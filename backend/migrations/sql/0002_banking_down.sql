DO $$
DECLARE name text; populated boolean;
BEGIN
  FOREACH name IN ARRAY ARRAY['reports', 'evidence', 'agent_runs', 'investigations', 'financial_profile_transactions', 'documents', 'customer_complaints', 'alerts', 'transactions', 'merchants', 'financial_profiles', 'account_profiles', 'kyc_profiles', 'accounts', 'users', 'institutions', 'import_runs', 'customers', 'audit_logs']
  LOOP
    EXECUTE format('SELECT EXISTS (SELECT 1 FROM banking.%I)', name) INTO populated;
    IF populated THEN RAISE EXCEPTION 'Banking data exists in %; refusing to downgrade', name; END IF;
  END LOOP;
END $$;
DROP TABLE banking.reports;
DROP TABLE banking.evidence;
DROP TABLE banking.agent_runs;
DROP TABLE banking.investigations;
DROP TABLE banking.financial_profile_transactions;
DROP TABLE banking.documents;
DROP TABLE banking.customer_complaints;
DROP TABLE banking.alerts;
DROP TABLE banking.transactions;
DROP TABLE banking.merchants;
DROP TABLE banking.financial_profiles;
DROP TABLE banking.account_profiles;
DROP TABLE banking.kyc_profiles;
DROP TABLE banking.accounts;
DROP TABLE banking.users;
DROP TABLE banking.institutions;
DROP TABLE banking.import_runs;
DROP TABLE banking.customers;
DROP TABLE banking.audit_logs;
DROP FUNCTION banking.check_related_transaction();
DROP SCHEMA banking;
