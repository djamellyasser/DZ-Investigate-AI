CREATE SCHEMA banking;

CREATE EXTENSION IF NOT EXISTS btree_gist;

REVOKE ALL ON SCHEMA banking FROM PUBLIC;

CREATE TABLE banking.audit_logs (
	audit_id TEXT NOT NULL, 
	actor_type TEXT NOT NULL, 
	actor_reference TEXT NOT NULL, 
	action TEXT NOT NULL, 
	resource_type TEXT NOT NULL, 
	resource_reference TEXT NOT NULL, 
	timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
	metadata JSONB NOT NULL, 
	PRIMARY KEY (audit_id)
);

CREATE TABLE banking.customers (
	customer_id TEXT NOT NULL, 
	first_name TEXT NOT NULL, 
	last_name TEXT NOT NULL, 
	age INTEGER NOT NULL, 
	wilaya TEXT NOT NULL, 
	municipality TEXT NOT NULL, 
	occupation TEXT NOT NULL, 
	employment_status TEXT NOT NULL, 
	customer_type TEXT NOT NULL, 
	monthly_income_centimes BIGINT NOT NULL, 
	income_source TEXT NOT NULL, 
	registration_date DATE NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (customer_id), 
	CHECK (monthly_income_centimes >= 0), 
	CHECK (age BETWEEN 18 AND 100)
);

CREATE TABLE banking.import_runs (
	release_sha256 TEXT NOT NULL, 
	imported_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	source_hashes JSONB NOT NULL, 
	table_counts JSONB NOT NULL, 
	PRIMARY KEY (release_sha256)
);

CREATE TABLE banking.institutions (
	institution_id TEXT NOT NULL, 
	institution_name TEXT NOT NULL, 
	institution_type TEXT NOT NULL, 
	country TEXT NOT NULL, 
	supported_payment_channels TEXT[] NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (institution_id), 
	CHECK (institution_type IN ('Commercial bank', 'Public-style bank', 'Private-style bank', 'Postal financial institution'))
);

CREATE TABLE banking.users (
	user_id TEXT NOT NULL, 
	display_name TEXT NOT NULL, 
	role TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (user_id)
);

CREATE TABLE banking.accounts (
	account_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	institution_id TEXT NOT NULL, 
	account_type TEXT NOT NULL, 
	opening_date DATE NOT NULL, 
	opening_balance_centimes BIGINT NOT NULL, 
	current_balance_centimes BIGINT NOT NULL, 
	currency TEXT NOT NULL, 
	account_status TEXT NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (account_id), 
	CHECK (opening_balance_centimes >= 0 AND current_balance_centimes >= 0), 
	CHECK (currency IN ('DZD')), 
	CHECK (account_status IN ('active')), 
	CHECK (account_type IN ('Current account', 'Savings account', 'Business account', 'Postal current account')), 
	UNIQUE (account_id, customer_id), 
	UNIQUE (account_id, customer_id, institution_id), 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT, 
	FOREIGN KEY(institution_id) REFERENCES banking.institutions (institution_id) ON DELETE RESTRICT
);

CREATE INDEX ix_accounts_customer ON banking.accounts (customer_id);

CREATE INDEX ix_accounts_institution ON banking.accounts (institution_id);

CREATE TABLE banking.kyc_profiles (
	kyc_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	customer_type TEXT NOT NULL, 
	declared_occupation TEXT NOT NULL, 
	employment_status TEXT NOT NULL, 
	employer_name TEXT, 
	income_source TEXT NOT NULL, 
	source_of_funds TEXT NOT NULL, 
	account_purpose TEXT NOT NULL, 
	verification_status TEXT NOT NULL, 
	verification_source TEXT NOT NULL, 
	source TEXT NOT NULL, 
	declared_monthly_income_centimes BIGINT NOT NULL, 
	declared_annual_income_centimes BIGINT NOT NULL, 
	expected_monthly_inflow_centimes BIGINT NOT NULL, 
	expected_monthly_outflow_centimes BIGINT NOT NULL, 
	expected_transaction_count BIGINT NOT NULL, 
	expected_payment_channels TEXT[] NOT NULL, 
	verification_date DATE, 
	last_review_date DATE NOT NULL, 
	next_review_date DATE NOT NULL, 
	valid_from DATE NOT NULL, 
	recorded_date DATE NOT NULL, 
	valid_until DATE, 
	is_current BOOLEAN NOT NULL, 
	synthetic BOOLEAN NOT NULL, 
	PRIMARY KEY (kyc_id), 
	CHECK (verification_status IN ('verified', 'pending', 'incomplete', 'expired', 'requires_update')), 
	CHECK (synthetic AND declared_monthly_income_centimes > 0 AND declared_annual_income_centimes = declared_monthly_income_centimes * 12), 
	CHECK (expected_monthly_inflow_centimes >= 0 AND expected_monthly_outflow_centimes >= 0 AND expected_transaction_count >= 0), 
	CHECK (valid_from <= recorded_date AND recorded_date <= last_review_date AND last_review_date <= next_review_date), 
	CHECK (valid_until IS NULL OR (valid_until > valid_from AND last_review_date < valid_until)), 
	CHECK (is_current = (valid_until IS NULL)), 
	CHECK (verification_date IS NULL OR verification_date BETWEEN recorded_date AND last_review_date), 
	UNIQUE (kyc_id, customer_id), 
	CONSTRAINT ex_kyc_nonoverlapping_versions EXCLUDE USING gist (customer_id WITH =, daterange(valid_from, valid_until, '[)') WITH &&), 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT
);

CREATE INDEX ix_kyc_customer_valid_from ON banking.kyc_profiles (customer_id, valid_from);

CREATE TABLE banking.account_profiles (
	account_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	institution_id TEXT NOT NULL, 
	account_purpose TEXT NOT NULL, 
	account_opening_reason TEXT NOT NULL, 
	expected_usage TEXT NOT NULL, 
	expected_monthly_activity TEXT NOT NULL, 
	account_metadata_status TEXT NOT NULL, 
	source TEXT NOT NULL, 
	authorized_payment_channels TEXT[] NOT NULL, 
	last_profile_review_date DATE NOT NULL, 
	PRIMARY KEY (account_id), 
	FOREIGN KEY(account_id, customer_id, institution_id) REFERENCES banking.accounts (account_id, customer_id, institution_id) ON DELETE RESTRICT
);

CREATE TABLE banking.financial_profiles (
	financial_profile_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	declared_kyc_id TEXT, 
	history_status TEXT NOT NULL, 
	source TEXT NOT NULL, 
	profile_period_start DATE NOT NULL, 
	profile_period_end DATE NOT NULL, 
	available_from DATE NOT NULL, 
	declared_monthly_income_centimes BIGINT, 
	observed_average_monthly_inflow_centimes BIGINT NOT NULL, 
	observed_average_monthly_outflow_centimes BIGINT NOT NULL, 
	observed_average_transaction_amount_centimes BIGINT NOT NULL, 
	median_transaction_amount_centimes BIGINT NOT NULL, 
	monthly_transaction_count BIGINT NOT NULL, 
	completed_transaction_count BIGINT NOT NULL, 
	rejected_transaction_count BIGINT NOT NULL, 
	failed_transaction_count BIGINT NOT NULL, 
	unique_counterparty_count BIGINT NOT NULL, 
	observed_salary_frequency BIGINT NOT NULL, 
	coverage_days BIGINT NOT NULL, 
	eligible_calendar_months BIGINT NOT NULL, 
	own_account_transfer_count BIGINT NOT NULL, 
	frequently_used_payment_channels TEXT[] NOT NULL, 
	recurring_income_sources TEXT[] NOT NULL, 
	recurring_counterparties TEXT[] NOT NULL, 
	main_spending_categories TEXT[] NOT NULL, 
	observed_business_activity BOOLEAN NOT NULL, 
	PRIMARY KEY (financial_profile_id), 
	FOREIGN KEY(declared_kyc_id, customer_id) REFERENCES banking.kyc_profiles (kyc_id, customer_id) ON DELETE RESTRICT, 
	UNIQUE (customer_id, profile_period_end, profile_period_start), 
	CHECK (profile_period_start <= profile_period_end AND available_from > profile_period_end), 
	CHECK ((declared_kyc_id IS NULL) = (declared_monthly_income_centimes IS NULL)), 
	CHECK (observed_average_monthly_inflow_centimes >= 0 AND observed_average_monthly_outflow_centimes >= 0 AND observed_average_transaction_amount_centimes >= 0 AND median_transaction_amount_centimes >= 0 AND monthly_transaction_count >= 0 AND completed_transaction_count >= 0 AND rejected_transaction_count >= 0 AND failed_transaction_count >= 0 AND unique_counterparty_count >= 0 AND observed_salary_frequency >= 0 AND coverage_days >= 0 AND eligible_calendar_months >= 0 AND own_account_transfer_count >= 0 AND declared_monthly_income_centimes >= 0), 
	CHECK (history_status IN ('observed', 'partial', 'unobserved')), 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT
);

CREATE TABLE banking.merchants (
	merchant_id TEXT NOT NULL, 
	merchant_name TEXT NOT NULL, 
	merchant_category TEXT NOT NULL, 
	wilaya TEXT NOT NULL, 
	settlement_account_id TEXT NOT NULL, 
	supported_payment_channels TEXT[] NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (merchant_id), 
	UNIQUE (merchant_id, settlement_account_id), 
	FOREIGN KEY(settlement_account_id) REFERENCES banking.accounts (account_id) ON DELETE RESTRICT
);

CREATE TABLE banking.transactions (
	transaction_id TEXT NOT NULL, 
	timestamp TIMESTAMP WITH TIME ZONE NOT NULL, 
	sender_account_id TEXT, 
	receiver_account_id TEXT, 
	amount_centimes BIGINT NOT NULL, 
	currency TEXT NOT NULL, 
	transaction_type TEXT NOT NULL, 
	payment_channel TEXT NOT NULL, 
	payment_instrument TEXT NOT NULL, 
	merchant_id TEXT, 
	transaction_status TEXT NOT NULL, 
	description TEXT NOT NULL, 
	source TEXT NOT NULL, 
	PRIMARY KEY (transaction_id), 
	FOREIGN KEY(merchant_id, receiver_account_id) REFERENCES banking.merchants (merchant_id, settlement_account_id) ON DELETE RESTRICT, 
	CHECK (amount_centimes > 0), 
	CHECK (sender_account_id IS DISTINCT FROM receiver_account_id), 
	CHECK (merchant_id IS NULL OR receiver_account_id IS NOT NULL), 
	CHECK ((sender_account_id IS NULL) = (transaction_type IN ('Salary payment','Income payment','Business revenue','Cash deposit'))), 
	CHECK ((receiver_account_id IS NULL) = (transaction_type IN ('ATM withdrawal','Business operating expense'))), 
	CHECK ((merchant_id IS NOT NULL) = (transaction_type IN ('Card payment','Merchant payment','Bill payment'))), 
	CHECK (currency IN ('DZD')), 
	CHECK (transaction_status IN ('completed', 'failed', 'rejected')), 
	FOREIGN KEY(sender_account_id) REFERENCES banking.accounts (account_id) ON DELETE RESTRICT, 
	FOREIGN KEY(receiver_account_id) REFERENCES banking.accounts (account_id) ON DELETE RESTRICT
);

CREATE INDEX ix_transactions_merchant ON banking.transactions (merchant_id);

CREATE INDEX ix_transactions_receiver_time ON banking.transactions (receiver_account_id, timestamp, transaction_id);

CREATE INDEX ix_transactions_sender_time ON banking.transactions (sender_account_id, timestamp, transaction_id);

CREATE INDEX ix_transactions_timestamp ON banking.transactions (timestamp);

CREATE TABLE banking.alerts (
	alert_id TEXT NOT NULL, 
	account_id TEXT NOT NULL, 
	triggering_transaction_id TEXT, 
	alert_type TEXT NOT NULL, 
	priority TEXT NOT NULL, 
	trigger_reason TEXT NOT NULL, 
	status TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (alert_id), 
	FOREIGN KEY(account_id) REFERENCES banking.accounts (account_id) ON DELETE RESTRICT, 
	FOREIGN KEY(triggering_transaction_id) REFERENCES banking.transactions (transaction_id) ON DELETE RESTRICT
);

CREATE TABLE banking.customer_complaints (
	complaint_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	account_id TEXT NOT NULL, 
	transaction_id TEXT, 
	complaint_type TEXT NOT NULL, 
	complaint_description TEXT NOT NULL, 
	complaint_channel TEXT NOT NULL, 
	complaint_status TEXT NOT NULL, 
	source TEXT NOT NULL, 
	resolution_summary TEXT, 
	submission_date DATE NOT NULL, 
	resolution_date DATE, 
	PRIMARY KEY (complaint_id), 
	FOREIGN KEY(account_id, customer_id) REFERENCES banking.accounts (account_id, customer_id) ON DELETE RESTRICT, 
	CHECK (complaint_status IN ('open', 'resolved')), 
	CHECK ((resolution_date IS NOT NULL) = (complaint_status = 'resolved')), 
	CHECK ((resolution_date IS NULL) = (resolution_summary IS NULL)), 
	CHECK (resolution_date IS NULL OR resolution_date >= submission_date), 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT, 
	FOREIGN KEY(transaction_id) REFERENCES banking.transactions (transaction_id) ON DELETE RESTRICT
);

CREATE INDEX ix_complaints_customer_submission ON banking.customer_complaints (customer_id, submission_date);

CREATE TABLE banking.documents (
	document_id TEXT NOT NULL, 
	customer_id TEXT NOT NULL, 
	account_id TEXT, 
	transaction_id TEXT, 
	document_type TEXT NOT NULL, 
	document_title TEXT NOT NULL, 
	verification_status TEXT NOT NULL, 
	document_status TEXT NOT NULL, 
	extracted_text TEXT, 
	content_hash TEXT, 
	file_path TEXT, 
	file_sha256 TEXT, 
	verification_source TEXT, 
	structured_metadata JSONB, 
	source TEXT NOT NULL, 
	issue_date DATE, 
	expiration_date DATE, 
	submission_date DATE, 
	verification_requested_date DATE, 
	verification_date DATE, 
	requested_date DATE NOT NULL, 
	synthetic BOOLEAN NOT NULL, 
	PRIMARY KEY (document_id), 
	FOREIGN KEY(account_id, customer_id) REFERENCES banking.accounts (account_id, customer_id) ON DELETE RESTRICT, 
	CHECK (document_status IN ('available', 'missing', 'expired', 'pending_verification', 'verified', 'inconsistent')), 
	CHECK (verification_status IN ('not_verified', 'verified', 'inconsistent')), 
	CHECK (synthetic AND (transaction_id IS NULL OR account_id IS NOT NULL)), 
	CHECK ((submission_date IS NULL) = (document_status = 'missing')), 
	CHECK (submission_date IS NULL OR (issue_date IS NOT NULL AND issue_date <= submission_date AND requested_date <= submission_date AND content_hash IS NOT NULL AND extracted_text IS NOT NULL AND structured_metadata IS NOT NULL)), 
	CHECK (submission_date IS NOT NULL OR (issue_date IS NULL AND content_hash IS NULL AND extracted_text IS NULL AND structured_metadata IS NULL AND file_path IS NULL)), 
	CHECK (verification_requested_date IS NULL OR (submission_date IS NOT NULL AND submission_date <= verification_requested_date)), 
	CHECK (verification_date IS NULL OR (verification_requested_date IS NOT NULL AND verification_requested_date <= verification_date)), 
	CHECK ((verification_date IS NULL) = (verification_status = 'not_verified')), 
	CHECK (expiration_date IS NULL OR (issue_date IS NOT NULL AND issue_date <= expiration_date)), 
	CHECK (content_hash IS NULL OR content_hash ~ '^[0-9a-f]{64}$'), 
	CHECK ((file_path IS NULL AND file_sha256 IS NULL) OR (file_path IS NOT NULL AND file_sha256 IS NOT NULL AND file_path = 'documents/' || document_id || '.pdf' AND file_sha256 ~ '^[0-9a-f]{64}$')), 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT, 
	FOREIGN KEY(transaction_id) REFERENCES banking.transactions (transaction_id) ON DELETE RESTRICT
);

CREATE INDEX ix_documents_customer_submission ON banking.documents (customer_id, submission_date);

CREATE INDEX ix_documents_transaction ON banking.documents (transaction_id);

CREATE TABLE banking.financial_profile_transactions (
	financial_profile_id TEXT NOT NULL, 
	reference_type TEXT NOT NULL, 
	ordinal INTEGER NOT NULL, 
	transaction_id TEXT NOT NULL, 
	PRIMARY KEY (financial_profile_id, reference_type, ordinal), 
	CHECK (reference_type IN ('period', 'own_transfer', 'recurrence')), 
	CHECK (ordinal >= 0), 
	UNIQUE (financial_profile_id, reference_type, transaction_id), 
	FOREIGN KEY(financial_profile_id) REFERENCES banking.financial_profiles (financial_profile_id) ON DELETE RESTRICT, 
	FOREIGN KEY(transaction_id) REFERENCES banking.transactions (transaction_id) ON DELETE RESTRICT
);

CREATE INDEX ix_financial_reference_transaction ON banking.financial_profile_transactions (transaction_id);

CREATE TABLE banking.investigations (
	investigation_id TEXT NOT NULL, 
	alert_id TEXT NOT NULL, 
	assigned_analyst_id TEXT, 
	investigation_status TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (investigation_id), 
	CHECK (updated_at >= created_at AND (completed_at IS NULL OR completed_at >= created_at)), 
	FOREIGN KEY(alert_id) REFERENCES banking.alerts (alert_id) ON DELETE RESTRICT, 
	FOREIGN KEY(assigned_analyst_id) REFERENCES banking.users (user_id) ON DELETE RESTRICT
);

CREATE TABLE banking.agent_runs (
	run_id TEXT NOT NULL, 
	investigation_id TEXT NOT NULL, 
	agent_name TEXT NOT NULL, 
	run_status TEXT NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE, 
	execution_metadata JSONB NOT NULL, 
	PRIMARY KEY (run_id), 
	CHECK (completed_at IS NULL OR completed_at >= started_at), 
	FOREIGN KEY(investigation_id) REFERENCES banking.investigations (investigation_id) ON DELETE RESTRICT
);

CREATE TABLE banking.evidence (
	evidence_id TEXT NOT NULL, 
	investigation_id TEXT NOT NULL, 
	source_type TEXT NOT NULL, 
	source_reference TEXT NOT NULL, 
	observation TEXT NOT NULL, 
	verification_status TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (evidence_id), 
	FOREIGN KEY(investigation_id) REFERENCES banking.investigations (investigation_id) ON DELETE RESTRICT
);

CREATE TABLE banking.reports (
	report_id TEXT NOT NULL, 
	investigation_id TEXT NOT NULL, 
	report_version INTEGER NOT NULL, 
	report_content TEXT NOT NULL, 
	report_status TEXT NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	reviewed_at TIMESTAMP WITH TIME ZONE, 
	reviewed_by TEXT, 
	PRIMARY KEY (report_id), 
	CHECK (report_version > 0 AND (reviewed_at IS NULL OR reviewed_at >= created_at)), 
	UNIQUE (investigation_id, report_version), 
	FOREIGN KEY(investigation_id) REFERENCES banking.investigations (investigation_id) ON DELETE RESTRICT, 
	FOREIGN KEY(reviewed_by) REFERENCES banking.users (user_id) ON DELETE RESTRICT
);

-- Related transactions must involve the referenced account and precede the event date.
CREATE FUNCTION banking.check_related_transaction() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    event_date date;
BEGIN
    IF NEW.transaction_id IS NULL THEN RETURN NEW; END IF;
    IF TG_TABLE_NAME = 'documents' THEN
        event_date := COALESCE(NEW.submission_date, NEW.requested_date);
    ELSE
        event_date := NEW.submission_date;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM banking.transactions t
        WHERE t.transaction_id = NEW.transaction_id
          AND NEW.account_id IN (t.sender_account_id, t.receiver_account_id)
          AND (t.timestamp AT TIME ZONE 'Africa/Algiers')::date <= event_date
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Related transaction is outside the account or event date';
    END IF;
    RETURN NEW;
END;
$$;
REVOKE ALL ON FUNCTION banking.check_related_transaction() FROM PUBLIC;
CREATE TRIGGER documents_transaction_consistency
BEFORE INSERT OR UPDATE ON banking.documents
FOR EACH ROW EXECUTE FUNCTION banking.check_related_transaction();
CREATE TRIGGER complaints_transaction_consistency
BEFORE INSERT OR UPDATE ON banking.customer_complaints
FOR EACH ROW EXECUTE FUNCTION banking.check_related_transaction();
