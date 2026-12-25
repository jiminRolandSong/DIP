import secrets
import ssl
import time
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from dip import agent, receiver
from dip.remote import Settings, destination, secret
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat

ORIGIN = "https://ingest.test:9443"
CONFIG = {
    "endpoint": ORIGIN,
    "host": "db.test",
    "port": 5432,
    "database": "lab",
    "engine": "postgresql",
}


@pytest.mark.parametrize(
    "url",
    [
        "http://db.test",
        "https://user@db.test",
        "https://db.test:0",
        "https://db.test:65536",
        "https://db.test/query",
        "https://db.test?x",
        "https://db.test#secret",
        "https://db.test\n",
        "https://a,b",
        "https://a\\b",
        "https://foo..local",
    ],
)
def test_https_origin_only(url):
    with pytest.raises(ValueError):
        destination(url)


@pytest.mark.parametrize(
    "fields",
    [
        {"host": "/tmp"},
        {"port": True},
        {"port": 0},
        {"database": "x?sslmode=disable"},
        {"sslmode": "disable"},
        {"user": "root"},
        {"engine": "unknown"},
        {"token": "hidden"},
    ],
)
def test_target_contract(fields):
    with pytest.raises(ValidationError):
        Settings.model_validate(CONFIG | fields)


def test_private_files(tmp_path):
    path = tmp_path / "token"
    path.write_text(secrets.token_urlsafe(32))
    path.chmod(0o644)
    with pytest.raises(ValueError):
        secret(path)
    path.chmod(0o600)
    assert secret(path) == path.read_text()
    alias = tmp_path / "alias"
    alias.symlink_to(path)
    with pytest.raises(ValueError):
        secret(alias)


def beat():
    return Heartbeat(
        version=2,
        engine="postgresql",
        event_id=uuid4(),
        epoch=uuid4(),
        sequence=1,
        observed=int(time.time()),
        poll=1,
        status="available",
        queued=0,
        oldest_seconds=0,
        dropped=0,
        storage_error=False,
    )


def test_destination_and_no_redirect(monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(agent, "HTTPSConnection", connection)
    connection.return_value.getresponse.return_value.status = 307
    context = ssl.create_default_context()
    settings = Settings.model_validate(CONFIG)
    password = secrets.token_hex(16)
    adapter = settings.adapter(password, "target.crt")
    assert adapter.url.query["sslmode"] == "verify-full"
    assert adapter.url.query["sslrootcert"] == "target.crt"
    assert (
        agent.send(
            beat(),
            secrets.token_urlsafe(32),
            context,
            endpoint=destination(settings.endpoint),
        )
        == 307
    )
    connection.assert_called_once_with("ingest.test", 9443, context=context, timeout=3)
    request = connection.return_value.request
    assert request.call_count == 1 and request.call_args.args[1] == HEARTBEAT
    assert password not in str(request.call_args) and "db.test" not in str(
        request.call_args
    )


def test_receiver(monkeypatch):
    for key in [
        "TARGET_HOST",
        "OBSERVER_PASSWORD",
        "DATABASE_URL",
        "MIGRATOR_PASSWORD",
        "RUNTIME_PASSWORD",
        "WORKSPACE_PASSWORD",
        "DIP_AGENT_TOKEN",
        "STORE_ADMIN_PASSWORD",
        "TARGET_ADMIN_PASSWORD",
    ]:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("DIP_RECEIVER_ORIGIN", ORIGIN)
    app = receiver.create_app()
    backend = MagicMock()
    app.state.accounts = backend
    client = TestClient(app, base_url=ORIGIN)
    token = secrets.token_urlsafe(32)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    body = beat().model_dump_json()
    for path in ("/", "/signup", "/docs", "/api/v1/agent/counters", "/api/v2/alerts"):
        assert client.post(path).status_code == 404
    assert client.get(HEARTBEAT).status_code == 405
    for extra, code in [
        ({"Origin": ORIGIN}, 401),
        ({"Cookie": "x=y"}, 401),
        ({"Host": "wrong.test"}, 403),
        ({"X-Forwarded-Proto": "https"}, 403),
        ({"Forwarded": "proto=https"}, 403),
        ({"Content-Encoding": "gzip"}, 415),
        ({"Authorization": "Basic x"}, 401),
    ]:
        assert (
            client.post(HEARTBEAT, headers=headers | extra, content=body).status_code
            == code
        )
    assert (
        client.post(HEARTBEAT + "?x", headers=headers, content=body).status_code == 401
    )
    assert (
        client.post(
            "http://ingest.test:9443" + HEARTBEAT, headers=headers, content=body
        ).status_code
        == 403
    )
    assert (
        client.post(SAMPLES, headers=headers, content=b"x" * 20481).status_code == 413
    )
    assert (
        client.post(HEARTBEAT, headers=headers, content=b"x" * 2049).status_code == 413
    )
    assert client.post(HEARTBEAT, headers=headers, content="{}").status_code == 422
    backend.push.assert_not_called()
    for code in (401, 201, 429):
        backend.push.return_value = code
        response = client.post(HEARTBEAT, headers=headers, content=body)
        assert response.status_code == code and not response.content
    assert token not in str(backend.push.call_args)
    monkeypatch.setenv("TARGET_HOST", "db.test")
    with pytest.raises(ValueError):
        receiver.create_app()


def test_staging_listener(monkeypatch):
    from dip.staging import validate

    env = {
        "PORT": "9443",
        "RAILWAY_ENVIRONMENT_NAME": "staging",
        "RAILWAY_SERVICE_NAME": "dip-receiver",
        "RAILWAY_PRIVATE_DOMAIN": "dip-receiver.railway.internal",
        "DIP_RECEIVER_ORIGIN": "https://dip-receiver.railway.internal:9443",
        "DIP_STORE_PROFILE": "supabase-session",
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert validate() == 9443
    for key, bad in (
        ("RAILWAY_ENVIRONMENT_NAME", "production"),
        ("RAILWAY_SERVICE_NAME", "DIP"),
        ("RAILWAY_PUBLIC_DOMAIN", "example.test"),
        ("RAILWAY_TCP_PROXY_DOMAIN", "example.test"),
        ("DIP_RECEIVER_ORIGIN", "https://example.test"),
        ("DIP_STORE_PROFILE", "other"),
    ):
        with monkeypatch.context() as patch:
            patch.setenv(key, bad)
            with pytest.raises(ValueError):
                validate()


def test_failed_auth_budget(monkeypatch):
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("DIP_RECEIVER_ORIGIN", ORIGIN)
    monkeypatch.setattr(receiver, "monotonic", lambda: 1.0)
    client = TestClient(receiver.create_app(), base_url=ORIGIN)
    for _ in range(40):
        assert client.post(HEARTBEAT).status_code == 401
    assert client.post(SAMPLES).status_code == 429
    monkeypatch.setattr(receiver, "monotonic", lambda: 2.1)
    assert client.post(HEARTBEAT).status_code == 401
