-- Part 1. Creates the read-only login that the DIP Agent uses.
-- Run as a database admin while connected to the database you want to observe.
-- Refuse any pre-existing cluster role. Never change other users' privileges.
BEGIN;
SET LOCAL search_path = pg_catalog;
CREATE ROLE observer LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
  NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 3;
ALTER ROLE observer SET default_transaction_read_only = on;
ALTER ROLE observer SET statement_timeout = '2s';
ALTER ROLE observer SET search_path = pg_catalog;
DO $$
BEGIN
  -- TEMP through PUBLIC is the PostgreSQL default and accepted. See ADR 0048.
  IF has_database_privilege('observer',current_database(),'CREATE')
     OR EXISTS (SELECT FROM pg_namespace WHERE nspname !~ '^pg_'
                AND has_schema_privilege('observer',oid,'CREATE')) THEN
    RAISE EXCEPTION 'Review inherited PUBLIC privileges before enrollment';
  END IF;
  EXECUTE format('GRANT CONNECT ON DATABASE %I TO observer',current_database());
END $$;
COMMIT;
-- The login has no password yet and cannot connect. Set one separately. In psql
-- use the \password observer command, which never shows it to the server log.
