from datetime import datetime, timezone
from time import perf_counter

from psycopg.types.json import Jsonb
from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import JSONB

from app.data_pipeline.database.transformer import RECEIPT, TABLES
from app.data_pipeline.database.validation import table_count, validate_database

LOCK = 384_303_2025


def stage_release(connection, release):
    driver = connection.connection.driver_connection
    with driver.cursor() as cursor:
        for name, table in TABLES.items():
            cursor.execute(f"CREATE TEMP TABLE stage_{name} (LIKE banking.{name}) ON COMMIT DROP")
            columns = list(table.columns)
            names = ", ".join(column.name for column in columns)
            with cursor.copy(f"COPY pg_temp.stage_{name} ({names}) FROM STDIN") as copy:
                for row in release.rows[name]:
                    copy.write_row(tuple(
                        Jsonb(row[column.name]) if row[column.name] is not None and isinstance(column.type, JSONB)
                        else row[column.name] for column in columns
                    ))


def lock_release(connection, *, importing):
    if importing:
        connection.execute(text("SELECT banking.lock_import()"))
    else:
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK})
        names = ", ".join(f"banking.{name}" for name in (*TABLES, "import_runs"))
        connection.exec_driver_sql(f"LOCK TABLE {names} IN ACCESS SHARE MODE")


def import_release(engine, release, *, extra_validation=None):
    started = perf_counter()
    with engine.begin() as connection:
        lock_release(connection, importing=True)
        stage_release(connection, release)
        receipts = connection.execute(select(RECEIPT)).mappings().all()
        if receipts:
            receipt = receipts[0]
            if len(receipts) != 1 or receipt["release_sha256"] != release.release_id or receipt["source_hashes"] != release.hashes:
                raise ValueError("Another release is already registered; no records were overwritten")
            status = "unchanged"
        else:
            if any(table_count(connection, name) for name in TABLES):
                raise ValueError("Banking records exist without a matching import receipt")
            for name in TABLES:
                connection.exec_driver_sql(f"INSERT INTO banking.{name} SELECT * FROM pg_temp.stage_{name}")
            status = "imported"
        report = validate_database(connection, release)
        if extra_validation is not None:
            extra_validation(connection, report)
        release.check_unchanged()
        if status == "imported":
            imported_at = datetime.now(timezone.utc)
            connection.execute(insert(RECEIPT).values(
                release_sha256=release.release_id, imported_at=imported_at,
                source_hashes=release.hashes, table_counts=report["counts"],
            ))
        else:
            imported_at = receipt["imported_at"]
            if receipt["table_counts"] != report["counts"]:
                raise ValueError("Registered counts differ from validated data")
    return report | {"status": status, "inserted_counts": report["counts"] if status == "imported" else
                     dict.fromkeys(report["counts"], 0), "release_sha256": release.release_id,
                     "first_imported_at": imported_at.astimezone(timezone.utc).isoformat(), "database_seconds": round(perf_counter() - started, 3)}


def validate_release(engine, release, *, extra_validation=None):
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection, connection.begin():
        lock_release(connection, importing=False)
        stage_release(connection, release)
        report = validate_database(connection, release)
        receipt = connection.execute(select(RECEIPT)).mappings().one_or_none()
        if not receipt or receipt["release_sha256"] != release.release_id or receipt["source_hashes"] != release.hashes or receipt["table_counts"] != report["counts"]:
            raise ValueError("Database has no matching verified import receipt")
        if extra_validation is not None:
            extra_validation(connection, report)
        release.check_unchanged()
        return report | {"release_sha256": release.release_id, "first_imported_at": receipt["imported_at"].astimezone(timezone.utc).isoformat()}
