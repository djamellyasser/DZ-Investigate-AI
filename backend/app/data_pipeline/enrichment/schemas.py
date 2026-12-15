import pyarrow as pa

S, I, D, B = pa.string(), pa.int64(), pa.date32(), pa.bool_()
L = pa.list_(pa.field("element", S, nullable=False))
T = pa.timestamp("us", tz="Africa/Algiers")


def schema(*groups, nullable=""):
    optional = set(nullable.split())
    return pa.schema([pa.field(name, dtype, nullable=name in optional)
                      for dtype, names in groups for name in names.split()])


TABLES = {
    "kyc_profiles": schema(
        (S, "kyc_id customer_id customer_type declared_occupation employment_status employer_name income_source source_of_funds account_purpose verification_status verification_source source"),
        (I, "declared_monthly_income_centimes declared_annual_income_centimes expected_monthly_inflow_centimes expected_monthly_outflow_centimes expected_transaction_count"),
        (L, "expected_payment_channels"),
        (D, "verification_date last_review_date next_review_date valid_from valid_until recorded_date"),
        (B, "is_current synthetic"), nullable="verification_date valid_until employer_name",
    ),
    "financial_profiles": schema(
        (S, "financial_profile_id customer_id declared_kyc_id history_status source"),
        (D, "profile_period_start profile_period_end available_from"),
        (I, "declared_monthly_income_centimes observed_average_monthly_inflow_centimes observed_average_monthly_outflow_centimes observed_average_transaction_amount_centimes median_transaction_amount_centimes monthly_transaction_count completed_transaction_count rejected_transaction_count failed_transaction_count unique_counterparty_count observed_salary_frequency coverage_days eligible_calendar_months own_account_transfer_count"),
        (L, "frequently_used_payment_channels recurring_income_sources recurring_counterparties main_spending_categories own_account_transfer_ids source_transaction_ids recurrence_transaction_ids"),
        (B, "observed_business_activity"), nullable="declared_kyc_id declared_monthly_income_centimes",
    ),
    "account_profiles": schema(
        (S, "account_id customer_id institution_id account_purpose account_opening_reason expected_usage expected_monthly_activity account_metadata_status source"),
        (L, "authorized_payment_channels"), (D, "last_profile_review_date"),
    ),
    "documents": schema(
        (S, "document_id customer_id account_id transaction_id document_type document_title verification_status document_status extracted_text structured_metadata content_hash file_path file_sha256 source verification_source"),
        (D, "issue_date expiration_date submission_date requested_date verification_requested_date verification_date"),
        (B, "synthetic"),
        nullable="account_id transaction_id extracted_text structured_metadata content_hash file_path file_sha256 verification_source issue_date expiration_date submission_date verification_requested_date verification_date",
    ),
    "customer_complaints": schema(
        (S, "complaint_id customer_id account_id transaction_id complaint_type complaint_description complaint_channel complaint_status resolution_summary source"),
        (D, "submission_date resolution_date"), nullable="transaction_id resolution_summary resolution_date",
    ),
}
SUPPORT = pa.list_(pa.field("element", pa.struct([
    pa.field("evidence_id", S, nullable=False), pa.field("record_type", S, nullable=False),
    pa.field("submitted_date", D, nullable=False), pa.field("amount_centimes", I),
    pa.field("narrative", S, nullable=False),
]), nullable=False))
CASES = schema(
    (S, "case_id customer_id original_transaction_id original_scenario_kind expected_agent_behavior"),
    (I, "original_reported_amount_centimes original_ledger_amount_centimes"),
    (L, "relevant_account_ids relevant_transaction_ids relevant_document_ids relevant_complaint_ids context_tags expected_observations expected_evidence_references alternative_legitimate_explanations missing_information limitations"),
    (SUPPORT, "supplemental_evidence"), (T, "investigation_timestamp"), nullable="original_reported_amount_centimes",
)


def as_table(rows, contract):
    if any(set(row) != set(contract.names) for row in rows):
        raise ValueError("A row does not match its enrichment schema")
    table = pa.Table.from_pylist(rows, schema=contract)
    if any(not field.nullable and table[field.name].null_count for field in contract):
        raise ValueError("An enrichment row omits a required value")
    return table
