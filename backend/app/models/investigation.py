from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKeyConstraint, Index, Integer, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base
from app.models.common import col, key, table, texts

STAMP = DateTime(timezone=True)


class User(Base):
    __table__ = table("users", key("user_id"), col("display_name"), col("role"), col("created_at", STAMP))


class Alert(Base):
    __table__ = table("alerts", key("alert_id"), col("account_id", fk="accounts.account_id"),
                      col("triggering_transaction_id", nullable=True, fk="transactions.transaction_id"),
                      *texts("alert_type priority trigger_reason status"), col("created_at", STAMP),
                      col("customer_id", nullable=True), col("fingerprint", nullable=True),
                      *[col(name, STAMP, nullable=True) for name in ("observation_start", "observation_end",
                        "baseline_start", "baseline_end", "monitoring_timestamp")],
                      col("triggered_rule_count", Integer, nullable=True), col("engine_version", nullable=True),
                      col("configuration_hash", nullable=True), col("source", nullable=True),
                      col("priority_explanation", nullable=True),
                      Column("synthetic", Boolean, nullable=False, server_default=text("false")),
                      ForeignKeyConstraint(["account_id", "customer_id"],
                          ["banking.accounts.account_id", "banking.accounts.customer_id"], name="fk_alert_customer_account",
                          ondelete="RESTRICT"),
                      UniqueConstraint("fingerprint", name="uq_alert_fingerprint"),
                      CheckConstraint("""NOT synthetic OR (
                        customer_id IS NOT NULL AND fingerprint IS NOT NULL AND triggering_transaction_id IS NOT NULL
                        AND monitoring_timestamp = observation_end AND observation_start < observation_end
                        AND baseline_start <= baseline_end AND baseline_end <= observation_start
                        AND triggered_rule_count > 0 AND engine_version IS NOT NULL AND configuration_hash IS NOT NULL
                        AND priority_explanation IS NOT NULL AND source IS NOT NULL
                        AND num_nonnulls(observation_start, observation_end, baseline_start, baseline_end,
                                         monitoring_timestamp, triggered_rule_count) = 6
                        AND priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'))""", name="ck_alert_monitoring_fields"),
                      Index("ix_alert_customer_observation", "customer_id", "observation_start", "observation_end"))


class Investigation(Base):
    __table__ = table("investigations", key("investigation_id"), col("alert_id", fk="alerts.alert_id"),
                      col("assigned_analyst_id", nullable=True, fk="users.user_id"), col("investigation_status"),
                      col("created_at", STAMP), col("updated_at", STAMP), col("completed_at", STAMP, nullable=True),
                      CheckConstraint("updated_at >= created_at AND (completed_at IS NULL OR completed_at >= created_at)"))


class Evidence(Base):
    __table__ = table("evidence", key("evidence_id"), col("investigation_id", fk="investigations.investigation_id"),
                      *texts("source_type source_reference observation verification_status"), col("created_at", STAMP))


class AgentRun(Base):
    __table__ = table("agent_runs", key("run_id"), col("investigation_id", fk="investigations.investigation_id"),
                      *texts("agent_name run_status"), col("started_at", STAMP),
                      col("completed_at", STAMP, nullable=True), col("execution_metadata", JSONB),
                      CheckConstraint("completed_at IS NULL OR completed_at >= started_at"))


class AuditLog(Base):
    __table__ = table("audit_logs", key("audit_id"), *texts("actor_type actor_reference action resource_type resource_reference"),
                      col("timestamp", STAMP), col("metadata", JSONB))


class Report(Base):
    __table__ = table("reports", key("report_id"), col("investigation_id", fk="investigations.investigation_id"),
                      col("report_version", Integer), *texts("report_content report_status"), col("created_at", STAMP),
                      col("reviewed_at", STAMP, nullable=True), col("reviewed_by", nullable=True, fk="users.user_id"),
                      CheckConstraint("report_version > 0 AND (reviewed_at IS NULL OR reviewed_at >= created_at)"),
                      UniqueConstraint("investigation_id", "report_version"))


class ImportRun(Base):
    __table__ = table("import_runs", key("release_sha256"), col("imported_at", STAMP),
                      col("source_hashes", JSONB), col("table_counts", JSONB))
