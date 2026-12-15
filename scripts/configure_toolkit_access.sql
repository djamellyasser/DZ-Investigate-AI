BEGIN;
DO $$
DECLARE role_name text;
BEGIN
 FOREACH role_name IN ARRAY ARRAY['dz_toolkit_reader','dz_toolkit_draft_writer']
 LOOP
  IF NOT EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname=role_name) THEN
   EXECUTE format('CREATE ROLE %I NOLOGIN',role_name);
  ELSIF EXISTS(SELECT FROM pg_catalog.pg_roles r WHERE r.rolname=role_name AND
   (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls OR
     EXISTS(SELECT FROM pg_catalog.pg_auth_members WHERE member=r.oid))) THEN
   RAISE EXCEPTION 'Toolkit group carries unexpected privileges';
  END IF;
 END LOOP;
END $$;
GRANT USAGE ON SCHEMA banking_read, toolkit_read TO dz_toolkit_reader;
GRANT EXECUTE ON FUNCTION banking_read.customer_at(text,timestamptz), banking_read.accounts_at(text,timestamptz),
 banking_read.account_at(text,timestamptz), banking_read.kyc_at(text,timestamptz), banking_read.documents_at(text,timestamptz),
 banking_read.complaints_at(text,timestamptz) TO dz_toolkit_reader;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA toolkit_read TO dz_toolkit_reader;
GRANT SELECT ON public.alembic_version TO dz_toolkit_reader;
GRANT USAGE ON SCHEMA toolkit_draft TO dz_toolkit_draft_writer;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA toolkit_draft TO dz_toolkit_draft_writer;
COMMIT;
