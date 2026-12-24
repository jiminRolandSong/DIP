"""Explicit staging-only tenant migration. Never initialize a PostgreSQL cluster."""

import argparse

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory

from dip.config import managed_store


def migrate(conn: sa.Connection, apply: bool) -> str:
    cfg = Config("alembic.ini", ini_section="tenants")
    head = ScriptDirectory.from_config(cfg).get_current_head()
    if head != "t007":
        raise ValueError("Review the new tenancy revision first")
    conn.exec_driver_sql("SET LOCAL lock_timeout='3s'")
    conn.exec_driver_sql("SET LOCAL statement_timeout='30s'")
    conn.exec_driver_sql("SET LOCAL search_path=pg_catalog")
    if not conn.exec_driver_sql("""
        SELECT current_database()='postgres' AND current_user='migrator'
        AND session_user=current_user AND pg_try_advisory_xact_lock(2302007)
        AND (SELECT nspowner='migrator'::regrole FROM pg_namespace WHERE nspname='tenancy')
        AND NOT EXISTS (SELECT FROM pg_roles
          WHERE rolname IN ('anon','authenticated','service_role')
          AND has_schema_privilege(oid,'tenancy','USAGE,CREATE'))
        AND count(*)=4
        AND bool_and(NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
            OR rolbypassrls OR has_database_privilege(oid,current_database(),'CREATE')
            OR has_schema_privilege(oid,'public','CREATE')
            OR (rolname <> 'migrator' AND has_schema_privilege(oid,'tenancy','CREATE'))
            OR EXISTS (SELECT FROM pg_auth_members WHERE member=pg_roles.oid)))
        FROM pg_roles WHERE rolname IN ('migrator','workspace','receiver','dip_maintenance')
    """).scalar_one():
        raise ValueError("Unexpected staging roles, database or schema owner")
    version = None
    if conn.exec_driver_sql("SELECT to_regclass('tenancy.alembic_version')").scalar():
        version = conn.exec_driver_sql(
            "SELECT version_num FROM tenancy.alembic_version"
        ).scalar_one()
        if version not in ("t006", head):
            raise ValueError("Unsupported starting revision")
    elif conn.exec_driver_sql("""
        SELECT EXISTS (SELECT FROM pg_class WHERE relnamespace='tenancy'::regnamespace)
        OR EXISTS (SELECT FROM pg_proc WHERE pronamespace='tenancy'::regnamespace)
    """).scalar():
        raise ValueError("Expected an empty tenancy schema")
    if not apply:
        return f"Preview: {version or 'empty'} -> {head}"
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, head)
    conn.exec_driver_sql("""
        GRANT USAGE ON SCHEMA tenancy TO receiver,dip_maintenance;
        GRANT EXECUTE ON FUNCTION tenancy.remote_push(text,boolean,jsonb) TO receiver;
        GRANT EXECUTE ON FUNCTION tenancy.prune(integer) TO dip_maintenance
    """)
    if conn.exec_driver_sql("""
        SELECT has_function_privilege('workspace','tenancy.prune(integer)','EXECUTE')
        OR has_function_privilege('workspace',
          'tenancy.remote_push(text,boolean,jsonb)','EXECUTE')
        OR EXISTS (
          SELECT FROM pg_roles r CROSS JOIN pg_proc p
          WHERE p.pronamespace='tenancy'::regnamespace
          AND r.rolname IN ('receiver','dip_maintenance')
          AND has_function_privilege(r.oid,p.oid,'EXECUTE')
          AND p.oid <> CASE WHEN r.rolname='receiver'
            THEN 'tenancy.remote_push(text,boolean,jsonb)'::regprocedure
            ELSE 'tenancy.prune(integer)'::regprocedure END)
        OR EXISTS (
          SELECT FROM pg_roles r CROSS JOIN pg_class c
          WHERE c.relnamespace='tenancy'::regnamespace AND c.relkind='r'
          AND r.rolname IN ('workspace','receiver','dip_maintenance')
          AND has_table_privilege(r.oid,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE'))
    """).scalar_one():
        raise ValueError("Unexpected tenant privileges")
    return f"Applied {head}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    engine = sa.create_engine(
        managed_store("migrator"), poolclass=sa.NullPool, hide_parameters=True
    )
    try:
        with engine.begin() as conn:
            result = migrate(conn, args.apply)
        print(result)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
