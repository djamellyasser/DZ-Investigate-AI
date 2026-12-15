CREATE SCHEMA banking_read;
REVOKE ALL ON SCHEMA banking_read FROM PUBLIC;

CREATE FUNCTION banking_read.customer_at(customer text, as_of timestamptz)
RETURNS SETOF banking.customers
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT c.* FROM banking.customers c WHERE c.customer_id = customer
 AND c.registration_date <= (as_of AT TIME ZONE 'Africa/Algiers')::date
$$;

CREATE FUNCTION banking_read.accounts_at(customer text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(a) - 'current_balance_centimes'
 FROM banking.accounts a WHERE a.customer_id = customer
 AND a.opening_date <= (as_of AT TIME ZONE 'Africa/Algiers')::date ORDER BY a.account_id
$$;

CREATE FUNCTION banking_read.account_at(account text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(a) - 'current_balance_centimes' || jsonb_build_object(
     'balance_at_centimes', a.opening_balance_centimes
       + COALESCE((SELECT sum(t.amount_centimes) FROM banking.transactions t
         WHERE t.receiver_account_id = account AND t.timestamp <= as_of AND t.transaction_status = 'completed'), 0)
       - COALESCE((SELECT sum(t.amount_centimes) FROM banking.transactions t
         WHERE t.sender_account_id = account AND t.timestamp <= as_of AND t.transaction_status = 'completed'), 0))
 FROM banking.accounts a WHERE a.account_id = account
 AND a.opening_date <= (as_of AT TIME ZONE 'Africa/Algiers')::date
$$;

CREATE FUNCTION banking_read.transactions_at(account text, start_at timestamptz, as_of timestamptz,
                                             direction text, statuses text[], row_limit integer)
RETURNS SETOF banking.transactions
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT q.* FROM (
   (SELECT t.* FROM banking.transactions t WHERE direction IN ('outgoing','both')
      AND t.sender_account_id = account AND t.timestamp >= start_at AND t.timestamp <= as_of
      AND (statuses IS NULL OR t.transaction_status = ANY(statuses))
    ORDER BY t.timestamp DESC, t.transaction_id DESC LIMIT GREATEST(0, LEAST(row_limit, 10000)))
   UNION ALL
   (SELECT t.* FROM banking.transactions t WHERE direction IN ('incoming','both')
      AND t.receiver_account_id = account AND t.timestamp >= start_at AND t.timestamp <= as_of
      AND (statuses IS NULL OR t.transaction_status = ANY(statuses))
    ORDER BY t.timestamp DESC, t.transaction_id DESC LIMIT GREATEST(0, LEAST(row_limit, 10000)))
 ) q ORDER BY q.timestamp DESC, q.transaction_id DESC LIMIT GREATEST(0, LEAST(row_limit, 10000))
$$;

CREATE FUNCTION banking_read.kyc_at(customer text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(k) || jsonb_build_object(
   'valid_until', NULL::date, 'is_current', true,
   'last_review_date', CASE WHEN k.last_review_date <= d.day THEN k.last_review_date END,
   'next_review_date', CASE WHEN k.last_review_date <= d.day THEN k.next_review_date END,
   'verification_date', CASE WHEN k.verification_date <= d.day THEN k.verification_date END,
   'verification_source', CASE WHEN k.last_review_date <= d.day THEN k.verification_source END,
   'verification_status', CASE WHEN k.last_review_date > d.day THEN 'pending'
        WHEN k.verification_status IN ('verified','expired') THEN
          CASE WHEN k.next_review_date < d.day THEN 'expired' ELSE 'verified' END
        ELSE k.verification_status END)
 FROM banking.kyc_profiles k CROSS JOIN LATERAL (SELECT (as_of AT TIME ZONE 'Africa/Algiers')::date AS day) d
 WHERE k.customer_id = customer AND k.recorded_date <= d.day
   AND k.valid_from <= d.day AND (k.valid_until IS NULL OR k.valid_until > d.day)
$$;

CREATE FUNCTION banking_read.documents_at(customer text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(doc) || jsonb_build_object(
   'document_status', CASE WHEN doc.expiration_date < d.day THEN 'expired'
      WHEN doc.verification_date <= d.day THEN doc.verification_status
      WHEN doc.verification_requested_date <= d.day THEN 'pending_verification' ELSE 'available' END,
   'verification_status', CASE WHEN doc.verification_date <= d.day THEN doc.verification_status ELSE 'not_verified' END,
   'verification_requested_date', CASE WHEN doc.verification_requested_date <= d.day THEN doc.verification_requested_date END,
   'verification_date', CASE WHEN doc.verification_date <= d.day THEN doc.verification_date END,
   'verification_source', CASE WHEN doc.verification_date <= d.day THEN doc.verification_source END)
 FROM banking.documents doc CROSS JOIN LATERAL (SELECT (as_of AT TIME ZONE 'Africa/Algiers')::date AS day) d
 WHERE doc.customer_id = customer AND doc.submission_date <= d.day
 ORDER BY doc.submission_date DESC, doc.document_id
$$;

CREATE FUNCTION banking_read.complaints_at(customer text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(c) || jsonb_build_object(
   'complaint_status', CASE WHEN c.resolution_date <= d.day THEN 'resolved' ELSE 'open' END,
   'resolution_date', CASE WHEN c.resolution_date <= d.day THEN c.resolution_date END,
   'resolution_summary', CASE WHEN c.resolution_date <= d.day THEN c.resolution_summary END)
 FROM banking.customer_complaints c CROSS JOIN LATERAL (SELECT (as_of AT TIME ZONE 'Africa/Algiers')::date AS day) d
 WHERE c.customer_id = customer AND c.submission_date <= d.day ORDER BY c.submission_date DESC, c.complaint_id
$$;

CREATE FUNCTION banking_read.financial_at(customer text, as_of timestamptz)
RETURNS SETOF jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT to_jsonb(p) || jsonb_build_object(
     'source_transaction_ids', COALESCE(refs.period_ids, '[]'::jsonb),
     'own_account_transfer_ids', COALESCE(refs.own_ids, '[]'::jsonb),
     'recurrence_transaction_ids', COALESCE(refs.recurring_ids, '[]'::jsonb))
 FROM banking.financial_profiles p
 CROSS JOIN LATERAL (
   SELECT jsonb_agg(r.transaction_id ORDER BY r.ordinal) FILTER (WHERE r.reference_type = 'period') AS period_ids,
          jsonb_agg(r.transaction_id ORDER BY r.ordinal) FILTER (WHERE r.reference_type = 'own_transfer') AS own_ids,
          jsonb_agg(r.transaction_id ORDER BY r.ordinal) FILTER (WHERE r.reference_type = 'recurrence') AS recurring_ids
   FROM banking.financial_profile_transactions r JOIN banking.transactions t USING (transaction_id)
   WHERE r.financial_profile_id = p.financial_profile_id AND t.timestamp <= as_of
 ) refs
 WHERE p.customer_id = customer AND p.profile_period_end <= (as_of AT TIME ZONE 'Africa/Algiers')::date
   AND p.available_from <= (as_of AT TIME ZONE 'Africa/Algiers')::date
 ORDER BY p.profile_period_end DESC
$$;

CREATE FUNCTION banking_read.counterparties_at(account text, start_at timestamptz, as_of timestamptz)
RETURNS TABLE(counterparty_account_id text, transaction_count bigint, amount_centimes numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT movements.peer, count(*), sum(movements.amount_centimes)
 FROM (
   SELECT t.receiver_account_id AS peer, t.amount_centimes FROM banking.transactions t
   WHERE t.sender_account_id = account AND t.timestamp BETWEEN start_at AND as_of AND t.transaction_status = 'completed'
   UNION ALL
   SELECT t.sender_account_id AS peer, t.amount_centimes FROM banking.transactions t
   WHERE t.receiver_account_id = account AND t.timestamp BETWEEN start_at AND as_of AND t.transaction_status = 'completed'
 ) movements WHERE movements.peer IS NOT NULL GROUP BY movements.peer ORDER BY count(*) DESC, movements.peer
$$;

CREATE FUNCTION banking_read.totals_at(account text, start_at timestamptz, as_of timestamptz)
RETURNS TABLE(direction text, attempts bigint, completed bigint, failed bigint, rejected bigint, amount_centimes numeric)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT 'incoming'::text, count(*), count(*) FILTER (WHERE t.transaction_status = 'completed'),
        count(*) FILTER (WHERE t.transaction_status = 'failed'), count(*) FILTER (WHERE t.transaction_status = 'rejected'),
        COALESCE(sum(t.amount_centimes) FILTER (WHERE t.transaction_status = 'completed'), 0)
 FROM banking.transactions t WHERE t.receiver_account_id = account AND t.timestamp BETWEEN start_at AND as_of
 UNION ALL
 SELECT 'outgoing'::text, count(*), count(*) FILTER (WHERE t.transaction_status = 'completed'),
        count(*) FILTER (WHERE t.transaction_status = 'failed'), count(*) FILTER (WHERE t.transaction_status = 'rejected'),
        COALESCE(sum(t.amount_centimes) FILTER (WHERE t.transaction_status = 'completed'), 0)
 FROM banking.transactions t WHERE t.sender_account_id = account AND t.timestamp BETWEEN start_at AND as_of
$$;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA banking_read FROM PUBLIC;
