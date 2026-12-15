"""Authenticated API for the portal."""
from datetime import date, datetime
import json
import os
from time import monotonic, sleep
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.agents.runtime import load_budget
from app.core.config import ROOT
from app.orchestration.workflow import HumanReview
from app.portal import catalog, regulatory_chat
from app.portal.auth import COOKIE, Credentials, Principal, authenticate, create_session, current_user, digest_token, origin
from app.portal.cases import context, establish, execute, run_case, workflow
from app.portal.storage import accessible, database, event, one, payload, query
from app.tools.helpers import instant
from app.tools.schemas import GraphIn, RegulationIn

router = APIRouter(prefix="/api/portal")
router.include_router(catalog.router)
router.include_router(regulatory_chat.router)
User = Annotated[Principal, Depends(current_user)]


class Launch(BaseModel):
    alert_id: str = Field(min_length=1, max_length=100)
    new_run: bool = False


class ReportEdit(BaseModel):
    version: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120, pattern=r"\S")
    observations: str = Field(default="", max_length=6000)
    sections: dict[Literal["executive_summary", "financial_findings", "regulatory_references", "limitations"],
                   Annotated[str, Field(max_length=3000)]] = Field(default_factory=dict, max_length=4)
    restore_original: bool = False


class ReviewInput(HumanReview):
    version: int = Field(ge=1)


class Assist(BaseModel):
    question: str = Field(min_length=2, max_length=500)


@router.post("/login")
def login(request: Request, response: Response, credentials: Credentials):
    origin(request)
    user = authenticate(request, credentials)
    with database(request) as conn:
        token = create_session(conn, user)
    response.set_cookie(COOKIE, token, httponly=True, secure=os.getenv("DZ_COOKIE_SECURE") == "1",
                        samesite="lax", max_age=28800, path="/api")
    return user


@router.get("/session")
def session(user: User):
    return user


@router.post("/logout")
def logout(request: Request, response: Response, _: User):
    origin(request)
    with database(request) as conn:
        conn.execute(text("DELETE FROM portal.sessions WHERE digest=:digest"),
                     {"digest": digest_token(request.cookies[COOKIE])})
    response.delete_cookie(COOKIE, path="/api")
    return {"signed_out": True}


@router.get("/investigations")
def investigations(request: Request, user: User, status: str = "", alert_id: str = "", page: Annotated[int, Query(ge=1, le=1000)] = 1):
    where = "WHERE (analyst=:name OR :admin) AND (:status='' OR status=:status) AND (:alert='' OR alert_id=:alert)"
    params = {"name": user.username, "admin": user.role == "admin", "status": status, "alert": alert_id, "offset": (page-1)*25}
    with database(request) as conn:
        items = query(conn, """SELECT id,alert_id,analyst,status,cutoff,created_at,updated_at FROM portal.cases """
                      + where + " ORDER BY updated_at DESC,id LIMIT 25 OFFSET :offset", **params)
        total = one(conn, "SELECT count(*) total FROM portal.cases " + where, **params)["total"]
    return {"items": items, "total": total, "page": page, "limit": 25}


@router.post("/investigations", status_code=202)
def launch(request: Request, user: User, body: Launch, background: BackgroundTasks):
    origin(request)
    ctx = establish(request, body.alert_id, user.username)
    with database(request) as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 31))"),
                     {"scope": f"{ctx.alert_id}:{user.username}"})
        row = one(conn, """SELECT * FROM portal.cases WHERE alert_id=:alert AND analyst=:analyst
                  ORDER BY (status IN ('queued','running','paused')) DESC,created_at DESC,id DESC LIMIT 1""",
                  alert=ctx.alert_id, analyst=user.username)
        if row is None or body.new_run and row["status"] not in ("queued", "running", "paused"):
            row = one(conn, """INSERT INTO portal.cases(id,alert_id,analyst,cutoff,status)
                      VALUES (:id,:alert,:analyst,:cutoff,'queued') RETURNING *""",
                      id=uuid4(), alert=ctx.alert_id, analyst=user.username, cutoff=ctx.as_of)
            event(conn, row["id"], "workflow.queued", {"actor": user.username})
    if row["status"] in ("queued", "failed"):
        background.add_task(run_case, request, row)
    return {"id": row["id"], "status": row["status"]}


@router.post("/investigations/{identifier}/recover", status_code=202)
def recover(request: Request, identifier: UUID, user: User, background: BackgroundTasks):
    origin(request)
    with database(request) as conn:
        row = accessible(conn, identifier, user, lock=True)
        if row["status"] in ("paused", "failed"):
            row = one(conn, """UPDATE portal.cases SET status='queued',cancel_requested=false,updated_at=now()
                      WHERE id=:id RETURNING *""", id=identifier)
            event(conn, identifier, "workflow.queued", {"actor": user.username, "recovery": True})
    if row["status"] in ("queued", "running"):
        background.add_task(run_case, request, row)
    return {"id": identifier, "status": row["status"]}


@router.post("/investigations/{identifier}/cancel", status_code=202)
def cancel_case(request: Request, identifier: UUID, user: User):
    origin(request)
    with database(request) as conn:
        row = accessible(conn, identifier, user, lock=True)
        if row["status"] not in ("queued", "running"):
            raise HTTPException(409, "This investigation is no longer running.")
        status = "paused" if row["status"] == "queued" else "running"
        conn.execute(text("UPDATE portal.cases SET cancel_requested=true,status=:status,updated_at=now() WHERE id=:id"),
                     {"id": identifier, "status": status})
        event(conn, identifier, "workflow.paused" if status == "paused" else "workflow.cancel_requested",
              {"actor": user.username})
    return {"status": status, "cancel_requested": True}


def visible(request, identifier, user):
    with database(request) as conn:
        return accessible(conn, identifier, user)


@router.get("/investigations/{identifier}")
def get_case(request: Request, identifier: UUID, user: User):
    row = visible(request, identifier, user)
    with database(request) as conn:
        evidence = query(conn, "SELECT fact,created_at FROM portal.evidence WHERE case_id=:id ORDER BY fact_id", id=identifier)
        latest = one(conn, "SELECT * FROM portal.report_revisions WHERE case_id=:id ORDER BY version DESC LIMIT 1", id=identifier)
        events = query(conn, "SELECT * FROM portal.events WHERE case_id=:id ORDER BY seq DESC LIMIT 100", id=identifier)
    return row | {"evidence": evidence, "report": latest, "events": list(reversed(events))}


@router.get("/investigations/{identifier}/events")
def stream(request: Request, identifier: UUID, user: User, last: Annotated[str | None, Header(alias="Last-Event-ID")] = None):
    visible(request, identifier, user)
    position = int(last) if last and last.isascii() and last.isdigit() and len(last) < 19 else 0

    def events():
        cursor = position
        until = monotonic() + 22
        while monotonic() < until:
            with database(request) as conn:
                row = accessible(conn, identifier, user)
                batch = query(conn, """SELECT seq,kind,payload,created_at FROM portal.events
                              WHERE case_id=:id AND seq>:seq ORDER BY seq LIMIT 100""", id=identifier, seq=cursor)
            for item in batch:
                cursor = item["seq"]
                yield f"id: {cursor}\ndata: {json.dumps(jsonable_encoder(item), ensure_ascii=False)}\n\n"
            if len(batch) < 100 and row["status"] not in ("queued", "running"):
                yield f"event: settled\ndata: {json.dumps({'status': row['status']})}\n\n"
                break
            yield ": heartbeat\n\n"
            sleep(0.7)

    return StreamingResponse(events(), media_type="text/event-stream", headers={
        "Cache-Control": "no-cache, no-store", "X-Accel-Buffering": "no",
    })


@router.get("/investigations/{identifier}/intel/{section}")
def intelligence(request: Request, identifier: UUID, user: User,
                 section: Literal["alert", "customer", "documents", "complaints", "transactions", "statistics", "profiles"]):
    row = visible(request, identifier, user)
    ctx = context(request, row)
    alert = execute(request, ctx, "get_alert", {"alert_id": row["alert_id"]})
    if section == "alert" or not alert["data"]:
        return alert
    data = alert["data"]["alert"]
    span = {"start_date": data["observation_start"], "end_date": data["observation_end"]}
    customer = {"customer_id": ctx.customer_id}
    account = {"account_id": data["account_id"], **span}
    name, args = {
        "customer": ("get_customer_profile", customer),
        "documents": ("get_kyc_documents", customer | {"limit": 25}),
        "complaints": ("get_customer_complaints", customer | span | {"limit": 20}),
        "transactions": ("get_transactions", account | {"limit": 25}),
        "statistics": ("calculate_statistics", account),
        "profiles": ("get_financial_profile", customer | {"limit": 15}),
    }[section]
    return execute(request, ctx, name, args)


@router.get("/investigations/{identifier}/documents/{document_id}/pdf")
def scoped_pdf(request: Request, identifier: UUID, document_id: str, user: User):
    from app.repositories.toolkit import ToolkitRepository, connect
    from app.tools.helpers import source
    ctx = context(request, visible(request, identifier, user))
    with connect(request.app.state.registry.reader) as connection:
        result, = ToolkitRepository(connection).resolve([source("document", document_id, ctx)], ctx)
    if result["state"] != "available":
        raise HTTPException(404, "Document unavailable in this historical scope.")
    record = result["record"]
    return catalog.pdf_file(ROOT / "data/enriched/documents", document_id + ".pdf",
                            record.get("file_sha256"), r"DZ-DOC-[0-9]+\.pdf")


@router.get("/graph/{alert_id}")
def graph(request: Request, alert_id: str, user: User, case_id: UUID | None = None,
          depth: Annotated[int, Query(ge=1, le=2)] = 1, start: date | None = None, end: date | None = None):
    row = visible(request, case_id, user) if case_id else None
    if row and row["alert_id"] != alert_id:
        raise HTTPException(404, "Investigation scope unavailable.")
    ctx = context(request, row) if row else establish(request, alert_id, user.username)
    alert = execute(request, ctx, "get_alert", {"alert_id": alert_id})
    if not alert["data"]:
        return alert
    data = alert["data"]["alert"]
    args = GraphIn(root_account_id=data["account_id"], start_date=start or datetime.fromisoformat(data["observation_start"]),
                   end_date=min(instant(end), ctx.as_of) if end else datetime.fromisoformat(data["observation_end"]),
                   max_hops=depth)
    return execute(request, ctx, "build_transaction_graph", args.model_dump(mode="json"))


@router.post("/investigations/{identifier}/regulations")
def scoped_regulations(request: Request, identifier: UUID, body: RegulationIn, user: User):
    origin(request)
    return execute(request, context(request, visible(request, identifier, user)), "search_regulations", body.model_dump(mode="json"))


@router.post("/investigations/{identifier}/evidence/{fact_id}/verify")
def reverify(request: Request, identifier: UUID, fact_id: str, user: User):
    origin(request)
    row = visible(request, identifier, user)
    with database(request) as conn:
        record = one(conn, "SELECT fact FROM portal.evidence WHERE case_id=:id AND fact_id=:fact", id=identifier, fact=fact_id)
    if not record:
        raise HTTPException(404, "Evidence unavailable.")
    result = execute(request, context(request, row), "verify_evidence", record["fact"]["verification_arguments"])
    with database(request) as conn:
        event(conn, identifier, "evidence.rechecked", {"actor": user.username, "fact_id": fact_id,
              "status": (result.get("data") or {}).get("verification_status", result["status"])})
    return result


@router.post("/investigations/{identifier}/assistant")
def assistant(request: Request, identifier: UUID, body: Assist, user: User):
    origin(request)
    row = visible(request, identifier, user)
    import re
    words = {term for term in re.findall(r"\w+", body.question.casefold()) if len(term) >= 4}
    draft = row["summary"].get("draft", {})
    facts = draft.get("facts", [])
    relevant = [fact for fact in facts if words & set(re.findall(r"\w+", (
        fact["description"] + " " + fact["id"]).casefold()))]
    mode = "verified_evidence_search"
    with database(request) as conn:
        accessible(conn, identifier, user, lock=True)
        count = one(conn, "SELECT count(*) count FROM portal.events WHERE case_id=:id AND kind='assistant.model'",
                    id=identifier)["count"]
        use_model = bool(facts and request.app.state.llm.configured and count < 4)
        event(conn, identifier, "assistant.model" if use_model else "assistant.retrieved", {"actor": user.username})
    if use_model:
        from app.agents.contracts import Selection
        from app.agents.runtime import Execution
        from app.services.llm.base import LLMError
        run = Execution(request.app.state.registry, context(request, row), request.app.state.llm, load_budget())
        candidates = {fact["id"]: fact for fact in facts[:16]}
        try:
            selected = run.ask("Case evidence assistant", Selection, {
                "question": body.question,
                "candidates": [{"id": fact["id"], "description": fact["description"]} for fact in candidates.values()],
            }, "Select the verified observations relevant to the question. Return no new narrative.")
            relevant = [candidates[key] for key in dict.fromkeys(selected.facts) if key in candidates]
            mode = "ai_selected_verified_evidence"
        except LLMError as exc:
            mode = "verified_evidence_search"
            with database(request) as conn:
                event(conn, identifier, "assistant.fallback", {"error": exc.code})
        with database(request) as conn:
            event(conn, identifier, "assistant.finished", {"usage": dict(run.usage), "matches": len(relevant)})
    return {"facts": relevant[:6], "missing": draft.get("missing_information", []), "mode": mode}



def revisions(conn, identifier):
    return query(conn, "SELECT * FROM portal.report_revisions WHERE case_id=:id ORDER BY version DESC LIMIT 50", id=identifier)


@router.get("/reports/{identifier}")
def report_versions(request: Request, identifier: UUID, user: User):
    row = visible(request, identifier, user)
    with database(request) as conn:
        return {"case": row, "items": revisions(conn, identifier)}


@router.post("/reports/{identifier}")
def save_report(request: Request, identifier: UUID, body: ReportEdit, user: User):
    origin(request)
    with database(request) as conn:
        row = accessible(conn, identifier, user, lock=True)
        latest = next(iter(revisions(conn, identifier)), None)
        if row["status"] not in ("awaiting_review", "changes_requested") or not latest or latest["version"] != body.version:
            raise HTTPException(409, "This report revision cannot be edited. Refresh and try again.")
        original = one(conn, "SELECT title,observations,sections FROM portal.report_revisions WHERE case_id=:id AND version=1",
                       id=identifier) if body.restore_original else None
        content = original or body.model_dump()
        result = one(conn, """INSERT INTO portal.report_revisions(case_id,version,author,title,observations,sections)
                     VALUES (:id,:v,:actor,:title,:notes,:sections) RETURNING *""", id=identifier, v=body.version+1,
                     actor=user.username, title=content["title"], notes=content["observations"],
                     sections=payload(content["sections"]))
        event(conn, identifier, "report.restored" if original else "report.revised",
              {"version": result["version"], "actor": user.username})
    return result


@router.post("/investigations/{identifier}/review")
def review_case(request: Request, identifier: UUID, body: ReviewInput, user: User):
    origin(request)
    with database(request) as conn:
        row = accessible(conn, identifier, user, lock=True)
        latest = next(iter(revisions(conn, identifier)), None)
        if row["status"] not in ("awaiting_review", "changes_requested") or not latest or latest["version"] != body.version:
            raise HTTPException(409, "Review requires the current draft revision.")
        review = body.model_dump(exclude={"version"})
        recorded = review | {"reviewer": user.username}
        if row["status"] == "awaiting_review":
            service = workflow(request, row, user.username)
            ctx = context(request, row)
            try:
                result = service.resume(identifier, ctx, reviewer=user.username, review=review)
            except ValueError:
                result = service.recover(identifier, ctx)
            if result.get("review") != recorded or result.get("__interrupt__"):
                raise HTTPException(409, "The workflow could not confirm this review.")
        status = body.disposition
        version = body.version+1
        conn.execute(text("""INSERT INTO portal.report_revisions(case_id,version,author,title,observations,sections,review)
                          VALUES (:id,:version,:actor,:title,:observations,:sections,:review)"""),
                     {"id": identifier, "version": version, "actor": user.username, "title": latest["title"],
                      "observations": latest["observations"], "sections": payload(latest["sections"]), "review": payload(recorded)})
        conn.execute(text("UPDATE portal.cases SET status=:status,updated_at=now() WHERE id=:id"), {"id": identifier, "status": status})
        event(conn, identifier, "human." + status, {"version": version, "actor": user.username, "notes": body.notes})
    return {"status": status, "version": version}


@router.get("/reports/{identifier}/pdf")
def export_report(request: Request, identifier: UUID, user: User, version: int | None = None, preview: bool = False):
    from app.portal.reports import render_pdf
    row = visible(request, identifier, user)
    with database(request) as conn:
        revision = one(conn, """SELECT * FROM portal.report_revisions WHERE case_id=:id
                       AND (CAST(:v AS integer) IS NULL OR version=:v) ORDER BY version DESC LIMIT 1""", id=identifier, v=version)
    if not revision or not row["summary"].get("draft"):
        raise HTTPException(404, "Report is unavailable.")
    ctx = context(request, row)
    alert = row["summary"].get("alert", {})
    customer = execute(request, ctx, "get_customer_profile", {"customer_id": ctx.customer_id}).get("data")
    draft = row["summary"]["draft"]
    if not draft.get("analysis") and alert:
        from app.agents.report_analysis import anchor_arguments, compose, customer_context, fallback_review, transaction_context, trigger_context

        args = {"account_id": alert["account_id"], "start_date": alert["observation_start"],
                "end_date": alert["observation_end"]}
        def tool(name, parameters):
            return execute(request, ctx, name, parameters).get("data") or {}

        trigger = trigger_context(tool("get_alert", {"alert_id": row["alert_id"]}))
        if alert.get("triggering_transaction_id"):
            anchor = tool("verify_evidence", anchor_arguments(alert))
            if anchor.get("verification_status") == "verified":
                trigger["anchor"] = anchor["historical_availability"].get("movement") or trigger["anchor"]
        stats = tool("calculate_statistics", args)
        comparison = tool("compare_activity", {key: alert[key] for key in (
            "account_id", "observation_start", "observation_end", "baseline_start", "baseline_end")
            if alert.get(key)})
        graph = tool("build_transaction_graph", {"root_account_id": alert["account_id"],
                     "start_date": args["start_date"], "end_date": args["end_date"], "max_nodes": 25, "max_edges": 50})
        citations = {}
        for fact in draft["facts"]:
            if fact["verification_arguments"]["claim_type"] == "regulatory_citation":
                verified = tool("verify_evidence", fact["verification_arguments"])
                if verified.get("verification_status") == "verified":
                    citations[fact["id"]] = verified["retrieved_value"]
        context_data = {"trigger": trigger, "customer": customer_context(customer or {}),
                        "transactions": transaction_context(alert, stats, comparison, graph)}
        legacy_checks = [fallback_review(trigger.get("rule"))]
        draft = draft | {"analysis": compose(alert, context_data, legacy_checks, citations, draft["facts"])}
        row = row | {"summary": row["summary"] | {"draft": draft}}
    pdf = render_pdf(row, revision, customer)
    with database(request) as conn:
        event(conn, identifier, "report.previewed" if preview else "report.exported", {"actor": user.username, "version": revision["version"],
              "disposition": (revision.get("review") or {}).get("disposition", "draft")})
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'{ "inline" if preview else "attachment" }; filename="DZ-{identifier}-v{revision["version"]}.pdf"',
                             "Cache-Control": "private, no-store"})


@router.get("/audit")
def audit(request: Request, user: User, kind: str = "", page: Annotated[int, Query(ge=1, le=1000)] = 1):
    args = {"name": user.username, "admin": user.role == "admin", "kind": kind+"%", "offset": (page-1)*30}
    where = "FROM portal.events e JOIN portal.cases c ON c.id=e.case_id WHERE (c.analyst=:name OR :admin) AND e.kind LIKE :kind"
    with database(request) as conn:
        items = query(conn, "SELECT e.* " + where + " ORDER BY seq DESC LIMIT 30 OFFSET :offset", **args)
        total = one(conn, "SELECT count(*) total " + where, **args)["total"]
    return {"items": items, "total": total, "page": page, "limit": 30}


@router.get("/evidence")
def evidence_directory(request: Request, user: User, page: Annotated[int, Query(ge=1, le=1000)] = 1):
    args = {"name": user.username, "admin": user.role == "admin", "offset": (page-1)*25}
    where = "FROM portal.evidence e JOIN portal.cases c ON c.id=e.case_id WHERE (c.analyst=:name OR :admin)"
    with database(request) as conn:
        items = query(conn, "SELECT e.*, c.alert_id " + where + " ORDER BY created_at DESC, fact_id LIMIT 25 OFFSET :offset", **args)
        total = one(conn, "SELECT count(*) total " + where, **args)["total"]
    return {"items": items, "total": total, "page": page, "limit": 25}


@router.get("/analytics")
def analytics(request: Request, user: User):
    scope = {"name": user.username, "admin": user.role == "admin"}
    with database(request) as conn:
        tools = query(conn, """SELECT e.payload->>'tool' AS name,count(*) AS value,
                      round(avg((e.payload->>'duration_ms')::numeric),1) avg_ms
                      FROM portal.events e JOIN portal.cases c ON c.id=e.case_id
                      WHERE e.kind='tool.finished' AND (c.analyst=:name OR :admin) GROUP BY 1 ORDER BY 2 DESC""", **scope)
        counts = one(conn, """SELECT count(*) investigations,count(*) FILTER (WHERE status='reviewed') reviewed,
                     coalesce(sum((summary->'usage'->>'prompt_tokens')::bigint),0) prompt_tokens,
                     coalesce(sum((summary->'usage'->>'completion_tokens')::bigint),0) completion_tokens
                     FROM portal.cases c WHERE c.analyst=:name OR :admin""", **scope)
        checks = query(conn, """SELECT payload->>'verification_status' name,count(*) value
                       FROM portal.events e JOIN portal.cases c ON c.id=e.case_id
                       WHERE (c.analyst=:name OR :admin) AND kind='tool.finished'
                       AND payload->>'verification_status' IS NOT NULL GROUP BY 1""", **scope)
        regulatory = one(conn, "SELECT (SELECT count(*) FROM regulatory.versions) versions,(SELECT count(*) FROM regulatory.chunks) passages")
    validation = {}
    for source, file, names in [
        ("Phase 5 median tool latency (ms)", ROOT / "data/reports/phase5/benchmark.json",
         ("get_alert", "build_transaction_graph", "verify_evidence")),
        ("Phase 6 median regulatory latency (ms)", ROOT / "data/regulatory/reports/benchmark.json",
         ("lexical", "hybrid", "citation")),
    ]:
        try:
            previous = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        validation[source] = {name: previous[name]["median_ms"] for name in names
                              if isinstance(previous.get(name), dict) and "median_ms" in previous[name]}
    return {"tools": tools, "counts": counts, "verification": checks, "regulatory": regulatory,
            "validation": validation}


@router.get("/settings")
def settings(request: Request, user: User):
    with database(request) as conn:
        corpus = one(conn, "SELECT (SELECT count(*) FROM regulatory.versions) versions,(SELECT count(*) FROM regulatory.chunks) passages")
    config = request.app.state.settings
    return {"profile": user, "version": config.app_version, "database": "operational", "corpus": corpus,
            "llm": {"configured": request.app.state.llm.configured, "model": config.llm_model, "provider": config.llm_provider},
            "limits": load_budget(), "retrieval": "hybrid" if request.app.state.registry.regulatory_model else "lexical",
            "embedding_model": "BAAI/bge-m3"}


@router.post("/settings/groq")
def test_groq(request: Request, user: User):
    origin(request)
    if user.role != "admin":
        raise HTTPException(403, "Connectivity test requires an administrator.")
    request.app.state.llm.test_connectivity()
    return {"status": "operational"}
