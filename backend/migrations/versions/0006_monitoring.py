"""Extend alert storage and add restricted operational monitoring reads."""
from pathlib import Path

from alembic import op

revision = "0006_monitoring"
down_revision = "0005_ledger_write_guard"
branch_labels = None
depends_on = None


def upgrade():
    sql = Path(__file__).resolve().parents[1] / "sql/0006_monitoring.sql"
    op.execute(sql.read_text(encoding="utf-8"))


def downgrade():
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM banking.monitoring_runs) OR EXISTS (SELECT 1 FROM banking.alerts WHERE synthetic)
          THEN RAISE EXCEPTION 'Monitoring data exists; refusing to downgrade'; END IF;
        END $$;
        DROP SCHEMA monitoring_read CASCADE;
        DROP TABLE banking.monitoring_run_alerts, banking.alert_source_references, banking.alert_rule_hits,
                   banking.alert_transactions, banking.monitoring_runs;
        DROP INDEX banking.ix_alert_customer_observation;
        ALTER TABLE banking.alerts DROP CONSTRAINT fk_alert_customer_account, DROP CONSTRAINT uq_alert_fingerprint,
            DROP CONSTRAINT ck_alert_monitoring_fields, DROP COLUMN customer_id, DROP COLUMN fingerprint,
            DROP COLUMN observation_start, DROP COLUMN observation_end, DROP COLUMN baseline_start,
            DROP COLUMN baseline_end, DROP COLUMN monitoring_timestamp, DROP COLUMN triggered_rule_count,
            DROP COLUMN engine_version, DROP COLUMN configuration_hash, DROP COLUMN source,
            DROP COLUMN priority_explanation, DROP COLUMN synthetic;
    """)
