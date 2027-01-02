"""Query analysis against an ordinary PostgreSQL with its default grants.

Runs inside lab/check-preflight.sh. Role and schema names are deliberately not
the ones of the synthetic demo.
"""

import subprocess
import sys
from pathlib import Path
from time import monotonic
from uuid import uuid4

from dip.adapters.base import ProbeError
from dip.agent import observe
from dip.remote import Settings

CANARY = "own-database-canary"


def check(root: Path, container: str, port: int) -> None:
    def psql(sql: str, user: str = "postgres", database: str = "shop") -> str:
        return subprocess.run(
            ["docker", "exec", "-i", container, "psql", "-XqAt", "-v"]
            + ["ON_ERROR_STOP=1", "-U", user, "-d", database],
            input=sql,
            text=True,
            capture_output=True,
            check=True,
        ).stdout

    psql("CREATE DATABASE shop", database="postgres")
    psql("""
        CREATE ROLE orders_app LOGIN;
        CREATE ROLE reports_app LOGIN;
        CREATE SCHEMA extensions;
        CREATE TABLE public.orders AS SELECT generate_series(1, 1000) AS id;
        GRANT SELECT, UPDATE ON public.orders TO orders_app, reports_app;
    """)
    adapter = Settings(
        engine="postgresql",
        host="localhost",
        port=port,
        database="shop",
        endpoint="https://receiver.test",
    ).adapter((root / "profile/password").read_text().strip(), str(root / "server.crt"))

    def sample():
        caps = adapter.probe()
        return caps, adapter.collect(monotonic() + 10, caps)

    def refused(grant: str, undo: str, code: str) -> None:
        psql(grant)
        try:
            adapter.probe()
        except ProbeError as error:
            assert (error.reason, error.grants) == ("denied", (code,)), error.grants
        else:
            raise AssertionError(f"accepted {code}")
        finally:
            psql(undo)

    # Default grants connect, and every gap has its own reason.
    assert psql("SELECT has_database_privilege('observer','shop','TEMP')") == "t\n"
    assert sample()[0].statements == "absent"
    psql("CREATE EXTENSION pg_stat_statements SCHEMA extensions")
    assert sample()[0].statements == "denied"
    psql("GRANT USAGE ON SCHEMA extensions TO observer")
    caps, point = sample()
    assert caps.statements == point.statements == "restricted" and not point.groups

    # Real write paths stay refused, each with its name.
    for case in (
        (
            "GRANT TEMP ON DATABASE shop TO observer",
            "REVOKE TEMP ON DATABASE shop FROM observer",
            "temp",
        ),
        (
            "GRANT CREATE ON DATABASE shop TO PUBLIC",
            "REVOKE CREATE ON DATABASE shop FROM PUBLIC",
            "database_create",
        ),
        (
            "GRANT CREATE ON SCHEMA public TO PUBLIC",
            "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
            "schema_create",
        ),
        (
            "GRANT orders_app TO observer",
            "REVOKE orders_app FROM observer",
            "membership",
        ),
        (
            "GRANT pg_read_all_data TO observer",
            "REVOKE pg_read_all_data FROM observer",
            "membership",
        ),
        (
            "ALTER ROLE observer SUPERUSER",
            "ALTER ROLE observer NOSUPERUSER",
            "superuser",
        ),
    ):
        refused(*case)

    # The owner opts in with the shipped file.
    psql(Path("deploy/observer-stats.sql").read_text())
    with adapter.connect() as conn:
        for forbidden in ("SELECT * FROM public.orders", "SET ROLE pg_read_all_stats"):
            try:
                with conn.transaction():
                    conn.execute(forbidden)
            except Exception as error:  # noqa: BLE001 - only the SQLSTATE matters
                assert getattr(error, "sqlstate", None) == "42501", error
            else:
                raise AssertionError(forbidden)
        # Accepted TEMP must not turn into a temporary table in a DIP session.
        conn.rollback()
        try:
            conn.execute("CREATE TEMP TABLE forbidden(id int)")
        except Exception as error:  # noqa: BLE001
            assert getattr(error, "sqlstate", None) == "25006", error
        else:
            raise AssertionError("temporary table created")

    psql("SELECT extensions.pg_stat_statements_reset()")
    query = f'SELECT count(*) AS "{CANARY}" FROM public.orders;'
    psql(query * 3, "orders_app")
    psql(query * 2, "reports_app")
    caps, point = sample()
    assert caps.statements == point.statements == "available"
    oids = psql(
        "SELECT string_agg(oid::text, ',' ORDER BY rolname) FROM pg_roles"
        " WHERE rolname IN ('observer','orders_app','reports_app')"
    )
    observer, orders, reports = oids.strip().split(",")
    calls = {}
    for group in point.groups:
        role = group.key.split(":")[1]
        calls.setdefault(role, []).append(group.calls)
    assert calls[orders] == [3] and calls[reports] == [2], calls
    assert observer not in calls and not point.truncated

    # Locks belong to the login that waits, even when two share a query ID.
    update = "UPDATE public.orders SET id = id WHERE id = 1;"
    psql(update, "orders_app")
    psql(update, "reports_app")
    hold = subprocess.Popen(
        ["docker", "exec", "-i", container, "psql", "-XqAt", "-U", "postgres", "shop"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    hold.stdin.write(f"BEGIN; {update} SELECT 'held';\n")
    hold.stdin.flush()
    assert hold.stdout.readline() == "held\n"
    waiter = subprocess.Popen(
        ["docker", "exec", container, "psql", "-XqAt", "-U", "orders_app", "shop"]
        + ["-c", update]
    )
    try:
        for _ in range(50):
            _, point = sample()
            if point.waits:
                break
        waiting = [g for g in point.groups if g.lock_waits]
        assert [g.key.split(":")[1] for g in waiting] == [orders]
    finally:
        hold.stdin.close()
        hold.wait(10)
        waiter.wait(10)

    # A busy database has more groups than one sample holds.
    psql(
        "".join(f"SELECT {'1+' * n}1 FROM public.orders LIMIT 1;" for n in range(120)),
        "orders_app",
    )
    _, point = sample()
    assert point.truncated and len(point.groups) == 100
    packet = observe(adapter, uuid4(), 1, "postgresql", "x" * 43).model_dump_json()
    assert CANARY not in packet and "orders" not in packet and "observer" not in packet

    # Withdrawing the grant takes effect on the next sample, and during one.
    stale = adapter.probe()
    psql("REVOKE pg_read_all_stats FROM observer")
    during = adapter.collect(monotonic() + 10, stale)
    assert during.statements == "restricted" and not during.groups
    assert sample()[1].statements == "restricted"
    print("Verified query groups on a default database with owner opt-in and undo")


if __name__ == "__main__":
    check(Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]))
