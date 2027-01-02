#!/usr/bin/env bash
# Inside the disposable managed-store container only, as its bootstrap user.
set -euo pipefail
cd /tmp/dip-retention
psql_lab() { psql -XqAt -v ON_ERROR_STOP=1 -U bootstrap -d retention "$@"; }
createdb -U bootstrap retention
pg_dump -U bootstrap -d postgres -n tenancy --schema-only -Fc |
    pg_restore -U bootstrap -d retention --exit-on-error --single-transaction
psql_lab <<'SQL'
-- Managed providers have a non-superuser administrator. PostgreSQL then
-- records an ADMIN-only grant that this administrator cannot revoke.
SET ROLE postgres;
CREATE ROLE dip_demo_cleanup NOLOGIN NOINHERIT;
RESET ROLE;
DO $$ BEGIN
    ASSERT (SELECT count(*)=1 AND bool_and(admin_option AND NOT set_option AND NOT inherit_option)
            FROM pg_auth_members WHERE roleid='dip_demo_cleanup'::regrole);
END $$;
INSERT INTO tenancy.alembic_version VALUES ('t007');
SQL

reject() {
    local expected=$1 setup=$2 output
    # Each failure disconnects with an open transaction. Check rollback from a new session.
    if output=$(psql_lab 2>&1 <<SQL
BEGIN;
\\i lab/demo_enroll.sql
RESET ROLE;
$setup
SET ROLE migrator;
\\i deploy/demo_retention.sql
SQL
    ); then
        echo "Unexpected installation success: $setup" >&2
        exit 1
    fi
    grep -Fq "$expected" <<<"$output" || { echo "$output" >&2; exit 1; }
    [[ $(psql_lab -c "SELECT to_regclass('tenancy.demo_scope') IS NULL
          AND to_regprocedure('tenancy.prune_demo()') IS NULL
          AND NOT has_schema_privilege('dip_demo_cleanup','tenancy','USAGE')
          AND NOT EXISTS (SELECT FROM tenancy.installation)") == t ]]
}
reject 'Unsafe migrator defaults' 'ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA tenancy GRANT UPDATE ON TABLES TO dip_demo_cleanup;'
reject 'Unsafe migrator defaults' 'ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA tenancy GRANT EXECUTE ON FUNCTIONS TO workspace;'
for setup in \
    'GRANT dip_maintenance TO dip_demo_cleanup WITH SET TRUE;' \
    'GRANT dip_demo_cleanup TO workspace WITH SET TRUE;' \
    'GRANT dip_demo_cleanup TO workspace WITH ADMIN TRUE, INHERIT FALSE, SET FALSE;' \
    'GRANT dip_demo_cleanup TO postgres WITH SET TRUE;' \
    'GRANT dip_demo_cleanup TO postgres WITH INHERIT TRUE;' \
    'SET ROLE postgres; GRANT dip_demo_cleanup TO postgres WITH SET TRUE, INHERIT FALSE; RESET ROLE;' \
    'SET ROLE postgres; GRANT dip_demo_cleanup TO postgres WITH SET FALSE, INHERIT FALSE; RESET ROLE;' \
    'ALTER ROLE dip_demo_cleanup CREATEDB;' \
    'ALTER ROLE dip_demo_cleanup LOGIN;' \
    'GRANT CREATE ON SCHEMA tenancy TO dip_demo_cleanup;' \
    'GRANT SELECT ON tenancy.observation TO dip_demo_cleanup;' \
    'GRANT UPDATE(revision) ON tenancy.installation TO dip_demo_cleanup;' \
    'GRANT EXECUTE ON FUNCTION tenancy.prune(integer) TO dip_demo_cleanup;' \
    'GRANT DELETE ON tenancy.observation TO PUBLIC;'
do
    reject 'Unsafe cleanup role' "$setup"
done
reject 'Expected a fresh' "INSERT INTO tenancy.installation(organization_id,label,token_hash)
    VALUES (:'org','sibling',repeat('c',64));"
reject 'Expected a fresh' 'UPDATE tenancy.installation SET revision=gen_random_uuid();'

# A provider SQL console has no psql. Install the rendered file as its administrator.
createdb -U bootstrap -T retention retention_console
console() { psql -XqAt -v ON_ERROR_STOP=1 -d retention_console "$@"; }
console -U bootstrap <<'SQL'
SET ROLE migrator;
INSERT INTO tenancy.organization(id,name)
VALUES ('00000000-0000-4000-8000-000000000001','synthetic');
INSERT INTO tenancy.installation(id,organization_id,label,token_hash,revision)
VALUES ('00000000-0000-4000-8000-000000000002','00000000-0000-4000-8000-000000000001',
        'demo',repeat('a',64),'00000000-0000-4000-8000-000000000003');
SQL
members="SELECT * FROM pg_auth_members ORDER BY oid"
before=$(console -U bootstrap -c "$members")
console -U postgres -f console.sql
[[ $before == "$(console -U bootstrap -c "$members")" ]]
console -U bootstrap <<'SQL'
\i deploy/demo_retention_guard.sql
DO $$ BEGIN
    ASSERT (SELECT installation_id='00000000-0000-4000-8000-000000000002'
            AND revision='00000000-0000-4000-8000-000000000003' FROM tenancy.demo_scope);
    ASSERT NOT pg_has_role('postgres','migrator','SET');
END $$;
SQL

psql_lab -f lab/demo_retention.sql
# Hold the transaction lock in another session until the rejection is observed.
coproc HOLDER { psql_lab; }
holder_pid=$HOLDER_PID
echo "BEGIN; SELECT pg_advisory_xact_lock(235007); SELECT 'locked';" >&"${HOLDER[1]}"
read -rt 10 _ <&"${HOLDER[0]}"
read -rt 10 ready <&"${HOLDER[0]}"
[[ $ready == locked ]]
if output=$(psql_lab -c 'SET ROLE dip_demo_cleanup; SELECT tenancy.prune_demo()' 2>&1); then
    exit 1
fi
grep -Fq 'Demo cleanup already running' <<<"$output"
echo 'ROLLBACK; \q' >&"${HOLDER[1]}"
wait "$holder_pid"
createdb -U bootstrap retention_copy
pg_dump -U bootstrap -d retention -Fc -n tenancy |
    pg_restore -U bootstrap -d retention_copy --exit-on-error --single-transaction
psql -XqAt -v ON_ERROR_STOP=1 -U bootstrap -d retention_copy <<'SQL'
\i deploy/demo_retention_guard.sql
DO $$
BEGIN
    ASSERT (SELECT count(*) FROM tenancy.demo_scope)=1;
    ASSERT (SELECT version_num FROM tenancy.alembic_version)='t007';
    ASSERT has_function_privilege('receiver','tenancy.remote_push(text,boolean,jsonb)','EXECUTE');
    ASSERT has_function_privilege('dip_maintenance','tenancy.prune(integer)','EXECUTE');
END $$;
UPDATE tenancy.installation SET engine='postgresql';
SET ROLE dip_demo_cleanup;
DO $$ BEGIN ASSERT tenancy.prune_demo()=0; END $$;
SQL
echo "Verified scoped cleanup, rejected polluted privileges and checked restored ACLs"
