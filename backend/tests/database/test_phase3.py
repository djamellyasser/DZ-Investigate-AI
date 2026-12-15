from datetime import datetime, timedelta
import os
from uuid import uuid4

from alembic import command
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.db.session import build_engine, new_session
from app.models.ledger import Account
from app.repositories.banking import BankingRepository

pytest.importorskip("pyarrow", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("reportlab", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("pypdf", reason="Install backend/requirements-enrichment.txt")

from app.data_pipeline.config import load_config
from app.data_pipeline.database.commands import ROOT, alembic_configuration, revision
from app.data_pipeline.database.historical import verify_asof
from app.data_pipeline.database.importer import import_release, lock_release, stage_release
from app.data_pipeline.database.loader import Release, contains_evaluation
from app.data_pipeline.database.transformer import transform
from app.data_pipeline.database.validation import validate_database
from app.data_pipeline.enrichment import pipeline as enrichment
from app.data_pipeline.enrichment.config import load_config as load_enrichment
from app.data_pipeline.enrichment.provenance import Inputs
from app.data_pipeline.enrichment.schemas import TABLES, as_table
from app.data_pipeline.pipeline import generate
from app.data_pipeline.validation import validate


@pytest.fixture(scope="module")
def disposable():
    if os.getenv("RUN_PHASE3_POSTGRES") != "1":
        pytest.skip("Set RUN_PHASE3_POSTGRES=1 to create a disposable PostgreSQL test database")
    settings = get_settings()
    admin = build_engine(settings)
    name = "dz_phase3_test_" + uuid4().hex[:16]
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    url = make_url(admin.url).set(database=name)
    test_settings = settings.model_copy(update={"database_url": SecretStr(url.render_as_string(hide_password=False))})
    engine = build_engine(test_settings)
    try:
        with engine.begin() as conn:
            cfg = alembic_configuration(conn)
            command.upgrade(cfg, "0005_ledger_write_guard")
            assert revision(conn) == "0005_ledger_write_guard"
            command.downgrade(cfg, "0001_enable_vector")
            assert conn.execute(text("SELECT to_regnamespace('banking')")).scalar_one() is None
            assert conn.execute(text("SELECT EXISTS (SELECT FROM pg_extension WHERE extname='vector')")).scalar_one()
            command.upgrade(cfg, "0005_ledger_write_guard")
            access = (ROOT / "scripts/configure_database_access.sql").read_text(encoding="utf-8")
            # The wrapper transaction belongs to SQLAlchemy for this test.
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(access.replace("BEGIN;\nDO", "DO", 1).removesuffix("COMMIT;\n"))
        yield engine
    finally:
        engine.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


@pytest.fixture(scope="module")
def release():
    config = load_config().model_copy(update={
        "customers": 18, "accounts": 26, "banks": 4, "merchants": 12,
        "transactions": 650, "history_months": 2, "scenarios": {},
    })
    from datetime import date

    phase2 = load_enrichment().model_copy(update={"as_of_date": date(2025, 2, 28)})
    phase2 = phase2.model_copy(update={
        "documents": phase2.documents.model_copy(update={"target_records": 72, "generate_pdf_samples": False}),
        "complaints": phase2.complaints.model_copy(update={"target_records": 30}),
    })
    tables, _ = generate(config)
    derived, _ = enrichment.generate(Inputs.from_tables(tables), phase2, config)
    raw = tables | {name: as_table(rows, TABLES[name]) for name, rows in derived.items()}
    return Release(transform(raw), {}, {}, validate(tables, config)["reconciliation"], 0)


def test_evaluation_detection_and_explicit_time():
    assert contains_evaluation([{"expected_observations": []}])
    assert contains_evaluation([{"description": "reference DZ-EVAL-00010"}])
    assert contains_evaluation([{"structured_metadata": {"nested": [{"answer_key": "evaluation"}]}}])
    with pytest.raises(ValueError, match="timezone-aware"):
        BankingRepository(None).transactions("test", start_at=datetime(2025, 1, 1), as_of=datetime(2025, 1, 2))


def test_integration_lifecycle(disposable, release):
    def fail(_, __):
        raise ValueError("simulated late validation failure")

    with pytest.raises(ValueError, match="late validation"):
        import_release(disposable, release, extra_validation=fail)
    with disposable.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM banking.transactions")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM banking.import_runs")).scalar_one() == 0

    first = import_release(disposable, release, extra_validation=lambda c, r: verify_asof(c, release, r))
    second = import_release(disposable, release)
    assert first["status"] == "imported" and second["status"] == "unchanged"
    assert sum(second["inserted_counts"].values()) == 0 and first["first_imported_at"] == second["first_imported_at"]
    assert first["counts"]["transactions"] == 650 and first["reconciliation"]["difference_minor"] == 0
    assert all(value > 0 for value in first["historical_assertions"].values())
    assert first["evaluation_columns"] == 0

    sample = release.rows["transactions"][0]
    aid = sample["receiver_account_id"] or sample["sender_account_id"]
    cid = next(row["customer_id"] for row in release.rows["accounts"] if row["account_id"] == aid)
    start = sample["timestamp"] - timedelta(days=1)
    end = sample["timestamp"] + timedelta(days=90)
    with new_session(disposable) as s:
        account = s.get(Account, aid)
        assert account.customer.customer_id == cid and account.institution.institution_id == account.institution_id
        repo = BankingRepository(s)
        assert repo.customer(cid, as_of=end)["customer_id"] == cid
        assert aid in {row["account_id"] for row in repo.accounts(cid, as_of=end)}
        assert repo.account(aid, as_of=end)["balance_at_centimes"] == account.current_balance_centimes
        assert any(row["transaction_id"] == sample["transaction_id"] for row in
                   repo.transactions(aid, start_at=start, as_of=end, limit=1000))
        totals = repo.totals(aid, start_at=start, as_of=end)
        assert sum(r["attempts"] for r in totals) > 0
        assert all(type(row["amount_centimes"]).__name__ == "Decimal" for row in repo.counterparties(aid, start_at=start, as_of=end))

    with disposable.begin() as conn:
        for statement, expected in (
            ("INSERT INTO banking.customers SELECT * FROM banking.customers LIMIT 1", "23505"),
            ("UPDATE banking.accounts SET customer_id='no-such-customer' WHERE account_id=:aid", "23503"),
            ("UPDATE banking.accounts SET current_balance_centimes=-1 WHERE account_id=:aid", "23514"),
            ("DELETE FROM banking.transactions WHERE transaction_id='nonexistent'", "55000"),
        ):
            with pytest.raises(DBAPIError) as err, conn.begin_nested():
                conn.execute(text(statement), {"aid": aid})
            assert err.value.orig.sqlstate == expected

    with disposable.begin() as conn:
        conn.execute(text("UPDATE banking.customers SET source='changed in disposable DB' WHERE customer_id=:id"), {"id": cid})
    with pytest.raises(ValueError, match="row conflict"):
        import_release(disposable, release)
    with disposable.begin() as conn:
        assert conn.execute(text("SELECT source FROM banking.customers WHERE customer_id=:id"), {"id": cid}).scalar_one() == "changed in disposable DB"
        conn.execute(text("UPDATE banking.customers SET source='synthetic:dz-banksim' WHERE customer_id=:id"), {"id": cid})

    with disposable.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE dz_banking_reader")
        assert BankingRepository(conn).customer(cid, as_of=end)
        with pytest.raises(DBAPIError) as err, conn.begin_nested():
            conn.execute(text("SELECT * FROM banking.transactions LIMIT 1"))
        assert err.value.orig.sqlstate == "42501"
    with disposable.begin() as conn:
        conn.exec_driver_sql("SET LOCAL ROLE dz_banking_import")
        lock_release(conn, importing=True)
        stage_release(conn, release)
        assert validate_database(conn, release)["valid"]
        with pytest.raises(DBAPIError) as err, conn.begin_nested():
            conn.execute(text("UPDATE banking.customers SET source='forbidden' WHERE customer_id=:id"), {"id": cid})
        assert err.value.orig.sqlstate == "42501"

    with pytest.raises(DBAPIError, match="refusing to downgrade"), disposable.begin() as conn:
        command.downgrade(alembic_configuration(conn), "0001_enable_vector")
    with disposable.connect() as conn:
        assert revision(conn) == "0005_ledger_write_guard"
        assert conn.execute(text("SELECT count(*) FROM banking.transactions")).scalar_one() == 650


def test_existing_pdf_hashes():
    import json
    from app.data_pipeline.enrichment.provenance import file_hash
    import pyarrow.parquet as pq

    root = ROOT / "data/enriched"
    manifest = root / "enrichment_metadata.json"
    if not manifest.is_file():
        pytest.skip("Run after building the Phase 2 local release")
    rows = pq.read_table(root / "documents.parquet", columns=["file_path", "file_sha256"]).to_pylist()
    files = [row for row in rows if row["file_path"]]
    assert len(files) == json.loads(manifest.read_text())["validation"]["pdf_count"]
    assert all(file_hash(root / row["file_path"]) == row["file_sha256"] for row in files)
