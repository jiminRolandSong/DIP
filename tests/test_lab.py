import os
from uuid import uuid4

import psycopg
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from dip.adapters.postgres import Postgres
from dip.config import database
from dip.main import create_app
from dip.repository import repository, target

pytestmark = pytest.mark.skipif(
    os.getenv("DIP_LAB") != "1", reason="isolated Compose lab only"
)


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO synthetic.orders VALUES (2)",
        "CREATE TABLE public.forbidden(id int)",
        "CREATE TEMP TABLE forbidden(id int)",
        "CREATE SCHEMA forbidden",
        "SET ROLE workload",
        "SELECT public.pg_stat_statements_reset()",
    ],
)
def test_acl_even_without_read_only(sql):
    with Postgres(database("observer")).connect() as conn:
        assert conn.execute("SHOW transaction_read_only").fetchone() == ("on",)
        conn.rollback()
        conn.execute("SET TRANSACTION READ WRITE")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(sql)
        conn.rollback()


def test_repository_permissions():
    engine = repository(database("runtime"))
    try:
        with engine.connect() as conn:
            conn.execute(
                target.insert().values(
                    id=uuid4(),
                    alias="fixture",
                    engine="postgresql",
                    generation=uuid4(),
                    capabilities={},
                )
            )
            assert (
                conn.scalar(
                    sa.select(target.c.alias).where(target.c.alias == "fixture")
                )
                == "fixture"
            )
            conn.rollback()
            with pytest.raises(sa.exc.ProgrammingError) as error:
                conn.exec_driver_sql("CREATE TABLE public.forbidden(id int)")
            assert error.value.orig.sqlstate == "42501"
            conn.rollback()
    finally:
        engine.dispose()


def test_no_leaks(caplog):
    password = database("observer").password
    with Postgres(database("workload")).connect() as conn:
        conn.execute("SELECT 'synthetic-sql-canary'")
        with TestClient(create_app(), base_url="http://localhost") as client:
            response = client.get("/api/v1/health")
            assert response.status_code == 200
            assert response.json()["capabilities"]["statements"] == "restricted"
            for value in (password, "synthetic-sql-canary"):
                assert value not in response.text + caplog.text


def test_no_second_writer():
    from dip.collector import LOCK

    engine = repository(database("runtime"))
    try:
        with engine.begin() as conn:
            assert not conn.scalar(
                sa.text("select pg_try_advisory_xact_lock(:key)"), {"key": LOCK}
            )
    finally:
        engine.dispose()


def test_history_transaction():
    from datetime import UTC, datetime, timedelta
    from time import monotonic

    from dip.adapters.base import Group, Snapshot
    from dip.collector import persist, prune
    from dip.repository import database_point, group_point, query_group, sample

    engine = repository(database("runtime"))
    caps = Postgres(database("observer")).probe()
    now = datetime.now(UTC)
    old = now - timedelta(days=8)
    point = Snapshot(
        old,
        old,
        None,
        100,
        0,
        1,
        0,
        "available",
        "available",
        (Group("synthetic", 1, 2.0, 0),),
    )
    try:
        with engine.connect() as conn:
            registration = conn.execute(
                sa.select(target).where(target.c.alias == "primary")
            ).one()

            def write(slot):
                persist(
                    conn,
                    registration,
                    slot,
                    uuid4(),
                    monotonic(),
                    caps,
                    point,
                    "available",
                )

            write(old)
            with pytest.raises(sa.exc.IntegrityError), conn.begin_nested():
                write(old)
            write(now - timedelta(days=1))
            assert prune(conn, now) == 1
            assert conn.scalar(sa.select(sa.func.count()).select_from(group_point)) == 1
            assert conn.scalar(sa.select(sa.func.count()).select_from(query_group)) == 1
            assert not conn.scalar(
                sa.select(sample.c.id).where(sample.c.slot_utc == old)
            )
            assert (
                conn.scalar(
                    sa.select(database_point.c.commits)
                    .join(sample)
                    .where(sample.c.slot_utc == now - timedelta(days=1))
                )
                == 100
            )
            conn.rollback()
            assert not conn.scalar(sa.select(group_point.c.sample_id))
    finally:
        engine.dispose()


def test_expired_deadline():
    from time import monotonic

    from dip.adapters.base import ProbeError

    observer = Postgres(database("observer"))
    with pytest.raises(ProbeError) as error:
        observer.collect(monotonic() - 1, observer.probe())
    assert error.value.reason == "timeout"


def test_metrics():
    with TestClient(create_app(), base_url="http://localhost") as client:
        body = client.get("/api/v1/metrics?limit=1").json()
        assert body["available_slots"] >= 1
        first = body["items"][0]
        assert first["rate_reason"] == "first"
        assert first["active_count"] is first["lock_wait_count"] is None
        assert first["quality"]["activity"] == "restricted"
        assert not client.get("/api/v1/health").json()["freshness"]["transactions"][
            "stale"
        ]


@pytest.mark.parametrize(
    "statement",
    [
        "DELETE FROM public.target WHERE false",
        "UPDATE public.target SET generation=generation WHERE false",
        "UPDATE public.sample SET tick=tick WHERE false",
        "DELETE FROM public.database_point WHERE false",
        "DELETE FROM public.group_point WHERE false",
    ],
)
def test_runtime_minimum_permissions(statement):
    engine = repository(database("runtime"))
    try:
        with engine.connect() as conn, pytest.raises(sa.exc.ProgrammingError) as denied:
            conn.exec_driver_sql(statement)
        assert denied.value.orig.sqlstate == "42501"
    finally:
        engine.dispose()


def test_collector_retry_and_duplicate_guard(monkeypatch):
    """Inject a timeout against an already-registered target, rolling back all writes."""
    from datetime import UTC, datetime, timedelta
    from unittest.mock import Mock

    from dip.adapters.base import ProbeError
    from dip.collector import Collector, slot_for
    from dip.repository import database_point, sample

    engine = repository(database("runtime"))
    adapter = Mock()
    adapter.probe.side_effect = ProbeError("timeout")
    worker = Collector(adapter, engine)
    clock = [100.0]
    monkeypatch.setattr("dip.collector.monotonic", lambda: clock[0])
    slot = slot_for(datetime.now(UTC)) + timedelta(minutes=10)
    try:
        with engine.connect() as conn:
            conn.begin()
            # Keep the fixture private while allowing a real savepoint per cycle.
            with monkeypatch.context() as patch:
                patch.setattr(conn, "begin", conn.begin_nested)
                worker.cycle(conn, slot)
                clock[0] += 15
                worker.cycle(conn, slot)
                assert adapter.probe.call_count == 1
                worker.cycle(conn, slot + timedelta(seconds=15))
                clock[0] += 15
                worker.cycle(conn, slot + timedelta(seconds=30))
                assert adapter.probe.call_count == 2
            failures = conn.execute(
                sa.select(sample.c.quality, database_point.c.commits)
                .outerjoin(database_point)
                .where(sample.c.slot_utc >= slot)
            ).all()
            assert len(failures) == 2
            assert all(
                r.quality["transactions"] == "timeout" and r.commits is None
                for r in failures
            )
            conn.rollback()
    finally:
        engine.dispose()
