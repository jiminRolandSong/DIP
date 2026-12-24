-- One-time administrator step on an EMPTY, dedicated staging project.
-- A name conflict aborts the transaction. No passwords or changes to public.
BEGIN;
DO $$
BEGIN
  IF current_database() <> 'postgres' OR current_user <> 'postgres' THEN
    RAISE EXCEPTION 'Expected the staging database administrator';
  END IF;
END $$;
CREATE ROLE migrator NOLOGIN NOINHERIT;
CREATE ROLE workspace NOLOGIN NOINHERIT;
CREATE ROLE receiver NOLOGIN NOINHERIT;
CREATE ROLE dip_maintenance NOLOGIN NOINHERIT;
GRANT CONNECT ON DATABASE postgres TO migrator, workspace, receiver, dip_maintenance;
GRANT migrator TO postgres WITH SET TRUE;
CREATE SCHEMA tenancy AUTHORIZATION migrator;
REVOKE ALL ON SCHEMA tenancy FROM PUBLIC;
REVOKE SET OPTION FOR migrator FROM postgres;
COMMIT;
