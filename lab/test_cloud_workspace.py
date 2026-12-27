"""The staging listener must never fall back to local or mixed credentials."""

import os
import secrets
import ssl
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dip.cloud_workspace import create_app, public_host, validate
from dip.telemetry import HEARTBEAT


@pytest.fixture
def isolated(monkeypatch):
    for name in tuple(os.environ):
        if (
            name.startswith(("PG", "DIP_", "RAILWAY_", "TARGET_", "OBSERVER_"))
            or name.endswith("_PASSWORD")
            or name == "DATABASE_URL"
        ):
            monkeypatch.delenv(name)
    pem = Path(ssl.get_default_verify_paths().cafile).read_text()
    ref = "a" * 20
    for k, v in {
        "DIP_CLOUD": "1",
        "DIP_STORE_PROFILE": "supabase-direct",
        "STORE_HOST": f"db.{ref}.supabase.co",
        "DIP_SUPABASE_REF": ref,
        "DIP_CA_PEM": pem,
        "DIP_RECEIVER_CA_PEM": pem,
        "WORKSPACE_PASSWORD": secrets.token_hex(24),
        "DIP_WORKSPACE_HOST": "workspace.example.org",
        "RAILWAY_ENVIRONMENT_NAME": "staging",
        "RAILWAY_SERVICE_NAME": "dip-workspace",
        "RAILWAY_PRIVATE_DOMAIN": "dip-workspace.railway.internal",
        "PORT": "9444",
    }.items():
        monkeypatch.setenv(k, v)


@pytest.mark.parametrize(
    "bad",
    [
        "localhost",
        "127.0.0.1",
        "a.local",
        "x.railway.internal",
        "a.example.org/path",
        "user@example.org",
        "a.example.org:8444",
        "a.example.org?x",
        "https://host.example.org",
    ],
)
def test_reject_ambiguous_host(bad):
    with pytest.raises(ValueError):
        public_host(bad)


@pytest.mark.parametrize(
    "key",
    [
        "RAILWAY_ENVIRONMENT_NAME",
        "RAILWAY_PUBLIC_DOMAIN",
        "RAILWAY_TCP_PROXY_DOMAIN",
        "DIP_PERSONAL",
        "RECEIVER_PASSWORD",
        "DIP_AGENT_TOKEN",
        "TARGET_HOST",
        "PGOPTIONS",
        "DATABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "DIP_STORE_PROFILE",
    ],
)
def test_isolation(isolated, monkeypatch, key):
    monkeypatch.setenv(key, "unexpected")
    with pytest.raises(ValueError):
        validate()


def test_edge(isolated):
    host, url, trust = validate()
    assert url.username == "workspace" and trust.check_hostname
    app = create_app()
    app.state.accounts = object()
    origin = "https://" + host
    client = TestClient(app, base_url=origin)
    assert client.get("/").status_code == 403
    client.headers["X-Forwarded-Proto"] = "https"
    assert client.get("http://" + host + "/").status_code == 403
    assert client.get("/", headers={"Forwarded": "proto=https"}).status_code == 403
    assert client.get("/", headers={"X-Forwarded-Host": host}).status_code == 403
    assert client.get("/", headers={"Authorization": "Bearer fake"}).status_code == 403
    assert (
        client.post(
            "/signup", headers={"Origin": "https://other.example.org"}
        ).status_code
        == 403
    )
    assert client.post(HEARTBEAT).status_code == 401
    assert client.get("/api/v1/me").status_code == 401
