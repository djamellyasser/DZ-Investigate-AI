import argparse
from pathlib import Path
from time import perf_counter

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import build_engine, check_database
from app.data_pipeline.database.historical import verify_asof
from app.data_pipeline.database.importer import import_release, validate_release
from app.data_pipeline.database.loader import load_release
from app.data_pipeline.exporter import write_json

ROOT = Path(__file__).resolve().parents[4]
HEAD = "0005_ledger_write_guard"


def arguments(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--source", default=ROOT / "data/synthetic", type=Path)
    parser.add_argument("--enriched", default=ROOT / "data/enriched", type=Path)
    parser.add_argument("--phase1-manifest", default=ROOT / "data/reports/summary.json", type=Path)
    parser.add_argument("--phase1-config", default=ROOT / "configs/dataset_config.yaml", type=Path)
    parser.add_argument("--report", default=ROOT / "data/reports/phase3/database-validation.json", type=Path)
    args = parser.parse_args()
    report = args.report.resolve()
    protected_manifests = {args.phase1_manifest.resolve(), (ROOT / "data/reports/summary.json").resolve()}
    if report.suffix != ".json" or report in protected_manifests or any(
        report.is_relative_to(path.resolve()) for path in (args.source, args.enriched, ROOT / "evaluation")
    ):
        parser.error("Write JSON reports outside the original and enriched data and evaluation directories")
    return args


def alembic_configuration(connection):
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["connection"] = connection
    return config


def revision(connection):
    return MigrationContext.configure(connection).get_current_revision()


def run(args, *, migrate=False, importing=False):
    started = perf_counter()
    engine = build_engine(get_settings())
    try:
        check_database(engine)
        release = load_release(args.source, args.enriched, args.phase1_manifest, args.phase1_config)
        if migrate:
            with engine.begin() as connection:
                command.upgrade(alembic_configuration(connection), "head")
        with engine.connect() as connection:
            current = revision(connection)
            if current not in {HEAD, "0006_monitoring", "0007_monitoring_indexes", "0008_investigation_toolkit", "0009_regulatory_rag", "0010_portal", "0011_regulatory_chat", "0012_case_execution_controls", "0013_investigation_indexes", "0014_report_language"}:
                raise ValueError(f"Expected migration {HEAD}, found {current}")
            versions = connection.execute(text(
                "SELECT current_setting('server_version') AS postgresql, "
                "(SELECT extversion FROM pg_extension WHERE extname='vector') AS pgvector"
            )).mappings().one()
            if not versions["pgvector"]:
                raise ValueError("pgvector extension is unavailable")
        operation = import_release if importing else validate_release

        def historical(connection, report):
            verify_asof(connection, release, report)

        report = operation(engine, release, extra_validation=historical)
        report.update({"revision": current, "versions": dict(versions),
                       "total_seconds": round(perf_counter() - started, 3)})
        write_json(report, args.report)
        print(f"{report.get('status', 'validated')} — {report['counts']['transactions']:,} transactions, "
              f"balance difference {report['reconciliation']['difference_minor']} centimes")
        print(args.report)
        return report
    finally:
        engine.dispose()
