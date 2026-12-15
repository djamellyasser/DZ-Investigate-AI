from sqlalchemy import text

from app.data_pipeline.database.reconciliation import reconcile
from app.data_pipeline.database.transformer import TABLES

FUTURE_TABLES = ("users", "alerts", "investigations", "evidence", "agent_runs", "audit_logs", "reports")


def table_count(connection, name):
    if name not in (*TABLES, *FUTURE_TABLES, "import_runs"):
        raise ValueError("Unknown banking table")
    return connection.execute(text(f"SELECT count(*) FROM banking.{name}")).scalar_one()


def compare_stage(connection, name):
    if name not in TABLES:
        raise ValueError("Unknown banking table")
    difference = connection.execute(text(f"""
      SELECT EXISTS (
        (SELECT * FROM pg_temp.stage_{name} EXCEPT ALL SELECT * FROM banking.{name})
        UNION ALL
        (SELECT * FROM banking.{name} EXCEPT ALL SELECT * FROM pg_temp.stage_{name})
      )
    """)).scalar_one()
    if difference:
        raise ValueError(f"Source/database row conflict: {name}")


def validate_database(connection, release):
    counts = {}
    for name, rows in release.rows.items():
        compare_stage(connection, name)
        counts[name] = table_count(connection, name)
        if counts[name] != len(rows):
            raise ValueError(f"Record count mismatch: {name}")
    reconciliation = reconcile(connection)
    if reconciliation != release.reconciliation | {"mismatch_count": 0}:
        raise ValueError("Database ledger does not reconcile with Phase 1")
    infrastructure = {name: table_count(connection, name) for name in FUTURE_TABLES}
    monitored = 0
    if connection.execute(text("SELECT to_regclass('banking.monitoring_runs') IS NOT NULL")).scalar_one():
        monitored = connection.execute(text("SELECT count(*) FROM banking.alerts WHERE synthetic AND fingerprint IS NOT NULL")).scalar_one()
    if any(count - (monitored if name == "alerts" else 0) for name, count in infrastructure.items()):
        raise ValueError("Investigation infrastructure is expected to be empty in Phase 3")
    isolation = connection.execute(text("""
        SELECT count(*) FROM information_schema.columns WHERE table_schema IN ('banking','banking_read')
        AND column_name IN ('case_id','expected_observations','scenario_kind','expected_review',
            'context_tags','expected_agent_behavior','supplemental_evidence','ground_truth')
    """)).scalar_one()
    if isolation:
        raise ValueError("Evaluation-only columns found in operational schemas")
    return {
        "valid": True, "counts": counts, "future_table_counts": infrastructure,
        "reconciliation": reconciliation, "evaluation_columns": isolation, "source_hashes": release.hashes,
        "pdf_references_verified": release.pdf_count,
        "kyc_versions": dict(connection.execute(text(
            "SELECT CASE WHEN is_current THEN 'current' ELSE 'historical' END, count(*) FROM banking.kyc_profiles GROUP BY is_current"
        )).all()),
        "transaction_statuses": dict(connection.execute(text(
            "SELECT transaction_status, count(*) FROM banking.transactions GROUP BY transaction_status"
        )).all()),
        "storage": dict(connection.execute(text("""
            SELECT pg_database_size(current_database()) AS database_bytes,
              (SELECT sum(pg_total_relation_size(c.oid))::bigint FROM pg_class c
               JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='banking' AND c.relkind='r') AS banking_bytes
        """)).mappings().one()),
    }
