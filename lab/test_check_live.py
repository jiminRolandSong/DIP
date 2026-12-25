import json
from unittest.mock import MagicMock

import pytest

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
    ],
)
def test_missing_or_unexpected_data(changes):
    with pytest.raises(ValueError):
        live.latest(feed(**changes))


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
