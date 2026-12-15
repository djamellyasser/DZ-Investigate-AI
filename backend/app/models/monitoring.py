from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKeyConstraint, Index, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base
from app.models.common import col, key, nonnegative, table, texts

STAMP = DateTime(timezone=True)


class MonitoringRun(Base):
    __table__ = table("monitoring_runs", key("monitoring_run_id"), *texts("engine_version configuration_hash release_sha256 execution_status"),
                      col("monitoring_start", STAMP), col("monitoring_end", STAMP),
                      col("started_at", STAMP), col("completed_at", STAMP),
                      *[col(name, Integer) for name in ("candidate_count", "generated_alert_count", "deduplicated_count", "selected_count")],
                      col("execution_metadata", JSONB),
                      col("selection_hash"),
                      CheckConstraint("monitoring_start < monitoring_end AND started_at <= completed_at"),
                      CheckConstraint("execution_status = 'COMPLETED'"),
                      nonnegative("candidate_count generated_alert_count deduplicated_count selected_count"),
                      CheckConstraint("generated_alert_count <= selected_count AND selected_count <= candidate_count - deduplicated_count"),
                      UniqueConstraint("engine_version", "configuration_hash", "release_sha256"))


class MonitoringRunAlert(Base):
    __table__ = table("monitoring_run_alerts",
                      col("monitoring_run_id", primary_key=True, fk="monitoring_runs.monitoring_run_id"),
                      col("alert_id", primary_key=True, fk="alerts.alert_id"),
                      col("selection_rank", Integer), col("reused", Boolean), col("selection_evidence", JSONB),
                      UniqueConstraint("monitoring_run_id", "selection_rank"),
                      CheckConstraint("selection_rank > 0"))


class AlertRuleHit(Base):
    __table__ = table("alert_rule_hits", key("rule_hit_id"), col("alert_id", fk="alerts.alert_id"),
                      *texts("rule_id rule_version comparison_method trigger_reason entity_type entity_id"),
                      *[col(name, JSONB) for name in ("observed_values", "baseline_values", "limitations", "result")],
                      CheckConstraint("rule_id ~ '^R(0[1-9]|10)$'"),
                      Index("ix_alert_rule_hits_alert", "alert_id"))


class AlertTransaction(Base):
    __table__ = table("alert_transactions", col("alert_id", primary_key=True, fk="alerts.alert_id"),
                      col("transaction_id", primary_key=True, fk="transactions.transaction_id"),
                      col("relationship_type", primary_key=True),
                      CheckConstraint("relationship_type IN ('observation', 'baseline', 'context')"),
                      Index("ix_alert_transactions_transaction", "transaction_id"))


class AlertSourceReference(Base):
    __table__ = table("alert_source_references", key("reference_id"), col("alert_id", fk="alerts.alert_id"),
                      col("customer_id", nullable=True, fk="customers.customer_id"),
                      col("account_id", nullable=True, fk="accounts.account_id"),
                      col("kyc_id", nullable=True, fk="kyc_profiles.kyc_id"),
                      col("financial_profile_id", nullable=True, fk="financial_profiles.financial_profile_id"),
                      col("complaint_id", nullable=True, fk="customer_complaints.complaint_id"),
                      col("document_id", nullable=True, fk="documents.document_id"),
                      CheckConstraint("num_nonnulls(customer_id, account_id, kyc_id, financial_profile_id, complaint_id, document_id) = 1"),
                      Index("ix_alert_source_references_alert", "alert_id"))
