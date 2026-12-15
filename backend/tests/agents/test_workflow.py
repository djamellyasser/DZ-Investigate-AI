from concurrent.futures import ThreadPoolExecutor
from os import getenv
from threading import Barrier
from uuid import uuid4

import pytest

from app.agents.contracts import Finding
from app.agents.demo import MockGroq
from app.agents.runtime import Budget, Execution
from app.orchestration.checkpoints import PostgresCheckpoints
from app.orchestration.workflow import InvestigationWorkflow
from app.services.llm.base import Completion
from app.tools.exceptions import ToolError

from test_specialists import FixtureRegistry


@pytest.fixture
def postgres():
    dsn = getenv("INVESTIGATION_TEST_CHECKPOINT_DSN")
    if not dsn:
        pytest.skip("Set INVESTIGATION_TEST_CHECKPOINT_DSN to a disposable PostgreSQL database")
    store = PostgresCheckpoints(dsn)
    store.setup()
    return store


def test_parallel_research_and_human_review_survive_restart(postgres, monkeypatch):
    import app.orchestration.workflow as module

    first_wave = Barrier(3, timeout=5)
    def specialist(run, alert, round_number):
        if not round_number:
            first_wave.wait()
        return Finding()

    class ResearchLLM(MockGroq):
        def generate_structured(self, messages, *args):
            if messages[0].content.startswith("Evidence"):
                return Completion('{"research":["transaction"]}', 5, 3)
            return super().generate_structured(messages, *args)

    monkeypatch.setattr(module, "SPECIALISTS", {key: specialist for key in module.SPECIALISTS})
    registry = FixtureRegistry()
    budget = Budget()
    context = registry.context()
    review = {"disposition": "reviewed", "notes": "Evidence assembled for analyst follow-up."}
    def workflow(registry, store):
        return InvestigationWorkflow(registry, ResearchLLM(), store, budget,
                                     authorize_review=lambda identity, _: identity == "authorized-human")

    thread = uuid4()
    first = workflow(registry, postgres)
    state = first.start(thread, context)
    assert state["__interrupt__"] and state["round_number"] == 2
    assert state["usage"]["prompt_tokens"] == 15
    assert registry.calls["verify_evidence"] == 1
    assert state["usage"]["cache_hits"] == 2

    restarted_registry = FixtureRegistry()
    restarted = workflow(restarted_registry, PostgresCheckpoints(postgres.dsn))
    context = restarted_registry.context()
    with pytest.raises(PermissionError):
        restarted.resume(thread, context, reviewer="agent", review=review)
    with pytest.raises(ValueError):
        restarted.resume(thread, context, reviewer="authorized-human", review={"disposition": "fraud", "notes": "no"})
    with pytest.raises(ToolError):
        restarted.recover(thread, context.model_copy(update={"account_ids": ("outside",)}))
    with pytest.raises(PermissionError):
        altered = restarted_registry.authority.seal(context.model_copy(update={"account_ids": ("outside",)}))
        restarted.recover(thread, altered)
    with pytest.raises(PermissionError):
        from datetime import timedelta
        altered = restarted_registry.authority.seal(context.model_copy(update={"as_of": context.as_of - timedelta(days=1)}))
        restarted.recover(thread, altered)
    assert restarted.recover(thread, context)["__interrupt__"]
    resumed = restarted.resume(thread, context, reviewer="authorized-human", review=review)
    assert resumed["review"] == review | {"reviewer": "authorized-human"}
    assert resumed["draft"]["status"] == "draft" and not resumed.get("__interrupt__")
    assert not restarted_registry.calls
    with pytest.raises(ValueError):
        restarted.resume(thread, context, reviewer="authorized-human", review=review)


def test_recovery_reuses_durable_usage_after_worker_failure(postgres, monkeypatch):
    import app.orchestration.workflow as module

    thread = uuid4()
    registry = FixtureRegistry()
    ctx = registry.context()
    def fail(*_):
        raise RuntimeError("simulated worker failure")
    monkeypatch.setattr(module, "SPECIALISTS", {"customer": fail, "transaction": fail, "compliance": fail})
    first = InvestigationWorkflow(registry, MockGroq(), postgres, Budget(), authorize_review=lambda *_: False)
    with pytest.raises(RuntimeError, match="simulated worker"):
        first.start(thread, ctx)
    monkeypatch.setattr(module, "SPECIALISTS", {key: lambda *_: Finding() for key in module.SPECIALISTS})
    restarted = InvestigationWorkflow(registry, MockGroq(), postgres, Budget(), authorize_review=lambda *_: False)
    recovered = restarted.recover(thread, ctx)
    assert recovered["__interrupt__"] and recovered["usage"]["llm_calls"] == 5
    assert recovered["round_number"] == 2
    assert registry.calls["get_alert"] == 1


def test_budget_and_parallel_cache():
    registry = FixtureRegistry()
    run = Execution(registry, registry.context(), MockGroq(), Budget())
    with ThreadPoolExecutor(max_workers=3) as workers:
        results = list(workers.map(lambda _: run.tool("get_alert", {"alert_id": "alert"}), range(3)))
    assert results[0] == results[1] == results[2]
    assert run.usage["tool_calls"] == 1 and run.usage["cache_hits"] == 2
    run.deadline = 0
    from app.services.llm.base import LLMError
    with pytest.raises(LLMError, match="deadline"):
        run.tool("get_alert", {"alert_id": "different"})


def test_requested_pause_preserves_checkpoints_for_resume(postgres, monkeypatch):
    import app.orchestration.workflow as module

    registry = FixtureRegistry()
    ctx = registry.context()
    thread = uuid4()
    paused = False

    def trace(kind, details):
        nonlocal paused
        if kind == "agent.finished" and details["agent"] == "supervisor":
            paused = True

    monkeypatch.setattr(module, "SPECIALISTS", {key: lambda *_: Finding() for key in module.SPECIALISTS})
    workflow = InvestigationWorkflow(registry, MockGroq(), postgres, Budget(research_rounds=0),
                                     authorize_review=lambda *_: False, observe=trace,
                                     should_stop=lambda: paused)
    with pytest.raises(module.InvestigationPaused):
        workflow.start(thread, ctx)
    paused = False
    state = workflow.recover(thread, ctx)
    assert state["__interrupt__"]
    assert registry.calls["get_alert"] == 1
    assert state["usage"]["llm_calls"] == 3
