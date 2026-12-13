\set ON_ERROR_STOP on
BEGIN;
DO $$
BEGIN
  IF current_database() <> 'lab' OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname='observer') THEN
    RAISE EXCEPTION 'Expected the DIP lab database';
  END IF;
END $$;
CREATE EXTENSION pg_stat_statements WITH SCHEMA public;
-- The reset function gained an extra argument after PostgreSQL 16.
SELECT format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', p.oid::regprocedure)
FROM pg_proc p WHERE p.pronamespace='public'::regnamespace
AND p.proname='pg_stat_statements_reset'
\gexec
COMMIT;
