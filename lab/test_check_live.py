import json
from unittest.mock import MagicMock

import pytest

from dip import gateway
from lab import check_live as live

HOST = "dip.example.workers.dev"


def feed(age=3, **changes):
    point = [age, 1, 0, 0, 0, None, []]
    return json.dumps(
        {
            "heartbeat": age,
            "agent": ["available", 0, 0, False],
            "points": [[age + 15, *point[1:]], point],
            "schedule": None,
            "queries": [],
            "since": 60,
            "incidents": [],
            "details": [],
            "outages": [],
        }
        | changes
    ).encode()


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "dip.example.workers.dev/",
        "a@b.example.workers.dev",
        "dip.example.workers.dev.evil",
    ],
)
def test_rejects_unexpected_destination(host, monkeypatch):
    monkeypatch.setattr(live, "HTTPSConnection", None)
    with pytest.raises(ValueError):
        live.check(host)


@pytest.mark.parametrize(
    "changes",
    [
        {"heartbeat": None},
        {"agent": None},
        {"points": []},
        {"unexpected": 1},
        {"heartbeat": 45},
        {"since": None},
        {"queries": None},
        {"outages": [[]] * 11},
    ],
)
def test_missing_or_unexpected_data(changes):
    with pytest.raises(ValueError):
        live.latest(feed(**changes))


def test_fields_match_the_gateway():
    served = {*gateway.Feed().snapshot(0), "schedule"}
    assert set(json.loads(feed())) == served
    live.latest(feed())
    assert live.LOGS == {
        "queries": gateway.TOP,
        "incidents": gateway.LOG,
        "details": gateway.TRACED,
        "outages": gateway.OUTAGES,
    }
    live.latest(feed(**{key: [[]] * size for key, size in live.LOGS.items()}))


@pytest.mark.parametrize("age", [10, 3, 25])
def test_two_reads(monkeypatch, age):
    read = MagicMock(side_effect=[b"DIP", b"", feed(), feed(age)])
    monkeypatch.setattr(live, "read", read)
    monkeypatch.setattr(live.time, "sleep", MagicMock())
    if age == 10:
        live.check(HOST)
    else:
        with pytest.raises(ValueError, match="advance"):
            live.check(HOST)


@pytest.mark.parametrize("status", [302, 200, 404])
def test_reject_redirect_cache_and_unmarked_error(monkeypatch, status):
    connection = MagicMock()
    response = connection.return_value.getresponse.return_value
    response.status = status
    response.headers.get_content_type.return_value = "application/json"
    response.headers.get.return_value = ""
    response.getheader.return_value = None
    monkeypatch.setattr(live, "HTTPSConnection", connection)
    with pytest.raises(ValueError):
        live.read(HOST, "/live.json", 404 if status == 404 else 200, "application/json")
    connection.return_value.close.assert_called_once()


def test_clock_notice_is_bounded():
    live.latest(feed(clock="relative"))
    with pytest.raises(ValueError, match="Unexpected clock state"):
        live.latest(feed(clock="unexpected"))


def test_quiet_is_a_bounded_interval_count():
    live.latest(feed(quiet=4))
    for invalid in (True, 0, 5, "idle"):
        with pytest.raises(ValueError, match="quiet"):
            live.latest(feed(quiet=invalid))
