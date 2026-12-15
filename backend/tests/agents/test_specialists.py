from collections import Counter
from datetime import datetime, timezone
import json
from types import SimpleNamespace

from app.agents.contracts import Finding
from app.agents.demo import MockGroq
from app.agents.runtime import Budget, Execution
from app.agents.specialists import report, supervisor, verify
from app.services.llm.base import Completion
from app.tools.context import Authority, InvestigationContext, Policy


class FixtureRegistry:
    def __init__(self):
        self.authority = Authority()
        self.calls = Counter()

    def context(self):
        stamp = datetime(2025, 7, 1, tzinfo=timezone.utc)
        policy = Policy()
        return self.authority.seal(InvestigationContext(
            alert_id="alert", customer_id="customer", account_ids=("account",),
            identity="analyst", as_of=stamp, investigation_timestamp=stamp,
            permitted_tools=("get_alert", "verify_evidence"), limits=policy.tools, graph=policy.graph,
        ))

    def execute(self, name, args, context):
        self.authority.verify(context)
        assert name in context.permitted_tools
        self.calls[name] += 1
        if name == "get_alert":
            data = {"alert": {"alert_type": "R01", "account_id": "account", "priority": "HIGH",
                              "observation_start": "2025-06-01", "observation_end": "2025-07-01"},
                    "rule_hits": [{"rule_id": "R01", "rule_hit_id": "hit",
                                   "observed_values": {"amount_centimes": 101}}]}
        else:
            data = {"verification_status": "verified" if args["claimed_value"] == 101 else "contradicted",
                    "verified_source_references": args["source_references"]}
        return SimpleNamespace(model_dump=lambda **_: {"data": data, "status": "success"})


def test_report_includes_only_independently_verified_facts_and_records_usage():
    class LLM(MockGroq):
        def generate_structured(self, messages, tokens, timeout):
            role = messages[0].content
            reply = super().generate_structured(messages, tokens, timeout)
            if role.startswith("Report Writer"):
                return Completion(json.dumps({"facts": ["invented", "alert-observation"]}), 20, 10)
            return Completion(reply.text, 20, 10)

    registry = FixtureRegistry()
    run = Execution(registry, registry.context(), LLM(), Budget())
    _, _, seed = supervisor(run)
    _, _, repeated = supervisor(run)
    assert repeated == seed
    observation = seed.facts[0]
    contradicted = observation.model_copy(update={
        "id": "false", "verification_arguments": observation.verification_arguments | {"claimed_value": 102},
    })
    verified, assessment = verify(run, [seed, Finding(facts=[contradicted])])
    draft = report(run, verified, assessment)
    assert [item.id for item in draft.facts] == ["alert-observation"]
    assert draft.facts[0].references[0].record_id == "hit"
    assert "false: contradicted." in draft.uncertainties
    assert run.usage["prompt_tokens"] == 80 and run.usage["completion_tokens"] == 40
    assert registry.calls["get_alert"] == run.usage["cache_hits"] == 1


def test_invalid_structured_output_retries_then_falls_back():
    class Invalid:
        def generate_structured(self, *_):
            return Completion('{"branches":["bad"]}', 2, 1)

    registry = FixtureRegistry()
    run = Execution(registry, registry.context(), Invalid(), Budget())
    _, plan, seed = supervisor(run)
    assert plan.branches == ["customer", "transaction", "compliance"]
    assert "structured_output" in seed.limitations[0]
    assert run.usage["llm_calls"] == 2 and run.usage["prompt_tokens"] == 4


def test_hypothesis_assessment_keeps_only_verified_evidence_ids():
    class LLM(MockGroq):
        def generate_structured(self, messages, tokens, timeout):
            if messages[0].content.startswith("Evidence"):
                return Completion(json.dumps({"checks": [{
                    "hypothesis": "ordinary_customer_activity",
                    "rationale": "Ordinary activity remains a possible explanation.",
                    "support": ["alert-observation", "fabricated"],
                    "contradiction": ["unknown"],
                    "missing": "Check the explanation against payment records.",
                }]}))
            return super().generate_structured(messages, tokens, timeout)

    registry = FixtureRegistry()
    run = Execution(registry, registry.context(), LLM(), Budget())
    alert, _, seed = supervisor(run)
    verified, assessment = verify(run, [seed])
    draft = report(run, verified, assessment, alert)
    assert draft.analysis["hypotheses"][0]["support"] == ["alert-observation"]
    assert draft.analysis["hypotheses"][0]["contradiction"] == []
    assert draft.alternatives_to_test == ["ordinary_customer_activity"]
