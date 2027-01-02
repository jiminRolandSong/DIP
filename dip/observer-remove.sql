-- Removes what observer.sql and observer-functions.sql created. Stop the Agent first.
-- Run as the same admin in the same database. Your data and the extension
-- pg_stat_statements stay. If another database on this server still uses the
-- observer, the last step fails and everything is kept.
BEGIN;
SET LOCAL search_path = pg_catalog;
DROP FUNCTION IF EXISTS dip.activity_v1(), dip.statements_v1(), dip.statements_info_v1();
DROP SCHEMA IF EXISTS dip;
DO $$
DECLARE
  place name;
BEGIN
  EXECUTE format('REVOKE ALL ON DATABASE %I FROM observer', current_database());
  SELECT n.nspname INTO place FROM pg_extension e
    JOIN pg_namespace n ON n.oid=e.extnamespace WHERE extname='pg_stat_statements';
  IF place IS NOT NULL THEN
    EXECUTE format('REVOKE ALL ON SCHEMA %I FROM observer', place);
    IF to_regrole('dip_stats') IS NOT NULL THEN
      EXECUTE format('REVOKE ALL ON SCHEMA %I FROM dip_stats', place);
    END IF;
  END IF;
  DROP ROLE IF EXISTS dip_stats;
  DROP ROLE observer;
END $$;
COMMIT;
