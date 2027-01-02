"""Delete one expired batch of the dedicated synthetic demo, then exit.

An hourly schedule starts it. It can call one function without parameters, so
neither this process nor its login can choose other data.
"""

import json
import os
import signal
from datetime import UTC, datetime

import sqlalchemy as sa

from dip.config import managed_store

ROLE = "dip_demo_cleanup"
DEADLINE = 15  # Seconds for the whole run. A dropped session rolls back.
BATCH = 1000
BUDGET = 500_000_000


def emit(**values) -> None:
    print(json.dumps({"utc": datetime.now(UTC).isoformat(), **values}), flush=True)


def validate(env) -> None:
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-cleanup"
        or any(
            env.get(key)
            for key in (
                "RAILWAY_PUBLIC_DOMAIN",
                "RAILWAY_TCP_PROXY_DOMAIN",
                "RAILWAY_TOKEN",
                "RAILWAY_API_TOKEN",
                "SUPABASE_SERVICE_ROLE_KEY",
            )
        )
    ):
        raise ValueError("Expected the private staging cleanup job")


def prune(engine: sa.Engine) -> tuple[int, int]:
    with engine.begin() as conn:
        conn.exec_driver_sql("SET LOCAL lock_timeout='2s'")
        conn.exec_driver_sql("SET LOCAL statement_timeout='10s'")
        removed = conn.exec_driver_sql("SELECT tenancy.prune_demo()").scalar_one()
        size = conn.exec_driver_sql(
            "SELECT pg_database_size(current_database())"
        ).scalar_one()
    return removed, size


def expire(*_) -> None:
    emit(event="failed", error="deadline")
    os._exit(1)


def main() -> int:
    signal.signal(signal.SIGALRM, expire)
    signal.alarm(DEADLINE)
    try:
        validate(os.environ)
        engine = sa.create_engine(
            managed_store(ROLE), poolclass=sa.NullPool, hide_parameters=True
        )
        removed, size = prune(engine)
    except ValueError as error:
        emit(event="refused", reason=str(error))
        return 2
    except sa.exc.SQLAlchemyError as error:
        # State only. Driver messages can include the host and SQL.
        state = getattr(getattr(error, "orig", None), "sqlstate", None)
        emit(event="failed", error=type(error).__name__, state=state)
        return 1
    backlog, pressure = removed >= BATCH, size >= BUDGET * 0.8
    emit(
        event="complete",
        removed=removed,
        database_bytes=size,
        backlog=backlog,
        pressure=pressure,
    )
    # The batch is committed. A failed run is how an operator notices either one.
    return 3 if backlog or pressure else 0


if __name__ == "__main__":
    raise SystemExit(main())
