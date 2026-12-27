from time import monotonic
from unittest.mock import MagicMock
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from sqlalchemy import URL

from dip.adapters.postgres import Postgres
from dip.database_health import analyze
from dip.health_view import render
from dip.telemetry import Sample

START = 1_800_000_000
EPOCH = uuid4()


def point(index, **changes):
    slot = START + 15 * index
    values = {
        "version": 2,
        "event_id": uuid4(),
        "epoch": EPOCH,
        "sequence": index,
        "engine": "postgresql",
        "observed": slot,
        "status": "available",
        "tick": float(15 * index),
        "restart": (START - 3600) * 1_000_000,
        "scope": "observer",
        "target_time": slot,
        "activity": "restricted",
        "commits": 28 * index,
        "rollbacks": 2 * index,
        "health": {
            "connections": 4,
            "max_connections": 100,
            "hits": 9 * index,
            "reads": index,
            "deadlocks": index,
            "temp_files": 2 * index,
            "temp_bytes": 100 * index,
        },
    }
    return {
        "slot": slot,
        "payload": Sample(**(values | changes)).model_dump(mode="json"),
    }


def summary(*rows):
    return analyze(list(rows), rows[-1]["slot"], live=True)


def test_interval_and_render():
    rows = [point(i) for i in range(241)]
    data = summary(*rows)
    last = data["items"][-1]
    assert last["uptime_seconds"] == 7200 and last["tps"] == 2
    assert last["cache_hit_pct"] == 90
    assert (last["deadlocks"], last["temp_files"], last["temp_bytes"]) == (1, 2, 100)
    assert data["unfilled_slots"] == 0 and len(data["items"]) == 240
    assert data["items"][0]["tps"] == 2
    assert "rate_reason" not in rows[0]
    page = render(uuid4(), data)
    assert "Connected" in page and "90.00%" in page and 'class="plot"' in page
    assert str(EPOCH) not in page


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"restart": 10}, "discontinuity"),
        ({"epoch": uuid4()}, "discontinuity"),
        ({"reset": 100}, "discontinuity"),
        ({"target_time": START}, "clock"),
        ({"tick": 15.1}, "clock"),
        ({"commits": 1}, "reset"),
    ],
)
def test_no_crossing_boundaries(change, expected):
    last = summary(point(1), point(2, **change))["items"][-1]
    assert last["quality"] == expected and last["tps"] is None
    assert last["deadlocks"] is last["cache_hit_pct"] is None


def test_gaps_staleness_and_failures():
    data = analyze([point(0), point(2)], START + 90, live=True)
    assert data["items"][-1]["quality"] == "gap" and data["stale"]
    assert "Stale" in render(uuid4(), data)
    failed = {"slot": START + 15, "payload": {"status": "timeout"}}
    items = summary(point(0), failed, point(2))["items"]
    assert items[1]["connections"] is None and items[2]["quality"] == "baseline"
    assert "Connected" not in render(uuid4(), summary(failed))
    assert "No samples" in render(uuid4(), analyze([], START, live=True))


def test_idle_reset_and_legacy():
    first = point(1)
    idle = point(2, health=first["payload"]["health"], commits=28, rollbacks=2)
    row = summary(first, idle)["items"][-1]
    assert row["cache_hit_pct"] is None and row["deadlocks"] == row["tps"] == 0
    idle["payload"]["health"]["reads"] = 0
    row = summary(first, idle)["items"][-1]
    assert row["quality"] == "counter reset" and row["temp_bytes"] is None
    old = point(2, health=None)
    assert "health" not in old["payload"]
    assert summary(first, old)["items"][-1]["tps"] == 2
    assert summary(old, point(3))["items"][-1]["cache_hit_pct"] is None


def test_sparse_size_and_breaks():
    rows = [point(i) for i in range(22)]
    rows[0]["payload"]["health"]["size_bytes"] = 1234
    rows[20]["payload"]["health"]["size_bytes"] = 1200
    result = summary(*rows)
    assert result["size_change_bytes"] == -34 and result["size"]["slot"] == START + 300
    assert result["items"][-1]["size_bytes"] is None
    assert summary(rows[0], rows[20])["size_change_bytes"] is None
    rows[-1]["payload"]["health"]["size_error"] = "denied"
    assert summary(*rows)["size"] is None
    assert summary(*rows)["size_error"] == "denied"


@pytest.mark.parametrize(
    "bad",
    [
        {"connections": True},
        {"max_connections": 0},
        {"hits": -1},
        {"reads": 2**63},
        {"sql": "secret"},
        {"size_bytes": 10, "size_error": "denied"},
    ],
)
def test_closed_numeric_wire(bad):
    health = point(1)["payload"]["health"]
    with pytest.raises(ValidationError):
        point(1, health=health | bad)


def test_pg_only():
    with pytest.raises(ValidationError):
        point(1, engine="mysql", scope="server", activity="unsupported")
    with pytest.raises(ValidationError):
        Sample(
            version=2,
            engine="postgresql",
            epoch=EPOCH,
            event_id=uuid4(),
            sequence=0,
            observed=START,
            tick=1.0,
            status="denied",
            health=point(1)["payload"]["health"],
        )


def test_denied_size_is_isolated_and_throttled():
    db = Postgres(URL.create("postgresql"))
    conn = MagicMock()
    counters = MagicMock()
    counters.fetchone.return_value = (1, 100, 3, 0, 1, 2, 3)
    conn.execute.side_effect = [
        None,
        counters,
        None,
        psycopg.errors.InsufficientPrivilege(),
        None,
        counters,
    ]
    first = db._health(conn, 42, monotonic() + 5)
    assert first.size_error == "denied" and first.hits == 3
    assert db._health(conn, 42, monotonic() + 5).size_error is None
    assert conn.execute.call_count == 6


def test_live_uses_observation_age_and_history_is_bounded():
    row = point(0)
    assert not analyze([row], START + 45, live=True, now=START + 45)["stale"]
    assert analyze([row], START + 45, live=True, now=START + 46)["stale"]
    oldest = analyze([row], START, live=False, now=START + 604800)
    assert oldest["previous_end"] is None and oldest["next_end"] == START + 3600
    assert not oldest["stale"]
