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


def test_restricted_database_health():
    from time import monotonic

    observer = Postgres(database("observer"))
    caps = observer.probe()
    assert observer.collect(monotonic() + 10, caps).health is None
    observer.health_enabled = True
    first = observer.collect(monotonic() + 10, caps)
    assert first.activity == "restricted"
    assert first.health.connections >= 1
    assert first.health.max_connections > 0
    assert first.health.size_bytes > 0
    assert observer.collect(monotonic() + 10, caps).health.size_bytes is None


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
        "UPDATE public.finding SET rule_code='bad' WHERE false",
        "DELETE FROM public.evidence WHERE false",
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
                assert worker.last_commit is None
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


def test_analysis_replay_and_evidence():
    from datetime import timedelta
    from uuid import uuid5

    from test_analysis import END, G, series

    from dip.collector import prune
    from dip.evaluations import checkpoint
    from dip.insights import connection
    from dip.repository import (
        assessment,
        evidence,
        finding,
        group_point,
        query_group,
        sample,
    )

    engine = repository(database("runtime"))
    app = create_app()
    with engine.connect() as conn:
        app.dependency_overrides[connection] = lambda: conn
        reg = conn.execute(sa.select(target).where(target.c.alias == "primary")).one()
        gid = uuid5(reg.generation, "canary-private-key")
        conn.execute(
            query_group.insert().values(
                id=gid,
                target_id=reg.id,
                generation=reg.generation,
                engine_key="canary-private-key",
            )
        )
        other = uuid5(reg.generation, "second")
        conn.execute(
            query_group.insert().values(
                id=other,
                target_id=reg.id,
                generation=reg.generation,
                engine_key="second",
            )
        )
        for i, r in enumerate(series(waits=2)):
            conn.execute(
                sample.insert().values(
                    id=r.id,
                    target_id=reg.id,
                    slot_utc=r.time,
                    captured_at=r.time,
                    epoch=r.epoch,
                    tick=r.tick,
                    elapsed_ms=2,
                    quality=r.quality,
                    restart=r.restart,
                    statement_reset=r.reset,
                    eviction_count=0,
                    analysis_state="pending" if r.time == END else "skipped",
                )
            )
            p = r.groups[G]
            conn.execute(
                group_point.insert().values(
                    group_id=gid,
                    sample_id=r.id,
                    calls=p.calls,
                    total_exec_ms=p.ms,
                    lock_wait_count=p.waits,
                )
            )
            conn.execute(
                group_point.insert().values(
                    group_id=other,
                    sample_id=r.id,
                    calls=i,
                    total_exec_ms=i,
                    lock_wait_count=None,
                )
            )
        ids = (
            sa.select(finding.c.id)
            .where(finding.c.group_id == gid)
            .order_by(finding.c.id)
        )
        crash = conn.begin_nested()
        assert checkpoint(conn, reg.id)
        expected = conn.scalars(ids).all()
        crash.rollback()
        assert not conn.scalars(ids).all()
        assert checkpoint(conn, reg.id)
        assert not checkpoint(conn, reg.id)
        assert conn.scalars(ids).all() == expected and len(expected) == 2
        client = TestClient(app, base_url="http://localhost/api/v1/")
        params = {
            "from": (END - timedelta(minutes=1)).isoformat(),
            "to": END.isoformat(),
        }
        page = client.get("queries", params=params)
        assert "canary-private-key" not in page.text
        assert [x["group_id"] for x in page.json()["items"]] == [str(gid), str(other)]
        assert page.json()["items"][1]["lock_samples"] is None
        assert page.json()["items"][0]["comparison"][
            "change_ms_per_s"
        ] == pytest.approx(10 / 3)
        line = client.get(f"queries/{gid}", params={**params, "limit": 2}).json()
        assert len(line["items"]) == 2
        assert (
            client.get(f"queries/{gid}", params={"cursor": line["next_cursor"]}).json()[
                "next_cursor"
            ]
            is None
        )
        reports = client.get("findings", params=params).json()["items"]
        assert len(reports[0]["findings"]) == 2
        for fid in expected:
            body = client.get(f"findings/{fid}").json()
            assert len(body["evidence"]) == 25
            assert body["details"]["current"]["lock_samples"] == 2
        assert client.get("queries?cursor=bad").status_code == 422
        prune(conn, END + timedelta(days=7))
        assert not conn.scalar(
            sa.select(evidence.c.sample_id).where(evidence.c.group_id == gid)
        )
        assert not conn.scalar(
            sa.select(assessment.c.id).where(assessment.c.end_at == END)
        )
        assert client.get(f"findings/{expected[0]}").status_code == 404
        conn.rollback()
    engine.dispose()


def test_session_visibility():
    from time import monotonic

    observer = Postgres(database("observer"))
    caps = observer.probe()
    full = os.getenv("DIP_SESSION_FULL") == "1"
    assert (caps.scope == "database") == full
    observer.sessions_enabled = True
    with Postgres(database("workload")).connect() as other, observer.connect() as own:
        other.execute("SELECT 'private-workload-marker'")
        own.execute("SELECT 'private-client-marker'")
        point = observer.collect(monotonic() + 10, caps)
        summary = point.sessions
        assert summary.visibility == ("database" if full else "visible")
        if full:
            assert summary.idle_tx >= 2
        else:
            assert summary.idle_tx == 1
        assert "marker" not in summary.model_dump_json()
