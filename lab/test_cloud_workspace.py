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


def test_release_bound_to_host_and_owner(isolated, monkeypatch, tmp_path):
    import hashlib
    from unittest.mock import Mock
    from uuid import uuid4

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from dip.adapters.personal import HostedAccounts
    from dip.cloud_workspace import installer
    from dip.tenants import COOKIE

    host = "workspace.example.org"
    exe = tmp_path / "DIP-Setup.exe"
    data = b"synthetic fixture"
    exe.write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    key = Ed25519PrivateKey.generate()
    signature = key.sign(f"DIP-Setup-v1\n{host}\n{digest}\n".encode())
    (tmp_path / "DIP-Setup.sig").write_bytes(signature)
    app = create_app()
    accounts = Mock(spec=HostedAccounts)
    app.state.accounts = accounts
    origin = "https://" + host
    client = TestClient(
        app, base_url=origin, headers={"X-Forwarded-Proto": "https", "Origin": origin}
    )
    route = "/download/DIP-Setup.exe"
    assert client.get(route).status_code == 401
    client.cookies.set(COOKIE, secrets.token_urlsafe(32))
    accounts.owner.return_value = True
    assert client.get(route).status_code == 404
    monkeypatch.setenv(
        "DIP_SETUP_PUBLIC_KEY", key.public_key().public_bytes_raw().hex()
    )
    app.state.installer = installer(host, tmp_path)
    with pytest.raises(InvalidSignature):
        installer("other.example.org", tmp_path)
    exe.write_bytes(data + b"tamper")
    with pytest.raises(InvalidSignature):
        installer(host, tmp_path)
    accounts.manage.return_value = uuid4()
    page = client.post("/installations", data={"action": "register", "label": "demo"})
    assert digest in page.text and route in page.text
    response = client.get(route)
    assert response.content == data and "no-store" in response.headers["cache-control"]
    assert client.get(route + "?token=x").status_code == 400
    accounts.owner.return_value = False
    assert client.get(route).status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://workspace.example.org",
        "https://localhost",
        "https://user@private.example.org",
        "https://app.example.org:443",
        "https://app.example.org/",
        "https://127.0.0.1",
        "https://private.railway.internal",
    ],
)
def test_cloud_setup_rejects_untrusted_origins(endpoint, tmp_path, monkeypatch):
    from dip import onboard

    monkeypatch.setenv("HOME", str(tmp_path))
    assert onboard.cloud_main(["connect", endpoint, "lab1"]) == 2
    assert not list((tmp_path / ".dip-cloud").iterdir())


def test_origin_confirmation_before_secrets(tmp_path, monkeypatch):
    from dip import onboard

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr("builtins.input", lambda _: "different.example.org")
    assert (
        onboard.cloud_main(["connect", "https://workspace.example.org", "trial"]) == 2
    )
    assert not list((tmp_path / ".dip-cloud").iterdir())


def test_window_input_never_in_arguments(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from dip import onboard
    from installer import setup_agent

    monkeypatch.setenv("HOME", str(tmp_path))
    ca = tmp_path / "ca.pem"
    ca.touch()
    fields = [
        "lab1",
        "5432",
        "synthetic",
        str(ca),
        secrets.token_urlsafe(24),
        secrets.token_urlsafe(32),
    ]
    calls = []

    def command(args, check):
        assert all(value not in str(args) for value in fields[-2:])
        if args[1] == "install":
            assert args[args.index("--endpoint") + 1] == "https://workspace.example.org"
            for flag, value in zip(
                ("--password-file", "--token-file"), fields[-2:], strict=True
            ):
                path = args[args.index(flag) + 1]
                assert path.stat().st_mode & 0o077 == 0 and path.read_text() == value
        calls.append(args[1])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(onboard.subprocess, "run", command)
    assert setup_agent.connect("workspace.example.org", fields) == 0
    assert calls == ["install", "doctor", "run"]
    assert not list((tmp_path / ".dip-cloud").iterdir())
    (tmp_path / ".dip-cloud/agent-lab1").mkdir()
    assert setup_agent.connect("workspace.example.org", fields) == 4
    assert calls == ["install", "doctor", "run"]
