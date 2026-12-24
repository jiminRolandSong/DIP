"""Aggregate-only capacity check for the isolated maintenance login."""

import sqlalchemy as sa


def maintain(conn: sa.Connection, days: int, apply: bool) -> dict:
    if not 3 <= days <= 7:
        raise ValueError("Retention must be 3 through 7 days")
    conn.exec_driver_sql("SET LOCAL search_path=pg_catalog")
    conn.exec_driver_sql("SET LOCAL statement_timeout='10s'")
    if not conn.exec_driver_sql("""
        SELECT current_database()='postgres' AND current_user='dip_maintenance'
        AND session_user=current_user AND NOT (rolsuper OR rolbypassrls OR rolcreaterole
          OR rolcreatedb OR rolreplication)
        AND has_function_privilege('tenancy.prune(integer)','EXECUTE')
        AND NOT has_table_privilege('tenancy.observation','SELECT,INSERT,UPDATE,DELETE')
        FROM pg_roles WHERE rolname=current_user
    """).scalar_one():
        raise ValueError("Unexpected maintenance identity")
    result = dict(
        conn.exec_driver_sql("""
        SELECT pg_database_size(current_database()) AS database_bytes,
          pg_total_relation_size('tenancy.observation') AS observation_bytes,
          pg_total_relation_size('tenancy.counter_sample') AS counter_bytes
    """)
        .mappings()
        .one()
    )
    result["retention_days"] = days
    result["applied"] = apply
    if apply:
        deleted = (
            conn.execute(sa.text("SELECT * FROM tenancy.prune(:days)"), {"days": days})
            .mappings()
            .one()
        )
        result.update(
            deleted_observations=deleted["observations"],
            deleted_counters=deleted["counters"],
        )
    return result
