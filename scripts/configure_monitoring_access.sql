BEGIN;
DO $$
BEGIN
  IF NOT EXISTS(SELECT 1 FROM pg_catalog.pg_roles WHERE rolname='dz_monitoring_writer') THEN
    CREATE ROLE dz_monitoring_writer NOLOGIN;
  ELSIF EXISTS(SELECT 1 FROM pg_catalog.pg_roles r WHERE rolname='dz_monitoring_writer'
    AND (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls
      OR EXISTS(SELECT 1 FROM pg_catalog.pg_auth_members WHERE member=r.oid))) THEN
    RAISE EXCEPTION 'Existing monitoring role does not match the restricted design';
  END IF;
END $$;
GRANT USAGE ON SCHEMA banking, monitoring_read TO dz_monitoring_writer;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA monitoring_read TO dz_monitoring_writer;
GRANT SELECT, INSERT ON banking.alerts, banking.monitoring_runs, banking.monitoring_run_alerts,
  banking.alert_rule_hits, banking.alert_transactions, banking.alert_source_references TO dz_monitoring_writer;
GRANT SELECT ON public.alembic_version TO dz_monitoring_writer;
COMMIT;
