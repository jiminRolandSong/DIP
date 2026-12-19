import secrets
from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from dip import agent
from dip.counters import PATH, Counters
from dip.portal import fingerprint
from dip.tenants import HOST, create_app

POINT = {"slot": 150, "commits": 0, "rollbacks": 5}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("STORE_HOST", "localhost")
    app = create_app()
    app.state.accounts = Mock()
    app.state.accounts.ingest.return_value = 201
    return TestClient(app, base_url=f"https://{HOST}")


def bearer():
    return {"Authorization": f"Bearer {secrets.token_urlsafe(32)}"}


def test_agent_projection():
    db = Mock()
    db.probe.return_value.transactions = "available"
    db.collect.return_value = Mock(
        target_time=datetime.fromtimestamp(161, UTC),
        commits=0,
        rollbacks=5,
        groups=(object(),),
    )
    assert agent.collect(db).model_dump() == POINT


def test_machine_boundary(client):
    auth = bearer()
    assert client.post(PATH, json=POINT).status_code == 401
    assert client.post(PATH + "?token=x", headers=auth, json=POINT).status_code == 401
    for extra in ({"Cookie": "sid=anything"}, {"Origin": f"https://{HOST}"}):
        assert client.post(PATH, json=POINT, headers=auth | extra).status_code == 401
    assert client.get("/api/v1/installations/latest", headers=auth).status_code == 401
    assert client.post(PATH, content="{}", headers=auth).status_code == 415
    assert client.post(PATH, headers=auth, json={"sql": "x" * 300}).status_code == 413
    assert client.post(PATH, json=POINT, headers=auth).status_code == 201
    client.app.state.accounts.ingest.assert_called_once_with(
        fingerprint(auth["Authorization"][7:]), Counters(**POINT)
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"organization_id": "other"},
        {"sql": "untrusted"},
        {"slot": 154},
        {"commits": True},
        {"commits": 2**63},
        {"rollbacks": -1},
        {"slot": "150"},
    ],
)
def test_invalid_payload_is_never_echoed(client, bad):
    r = client.post(PATH, headers=bearer(), json=POINT | bad)
    assert r.status_code == 422 and not r.content
    client.app.state.accounts.ingest.assert_not_called()


def test_agent_recovers_without_overlap_and_stops_on_denial(monkeypatch):
    monkeypatch.setattr(
        agent.os,
        "environ",
        {
            "DIP_AGENT_TOKEN": secrets.token_urlsafe(32),
            "TARGET_HOST": "localhost",
            "OBSERVER_PASSWORD": secrets.token_urlsafe(24),
            "DIP_CLOUD": "1",
        },
    )
    monkeypatch.setattr("sys.argv", ["agent"])
    db = Mock()
    monkeypatch.setattr(agent, "Postgres", lambda _: db)
    monkeypatch.setattr(agent, "database", lambda _: None)
    monkeypatch.setattr(agent, "ca_file", lambda: None)
    monkeypatch.setattr(agent, "collect", Mock(return_value=Counters(**POINT)))
    send = Mock(side_effect=[TimeoutError(), 201, 401])
    monkeypatch.setattr(agent, "send", send)
    sleep = Mock()
    monkeypatch.setattr(agent.time, "sleep", sleep)
    assert agent.main() == 1
    assert sleep.call_count == 2
    db.close.assert_called_once()
