from sqlalchemy import ARRAY, BigInteger, Boolean, CheckConstraint, Date, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint, JSONB

from app.db.base import Base
from app.models.common import choices, col, integers, key, nonnegative, table, texts

FLOW_COUNTS = """observed_average_monthly_inflow_centimes observed_average_monthly_outflow_centimes
observed_average_transaction_amount_centimes median_transaction_amount_centimes monthly_transaction_count
completed_transaction_count rejected_transaction_count failed_transaction_count unique_counterparty_count
observed_salary_frequency coverage_days eligible_calendar_months own_account_transfer_count"""


class KYCProfile(Base):
    __table__ = table("kyc_profiles", key("kyc_id"), col("customer_id", fk="customers.customer_id"),
                      *texts("customer_type declared_occupation employment_status"), col("employer_name", nullable=True),
                      *texts("income_source source_of_funds account_purpose verification_status verification_source source"),
                      *integers("declared_monthly_income_centimes declared_annual_income_centimes expected_monthly_inflow_centimes expected_monthly_outflow_centimes expected_transaction_count"),
                      col("expected_payment_channels", ARRAY(Text)), col("verification_date", Date, nullable=True),
                      *[col(name, Date) for name in ("last_review_date", "next_review_date", "valid_from", "recorded_date")],
                      col("valid_until", Date, nullable=True), col("is_current", Boolean), col("synthetic", Boolean),
                      choices("verification_status", "verified", "pending", "incomplete", "expired", "requires_update"),
                      CheckConstraint("synthetic AND declared_monthly_income_centimes > 0 AND declared_annual_income_centimes = declared_monthly_income_centimes * 12"),
                      nonnegative("expected_monthly_inflow_centimes expected_monthly_outflow_centimes expected_transaction_count"),
                      CheckConstraint("valid_from <= recorded_date AND recorded_date <= last_review_date AND last_review_date <= next_review_date"),
                      CheckConstraint("valid_until IS NULL OR (valid_until > valid_from AND last_review_date < valid_until)"),
                      CheckConstraint("is_current = (valid_until IS NULL)"),
                      CheckConstraint("verification_date IS NULL OR verification_date BETWEEN recorded_date AND last_review_date"),
                      UniqueConstraint("kyc_id", "customer_id"),
                      ExcludeConstraint(("customer_id", "="), (text("daterange(valid_from, valid_until, '[)')"), "&&"),
                                        name="ex_kyc_nonoverlapping_versions"),
                      Index("ix_kyc_customer_valid_from", "customer_id", "valid_from"))


class FinancialProfile(Base):
    __table__ = table("financial_profiles", key("financial_profile_id"), col("customer_id", fk="customers.customer_id"),
                      col("declared_kyc_id", nullable=True), *texts("history_status source"),
                      *[col(name, Date) for name in ("profile_period_start", "profile_period_end", "available_from")],
                      col("declared_monthly_income_centimes", BigInteger, nullable=True), *integers(FLOW_COUNTS),
                      *[col(name, ARRAY(Text)) for name in ("frequently_used_payment_channels", "recurring_income_sources",
                                                           "recurring_counterparties", "main_spending_categories")],
                      col("observed_business_activity", Boolean),
                      ForeignKeyConstraint(["declared_kyc_id", "customer_id"], ["banking.kyc_profiles.kyc_id", "banking.kyc_profiles.customer_id"], ondelete="RESTRICT"),
                      UniqueConstraint("customer_id", "profile_period_end", "profile_period_start"),
                      CheckConstraint("profile_period_start <= profile_period_end AND available_from > profile_period_end"),
                      CheckConstraint("(declared_kyc_id IS NULL) = (declared_monthly_income_centimes IS NULL)"),
                      nonnegative(FLOW_COUNTS + " declared_monthly_income_centimes"),
                      choices("history_status", "observed", "partial", "unobserved"))


class FinancialProfileTransaction(Base):
    __table__ = table("financial_profile_transactions",
                      col("financial_profile_id", primary_key=True, fk="financial_profiles.financial_profile_id"),
                      col("reference_type", primary_key=True), col("ordinal", Integer, primary_key=True),
                      col("transaction_id", fk="transactions.transaction_id"),
                      choices("reference_type", "period", "own_transfer", "recurrence"),
                      CheckConstraint("ordinal >= 0"),
                      UniqueConstraint("financial_profile_id", "reference_type", "transaction_id"),
                      Index("ix_financial_reference_transaction", "transaction_id"))


class AccountProfile(Base):
    __table__ = table("account_profiles", key("account_id"), *texts("customer_id institution_id account_purpose account_opening_reason expected_usage expected_monthly_activity account_metadata_status source"),
                      col("authorized_payment_channels", ARRAY(Text)), col("last_profile_review_date", Date),
                      ForeignKeyConstraint(["account_id", "customer_id", "institution_id"],
                                           ["banking.accounts.account_id", "banking.accounts.customer_id", "banking.accounts.institution_id"], ondelete="RESTRICT"))


class Document(Base):
    __table__ = table("documents", key("document_id"), col("customer_id", fk="customers.customer_id"),
                      col("account_id", nullable=True), col("transaction_id", nullable=True, fk="transactions.transaction_id"),
                      *texts("document_type document_title verification_status document_status"),
                      *[col(name, nullable=True) for name in ("extracted_text", "content_hash", "file_path", "file_sha256", "verification_source")],
                      col("structured_metadata", JSONB(none_as_null=True), nullable=True), col("source"),
                      *[col(name, Date, nullable=True) for name in ("issue_date", "expiration_date", "submission_date", "verification_requested_date", "verification_date")],
                      col("requested_date", Date), col("synthetic", Boolean),
                      ForeignKeyConstraint(["account_id", "customer_id"], ["banking.accounts.account_id", "banking.accounts.customer_id"], ondelete="RESTRICT"),
                      choices("document_status", "available", "missing", "expired", "pending_verification", "verified", "inconsistent"),
                      choices("verification_status", "not_verified", "verified", "inconsistent"),
                      CheckConstraint("synthetic AND (transaction_id IS NULL OR account_id IS NOT NULL)"),
                      CheckConstraint("(submission_date IS NULL) = (document_status = 'missing')"),
                      CheckConstraint("submission_date IS NULL OR (issue_date IS NOT NULL AND issue_date <= submission_date AND requested_date <= submission_date AND content_hash IS NOT NULL AND extracted_text IS NOT NULL AND structured_metadata IS NOT NULL)"),
                      CheckConstraint("submission_date IS NOT NULL OR (issue_date IS NULL AND content_hash IS NULL AND extracted_text IS NULL AND structured_metadata IS NULL AND file_path IS NULL)"),
                      CheckConstraint("verification_requested_date IS NULL OR (submission_date IS NOT NULL AND submission_date <= verification_requested_date)"),
                      CheckConstraint("verification_date IS NULL OR (verification_requested_date IS NOT NULL AND verification_requested_date <= verification_date)"),
                      CheckConstraint("(verification_date IS NULL) = (verification_status = 'not_verified')"),
                      CheckConstraint("expiration_date IS NULL OR (issue_date IS NOT NULL AND issue_date <= expiration_date)"),
                      CheckConstraint("content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'"),
                      CheckConstraint("(file_path IS NULL AND file_sha256 IS NULL) OR (file_path IS NOT NULL AND file_sha256 IS NOT NULL AND file_path = 'documents/' || document_id || '.pdf' AND file_sha256 ~ '^[0-9a-f]{64}$')"),
                      Index("ix_documents_customer_submission", "customer_id", "submission_date"),
                      Index("ix_documents_transaction", "transaction_id"))


class CustomerComplaint(Base):
    __table__ = table("customer_complaints", key("complaint_id"), col("customer_id", fk="customers.customer_id"),
                      col("account_id"), col("transaction_id", nullable=True, fk="transactions.transaction_id"),
                      *texts("complaint_type complaint_description complaint_channel complaint_status source"),
                      col("resolution_summary", nullable=True), col("submission_date", Date),
                      col("resolution_date", Date, nullable=True),
                      ForeignKeyConstraint(["account_id", "customer_id"], ["banking.accounts.account_id", "banking.accounts.customer_id"], ondelete="RESTRICT"),
                      choices("complaint_status", "open", "resolved"),
                      CheckConstraint("(resolution_date IS NOT NULL) = (complaint_status = 'resolved')"),
                      CheckConstraint("(resolution_date IS NULL) = (resolution_summary IS NULL)"),
                      CheckConstraint("resolution_date IS NULL OR resolution_date >= submission_date"),
                      Index("ix_complaints_customer_submission", "customer_id", "submission_date"))
