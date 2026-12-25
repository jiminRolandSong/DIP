import hashlib
import secrets
import ssl
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from dip import gateway
from dip.telemetry import HEARTBEAT, SAMPLES

HOST = "demo.up.railway.app"


@pytest.fixture
def edge(monkeypatch):
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    client = TestClient(
        gateway.create_app(HOST, digest, ssl.create_default_context(), "192.0.2.1"),
        client=("192.0.2.1", 1234),
        base_url="https://" + HOST,
        headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "192.0.2.2"},
    )
    mock = Mock(return_value=201)
    monkeypatch.setattr(gateway, "forward", mock)
    return (
        client,
        {"Authorization": "Bearer " + token, "Content-Type": "application/json"},
        mock,
    )


def test_boundary(edge):
    client, auth, upstream = edge
    assert client.get("/").headers["cache-control"] == "no-store"
    assert (
        "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]
    )
    for url in (
        "/docs",
        "/api/v1/health",
        "/live.json?private=1",
        "/live%2ejson",
        "/login",
    ):
        assert client.get(url).status_code == 404
    for changes, code in [
        ({"Host": "wrong.test"}, 403),
        ({"X-Forwarded-Proto": "http"}, 403),
        ({"Authorization": "Bearer " + secrets.token_urlsafe(32)}, 401),
        ({"Origin": "https://example.test"}, 401),
        ({"Cookie": "foo"}, 401),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Content-Type": "text/plain"}, 415),
        ({}, 422),
    ]:
        assert (
            client.post(HEARTBEAT, headers=auth | changes, content=b"{}").status_code
            == code
        )
    assert client.post(HEARTBEAT, headers=auth, content=b"x" * 2049).status_code == 413
    assert client.post(SAMPLES, headers=auth, content=b"x" * 20481).status_code == 413
    upstream.assert_not_called()


def test_feed(edge, monkeypatch):
    client, headers, upstream = edge
    point = {
        "version": 2,
        "engine": "postgresql",
        "event_id": secrets.token_hex(16),
        "epoch": secrets.token_hex(16),
        "sequence": 2,
        "observed": 1000,
        "status": "available",
        "tick": 1,
        "commits": 12345,
        "rollbacks": 90,
        "restart": 10,
        "scope": "database",
        "target_time": 1000,
        "activity": "available",
        "active": 8,
        "waits": 3,
    }
    monkeypatch.setattr(gateway, "time", lambda: 1010)
    empty = {"heartbeat": None, "points": []}
    for code in (200, 401, 429, 502):
        upstream.return_value = code
        assert client.post(SAMPLES, headers=headers, json=point).status_code == code
        assert client.get("/live.json").json() == empty
    upstream.return_value = 201
    assert client.post(SAMPLES, headers=headers, json=point).status_code == 201
    restricted = point | {
        "activity": "restricted",
        "active": None,
        "waits": None,
        "observed": 1005,
    }
    assert client.post(SAMPLES, headers=headers, json=restricted).status_code == 201
    assert client.get("/live.json").json() == {
        "heartbeat": None,
        "points": [[10, 8, 3], [5, None, None]],
    }
    monkeypatch.setattr(gateway, "time", lambda: 1605)
    assert client.get("/live.json").json() == empty


def test_separate_limits(edge, monkeypatch):
    client, _, upstream = edge
    monkeypatch.setattr(gateway, "monotonic", lambda: 1)
    for _ in range(8):
        assert client.post(HEARTBEAT).status_code == 401
    assert client.post(SAMPLES).status_code == 429
    assert (
        client.post(
            SAMPLES, headers={"X-Forwarded-For": "::ffff:192.0.2.2"}
        ).status_code
        == 429
    )
    for _ in range(4):
        assert (
            client.post(SAMPLES, headers={"X-Forwarded-For": "192.0.2.3"}).status_code
            == 401
        )
    assert (
        client.post(SAMPLES, headers={"X-Forwarded-For": "192.0.2.4"}).status_code
        == 429
    )
    assert client.get("/live.json").status_code == 200
    monkeypatch.setattr(gateway, "monotonic", lambda: 2)
    assert client.post(HEARTBEAT).status_code == 401
    upstream.assert_not_called()


def test_no_redirect_or_private_error(monkeypatch):
    conn = Mock()
    monkeypatch.setattr(gateway.http.client, "HTTPSConnection", Mock(return_value=conn))
    conn.getresponse.return_value.status = 307
    assert gateway.forward(HEARTBEAT, b"", "", ssl.create_default_context()) == 502
    conn.request.side_effect = ssl.SSLCertVerificationError()
    assert gateway.forward(HEARTBEAT, b"", "", ssl.create_default_context()) == 502
    assert conn.close.call_count == 2


@pytest.mark.parametrize(
    "key",
    [
        "STORE_HOST",
        "RECEIVER_PASSWORD",
        "DIP_AGENT_TOKEN",
        "RAILWAY_TCP_PROXY_DOMAIN",
        "DIP_RECEIVER_KEY_PEM",
        "RAILWAY_ENVIRONMENT_NAME",
    ],
)
def test_credentials_stay_out(monkeypatch, key):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "dip-gateway")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", HOST)
    monkeypatch.setenv("DIP_RECEIVER_CA_PEM", "")
    monkeypatch.setenv(key, "unexpected")
    with pytest.raises(ValueError, match="isolated staging"):
        gateway.main()


def test_ambiguous_source(edge):
    client, _, backend = edge
    for source in ("", "invalid", "192.0.2.1, 192.0.2.2", "fe80::1%host"):
        assert (
            client.get("/live.json", headers={"X-Forwarded-For": source}).status_code
            == 403
        )
    assert (
        client.get(
            "/live.json",
            headers=[
                ("X-Forwarded-For", "192.0.2.1"),
                ("X-Forwarded-For", "192.0.2.2"),
            ],
        ).status_code
        == 403
    )
    assert client.get("/", headers={"Forwarded": "proto=https"}).status_code == 403
    backend.assert_not_called()


@pytest.mark.parametrize("peers", ["", "*", "0.0.0.0", "10.0.0.0/8", "::", "localhost"])
def test_no_wildcard_edge(peers):
    with pytest.raises(ValueError):
        gateway.create_app(HOST, "a" * 64, ssl.create_default_context(), peers)
