#!/bin/bash
set -eu
psql -X -v ON_ERROR_STOP=1 -U postgres -d telemetry <<'SQL'
REVOKE ALL ON DATABASE telemetry, postgres, template1 FROM PUBLIC;
CREATE ROLE runtime LOGIN;
CREATE ROLE migrator LOGIN;
GRANT CONNECT ON DATABASE telemetry TO runtime, migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CREATE ON SCHEMA public TO migrator;
SQL

# psql encrypts locally and reads the two matching prompts from stdin.
for role in migrator runtime; do
  cat "/dev/shm/$role" "/dev/shm/$role" |
    psql -X -v ON_ERROR_STOP=1 -U postgres -d telemetry -c "\password $role"
done
