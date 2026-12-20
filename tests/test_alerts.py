import secrets
import time
from uuid import uuid4

import pytest
from pydantic import ValidationError

from dip.spool import Spool
from dip.telemetry import Sample, history


def point(**fields):
    now = int(time.time())
    data = {
        "version": 2,
        "engine": "postgresql",
        "event_id": uuid4(),
        "epoch": uuid4(),
        "sequence": 1,
        "observed": now,
        "tick": 1.0,
        "status": "available",
        "restart": 1,
        "target_time": now,
        "commits": 0,
        "rollbacks": 0,
        "scope": "observer",
        "activity": "restricted",
    }
    return Sample(**(data | fields))


@pytest.mark.parametrize(
    "bad",
    [
        {"sql": "text"},
        {"organization": "foreign"},
        {"commits": True},
        {"active": 1},
        {"status": "timeout"},
        {"tick": float("nan")},
        {"waits": 1},
    ],
)
def test_wire_rejects_ambiguous_data(bad):
    with pytest.raises(ValidationError):
        point(**bad)


def test_history():
    first = point()
    next_sample = point(
        epoch=first.epoch,
        tick=16,
        observed=first.observed + 15,
        target_time=first.observed + 15,
        commits=30,
    )
    for change, reason in [
        ({}, None),
        ({"restart": 2}, "discontinuity"),
        ({"tick": 1}, "clock"),
        ({"observed": first.observed + 45}, "gap"),
        ({"scope": "database"}, "discontinuity"),
        ({"target_time": first.observed}, "clock"),
    ]:
        result = history(
            [
                {"payload": first.model_dump()},
                {"payload": next_sample.model_dump() | change},
            ]
        )
        assert result[1]["rate_reason"] == reason
        assert result[1]["commits_per_s"] == (None if reason else 2)
        assert result[1]["rollbacks_per_s"] == (None if reason else 0)


def test_retry_after_restart_and_rotation(tmp_path, monkeypatch):
    token = secrets.token_urlsafe(32)
    sample = point()
    queue = Spool(tmp_path, token)
    queue.put(sample)
    queue.drain(lambda _: 503)
    queue.db.close()
    assert token.encode() not in (tmp_path / "queue.sqlite").read_bytes()
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 5)
    queue = Spool(tmp_path, token)
    seen = []

    def retry(item):
        seen.append(item)
        return 200

    queue.drain(retry)
    assert seen == [sample]
    assert queue.stats() == (0, 0, 0)
    queue.put(sample)
    queue.drain(lambda _: 401)
    assert queue.stats()[0] == 1
    replacement = Spool(tmp_path, secrets.token_urlsafe(32))
    assert replacement.stats() == (0, 0, 0)
    with pytest.raises(RuntimeError):
        queue.stats()
    replacement.db.close()
    queue.db.close()


def test_bounded_queue(tmp_path):
    queue = Spool(tmp_path, secrets.token_urlsafe(32))
    for i in range(241):
        queue.put(point(observed=int(time.time()) - i))
    count, _, drops = queue.stats()
    assert (count, drops) == (240, 1)
    queue.put(point(observed=int(time.time()) - 3700))
    assert queue.stats()[2] == 2
    queue.drain(lambda _: 422)
    assert queue.stats()[2] == 10
    queue.db.close()


def test_cursor_bound_to_installation_and_session(monkeypatch):
    from unittest.mock import Mock

    from fastapi.testclient import TestClient

    from dip.tenants import COOKIE, HOST, create_app

    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("STORE_HOST", "localhost")
    app = create_app()
    accounts = Mock()
    app.state.accounts = accounts
    client = TestClient(app, base_url=f"https://{HOST}")
    client.cookies.set(COOKIE, secrets.token_urlsafe(32))
    source = uuid4()
    url = f"/api/v2/installations/{source}/metrics"
    epoch = uuid4()

    def fetch(digest, identifier, start, end):
        assert identifier == source
        return [
            {
                "slot": i,
                "payload": point(
                    epoch=epoch, observed=i, target_time=i, tick=float(i)
                ).model_dump(mode="json"),
            }
            for i in range(start, end, 15)
        ][:501]

    accounts.series.side_effect = fetch
    page = client.get(url, params={"start": 15, "end": 7530}).json()
    assert len(page["items"]) == 500
    params = {"cursor": page["cursor"]}
    next_page = client.get(url, params=params).json()
    assert len(next_page["items"]) == 1 and next_page["items"][0]["commits_per_s"] == 0
    assert (
        client.get(url.replace(str(source), str(uuid4())), params=params).status_code
        == 400
    )
    client.cookies.set(COOKIE, secrets.token_urlsafe(32))
    assert client.get(url, params=params).status_code == 400
    assert client.get(url, params={"start": 0, "end": 86401}).status_code == 400


def test_wait_partition_and_engine_contract():
    assert "wait_events" not in point().model_dump()
    events = {"io": 1, "lwlock": 2, "other": 0}
    fields = {"activity": "available", "active": 4, "waits": 1, "wait_events": events}
    assert point(**fields).wait_events.io == 1
    for invalid in [
        fields | {"active": 3},
        {"wait_events": events},
        {"scope": "server"},
        {"engine": "mysql", "scope": "server"},
        {"engine": "mysql", "activity": "unsupported"},
        fields | {"wait_events": events | {"query": "no"}},
    ]:
        with pytest.raises(ValidationError):
            point(**invalid)
    mysql = point(engine="mysql", scope="server", activity="unsupported")
    assert mysql.wait_events is None and mysql.waits is None
