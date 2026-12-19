"""One-shot telemetry upgrade for an existing private installation."""

import argparse
import os

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.pool import NullPool

from dip.collector import LOCK
from dip.config import database


def migrate(apply: bool = False) -> None:
    if not (os.getenv("RAILWAY_ENVIRONMENT_ID") or os.getenv("DIP_CLOUD") == "1"):
        raise ValueError("Cloud configuration required")
    if any(
        os.getenv(key)
        for key in (
            "DATABASE_URL",
            "TARGET_HOST",
            "PGPASSWORD",
            "STORE_ADMIN_PASSWORD",
            "TARGET_ADMIN_PASSWORD",
            "RUNTIME_PASSWORD",
            "OBSERVER_PASSWORD",
            "WORKLOAD_PASSWORD",
            "DIP_DASHBOARD_SHA256",
        )
    ):
        raise ValueError("Expected isolated migrator configuration")
    cfg = Config("alembic.ini")
    head = ScriptDirectory.from_config(cfg).get_current_head()
    if head != "0004":
        raise ValueError("Review new migration before release")
    engine = sa.create_engine(
        database("migrator"), poolclass=NullPool, hide_parameters=True
    )
    with engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout='3s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout='60s'")
        if not conn.exec_driver_sql("""SELECT current_database()='telemetry' AND current_user='migrator'
        AND NOT (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)
        AND NOT EXISTS(SELECT 1 FROM pg_auth_members WHERE member=pg_roles.oid)
        FROM pg_roles WHERE rolname=current_user""").scalar_one():
            raise ValueError("Unexpected migration identity")
        if not conn.scalar(
            sa.text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": LOCK}
        ):
            raise ValueError("Stop collector before checking or migrating")
        current = conn.exec_driver_sql(
            "SELECT version_num FROM public.alembic_version"
        ).scalar_one()
        if current not in ("0003", head):
            raise ValueError("Unsupported starting revision")
        cfg.attributes["connection"] = conn
        if current != head:
            if not apply:
                raise ValueError("Upgrade required. Verify backup and pass --apply")
            command.upgrade(cfg, head)
        command.check(cfg)
        if (
            conn.exec_driver_sql(
                "SELECT version_num FROM public.alembic_version"
            ).scalar_one()
            != head
        ):
            raise RuntimeError("Unexpected final revision")
    print(f"Verified telemetry {current} -> {head}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Upgrade 0003 after backup and restore verification",
    )
    try:
        migrate(parser.parse_args().apply)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    except Exception:  # noqa: BLE001 - keep driver errors out of deployment logs
        raise SystemExit(
            "Release check failed. Inspect schema, TLS and grants privately."
        ) from None
