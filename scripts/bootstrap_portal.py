"""Initialize the existing release in an empty Compose database without regenerating data."""
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.data_pipeline.database.importer import import_release
from app.data_pipeline.database.loader import load_release
from app.db.session import build_engine
from app.monitoring.commands import generate
from app.monitoring.config import load_config
from app.rag.commands import acquire_sources
from app.rag.config import settings
from app.rag.indexer import ingest

ROOT = Path(__file__).resolve().parents[1]


def main():
    engine = build_engine(get_settings())
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock(715009)")
            with conn.connection.driver_connection.cursor() as cursor:
                for kind in ("database", "monitoring", "toolkit", "regulatory"):
                    sql = (ROOT / f"scripts/configure_{kind}_access.sql").read_text()
                    lines = [line for line in sql.splitlines() if line.strip() not in {"BEGIN;", "COMMIT;"}]
                    cursor.execute("\n".join(lines))
            transactions = conn.execute(text("SELECT count(*) FROM banking.transactions")).scalar_one()
            alerts = conn.execute(text("SELECT count(*) FROM banking.alerts")).scalar_one()
            passages = conn.execute(text("SELECT count(*) FROM regulatory.chunks")).scalar_one()
        if transactions == 0:
            release = load_release(ROOT / "data/synthetic", ROOT / "data/enriched",
                                   ROOT / "data/reports/summary.json", ROOT / "configs/dataset_config.yaml")
            import_release(engine, release)
        if alerts == 0:
            generate(load_config(), dry_run=False, engine=engine)
        if passages == 0:
            sources, _ = acquire_sources(False)
            if sources:
                ingest(engine, sources, ROOT / "data/regulatory/raw", settings(), None)
            else:
                print("No local regulatory PDFs found. Regulatory search will return no passages.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
