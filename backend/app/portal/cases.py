"""Application adapter for the existing sealed toolkit and checkpointed workflow."""
from threading import Lock

from fastapi import HTTPException
from sqlalchemy import text

from app.agents.runtime import load_budget
from app.orchestration.checkpoints import PostgresCheckpoints
from app.orchestration.workflow import InvestigationPaused, InvestigationWorkflow
from app.portal.storage import database, event, payload, query
from app.tools.context import fingerprint
from app.tools.exceptions import ToolError

_guard = Lock()
_initialized = set()


def store(request):
    import os
    dsn = os.environ.get("INVESTIGATION_CHECKPOINT_DSN")
    if not dsn:
        # The application schema and checkpoint tables have independent access paths.
        dsn = request.app.state.engine.url.set(drivername="postgresql").render_as_string(hide_password=False)
    checkpoints = PostgresCheckpoints(dsn)
    with _guard:
        if dsn not in _initialized:
            checkpoints.setup()
            _initialized.add(dsn)
    return checkpoints


def establish(request, alert, identity, *, case_id=None, cutoff=None):
    registry = request.app.state.registry
    try:
        return registry.establish(alert, identity=identity, include_owned=True,
                                  investigation_id=str(case_id) if case_id else None, as_of=cutoff)
    except ToolError as exc:
        raise HTTPException(404, "Alert or investigation scope unavailable.") from exc


def execute(request, ctx, name, args):
    return request.app.state.registry.execute(name, args, ctx).model_dump(mode="json")


def workflow(request, row, reviewer=None):
    def observe(kind, details):
        with database(request) as conn:
            event(conn, row["id"], kind, details)

    def should_stop():
        with database(request) as conn:
            return conn.execute(text("SELECT cancel_requested FROM portal.cases WHERE id=:id"), {"id": row["id"]}).scalar()

    return InvestigationWorkflow(request.app.state.registry, request.app.state.llm, store(request),
                                 load_budget(), authorize_review=lambda identity, _: identity == reviewer,
                                 observe=observe, required_branches=("customer", "transaction", "compliance"),
                                 should_stop=should_stop)


def context(request, row):
    return establish(request, row["alert_id"], row["analyst"], case_id=row["id"], cutoff=row["cutoff"])


def persist(request, row, result):
    draft = result.get("draft")
    if draft is None:
        raise RuntimeError("Workflow completed without a draft.")
    status = "awaiting_review" if result.get("__interrupt__") else "reviewed" if (
        result.get("review", {}).get("disposition") == "reviewed") else "changes_requested"
    data = {k: result[k] for k in ("draft", "usage", "round_number", "review", "alert") if k in result}
    with database(request) as conn:
        verified_calls = {item["claim_key"]: item["seq"] for item in query(conn, """
            SELECT seq, payload->>'claim_key' claim_key FROM portal.events
            WHERE case_id=:id AND kind='tool.finished' AND payload->>'verification_status'='verified'
            ORDER BY seq
        """, id=row["id"])}
        for fact in draft["facts"]:
            if not (fact.get("references") or fact.get("provenance")):
                raise RuntimeError("Verified evidence is missing its source.")
            trace_id = verified_calls.get(fingerprint(fact["verification_arguments"]))
            record = fact | {"verification_event": trace_id}
            conn.execute(text("""
                INSERT INTO portal.evidence(case_id,fact_id,fact) VALUES (:id,:fact_id,:fact)
                ON CONFLICT DO NOTHING
            """), {"id": row["id"], "fact_id": fact["id"], "fact": payload(record)})
        conn.execute(text("""
            INSERT INTO portal.report_revisions(case_id,version,author,title,observations)
            VALUES (:id,1,:author,'Investigation report','') ON CONFLICT DO NOTHING
        """), {"id": row["id"], "author": row["analyst"]})
        conn.execute(text("UPDATE portal.cases SET status=:s,summary=:d,cancel_requested=false,updated_at=now() WHERE id=:id"),
                     {"id": row["id"], "s": status, "d": payload(data)})
        event(conn, row["id"], "workflow." + status, {"facts": len(draft["facts"]), "usage": result.get("usage", {})})


def run_case(request, row):
    with database(request) as conn:
        claimed = conn.execute(text("""
            UPDATE portal.cases SET status='running',cancel_requested=false,updated_at=now() WHERE id=:id
            AND (status IN ('queued','failed') OR (status='running' AND updated_at < now()-interval '7 minutes'))
            RETURNING id
        """), {"id": row["id"]}).scalar()
        if not claimed:
            return
        event(conn, row["id"], "workflow.running", {})
    try:
        result = workflow(request, row).start(row["id"], context(request, row))
        persist(request, row, result)
    except InvestigationPaused:
        with database(request) as conn:
            conn.execute(text("UPDATE portal.cases SET status='paused',updated_at=now() WHERE id=:id"), {"id": row["id"]})
            event(conn, row["id"], "workflow.paused", {})
    except Exception as exc:
        with database(request) as conn:
            conn.execute(text("UPDATE portal.cases SET status='failed',updated_at=now() WHERE id=:id"), {"id": row["id"]})
            event(conn, row["id"], "workflow.failed", {"error": type(exc).__name__})
