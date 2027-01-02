import time
from unittest.mock import MagicMock
from uuid import uuid4

import psycopg
import pytest
from pydantic import ValidationError
from sqlalchemy import URL

from dip.adapters.postgres import Postgres
from dip.sessions import analyze, render
from dip.telemetry import BlockingLink, Sample, Sessions

NOW = 1_800_000_000


def link(a=1, b=2, **kwargs):
    return BlockingLink(
        **(
            {
                "blocker": a,
                "waiter": b,
                "wait_ms": 125,
                "idle_transaction": True,
                "transaction_s": 81,
            }
            | kwargs
        )
    )


def summary(**changes):
    return Sessions(
        **(
            {
                "visibility": "visible",
                "running": 2,
                "idle": 0,
                "idle_tx": 1,
                "other": 0,
                "long_queries": 1,
                "long_transactions": 1,
                "oldest_query_s": 60,
                "oldest_transaction_s": 81,
                "lock_waiters": 2,
                "links": (link(), link(1, 3, wait_ms=400)),
            }
            | changes
        )
    )


def sample(sessions, **changes):
    return Sample(
        **(
            {
                "version": 2,
                "engine": "postgresql",
                "event_id": uuid4(),
                "epoch": uuid4(),
                "sequence": 1,
                "observed": NOW,
                "tick": 21.0,
                "commits": 4,
                "rollbacks": 0,
                "status": "available",
                "restart": 1,
                "target_time": NOW,
                "activity": "restricted",
                "scope": "observer",
                "sessions": sessions,
            }
            | changes
        )
    )


def row(value, slot=NOW):
    return {
        "slot": slot,
        "payload": sample(value, observed=slot).model_dump(mode="json"),
    }


def test_ranking_and_discrete_history():
    data = analyze(
        [
            row(summary(), NOW - 3600),
            row(summary(), NOW - 45),
            row("restricted", NOW - 15),
            row(summary()),
        ],
        NOW,
        NOW,
        True,
    )
    assert len(data["items"]) == 3
    assert data["contended_slots"] == data["measured_slots"] == 2
    last = data["items"][-1]
    assert last["max_wait_ms"] == 400
    assert last["top_blockers"] == [1] and last["max_direct_waiters"] == 2
    html = render(uuid4(), data)
    assert "Restricted visibility" in html and "Idle in transaction" in html
    assert "400 ms" in html and "2 of 2" in html
    assert "60 seconds" in html and "lock wait" in html


def test_unknowns_and_freshness():
    for state in (
        None,
        "restricted",
        "timeout",
        "denied",
        "unavailable",
        "unsupported",
    ):
        data = analyze([row(state)], NOW, NOW + 46, True)
        assert data["stale"] and data["contended_slots"] is None
        assert "counts" not in data["items"][0]
        assert "No lock waits" not in render(uuid4(), data)
    assert "sessions" not in sample(None).model_dump()
    assert "No samples" in render(uuid4(), analyze([], NOW, NOW, True))
    failed = {"slot": NOW, "payload": {"status": "denied", "observed": NOW}}
    historic = analyze([failed], NOW, NOW + 604800, False)
    assert historic["previous_end"] is None and historic["next_end"] == NOW + 3600
    assert historic["items"][0]["quality"] == "denied"


def test_incomplete_no_false_root_or_elapsed():
    limited = summary(partial=True, links=(link(wait_ms=None),))
    data = analyze([row(limited)], NOW, NOW, True)
    assert data["items"][0]["max_wait_ms"] is None
    assert "Incomplete graph" in render(uuid4(), data)
    hidden = summary(partial=True, links=())
    data = analyze([row(hidden)], NOW, NOW, True)
    assert "could not be confirmed" in render(uuid4(), data)
    assert data["items"][0]["top_blockers"] == []
    assert "links" not in hidden.model_dump()
    tied = summary(links=(link(), link(2, 3, idle_transaction=False)))
    assert analyze([row(tied)], NOW, NOW, True)["items"][0]["top_blockers"] == [1, 2]


@pytest.mark.parametrize(
    "change",
    [
        {"pid": 12},
        {"query": "unexpected"},
        {"username": "name"},
        {"running": True},
        {"long_queries": 3},
        {"oldest_query_s": 59},
        {"oldest_transaction_s": 59},
        {"lock_waiters": 4},
        {"links": (link(), link())},
        {"links": (link(1, 1), link(1, 2))},
        {"links": (link(4, 2), link(1, 3))},
        {"links": (link(),) * 17},
    ],
)
def test_closed_shape(change):
    with pytest.raises(ValidationError):
        summary(**change)


def test_visibility_and_wire():
    for changes in [
        {"engine": "mysql", "scope": "server", "activity": "unsupported"},
        {"status": "denied"},
    ]:
        with pytest.raises(ValidationError):
            sample(summary(), **changes)
    with pytest.raises(ValidationError):
        sample(summary(visibility="database"))
    with pytest.raises(ValidationError):
        link(pid=123)
    with pytest.raises(ValidationError):
        link(wait_ms=-1)
    event = sample(summary())
    assert Sample.model_validate_json(event.model_dump_json()) == event
    clean = summary(
        lock_waiters=0,
        links=(),
        oldest_query_s=59,
        long_queries=0,
        oldest_transaction_s=59,
        long_transactions=0,
    )
    result = analyze([row(clean)], NOW, NOW, True)
    assert result["contended_slots"] == 0 and not result["stale"]
    assert "reached the duration" not in render(uuid4(), result)


def test_no_lock_lookup_without_wait_and_failure_isolation():
    db = Postgres(URL.create("postgresql"))
    conn = MagicMock()
    until = time.monotonic() + 5
    assert db._sessions(conn, 42, until, "unsupported", "grant") == "unsupported"
    assert db._sessions(conn, 42, 0, "available", "grant") == "timeout"
    conn.execute.assert_not_called()
    result = MagicMock()
    result.fetchone.return_value = (1, 0, 1, 0, 0, 0, None, None, 0, True)
    conn.execute.side_effect = [None, result]
    assert db._sessions(conn, 42, until, "available", "grant").idle == 1
    assert conn.execute.call_count == 2
    conn.execute.side_effect = [None, psycopg.errors.InsufficientPrivilege()]
    assert db._sessions(conn, 42, until, "restricted", None) == "denied"
    result.fetchone.return_value = (1, 1, 0, 0, 0, 0, 12, 12, 1, False)
    conn.execute.side_effect = [None, result, None, psycopg.errors.QueryCanceled()]
    data = db._sessions(conn, 42, until, "restricted", None)
    assert data.partial and data.lock_waiters == 1 and not data.links


def test_wire_budget_with_statement_groups_and_graph():
    limit = 2**63 - 1
    graph = summary(
        running=200,
        lock_waiters=8,
        links=tuple(
            link(100 + i, 1 + i % 8, wait_ms=limit, transaction_s=limit)
            for i in range(16)
        ),
    )
    point = sample(
        graph,
        queries={
            "status": "available",
            "reset_us": limit,
            "evictions": limit,
            "truncated": False,
            "groups": tuple(
                {"group": uuid4(), "calls": limit, "execution_us": limit, "locks": None}
                for _ in range(100)
            ),
        },
        health={
            "connections": 201,
            "max_connections": 250,
            "hits": limit,
            "reads": limit,
            "deadlocks": limit,
            "temp_files": limit,
            "temp_bytes": limit,
            "size_bytes": limit,
        },
    )
    assert len(point.model_dump_json().encode()) <= 20480
    result = analyze(
        [{"slot": NOW, "payload": point.model_dump(mode="json")}], NOW, NOW, True
    )
    assert result["items"][0]["database_connections"] == 201
    assert "queries" not in result["items"][0]
    assert str(point.event_id) not in str(result)
