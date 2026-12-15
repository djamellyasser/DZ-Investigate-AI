from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
from statistics import median
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import ROOT, get_settings
from app.db.session import build_engine
from app.repositories.toolkit import ToolkitRepository, connect, toolkit_engines
from app.tools import build_registry
from app.tools.context import InvestigationContext, ZONE, load_policy
from app.tools.demo import audit_demo, setup, walk
from app.tools.helpers import portable_document
from app.tools.relationship_tools import walk as graph_walk
from app.tools.schemas import ActivityIn

CUT = datetime(2025, 7, 1, tzinfo=ZONE)


def test_registry_schema_and_sealed_context():
    registry = build_registry(None, None, load_policy())
    assert len(registry.catalog()) == 14
    assert sum(not tool["available"] for tool in registry.catalog()) == 0
    assert all(tool["input_schema"]["type"] == "object" and tool["output_schema"]["type"] == "object" for tool in registry.catalog())
    p = load_policy()
    c = registry.authority.seal(InvestigationContext(
        alert_id="alert", customer_id="customer", account_ids=("account",), as_of=CUT,
        investigation_timestamp=CUT, permitted_tools=("get_transactions", "search_regulations"),
        identity="test", limits=p.tools, graph=p.graph,
    ))
    assert registry.execute("get_transactions", {"account_id": "outside", "start_date": "2025-06-01",
                                                "end_date": "2025-07-01"}, c).status == "permission_denied"
    assert registry.execute("get_transactions", {"account_id": "account"}, c).status == "invalid_input"
    assert registry.execute("search_regulations", {"query": "test", "as_of": "2026-05-01"}, c).status == "invalid_input"
    assert registry.execute("search_regulations", {"query": "test"}, c.model_copy(update={"draft_writer": True})).status == "permission_denied"
    token = registry.authority.cursor(c, "bound", 8)
    assert registry.authority.unpack(c, "bound", token) == 8
    from app.tools.exceptions import ToolError
    with pytest.raises(ToolError):
        registry.authority.unpack(c, "another-query", token)
    with pytest.raises(ValidationError):
        ActivityIn(account_id="x", customer_id="y", start_date=date(2025, 6, 1), end_date=CUT)
    assert c.safe_day == date(2025, 6, 30)


def test_graph_boundaries_and_portable_document():
    rows = [
        {"transaction_id": "1", "sender_account_id": "A", "receiver_account_id": "B"},
        {"transaction_id": "2", "sender_account_id": "B", "receiver_account_id": "A"},
        {"transaction_id": "3", "sender_account_id": "B", "receiver_account_id": "outside"},
        {"transaction_id": "4", "sender_account_id": "outside", "receiver_account_id": "foreign"},
    ]
    depth, links = graph_walk(rows, "A", {"A", "B"}, 2, "both")
    assert depth == {"A": 0, "B": 1, "outside": 2}
    assert set(links) == {("A", "B"), ("B", "A"), ("B", "outside")}
    assert portable_document({"document_id": "DZ-DOC-1", "file_path": "../evaluation/answers.pdf"})["document_reference"] is None
    assert portable_document({"document_id": "DZ-DOC-1", "file_path": "documents/DZ-DOC-1.pdf"})["document_reference"] == "documents/DZ-DOC-1.pdf"


def test_live_readonly_demonstrations():
    if os.getenv("RUN_PHASE5_POSTGRES") != "1":
        pytest.skip("Set RUN_PHASE5_POSTGRES=1")
    reader, writer = toolkit_engines()
    try:
        registry, examples, before = setup(reader, writer)
        for example in examples:
            demo, ctx, _ = walk(registry, example["alert_id"])
            assert audit_demo(registry, demo, ctx) > 10
            assert demo["results"]["verify_rule_observation"]["data"]["verification_status"] == "verified"
            stats = demo["results"]["calculate_statistics"]["data"]
            prov = stats["provenance"]
            wrong = registry.execute("verify_evidence", {
                "claim_type": "transaction_count", "claimed_value": stats["figures"]["attempts"] + 1,
                "calculation_parameters": {"account_id": prov["scope"][0], "start_date": prov["start"],
                                           "end_date": prov["end_exclusive"]},
            }, ctx)
            assert wrong.data["verification_status"] == "contradicted"
            missing = registry.execute("verify_evidence", {"claim_type": "transaction_exists",
                "source_references": [{"source_type": "transaction", "record_id": "NONEXISTENT"}]}, ctx)
            assert missing.data["verification_status"] == "missing_source"
            denied = registry.execute("save_investigation", {"alert_id": ctx.alert_id, "draft_observations": ["Draft"],
                "verified_source_references": [{"source_type": "alert", "record_id": ctx.alert_id}]}, ctx)
            assert denied.status == "permission_denied"
            account = demo["results"]["get_account_details"]["data"]["account"]["account_id"]
            args = {"account_id": account, "start_date": "2025-01-01", "end_date": ctx.as_of.isoformat(), "limit": 1}
            first = registry.execute("get_transactions", args, ctx)
            assert first.metadata.has_more
            second = registry.execute("get_transactions", args | {"cursor": first.data["next_cursor"]}, ctx)
            assert second.data["transactions"][0]["transaction_id"] != first.data["transactions"][0]["transaction_id"]
            assert all(datetime.fromisoformat(row["timestamp"]) < ctx.as_of for row in second.data["transactions"])
            profile = demo["results"]["get_financial_profile"]["data"]["profiles"][0]
            check = registry.execute("verify_evidence", {
                "claim_type": "financial_profile_value", "field": "completed_transaction_count",
                "claimed_value": profile["completed_transaction_count"],
                "source_references": [{"source_type":"financial_profile","record_id":profile["financial_profile_id"]}],
            }, ctx)
            assert check.data["verification_status"] == "verified"
            docs = demo["results"]["get_kyc_documents"]["data"]["documents"]
            if docs:
                doc = docs[0]
                check = registry.execute("verify_evidence", {
                    "claim_type":"document_hash","claimed_value":doc["content_hash"],
                    "source_references":[{"source_type":"document","record_id":doc["document_id"]}],
                }, ctx)
                assert check.data["verification_status"] == "verified"
        assert setup(reader, writer)[2] == before
    finally:
        reader.dispose()
        writer.dispose()


@pytest.fixture(scope="module")
def draft_db():
    if os.getenv("RUN_PHASE5_POSTGRES") != "1":
        pytest.skip("Set RUN_PHASE5_POSTGRES=1 to use a disposable PostgreSQL database")
    settings = get_settings()
    admin = build_engine(settings)
    name = "dz_phase5_test_" + uuid4().hex[:12]
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    url = admin.url.set(database=name).render_as_string(hide_password=False)
    engine = build_engine(settings.model_copy(update={"database_url": SecretStr(url)}))
    try:
        config = Config(str(ROOT / "backend/alembic.ini"))
        with engine.begin() as conn:
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            sql = (ROOT / "scripts/configure_toolkit_access.sql").read_text()
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(sql.removeprefix("BEGIN;\n").removesuffix("COMMIT;\n"))
                cursor.execute("""
                    INSERT INTO banking.institutions VALUES ('I','Fictional','Commercial bank','Algeria',ARRAY['Branch'],'synthetic');
                    INSERT INTO banking.customers VALUES ('C','Fictional','Scope',30,'Alger','Alger Centre','Test','employed','employee',1000,'Salary','2024-01-01','synthetic');
                    INSERT INTO banking.accounts VALUES ('A','C','I','Current account','2024-01-02',1000,1100,'DZD','active','synthetic');
                    INSERT INTO banking.transactions VALUES ('T','2025-06-01 10:00+01',NULL,'A',100,'DZD','Cash deposit','Branch','Cash',NULL,'completed','Fixture','synthetic');
                    INSERT INTO banking.alerts (
                      alert_id,account_id,triggering_transaction_id,alert_type,priority,trigger_reason,status,created_at,
                      customer_id,fingerprint,observation_start,observation_end,baseline_start,baseline_end,monitoring_timestamp,
                      triggered_rule_count,engine_version,configuration_hash,source,priority_explanation,synthetic)
                    VALUES ('ALT','A','T','R01','LOW','Fixture','OPEN','2025-07-01 00:00+01','C','fixture','2025-06-01 00:00+01',
                            '2025-07-01 00:00+01','2025-05-01 00:00+01','2025-06-01 00:00+01','2025-07-01 00:00+01',
                            1,'test','test','synthetic','Fixture',true);
                """)
        yield engine
    finally:
        engine.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


def test_draft_lifecycle_role_and_rollback(draft_db):
    registry = build_registry(draft_db, draft_db, load_policy())
    ctx = registry.establish("ALT", identity="disposable-analyst", draft_writer=True)
    spec = {"alert_id": "ALT", "draft_observations": ["Synthetic note"], "verified_source_references": [
        {"source_type": "transaction", "record_id": "T"}
    ]}
    first = registry.execute("save_investigation", spec, ctx)
    assert first.status == "success" and first.data["revision"] == 1
    early = registry.establish("ALT", identity="historical", as_of=datetime(2025, 6, 1, 8, tzinfo=ZONE))
    balance = registry.execute("get_account_details", {"account_id": "A"}, early)
    assert balance.data["account"]["balance_at_centimes"] == 1000
    unavailable = registry.execute("verify_evidence", {"claim_type": "transaction_exists",
        "source_references": [{"source_type": "transaction", "record_id": "T"}]}, early)
    assert unavailable.data["verification_status"] == "unavailable_at_cutoff"
    samples = [first.metadata.execution_time_ms]
    for _ in range(3):
        again = registry.execute("save_investigation", spec, ctx)
        assert again.data["idempotent"] and again.data["revision"] == 1
        samples.append(again.metadata.execution_time_ms)
    bad = registry.execute("save_investigation", spec | {"draft_status": "READY_FOR_REVIEW"}, ctx)
    assert bad.status == "invalid_input"
    ready = registry.execute("save_investigation", spec | {"draft_status": "READY_FOR_REVIEW", "expected_revision": 1}, ctx)
    assert ready.data["revision"] == 2
    assert registry.execute("save_investigation", spec | {"expected_revision": 2}, ctx).status == "invalid_input"
    with pytest.raises(RuntimeError), connect(draft_db, writer=True) as conn:
        conn.execute(text("SELECT toolkit_draft.save('rollback','ALT',NULL,'other',0,'DRAFT',CAST('{}' AS jsonb))"))
        raise RuntimeError("rollback")
    with draft_db.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM banking.investigation_drafts")).scalar_one() == 1
        assert conn.execute(text("SELECT status FROM banking.alerts WHERE alert_id='ALT'")).scalar_one() == "OPEN"
        assert conn.execute(text("SELECT amount_centimes FROM banking.transactions WHERE transaction_id='T'")).scalar_one() == 100
    for writer in (False, True):
        with connect(draft_db, writer=writer) as conn:
            for sql in ("SELECT * FROM banking.transactions", "SELECT * FROM banking.investigation_drafts"):
                with pytest.raises(DBAPIError) as exc, conn.begin_nested():
                    conn.execute(text(sql))
                assert exc.value.orig.sqlstate == "42501"
    metric = os.getenv("PHASE5_DRAFT_METRICS_FILE")
    if metric:
        Path(metric).write_text(json.dumps({"min_ms": min(samples), "median_ms": median(samples),
            "p95_ms": max(samples), "repetitions": len(samples), "record_counts": [1],
            "condition": "Disposable database, one create and three idempotent saves."}), encoding="utf-8")


def test_exact_customer_aggregation_and_own_transfer():
    from app.tools.statistics_tools import calculate

    class Stub:
        def activity(self, scope, lo, hi, filters, limit):
            return [dict(transaction_id=key, timestamp="2025-06-01T12:00:00+01:00", sender_account_id=s,
                         receiver_account_id=d, amount_centimes=amount, transaction_status=status,
                         payment_channel="Branch", transaction_type="Bank transfer", merchant_id=None,
                         own_transfer=own)
                    for key,s,d,amount,status,own in
                    (("T4","A","E",999,"failed",False), ("T3","A","B",80,"completed",True),
                     ("T2","B","E",20,"completed",False), ("T1",None,"A",101,"completed",False))]
    policy = load_policy()
    context = InvestigationContext(alert_id="Q", customer_id="C", account_ids=("A","B"),
                                   investigation_timestamp=CUT, as_of=CUT, permitted_tools=(),
                                   identity="fixture", limits=policy.tools, graph=policy.graph)
    stats, peers = calculate(Stub(), context.account_ids, (datetime(2025, 6, 1, tzinfo=ZONE), CUT), "both", context)
    assert stats.figures["attempts"] == 4 and stats.figures["completed"] == 3
    assert stats.figures["external_inflow_centimes"] == 101 and stats.figures["external_outflow_centimes"] == 20
    assert stats.figures["internal_transfers"] == 1 and stats.figures["failed"] == 1
    assert stats.figures["mean_centimes"] == 60 and stats.figures["median_centimes"] == 61
    assert peers == {"E"} and stats.provenance.record_count == 4
