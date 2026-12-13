from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_api import AggregateOnly

from dip.history import metric
from dip.main import create_app

T = datetime(2026, 1, 1, tzinfo=UTC)


def row(n, **changes):
    values = {
        "id": uuid4(),
        "slot_utc": T + timedelta(seconds=15 * n),
        "captured_at": T,
        "tick": n * 15,
        "epoch": 1,
        "restart": T,
        "reset_at": None,
        "commits": 100 + 30 * n,
        "rollbacks": 1,
        "active_count": None,
        "lock_wait_count": None,
        "quality": {"transactions": "available", "scope": "observer"},
    }
    return SimpleNamespace(**(values | changes))


def test_rates():
    assert metric(None, row(0)).rate_reason == "first"
    result = metric(row(0), row(1))
    assert result.commits_per_s == 2 and result.rollbacks_per_s == 0
    assert result.active_count is None
    assert metric(row(0), row(1, tick=12)).commits_per_s == 2.5


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"slot_utc": T + timedelta(seconds=30)}, "gap"),
        ({"commits": 1}, "reset"),
        ({"reset_at": T}, "reset"),
        ({"epoch": 2}, "restart"),
        ({"restart": None}, "restart"),
        ({"tick": 0}, "clock"),
        ({"quality": {"scope": "database"}}, "scope"),
        ({"commits": None, "quality": {"transactions": "timeout"}}, "timeout"),
    ],
)
def test_invalid(changes, reason):
    result = metric(row(0), row(1, **changes))
    assert result.rate_reason == reason
    assert result.commits_per_s is result.rollbacks_per_s is None


@pytest.mark.parametrize(
    "params",
    [
        {"cursor": "?"},
        {"limit": 101},
        {"from": "2026-01-01"},
        {"from": "2026-01-01T00:00:00Z", "to": "2026-01-03T00:00:00Z"},
    ],
)
def test_invalid_ranges(params):
    with TestClient(
        create_app(AggregateOnly(None), lambda: True), base_url="http://localhost"
    ) as client:
        assert client.get("/api/v1/metrics", params=params).status_code == 422


def test_invalid_timestamp_redacted():
    with TestClient(
        create_app(AggregateOnly(None), lambda: True), base_url="http://localhost"
    ) as client:
        response = client.get("/api/v1/metrics", params={"from": "synthetic-canary"})
        assert response.status_code == 422
        assert "synthetic-canary" not in response.text
