\set ON_ERROR_STOP on
\ir preflight.sql
CREATE DATABASE lab;
\connect lab
BEGIN;
REVOKE ALL ON DATABASE lab FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE ROLE observer LOGIN CONNECTION LIMIT 5;
ALTER ROLE observer SET default_transaction_read_only = on;
CREATE ROLE workload NOLOGIN;
GRANT CONNECT ON DATABASE lab TO observer, workload;
CREATE SCHEMA synthetic AUTHORIZATION workload;
SET LOCAL password_encryption = 'scram-sha-256';
\password observer
COMMIT;
