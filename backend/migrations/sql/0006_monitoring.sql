ALTER TABLE banking.alerts ADD COLUMN customer_id TEXT;

ALTER TABLE banking.alerts ADD COLUMN fingerprint TEXT;

ALTER TABLE banking.alerts ADD COLUMN observation_start TIMESTAMP WITH TIME ZONE;

ALTER TABLE banking.alerts ADD COLUMN observation_end TIMESTAMP WITH TIME ZONE;

ALTER TABLE banking.alerts ADD COLUMN baseline_start TIMESTAMP WITH TIME ZONE;

ALTER TABLE banking.alerts ADD COLUMN baseline_end TIMESTAMP WITH TIME ZONE;

ALTER TABLE banking.alerts ADD COLUMN monitoring_timestamp TIMESTAMP WITH TIME ZONE;

ALTER TABLE banking.alerts ADD COLUMN triggered_rule_count INTEGER;

ALTER TABLE banking.alerts ADD COLUMN engine_version TEXT;

ALTER TABLE banking.alerts ADD COLUMN configuration_hash TEXT;

ALTER TABLE banking.alerts ADD COLUMN source TEXT;

ALTER TABLE banking.alerts ADD COLUMN priority_explanation TEXT;

ALTER TABLE banking.alerts ADD COLUMN synthetic BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE banking.alerts ADD CONSTRAINT ck_alert_monitoring_fields CHECK (NOT synthetic OR (
                        customer_id IS NOT NULL AND fingerprint IS NOT NULL AND triggering_transaction_id IS NOT NULL
                        AND monitoring_timestamp = observation_end AND observation_start < observation_end
                        AND baseline_start <= baseline_end AND baseline_end <= observation_start
                        AND triggered_rule_count > 0 AND engine_version IS NOT NULL AND configuration_hash IS NOT NULL
                        AND priority_explanation IS NOT NULL AND source IS NOT NULL
                        AND num_nonnulls(observation_start, observation_end, baseline_start, baseline_end,
                                         monitoring_timestamp, triggered_rule_count) = 6
                        AND priority IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')));

ALTER TABLE banking.alerts ADD CONSTRAINT fk_alert_customer_account FOREIGN KEY(account_id, customer_id) REFERENCES banking.accounts (account_id, customer_id) ON DELETE RESTRICT;

ALTER TABLE banking.alerts ADD CONSTRAINT uq_alert_fingerprint UNIQUE (fingerprint);

CREATE INDEX ix_alert_customer_observation ON banking.alerts (customer_id, observation_start, observation_end);

CREATE TABLE banking.monitoring_runs (
	monitoring_run_id TEXT NOT NULL, 
	engine_version TEXT NOT NULL, 
	configuration_hash TEXT NOT NULL, 
	release_sha256 TEXT NOT NULL, 
	execution_status TEXT NOT NULL, 
	monitoring_start TIMESTAMP WITH TIME ZONE NOT NULL, 
	monitoring_end TIMESTAMP WITH TIME ZONE NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	completed_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	candidate_count INTEGER NOT NULL, 
	generated_alert_count INTEGER NOT NULL, 
	deduplicated_count INTEGER NOT NULL, 
	selected_count INTEGER NOT NULL, 
	execution_metadata JSONB NOT NULL, 
	selection_hash TEXT NOT NULL, 
	PRIMARY KEY (monitoring_run_id), 
	CHECK (monitoring_start < monitoring_end AND started_at <= completed_at), 
	CHECK (execution_status = 'COMPLETED'), 
	CHECK (candidate_count >= 0 AND generated_alert_count >= 0 AND deduplicated_count >= 0 AND selected_count >= 0), 
	CHECK (generated_alert_count <= selected_count AND selected_count <= candidate_count - deduplicated_count), 
	UNIQUE (engine_version, configuration_hash, release_sha256)
);

CREATE TABLE banking.alert_rule_hits (
	rule_hit_id TEXT NOT NULL, 
	alert_id TEXT NOT NULL, 
	rule_id TEXT NOT NULL, 
	rule_version TEXT NOT NULL, 
	comparison_method TEXT NOT NULL, 
	trigger_reason TEXT NOT NULL, 
	entity_type TEXT NOT NULL, 
	entity_id TEXT NOT NULL, 
	observed_values JSONB NOT NULL, 
	baseline_values JSONB NOT NULL, 
	limitations JSONB NOT NULL, 
	result JSONB NOT NULL, 
	PRIMARY KEY (rule_hit_id), 
	CHECK (rule_id ~ '^R(0[1-9]|10)$'), 
	FOREIGN KEY(alert_id) REFERENCES banking.alerts (alert_id) ON DELETE RESTRICT
);

CREATE TABLE banking.alert_source_references (
	reference_id TEXT NOT NULL, 
	alert_id TEXT NOT NULL, 
	customer_id TEXT, 
	account_id TEXT, 
	kyc_id TEXT, 
	financial_profile_id TEXT, 
	complaint_id TEXT, 
	document_id TEXT, 
	PRIMARY KEY (reference_id), 
	CHECK (num_nonnulls(customer_id, account_id, kyc_id, financial_profile_id, complaint_id, document_id) = 1), 
	FOREIGN KEY(alert_id) REFERENCES banking.alerts (alert_id) ON DELETE RESTRICT, 
	FOREIGN KEY(customer_id) REFERENCES banking.customers (customer_id) ON DELETE RESTRICT, 
	FOREIGN KEY(account_id) REFERENCES banking.accounts (account_id) ON DELETE RESTRICT, 
	FOREIGN KEY(kyc_id) REFERENCES banking.kyc_profiles (kyc_id) ON DELETE RESTRICT, 
	FOREIGN KEY(financial_profile_id) REFERENCES banking.financial_profiles (financial_profile_id) ON DELETE RESTRICT, 
	FOREIGN KEY(complaint_id) REFERENCES banking.customer_complaints (complaint_id) ON DELETE RESTRICT, 
	FOREIGN KEY(document_id) REFERENCES banking.documents (document_id) ON DELETE RESTRICT
);

CREATE TABLE banking.alert_transactions (
	alert_id TEXT NOT NULL, 
	transaction_id TEXT NOT NULL, 
	relationship_type TEXT NOT NULL, 
	PRIMARY KEY (alert_id, transaction_id, relationship_type), 
	CHECK (relationship_type IN ('observation', 'baseline', 'context')), 
	FOREIGN KEY(alert_id) REFERENCES banking.alerts (alert_id) ON DELETE RESTRICT, 
	FOREIGN KEY(transaction_id) REFERENCES banking.transactions (transaction_id) ON DELETE RESTRICT
);

CREATE TABLE banking.monitoring_run_alerts (
	monitoring_run_id TEXT NOT NULL, 
	alert_id TEXT NOT NULL, 
	selection_rank INTEGER NOT NULL, 
	reused BOOLEAN NOT NULL, 
	selection_evidence JSONB NOT NULL,
	PRIMARY KEY (monitoring_run_id, alert_id), 
	UNIQUE (monitoring_run_id, selection_rank), 
	CHECK (selection_rank > 0), 
	FOREIGN KEY(monitoring_run_id) REFERENCES banking.monitoring_runs (monitoring_run_id) ON DELETE RESTRICT, 
	FOREIGN KEY(alert_id) REFERENCES banking.alerts (alert_id) ON DELETE RESTRICT
);

CREATE SCHEMA monitoring_read;
REVOKE ALL ON SCHEMA monitoring_read FROM PUBLIC;

CREATE FUNCTION monitoring_read.release_info()
RETURNS TABLE(release_sha256 text, first_day date, end_exclusive date)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT i.release_sha256,
   (SELECT (min(timestamp) AT TIME ZONE 'Africa/Algiers')::date FROM banking.transactions),
   (SELECT (max(timestamp) AT TIME ZONE 'Africa/Algiers')::date + 1 FROM banking.transactions)
 FROM banking.import_runs i
$$;

CREATE FUNCTION monitoring_read.accounts_at(end_at timestamptz)
RETURNS TABLE(account_id text, customer_id text, opening_date date, business boolean, channels text[])
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT a.account_id, a.customer_id, a.opening_date, a.account_type = 'Business account',
   ARRAY(SELECT channel FROM unnest(i.supported_payment_channels) channel
         WHERE a.account_type <> 'Savings account' OR channel IN ('Bank transfer','Branch'))
 FROM banking.accounts a JOIN banking.institutions i USING (institution_id)
 WHERE a.opening_date < (end_at AT TIME ZONE 'Africa/Algiers')::date ORDER BY a.account_id
$$;

CREATE FUNCTION monitoring_read.transactions_between(start_at timestamptz, end_at timestamptz)
RETURNS TABLE(transaction_id text, "timestamp" timestamptz, sender_account_id text, receiver_account_id text,
              amount_centimes bigint, transaction_status text, payment_channel text, transaction_type text, merchant_id text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT t.transaction_id,t.timestamp,t.sender_account_id,t.receiver_account_id,t.amount_centimes,
        t.transaction_status,t.payment_channel,t.transaction_type,t.merchant_id
 FROM banking.transactions t WHERE t.timestamp >= start_at AND t.timestamp < end_at
 ORDER BY t.timestamp,t.transaction_id
$$;

CREATE FUNCTION monitoring_read.context_at(as_of timestamptz)
RETURNS TABLE(customer_id text, kyc jsonb, financial jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT c.customer_id, k.row, p.row
 FROM banking.customers c
 LEFT JOIN LATERAL banking_read.kyc_at(c.customer_id, as_of) AS k(row) ON true
 LEFT JOIN LATERAL (
   SELECT jsonb_build_object('financial_profile_id',f.financial_profile_id,
       'observed_average_monthly_inflow_centimes',f.observed_average_monthly_inflow_centimes) AS row
   FROM banking.financial_profiles f WHERE f.customer_id=c.customer_id
     AND f.available_from <= (as_of AT TIME ZONE 'Africa/Algiers')::date
     AND f.profile_period_end <= (as_of AT TIME ZONE 'Africa/Algiers')::date
   ORDER BY f.profile_period_end DESC LIMIT 1
 ) p ON true
 WHERE c.registration_date <= (as_of AT TIME ZONE 'Africa/Algiers')::date ORDER BY c.customer_id
$$;

CREATE FUNCTION monitoring_read.complaints_between(start_day date, end_day date)
RETURNS TABLE(complaint_id text, account_id text, transaction_id text, submission_date date, complaint_type text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT c.complaint_id,c.account_id,c.transaction_id,c.submission_date,c.complaint_type
 FROM banking.customer_complaints c JOIN banking.transactions t USING (transaction_id)
 WHERE c.submission_date >= start_day AND c.submission_date < end_day
   AND t.timestamp < ((c.submission_date + 1)::timestamp AT TIME ZONE 'Africa/Algiers')
 ORDER BY c.submission_date,c.complaint_id
$$;

CREATE FUNCTION monitoring_read.ledger_identity()
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp SET timezone='UTC' AS $$
 WITH movements AS (
   SELECT sender_account_id account_id,-amount_centimes movement FROM banking.transactions
   WHERE transaction_status='completed' AND sender_account_id IS NOT NULL
   UNION ALL
   SELECT receiver_account_id,amount_centimes FROM banking.transactions
   WHERE transaction_status='completed' AND receiver_account_id IS NOT NULL
 ), flows AS (SELECT account_id,sum(movement) net FROM movements GROUP BY account_id),
 balances AS (
   SELECT count(*) FILTER (WHERE a.opening_balance_centimes+coalesce(f.net,0)<>a.current_balance_centimes) mismatch_count,
          sum(a.current_balance_centimes-a.opening_balance_centimes-coalesce(f.net,0)) difference_centimes,
          encode(sha256(convert_to(string_agg(to_jsonb(a)::text,E'\n' ORDER BY a.account_id),'UTF8')),'hex') accounts_sha256
   FROM banking.accounts a LEFT JOIN flows f USING (account_id)
 ), ledger AS (
   SELECT count(*) transaction_count,
          encode(sha256(convert_to(string_agg(to_jsonb(t)::text,E'\n' ORDER BY t.transaction_id),'UTF8')),'hex') transactions_sha256
   FROM banking.transactions t
 )
 SELECT to_jsonb(balances)||to_jsonb(ledger) FROM balances CROSS JOIN ledger
$$;

CREATE FUNCTION monitoring_read.validate_run(run_id text)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 WITH selected AS (
   SELECT a.*, r.reused FROM banking.monitoring_run_alerts r JOIN banking.alerts a USING(alert_id)
   WHERE r.monitoring_run_id=run_id
 ), tx_errors AS (
   SELECT count(*) n FROM selected a JOIN banking.alert_transactions x USING(alert_id)
   JOIN banking.transactions t USING(transaction_id)
   LEFT JOIN banking.accounts s ON s.account_id=t.sender_account_id
   LEFT JOIN banking.accounts d ON d.account_id=t.receiver_account_id
   WHERE t.timestamp>=a.monitoring_timestamp OR
     (s.customer_id IS DISTINCT FROM a.customer_id AND d.customer_id IS DISTINCT FROM a.customer_id)
     OR (x.relationship_type='baseline' AND (t.timestamp<a.baseline_start OR t.timestamp>=a.baseline_end))
     OR (x.relationship_type='observation' AND t.timestamp<a.observation_start)
 ), ref_errors AS (
   SELECT count(*) n FROM selected a JOIN banking.alert_source_references r USING(alert_id)
   LEFT JOIN banking.kyc_profiles k ON k.kyc_id=r.kyc_id
   LEFT JOIN banking.financial_profiles f ON f.financial_profile_id=r.financial_profile_id
   LEFT JOIN banking.customer_complaints c ON c.complaint_id=r.complaint_id
   LEFT JOIN banking.documents d ON d.document_id=r.document_id
   LEFT JOIN banking.accounts ac ON ac.account_id=r.account_id
   CROSS JOIN LATERAL (SELECT ((a.monitoring_timestamp-interval '1 microsecond') AT TIME ZONE 'Africa/Algiers')::date AS day) cutoff_day
   WHERE COALESCE(r.customer_id,k.customer_id,f.customer_id,c.customer_id,d.customer_id,ac.customer_id) IS DISTINCT FROM a.customer_id
     OR (k.kyc_id IS NOT NULL AND (k.recorded_date>cutoff_day.day OR k.valid_from>cutoff_day.day OR k.valid_until<=cutoff_day.day))
     OR (f.financial_profile_id IS NOT NULL AND (f.available_from>cutoff_day.day OR f.profile_period_end>cutoff_day.day))
     OR (c.complaint_id IS NOT NULL AND c.submission_date>cutoff_day.day)
     OR (d.document_id IS NOT NULL AND (d.submission_date IS NULL OR d.submission_date>cutoff_day.day))
 ), incomplete AS (
   SELECT count(*) n FROM selected a WHERE
     (SELECT count(*) FROM banking.alert_rule_hits h WHERE h.alert_id=a.alert_id)<>a.triggered_rule_count
     OR NOT EXISTS(SELECT 1 FROM banking.alert_transactions t WHERE t.alert_id=a.alert_id AND t.relationship_type<>'baseline')
     OR NOT EXISTS(SELECT 1 FROM banking.alert_source_references r WHERE r.alert_id=a.alert_id)
     OR NOT EXISTS(SELECT 1 FROM banking.alert_transactions t WHERE t.alert_id=a.alert_id AND t.transaction_id=a.triggering_transaction_id AND t.relationship_type<>'baseline')
 )
 SELECT jsonb_build_object('selected', (SELECT count(*) FROM selected), 'transaction_errors', tx_errors.n,
                           'source_reference_errors',ref_errors.n,'incomplete_alerts',incomplete.n)
 FROM tx_errors,ref_errors,incomplete
$$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA monitoring_read FROM PUBLIC;
