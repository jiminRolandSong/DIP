\set ON_ERROR_STOP on
CREATE DATABASE lab;
\connect lab
BEGIN;
REVOKE ALL ON DATABASE lab FROM PUBLIC;
REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE ROLE observer LOGIN CONNECTION LIMIT 3 PASSWORD :'observer';
ALTER ROLE observer SET default_transaction_read_only = on;
CREATE ROLE workload LOGIN CONNECTION LIMIT 6 PASSWORD :'workload';
GRANT CONNECT ON DATABASE lab TO observer, workload;
GRANT USAGE ON SCHEMA public TO observer;
CREATE SCHEMA synthetic AUTHORIZATION workload;
ALTER ROLE workload SET search_path = synthetic;
-- The workload can read its identity and its kill switch, and change neither.
CREATE SCHEMA demo;
CREATE TABLE demo.control (
  one boolean PRIMARY KEY DEFAULT true CHECK (one),
  identity text NOT NULL,
  enabled boolean NOT NULL DEFAULT true
);
INSERT INTO demo.control (identity) VALUES (:'id');
GRANT USAGE ON SCHEMA demo TO workload;
GRANT SELECT ON demo.control TO workload;
COMMIT;
-- Explicit opt-in, see ADR 0022. Read-only statistics on this synthetic cluster.
\if :stats
GRANT pg_read_all_stats TO observer WITH INHERIT TRUE, SET FALSE;
\endif
