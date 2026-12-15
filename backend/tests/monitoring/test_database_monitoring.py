from datetime import date, datetime, timezone
import os
from uuid import uuid4

import pytest
from alembic import command
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from pydantic import SecretStr

pytest.importorskip("pyarrow", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("reportlab", reason="Install backend/requirements-enrichment.txt")
pytest.importorskip("pypdf", reason="Install backend/requirements-enrichment.txt")

from app.core.config import ROOT, get_settings
from app.db.session import build_engine
from app.data_pipeline.config import load_config as dataset_config
from app.data_pipeline.database.commands import alembic_configuration
from app.data_pipeline.database.importer import import_release
from app.data_pipeline.database.loader import Release
from app.data_pipeline.database.transformer import transform
from app.data_pipeline.enrichment import pipeline
from app.data_pipeline.enrichment.config import load_config as enrich_config
from app.data_pipeline.enrichment.provenance import Inputs
from app.data_pipeline.enrichment.schemas import TABLES, as_table
from app.data_pipeline.pipeline import generate as make_data
from app.data_pipeline.validation import validate
from app.monitoring.alert_engine import run
from app.monitoring.commands import generate, monitoring_connection
from app.monitoring.config import load_config
from app.monitoring.persistence import persist
from app.monitoring.repository import MonitoringRepository


@pytest.fixture(scope="module")
def disposable():
    if os.getenv("RUN_PHASE4_POSTGRES") != "1":
        pytest.skip("Set RUN_PHASE4_POSTGRES=1 to test in a disposable PostgreSQL database")
    settings = get_settings()
    admin = build_engine(settings)
    name = "dz_phase4_test_" + uuid4().hex[:12]
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f"CREATE DATABASE {name}")
    url = admin.url.set(database=name).render_as_string(hide_password=False)
    engine = build_engine(settings.model_copy(update={"database_url": SecretStr(url)}))
    try:
        with engine.begin() as conn:
            migration = alembic_configuration(conn)
            command.upgrade(migration, "head")
            command.downgrade(migration, "0005_ledger_write_guard")
            assert conn.execute(text("SELECT to_regnamespace('monitoring_read')")).scalar_one() is None
            command.upgrade(migration, "head")
            sql = (ROOT / "scripts/configure_monitoring_access.sql").read_text()
            with conn.connection.driver_connection.cursor() as cursor:
                cursor.execute(sql.removeprefix("BEGIN;\n").removesuffix("COMMIT;\n"))
        p1 = dataset_config().model_copy(update=dict(customers=20, accounts=25, banks=4, merchants=10, transactions=850,
                                                     scenarios={}, history_start=date(2025, 4, 1), history_months=3))
        tables, _ = make_data(p1)
        p2 = enrich_config()
        p2 = p2.model_copy(update={
            "documents": p2.documents.model_copy(update=dict(target_records=50, generate_pdf_samples=False)),
            "complaints": p2.complaints.model_copy(update=dict(target_records=15)),
        })
        enriched, _ = pipeline.generate(Inputs.from_tables(tables), p2, p1)
        data = tables | {name: as_table(rows, TABLES[name]) for name, rows in enriched.items()}
        import_release(engine, Release(transform(data), {}, {}, validate(tables, p1)["reconciliation"], 0))
        yield engine
    finally:
        engine.dispose()
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql(f"DROP DATABASE {name}")
        admin.dispose()


def test_monitoring_db_lifecycle(disposable):
    from app.monitoring.config import Rule

    cfg = load_config()
    cfg = cfg.model_copy(update={"rules": {rid: Rule(enabled=rid == "R02", min_samples=1, min_observed=1,
                                                     ratio_bps=1) for rid in cfg.rules},
                                 "output": cfg.output.model_copy(update={"target_alert_count": 8})})
    dry = generate(cfg, dry_run=True, engine=disposable)
    assert dry["statistics"]["selected_count"] == 8
    with disposable.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM banking.monitoring_runs")).scalar_one() == 0

    with pytest.raises(IntegrityError):
        with monitoring_connection(read_only=False, engine=disposable) as conn:
            release, selected, stats, timestamps = run(MonitoringRepository(conn), cfg)
            selected[-1] = selected[-1].model_copy(update={"account_id": "unknown-account"})
            persist(conn, cfg, release, selected, stats, datetime.now(timezone.utc), timestamps)
    with disposable.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM banking.alerts")).scalar_one() == 0

    first = generate(cfg, dry_run=False, engine=disposable)
    again = generate(cfg, dry_run=False, engine=disposable)
    assert first["persistence"]["inserted"] == 8 and again["persistence"]["inserted"] == 0
    assert again["persistence"]["mode"] == "unchanged"
    assert first["validation"]["monitoring_run_id"] == again["validation"]["monitoring_run_id"]
    assert first["validation"]["ledger"] == again["validation"]["ledger"]
    assert all(a["supporting_transaction_ids"] for a in first["distribution"]["examples"])
    aid = first["distribution"]["examples"][0]["alert_id"]
    with disposable.begin() as conn:
        conn.execute(text("UPDATE banking.alerts SET status='IN_REVIEW' WHERE alert_id=:aid"), {"aid": aid})
    varied = cfg.model_copy(update={"engine": cfg.engine.model_copy(update={"random_seed": 43})})
    second = generate(varied, dry_run=False, engine=disposable)
    assert second["persistence"]["inserted"] == 0 and second["persistence"]["selected"] == 8
    assert second["validation"]["monitoring_run_id"] != first["validation"]["monitoring_run_id"]
    with disposable.connect() as conn:
        assert conn.execute(text("SELECT status FROM banking.alerts WHERE alert_id=:aid"), {"aid": aid}).scalar_one() == "IN_REVIEW"

    with monitoring_connection(read_only=False, engine=disposable) as conn:
        for statement in (
            "SELECT * FROM banking.transactions",
            "SELECT * FROM banking.documents",
            "UPDATE banking.accounts SET current_balance_centimes=0",
            "UPDATE banking.alerts SET status='CLOSED'",
            "DELETE FROM banking.transactions",
        ):
            with pytest.raises(DBAPIError) as error, conn.begin_nested():
                conn.execute(text(statement))
            assert error.value.orig.sqlstate == "42501"
        assert conn.execute(text("SELECT count(*) FROM information_schema.schemata WHERE schema_name='evaluation'")).scalar_one() == 0
