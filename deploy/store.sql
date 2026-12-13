\set ON_ERROR_STOP on
\ir preflight.sql
CREATE DATABASE telemetry;
\connect telemetry
BEGIN;
REVOKE ALL ON DATABASE telemetry FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;
CREATE ROLE runtime LOGIN;
CREATE ROLE migrator LOGIN;
GRANT CONNECT ON DATABASE telemetry TO runtime, migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CREATE ON SCHEMA public TO migrator;
SET LOCAL password_encryption = 'scram-sha-256';
\password migrator
\password runtime
COMMIT;
