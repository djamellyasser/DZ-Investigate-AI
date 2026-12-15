-- Run after the Phase 5 role bootstrap and the Phase 6 migration.
BEGIN;
GRANT USAGE ON SCHEMA regulatory_read TO dz_toolkit_reader;
GRANT EXECUTE ON FUNCTION regulatory_read.rank_passages(date,boolean,text,text,text,text,text,text,text,integer,integer,integer),
  regulatory_read.citation_at(text,date,boolean) TO dz_toolkit_reader;
COMMIT;
