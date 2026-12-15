"""Read-only operational directories and dashboard projections."""
from datetime import date, datetime, timezone
from io import StringIO
from pathlib import Path
import csv
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.config import ROOT
from app.portal.auth import Principal, current_user
from app.portal.cases import establish, execute
from app.portal.storage import database, one, query
from app.rag.config import settings
from app.rag.service import search
from app.storage.objects import ObjectStorageError, read_bytes
from app.repositories.banking import BankingRepository
from app.repositories.toolkit import ToolkitRepository, connect
from app.tools.helpers import portable_document

router = APIRouter()
User = Annotated[Principal, Depends(current_user)]


class ListFilters(BaseModel):
    q: str = Field(default="", max_length=120)
    page: int = Field(default=1, ge=1, le=5000)
    limit: int = Field(default=25, ge=1, le=100)
    start: date | None = None
    end: date | None = None
    status: str = Field(default="", max_length=40)
    category: str = Field(default="", max_length=60)
    priority: str = Field(default="", max_length=20)
    sender: str = Field(default="", max_length=100)
    receiver: str = Field(default="", max_length=100)
    minimum: int | None = Field(default=None, ge=0, le=10**15)
    maximum: int | None = Field(default=None, ge=0, le=10**15)
    customer: str = Field(default="", max_length=100)


# SQL identifiers and predicates are fixed by this server-side resource map.
DIRECTORIES = {
    "alerts": ("banking.alerts a", "a.*", "created_at DESC, alert_id", """
        AND (:q='' OR concat_ws(' ',alert_id, customer_id, account_id, alert_type, trigger_reason) ILIKE :match)
        AND (:status='' OR status=:status) AND (:category='' OR alert_type=:category)
        AND (:priority='' OR priority=:priority)
        AND (CAST(:start AS date) IS NULL OR created_at>=CAST(:start AS date))
        AND (CAST(:end AS date) IS NULL OR created_at<CAST(:end AS date)+1)"""),
    "customers": ("banking.customers c", """
        customer_id,first_name,last_name,wilaya,occupation,customer_type,monthly_income_centimes
        """, "last_name,first_name,customer_id", """
        AND (:q='' OR concat_ws(' ',customer_id,first_name,last_name,wilaya,occupation) ILIKE :match)
        AND (:category='' OR customer_type=:category)"""),
    "transactions": ("banking.transactions t", """
        transaction_id,timestamp,sender_account_id,receiver_account_id,amount_centimes,currency,
        transaction_type,payment_channel,transaction_status,description,payment_instrument,merchant_id
        """, "timestamp DESC,transaction_id DESC", """
        AND (:q='' OR concat_ws(' ',transaction_id,sender_account_id,receiver_account_id,transaction_type) ILIKE :match)
        AND (:status='' OR transaction_status=:status) AND (:category='' OR payment_channel=:category)
        AND (:sender='' OR sender_account_id=:sender) AND (:receiver='' OR receiver_account_id=:receiver)
        AND (CAST(:start AS date) IS NULL OR timestamp>=CAST(:start AS date))
        AND (CAST(:end AS date) IS NULL OR timestamp<CAST(:end AS date)+1)
        AND (CAST(:minimum AS bigint) IS NULL OR amount_centimes>=:minimum)
        AND (CAST(:maximum AS bigint) IS NULL OR amount_centimes<=:maximum)"""),
    "documents": ("banking.documents d", """
        document_id,customer_id,account_id,document_title,document_type,verification_status,
        document_status,expiration_date,requested_date, file_path IS NOT NULL AS has_pdf
        """, "requested_date DESC,document_id", """
        AND (:q='' OR concat_ws(' ',document_id,customer_id,document_title,document_type) ILIKE :match)
        AND (:status='' OR document_status=:status) AND (:category='' OR document_type=:category)
        AND (:customer='' OR customer_id=:customer)"""),
}


def list_rows(request, kind, params, *, export=False):
    table, columns, order, where = DIRECTORIES[kind]
    values = params.model_dump() | {"match": f"%{params.q}%", "size": 5000 if export else params.limit,
                                    "offset": 0 if export else (params.page - 1) * params.limit}
    with database(request) as conn:
        if export:
            return query(conn, f"SELECT {columns} FROM {table} WHERE true {where} ORDER BY {order} LIMIT :size", **values)
        total = one(conn, f"SELECT count(*) total FROM {table} WHERE true {where}", **values)["total"]
        rows = query(conn, f"SELECT {columns} FROM {table} WHERE true {where} ORDER BY {order} LIMIT :size OFFSET :offset", **values)
    return {"items": rows, "total": total, "page": params.page, "limit": params.limit}


@router.get("/directory/{kind}")
def directory(request: Request, kind: Literal["alerts", "customers", "transactions", "documents"],
              filters: Annotated[ListFilters, Query()], _: User):
    return list_rows(request, kind, filters)


@router.get("/transactions/export")
def export_transactions(request: Request, filters: Annotated[ListFilters, Query()], user: User):
    if user.role != "admin":
        raise HTTPException(403, "Transaction export requires an administrator.")
    rows = list_rows(request, "transactions", filters, export=True)
    buf = StringIO()
    if rows:
        fields = list(rows[0])
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: "'" + val if isinstance(val, str) and val.lstrip().startswith(("=", "+", "-", "@"))
                             else val for key, val in row.items()})
    return Response(buf.getvalue(), media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="dz-transactions.csv"', "X-Export-Limit": "5000",
    })


@router.get("/alerts/{alert_id}")
def alert_detail(request: Request, alert_id: str, user: User):
    ctx = establish(request, alert_id, user.username)
    result = execute(request, ctx, "get_alert", {"alert_id": alert_id})
    if not result["data"]:
        raise HTTPException(404, "Alert unavailable at the historical cutoff.")
    alert = result["data"]["alert"]
    account = execute(request, ctx, "get_account_details", {"account_id": alert["account_id"]})
    customer = execute(request, ctx, "get_customer_profile", {"customer_id": ctx.customer_id})
    return result["data"] | {"as_of": ctx.as_of, "customer": customer["data"], "account": account["data"]}


@router.get("/customers/{identifier}")
def customer_detail(request: Request, identifier: str, _: User):
    today = datetime.now(timezone.utc)
    with database(request) as conn:
        customer = one(conn, "SELECT * FROM banking.customers WHERE customer_id=:id", id=identifier)
        if not customer:
            raise HTTPException(404, "Customer unavailable.")
        accounts = query(conn, "SELECT * FROM banking.accounts WHERE customer_id=:id ORDER BY account_id", id=identifier)
        kyc = query(conn, "SELECT * FROM banking.kyc_profiles WHERE customer_id=:id ORDER BY valid_from DESC LIMIT 24", id=identifier)
        history = BankingRepository(conn)
        documents = [portable_document(dict(row)) for row in history.documents(identifier, as_of=today)]
        profiles = history.financial_profiles(identifier, as_of=today)
        complaints = history.complaints(identifier, as_of=today)
        alerts = query(conn, "SELECT alert_id,alert_type,priority,status,created_at FROM banking.alerts WHERE customer_id=:id", id=identifier)
        activity = query(conn, """
            WITH owned AS (SELECT array_agg(account_id) ids FROM banking.accounts WHERE customer_id=:id)
            SELECT to_char(t.timestamp AT TIME ZONE 'Africa/Algiers','YYYY-MM') AS "month",
                coalesce(sum(t.amount_centimes) FILTER (WHERE t.receiver_account_id=ANY(ids)
                    AND NOT coalesce(t.sender_account_id=ANY(ids),false)),0)::bigint inflow_centimes,
                coalesce(sum(t.amount_centimes) FILTER (WHERE t.sender_account_id=ANY(ids)
                    AND NOT coalesce(t.receiver_account_id=ANY(ids),false)),0)::bigint outflow_centimes
            FROM banking.transactions t CROSS JOIN owned
            WHERE t.transaction_status='completed' AND t.timestamp<:as_of
            AND (t.sender_account_id=ANY(ids) OR t.receiver_account_id=ANY(ids))
            GROUP BY 1 ORDER BY 1
        """, id=identifier, as_of=today)
    return {"customer": customer, "accounts": accounts, "kyc": kyc, "documents": documents, "profiles": profiles,
            "complaints": complaints, "alerts": alerts, "monthly_flows": activity, "as_of": today}


def document_record(request, identifier):
    with database(request) as conn:
        row = one(conn, "SELECT * FROM banking.documents WHERE document_id=:id", id=identifier)
    if not row:
        raise HTTPException(404, "Document unavailable.")
    return row


def pdf_file(directory: Path, filename: str, expected: str | None, pattern: str):
    from hashlib import sha256
    if not re.fullmatch(pattern, filename):
        raise HTTPException(404, "PDF unavailable.")
    path = directory / filename
    if not expected:
        raise HTTPException(404, "PDF unavailable.")
    prefix = "regulatory/raw" if directory.name == "raw" else "enriched/documents"
    try:
        content = read_bytes(f"{prefix}/{filename}", local_path=path)
    except ObjectStorageError:
        raise HTTPException(404, "PDF unavailable in configured document storage.") from None
    if sha256(content).hexdigest() != expected:
        raise HTTPException(409, "PDF integrity check failed.")
    return Response(content, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{filename}"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/documents/{identifier}")
def document_detail(request: Request, identifier: str, _: User):
    return portable_document(document_record(request, identifier))


@router.get("/documents/{identifier}/pdf")
def document_pdf(request: Request, identifier: str, _: User):
    row = document_record(request, identifier)
    return pdf_file(ROOT / "data/enriched/documents", Path(row["file_path"] or "").name, row["file_sha256"], r"DZ-DOC-[0-9]+\.pdf")


@router.get("/regulations")
def regulations(request: Request, _: User, q: Annotated[str, Query(min_length=2, max_length=500)],
                as_of: date | None = None, language: Literal["fr", "ar", "en"] | None = None):
    day = min(as_of or date.today(), date.today())
    registry = request.app.state.registry
    with connect(registry.reader) as conn:
        rows, notes = search(ToolkitRepository(conn), q, day, settings(), language=language,
                             top_k=8, model=registry.regulatory_model)
    return {"items": rows, "limitations": notes, "as_of": day}


@router.get("/regulations/{identifier}/pdf")
def regulation_pdf(request: Request, identifier: str, _: User, as_of: date | None = None):
    registry = request.app.state.registry
    with connect(registry.reader) as conn:
        row = ToolkitRepository(conn).scalar("SELECT regulatory_read.citation_at(:id,:day,false)",
                                             id=identifier, day=min(as_of or date.today(), date.today()))
    if not row:
        raise HTTPException(404, "Regulatory source unavailable at this date.")
    return pdf_file(ROOT / "data/regulatory/raw", row["file_path"], row["source_sha256"], r"[a-z0-9-]+\.pdf")


@router.get("/dashboard")
def dashboard(request: Request, user: User):
    scope = {"name": user.username, "admin": user.role == "admin"}
    with database(request) as conn:
        priorities = query(conn, "SELECT priority AS name,count(*) AS value FROM banking.alerts GROUP BY priority")
        rules = query(conn, "SELECT alert_type AS name,count(*) AS value FROM banking.alerts GROUP BY alert_type ORDER BY name")
        channels = query(conn, "SELECT payment_channel AS name,count(*) AS value FROM banking.transactions GROUP BY payment_channel ORDER BY value DESC")
        volume = one(conn, """SELECT count(*) attempts,count(*) FILTER(WHERE transaction_status='completed') completed,
                   coalesce(sum(amount_centimes) FILTER(WHERE transaction_status='completed'),0)::bigint cents FROM banking.transactions""")
        months = query(conn, """SELECT to_char(timestamp AT TIME ZONE 'Africa/Algiers','YYYY-MM') name,count(*) value
                       FROM banking.transactions GROUP BY 1 ORDER BY 1""")
        status = query(conn, """SELECT status name,count(*) value FROM portal.cases
                       WHERE analyst=:name OR :admin GROUP BY status""", **scope)
        recent = query(conn, """SELECT alert_id,alert_type,priority,status,customer_id,created_at
                       FROM banking.alerts ORDER BY created_at DESC,alert_id LIMIT 6""")
        demo = query(conn, """SELECT DISTINCT ON(alert_type) alert_id,alert_type,priority,status,customer_id,created_at
                     FROM banking.alerts WHERE alert_type IN ('R01','R09','R10')
                     ORDER BY alert_type, priority, alert_id""")
        cases = query(conn, """SELECT id,alert_id,status,analyst,created_at,updated_at FROM portal.cases
                      WHERE analyst=:name OR :admin ORDER BY updated_at DESC LIMIT 6""", **scope)
        activity = query(conn, """SELECT e.seq,e.kind,e.case_id,e.created_at,e.payload FROM portal.events e
                         JOIN portal.cases c ON c.id=e.case_id WHERE c.analyst=:name OR :admin
                         ORDER BY e.seq DESC LIMIT 8""", **scope)
    # The canonical demonstrations come from the existing toolkit database function.
    with connect(request.app.state.registry.reader) as conn:
        canonical = {row["alert_type"]: row["alert_id"] for row in
                     query(conn, "SELECT * FROM toolkit_read.demo_alerts()")}
    return {"priorities": priorities, "rules": rules, "channels": channels, "volume": volume, "months": months,
            "status": status, "recent_alerts": recent, "recent_cases": cases, "activity": activity,
            "demo": [row | {"alert_id": canonical.get(row["alert_type"], row["alert_id"])} for row in demo]}
