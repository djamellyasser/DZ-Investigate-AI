"""StateGraph orchestration with scoped recovery and mandatory human review."""
from operator import add
from time import monotonic
from time import time
from typing import Annotated, Literal, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from pydantic import Field

from app.agents import trace
from app.agents.contracts import Assessment, Branch, Finding, Structured
from app.agents.runtime import Execution
from app.agents.specialists import SPECIALISTS, report, supervisor, verify
from app.tools.context import fingerprint
from app.tools.schemas import Record


class HumanReview(Structured):
    disposition: Literal["reviewed", "changes_requested"]
    notes: str = Field(min_length=1, max_length=1500, pattern=r"\S")


class InvestigationState(TypedDict, total=False):
    alert: Record
    alert_id: str
    branches: list[Branch]
    visited_branches: list[Branch]
    round_number: int
    research_branches: list[Branch]
    findings: Annotated[list[Record], add]
    verified: Record
    assessment: Record
    draft: Record
    usage: dict[str, int]
    review: Record


class InvestigationPaused(Exception):
    """The operator requested a checkpoint-safe pause."""


def investigation_graph(run, checkpointer, approved_review=None, required_branches=(), should_stop=None):
    def plan(state):
        alert, proposal, seed = supervisor(run)
        branches = list(dict.fromkeys([*proposal.branches, *required_branches])) if alert else []
        run.observe("plan.created", {"branches": branches, "rule": alert.get("alert_type"),
                                     "reason": "Alert profile and specialist selection"})
        return {"alert": alert, "branches": branches,
                "findings": [seed.model_dump(mode="json")], "round_number": 0, "visited_branches": branches}

    def fanout(state):
        return [Send(branch, {"alert": state["alert"], "round_number": state["round_number"]})
                for branch in state["branches"]] or ["verify"]

    def specialist(branch):
        def analyze(task):
            finding = SPECIALISTS[branch](run, task["alert"], task["round_number"])
            return {"findings": [finding.model_dump(mode="json")]}
        return analyze

    def evidence(state):
        verified, assessment = verify(run, [Finding.model_validate(item) for item in state["findings"]])
        requested = list(assessment.research)
        # Try newly relevant specialists once even when model assessment is unavailable.
        unlocked = {"identity_documentation": "customer", "complaint_followup": "customer",
                    "regulatory_applicability": "compliance", "counterparty_context": "transaction"}
        visited = set(state.get("visited_branches", state["branches"]))
        requested.extend(unlocked[gap] for gap in verified.missing
                         if gap in unlocked and unlocked[gap] not in visited)
        if not verified.facts:
            requested.extend(state["branches"])
        # A citation gap can be addressed with a different, bounded source query.
        if "compliance" in state["branches"] and not any(
            fact.verification_arguments["claim_type"] == "regulatory_citation" for fact in verified.facts
        ):
            requested.append("compliance")
        return {"verified": verified.model_dump(mode="json"), "assessment": assessment.model_dump(mode="json"),
                "research_branches": list(dict.fromkeys(requested))}

    def next_step(state):
        if (state["alert"] and state["round_number"] < run.budget.research_rounds
                and state["research_branches"]
                and run.can_research()):
            return "research"
        reason = "required_checks_finished"
        if state["research_branches"]:
            reason = "execution_budget_reached" if not run.can_research() else "iteration_limit_reached"
        if (state["verified"].get("missing") or any(check.get("contradiction") for check in state["assessment"].get("checks", []))) and reason == "required_checks_finished":
            reason = "human_input_required"
        run.observe("plan.stopped", {"reason": reason, "pending_branches": state["research_branches"]})
        return "report"

    def research(state):
        run.observe("plan.updated", {"branches": state["research_branches"],
                                     "reason": "Evidence assessment identified follow-up research",
                                     "round": state["round_number"] + 1})
        return {"branches": state["research_branches"],
                "visited_branches": list(dict.fromkeys([*state.get("visited_branches", state["branches"]), *state["research_branches"]])),
                "round_number": state["round_number"] + 1}

    def draft(state):
        output = report(run, Finding.model_validate(state["verified"]), Assessment.model_validate(state["assessment"]), state["alert"])
        return {"draft": output.model_dump(mode="json"), "usage": dict(run.usage)}

    def review(state):
        received = interrupt({"kind": "investigation_draft_review", "alert_id": state["alert_id"]})
        if approved_review is None or received != approved_review:
            # Replayed review commands are accepted only through the authenticated service boundary.
            raise PermissionError("An authorized human review is required.")
        return {"review": approved_review}

    def traced(name, node):
        def invoke(state):
            if should_stop and should_stop():
                raise InvestigationPaused()
            token = trace.start(name, state.get("round_number", 0))
            started = monotonic()
            try:
                run.observe("agent.started", {})
                try:
                    result = node(state)
                except Exception as exc:
                    run.observe("agent.failed", {"error": type(exc).__name__,
                                                "duration_ms": round((monotonic() - started) * 1000, 1)})
                    raise
                run.observe("agent.finished", {"duration_ms": round((monotonic() - started) * 1000, 1),
                                               "output": trace.node_result(result),
                                               "verification": "verified" if name in ("verify", "report") else "candidate"})
                if name == "supervisor":
                    for branch in SPECIALISTS.keys() - set(result["branches"]):
                        run.observe("agent.skipped", {"agent": branch, "reason": "No branch was planned for this alert."})
                return result
            finally:
                trace.execution.reset(token)
        return invoke

    graph = StateGraph(InvestigationState)
    graph.add_edge(START, "supervisor")
    graph.add_node("supervisor", traced("supervisor", plan))
    graph.add_conditional_edges("supervisor", fanout, [*SPECIALISTS, "verify"])
    for branch in SPECIALISTS:
        graph.add_node(branch, traced(branch, specialist(branch)))
        graph.add_edge(branch, "verify")
    graph.add_node("verify", traced("verify", evidence))
    graph.add_conditional_edges("verify", next_step, ["research", "report"])
    graph.add_node("research", traced("research", research))
    graph.add_conditional_edges("research", fanout, [*SPECIALISTS, "verify"])
    graph.add_node("report", traced("report", draft))
    graph.add_edge("report", "human_review")
    graph.add_node("human_review", review)
    graph.add_edge("human_review", END)
    return graph.compile(checkpointer=checkpointer)


class InvestigationWorkflow:
    """Application service. Contexts and reviewer identities come from the authenticated caller."""

    def __init__(self, registry, llm, checkpoints, budget, *, authorize_review, observe=None, required_branches: tuple[Branch, ...] = (), should_stop=None):
        self.registry, self.llm, self.checkpoints, self.budget = registry, llm, checkpoints, budget
        self.authorize_review = authorize_review
        self.observe = observe
        self.required_branches = required_branches
        self.should_stop = should_stop

    def start(self, thread_id, context):
        return self._invoke(thread_id, context, create=True)

    def recover(self, thread_id, context):
        """Continue failed computation or return an existing pending/completed snapshot."""
        return self._invoke(thread_id, context)

    def resume(self, thread_id, context, *, reviewer, review):
        self.registry.authority.verify(context)
        if not self.authorize_review(reviewer, context):
            raise PermissionError("Reviewer is unauthorized for this investigation.")
        validated = HumanReview.model_validate(review).model_dump(mode="json")
        return self._invoke(thread_id, context, review=validated | {"reviewer": reviewer})

    def _invoke(self, thread_id, context, *, create=False, review=None):
        self.registry.authority.verify(context)
        thread_id = str(UUID(str(thread_id)))
        binding = fingerprint({"scope": context.model_dump(mode="json", exclude={"seal"}),
                               "budget": self.budget.model_dump(mode="json")})
        config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 20}
        with self.checkpoints.thread(thread_id) as (checkpointer, journal):
            expires_at, usage, cache = journal.load(binding, time() + self.budget.timeout_seconds, create=create)
            run = Execution(self.registry, context, self.llm, self.budget, expires_at=expires_at,
                            prior_usage=usage, cache=cache, persist=journal.save, observe=self.observe)
            graph = investigation_graph(run, checkpointer, approved_review=review, required_branches=self.required_branches, should_stop=self.should_stop)
            snapshot = graph.get_state(config)
            pending = snapshot.interrupts
            if review is not None:
                if len(pending) != 1:
                    raise ValueError("Investigation is not awaiting human review.")
                input_value = Command(resume={pending[0].id: review})
            elif pending or snapshot.values and not snapshot.next:
                return dict(snapshot.values) | ({"__interrupt__": pending} if pending else {})
            else:
                input_value = None if snapshot.values else {"alert_id": context.alert_id}
            return graph.invoke(input_value, config, durability="sync", version="v1")
