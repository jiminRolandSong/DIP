#!/bin/bash
set -euo pipefail
cat /dev/shm/observer /dev/shm/observer | psql -X -U postgres -d postgres -f /deploy/target.sql
psql -X -U postgres -d lab -f /deploy/statements.sql
psql -X -v ON_ERROR_STOP=1 -U postgres -d lab <<'SQL'
ALTER ROLE workload LOGIN;
SET ROLE workload;
CREATE TABLE synthetic.orders (id integer PRIMARY KEY);
INSERT INTO synthetic.orders VALUES (1);
SQL
cat /dev/shm/workload /dev/shm/workload | psql -X -U postgres -d lab -c '\password workload'
