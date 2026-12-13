#!/bin/bash
set -eu
psql -X -v ON_ERROR_STOP=1 -U postgres -d lab <<'SQL'
REVOKE ALL ON DATABASE lab FROM PUBLIC;
REVOKE ALL ON DATABASE postgres, template1 FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE ROLE observer LOGIN CONNECTION LIMIT 5;
ALTER ROLE observer SET default_transaction_read_only = on;
CREATE ROLE workload LOGIN;
GRANT CONNECT ON DATABASE lab TO observer, workload;
CREATE SCHEMA synthetic AUTHORIZATION workload;
SET ROLE workload;
CREATE TABLE synthetic.orders (id integer PRIMARY KEY);
INSERT INTO synthetic.orders VALUES (1);
RESET ROLE;
CREATE EXTENSION pg_stat_statements;
REVOKE EXECUTE ON FUNCTION public.pg_stat_statements_reset(oid,oid,bigint) FROM PUBLIC;
SQL

# psql encrypts locally and reads the two matching prompts from stdin.
for role in observer workload; do
  cat "/dev/shm/$role" "/dev/shm/$role" |
    psql -X -v ON_ERROR_STOP=1 -U postgres -d lab -c "\password $role"
done
