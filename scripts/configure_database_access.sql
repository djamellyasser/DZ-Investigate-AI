-- Run as a database owner with CREATEROLE, after upgrading to Phase 3.
BEGIN;
DO $$
DECLARE group_name text;
BEGIN
    FOREACH group_name IN ARRAY ARRAY['dz_banking_import', 'dz_banking_app', 'dz_banking_reader']
    LOOP
        IF EXISTS (
            SELECT 1 FROM pg_catalog.pg_roles r WHERE r.rolname = group_name
            AND (r.rolsuper OR r.rolcanlogin OR r.rolbypassrls OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication
                OR EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member = r.oid))
        ) THEN
            RAISE EXCEPTION 'Existing role % does not match the restricted group design', group_name;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = group_name) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', group_name);
        END IF;
    END LOOP;
END;
$$;

GRANT USAGE ON SCHEMA banking_read TO dz_banking_app, dz_banking_reader, dz_banking_import;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA banking_read TO dz_banking_app, dz_banking_reader, dz_banking_import;
GRANT USAGE ON SCHEMA banking TO dz_banking_import;
GRANT SELECT ON ALL TABLES IN SCHEMA banking TO dz_banking_import;
GRANT INSERT ON banking.institutions, banking.customers, banking.accounts, banking.merchants,
    banking.transactions, banking.kyc_profiles, banking.financial_profiles, banking.account_profiles,
    banking.documents, banking.customer_complaints, banking.financial_profile_transactions,
    banking.import_runs TO dz_banking_import;
GRANT EXECUTE ON FUNCTION banking.lock_import() TO dz_banking_import;
GRANT SELECT ON public.alembic_version TO dz_banking_import;
COMMIT;
