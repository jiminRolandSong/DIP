"""Safety and time boundaries shared by disposable experiment containers."""

import json
import os
import re
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime

import psycopg

from dip.config import database


def check_identity(identity: tuple, role: str) -> None:
    marker = os.environ.get("LAB_ID", "")
    db = "telemetry" if role == "runtime" else "lab"
    if (
        os.getenv("DIP_LAB") != "1"
        or not re.fullmatch("dipm4-[a-f0-9]{16}", marker)
        or identity != (marker, db, role, False, False, False, False, False, False)
    ):
        raise ValueError("disposable lab identity mismatch")


def endpoint(role: str):
    if role not in {"runtime", "observer", "workload"} or os.getenv("DIP_LAB") != "1":
        raise ValueError("lab only")
    if any(
        k in os.environ
        for k in (
            "RAILWAY_ENVIRONMENT_ID",
            "DIP_CLOUD",
            "TARGET_HOST",
            "STORE_HOST",
            "TARGET_PORT",
            "STORE_PORT",
            "PGHOSTADDR",
            "PGSERVICE",
            "PGOPTIONS",
            role.upper() + "_PASSWORD",
        )
    ):
        raise ValueError("connection overrides disabled")
    return database(role)


def connect(role: str, app: str = "dip-m4") -> psycopg.Connection:
    url = endpoint(role)
    conn = psycopg.connect(
        **url.translate_connect_args(username="user", database="dbname"),
        connect_timeout=3,
        autocommit=True,
        application_name=app,
        options="-c search_path=pg_catalog -c statement_timeout=45000 -c idle_in_transaction_session_timeout=50000",
    )
    try:
        row = conn.execute("""SELECT current_setting('cluster_name'),current_database(),current_user,
            rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls,
            EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid AND NOT (current_user='observer' AND roleid='pg_read_all_stats'::regrole))
            FROM pg_roles r WHERE rolname=current_user""").fetchone()
        check_identity(row, role)
        return conn
    except BaseException:
        conn.close()
        raise


def wait(deadline: float) -> None:
    time.sleep(max(0, deadline - time.monotonic()))


def origin(start: int) -> float:
    delay = start - time.time()
    if not 0 < delay < 240:
        raise ValueError("invalid start")
    return time.monotonic() + delay


def emit(**values) -> None:
    print(json.dumps({"utc": datetime.now(UTC).isoformat(), **values}), flush=True)


def cli(fn: Callable) -> None:
    try:
        fn(*sys.argv[1:])
    except Exception as exc:  # noqa: BLE001
        emit(failure=type(exc).__name__)
        sys.exit(1)
