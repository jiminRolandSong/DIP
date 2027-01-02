"""The staging listener must never fall back to local or mixed credentials."""

import os
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from dip.cloud_workspace import create_app, public_host, validate
from dip.telemetry import HEARTBEAT


@pytest.fixture(scope="module")
def synthetic_ca():
    # One small in-memory CA works without a system bundle or a Windows env override.
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "DIP fixture")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .issuer_name(name)
        .subject_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode("ascii")


@pytest.fixture
def isolated(monkeypatch, synthetic_ca):
    for name in tuple(os.environ):
        if (
            name.startswith(("PG", "DIP_", "RAILWAY_", "TARGET_", "OBSERVER_"))
            or name.endswith("_PASSWORD")
            or name == "DATABASE_URL"
        ):
            monkeypatch.delenv(name)
    pem = synthetic_ca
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
        "dip-ingress.dip-staging-741e6515.workers.dev",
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
    home = client.get("/")
    assert "Join with a code" in home.text and "Public synthetic demo" in home.text
    assert "no-store" in home.headers["cache-control"]
    assert client.get("/download").status_code == 401
    assert client.get(route).status_code == 401
    client.cookies.set(COOKIE, secrets.token_urlsafe(32))
    accounts.owner.return_value = True
    from dip.adapters.accounts import Identity

    accounts.identity.return_value = Identity("owner", uuid4(), "My lab")
    accounts.inventory.return_value = []
    accounts.team.return_value = {"members": [], "pending": []}
    accounts.alerts.return_value = {"incidents": [], "inbox": [], "streams": {}}
    assert "Check installer availability" in client.get("/").text
    blocked = client.get("/download")
    assert "Signed download unavailable" in blocked.text
    assert "/installations" not in blocked.text
    registration = {"action": "windows", "label": "demo", "release": digest}
    assert client.post("/installations", data=registration).status_code == 409
    accounts.manage.assert_not_called()
    assert client.get(route).status_code == 404
    monkeypatch.setenv(
        "DIP_SETUP_PUBLIC_KEY", key.public_key().public_bytes_raw().hex()
    )
    import sys

    from installer import release

    monkeypatch.setattr(sys, "argv", ["release", "verify", host, str(tmp_path)])
    release.main()
    app.state.installer = installer(host, tmp_path)
    with pytest.raises(InvalidSignature):
        installer("other.example.org", tmp_path)
    exe.write_bytes(data + b"tamper")
    with pytest.raises(InvalidSignature):
        installer(host, tmp_path)
    accounts.manage.return_value = uuid4()
    assert "Set up Windows Agent" in client.get("/").text
    for fields, status in [
        ({"action": "windows", "label": "demo"}, 400),
        (registration | {"release": "0" * 64}, 409),
        (registration | {"label": "bad alias"}, 400),
    ]:
        assert client.post("/installations", data=fields).status_code == status
    accounts.manage.assert_not_called()
    page = client.post("/installations", data=registration)
    accounts.manage.assert_called_once()
    assert accounts.manage.call_args.args[1:3] == ("register", "demo")
    assert digest in page.text and route in page.text
    assert "Finish connecting demo" in page.text and host in page.text
    assert page.text.count("Show installation token") == 1
    assert f"/connection/{accounts.manage.return_value}" in page.text
    assert "./dip-cloud" not in page.text and "./dip-shop" not in page.text
    assert "no-store" in page.headers["cache-control"]
    guide = client.get("/download")
    assert 'name="release" value="' + digest + '" required' in guide.text
    assert 'value="windows"' in guide.text
    assert "한국어 설치 및 복구 안내" in guide.text
    assert "Manual update" in guide.text
    assert "Browse is disabled" in guide.text
    assert digest in guide.text and route in guide.text and "Check port" in guide.text
    assert client.get("/download?x=1").status_code == 400
    response = client.get(route)
    assert response.content == data and "no-store" in response.headers["cache-control"]
    assert client.get(route + "?token=x").status_code == 400
    accounts.owner.return_value = False
    assert "Set up Windows Agent" not in client.get("/").text
    assert client.post("/installations", data=registration).status_code == 403
    accounts.manage.assert_called_once()
    assert client.get("/download").status_code == 403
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

    monkeypatch.setattr(onboard.Path, "home", lambda: tmp_path)
    assert onboard.cloud_main(["connect", endpoint, "lab1"]) == 2
    assert not (tmp_path / ".dip-cloud").exists()


def test_origin_confirmation_before_secrets(tmp_path, monkeypatch):
    from dip import onboard

    monkeypatch.setattr(onboard.Path, "home", lambda: tmp_path)
    prompts = []

    def mismatch(prompt):
        prompts.append(prompt)
        return "different.example.org"

    monkeypatch.setattr("builtins.input", mismatch)
    assert (
        onboard.cloud_main(["connect", "https://workspace.example.org", "trial"]) == 2
    )
    assert not (tmp_path / ".dip-cloud").exists()
    assert len(prompts) == 1 and "hostname" in prompts[0]


@pytest.mark.skipif(
    os.name != "posix", reason="WSL bootstrap checks POSIX file ownership"
)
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


def test_beta_estimate():
    from deploy.beta import GATES, review

    plan = dict.fromkeys(GATES, True) | {
        "host": "workspace.example.org",
        "railway_cents": 900,
        "other_cents": 200,
        "additional_cents": 100,
        "used_bytes": 0,
        "quota_bytes": 500_000_000,
        "daily_bytes_per_agent": 25_000_000,
        "agents": 1,
        "days": 7,
    }
    result = review(plan)
    assert result["decision"] == "ready_for_owner_review"
    assert result["agents_below_storage_warning"] == 1
    assert result["expected_slots"] == 40320
    assert review(plan | {"agents": 2, "additional_cents": 700})["issues"] == [
        "budget_review",
        "storage_review",
    ]
    assert review(plan | {"used_bytes": 225_000_000, "other_cents": 1000})[
        "issues"
    ] == [
        "budget_stop",
        "storage_stop",
    ]
    assert review(plan | {"quota_bytes": 200_000_000})["issues"] == ["storage_stop"]
    for key in GATES:
        assert review(plan | {key: False})["decision"] == "hold"
        with pytest.raises(ValueError):
            review({k: v for k, v in plan.items() if k != key})
    for bad in (
        {"days": 8},
        {"agents": True},
        {"railway_cents": None},
        {"other_cents": -1},
        {"host": "localhost"},
        {"trial_ended": "yes"},
        {"daily_bytes_per_agent": 0},
    ):
        with pytest.raises(ValueError):
            review(plan | bad)


def test_aggregate_separates_waiting_and_changed_revisions():
    from dip.personal import overview

    result = overview(
        [
            "Sample verified",
            "Heartbeat stale",
            "Installation changed",
            "Waiting for agent",
        ],
        False,
    )
    assert "Fresh &amp; verified</dt><dd>1" in result
    assert "Waiting for Agent</dt><dd>1" in result
    assert "Needs checking</dt><dd>2" in result
    assert "Download Agent" not in result


def test_candidate_review_requires_exact_signed_release(tmp_path, monkeypatch):
    import hashlib
    import json

    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from deploy.candidate import assess
    from dip.cloud_workspace import release_message

    data = b"synthetic candidate"
    digest = hashlib.sha256(data).hexdigest()
    plan = {
        "host": "workspace.example.org",
        "installer_sha256": digest,
        "railway_cents": 900,
        "other_cents": 200,
        "additional_cents": 100,
        "used_bytes": 20_000_000,
        "quota_bytes": 500_000_000,
        "daily_bytes_per_agent": 25_000_000,
        "agents": 1,
        "days": 7,
        "trial_ended": True,
        "isolated": True,
        "windows_tested": True,
        "publisher_verified": True,
    }
    key = Ed25519PrivateKey.generate()
    exe = tmp_path / "DIP-Setup.exe"
    exe.write_bytes(data)
    (tmp_path / "DIP-Setup.sig").write_bytes(
        key.sign(release_message(plan["host"], digest))
    )

    def check(**changes):
        return assess(json.dumps(plan | changes).encode(), tmp_path)

    monkeypatch.delenv("DIP_SETUP_PUBLIC_KEY", raising=False)
    with pytest.raises(ValueError):
        check()
    monkeypatch.setenv(
        "DIP_SETUP_PUBLIC_KEY", key.public_key().public_bytes_raw().hex()
    )
    result = check()
    assert result["decision"] == "ready_for_owner_review"
    assert result["remaining_to_budget_review_cents"] == 600
    assert result["remaining_to_budget_stop_cents"] == 800
    assert result["projected_bytes"] == 195_000_000
    assert check(trial_ended=False, publisher_verified=False)["decision"] == "hold"
    assert check(additional_cents=900)["issues"] == ["budget_stop"]
    with pytest.raises(ValueError):
        check(release_verified=True)
    with pytest.raises(ValueError):
        check(installer_sha256="0" * 64)
    with pytest.raises(ValueError):
        assess(b'{"days":2,' + json.dumps(plan).encode()[1:], tmp_path)
    with pytest.raises(InvalidSignature):
        check(host="other.example.org")
    private = {
        "host": "app.dipcloud.dev",
        "private_ref": "a" * 20,
        "demo_ref": "b" * 20,
        "configured_ref": "a" * 20,
        "domain_annual_cents": 1199,
        "rollback_rehearsed": True,
    }
    (tmp_path / "DIP-Setup.sig").write_bytes(
        key.sign(release_message(private["host"], digest))
    )
    assert check(**private, additional_cents=600)["issues"] == ["budget_review"]
    assert check(**private, additional_cents=800)["issues"] == ["budget_stop"]
    assert check(**private, additional_cents=0)["decision"] == "ready_for_owner_review"
    assert check(**(private | {"rollback_rehearsed": False}), additional_cents=0)[
        "issues"
    ] == ["rollback_rehearsal"]
    for invalid in (
        {"domain_annual_cents": True},
        {"demo_ref": "a" * 20},
        {"configured_ref": "b" * 20},
        {"rollback_rehearsed": 1},
    ):
        with pytest.raises(ValueError):
            check(**(private | invalid))
    (tmp_path / "DIP-Setup.sig").write_bytes(
        key.sign(release_message(plan["host"], digest))
    )
    exe.write_bytes(data + b"changed")
    with pytest.raises(InvalidSignature):
        check()


@pytest.mark.parametrize(
    "host",
    [
        "dipcloud.dev",
        "www.dipcloud.dev",
        "demo.dipcloud.dev",
        "docs.dipcloud.dev",
        "other.app.dipcloud.dev",
    ],
)
def test_dipcloud_private_authority(isolated, monkeypatch, host):
    from dip.origin import WORKSPACE_HOST

    monkeypatch.setenv("DIP_WORKSPACE_HOST", host)
    with pytest.raises(ValueError):
        validate()
    monkeypatch.setenv("DIP_WORKSPACE_HOST", WORKSPACE_HOST)
    with pytest.raises(ValueError, match="store assignment"):
        validate()
    monkeypatch.setenv("DIP_PRIVATE_STORE_REF", "a" * 20)
    monkeypatch.setenv("DIP_DEMO_STORE_REF", "b" * 20)
    assert validate()[0] == "app.dipcloud.dev"


def test_private_release_pin_and_closed_rollback(isolated, monkeypatch):
    from dip import cloud_workspace as cloud

    monkeypatch.setenv("DIP_WORKSPACE_HOST", "app.dipcloud.dev")
    monkeypatch.setenv("DIP_PRIVATE_STORE_REF", "a" * 20)
    monkeypatch.setenv("DIP_DEMO_STORE_REF", "b" * 20)
    monkeypatch.setenv("DIP_APPROVED_SETUP_SHA256", "c" * 64)
    with pytest.raises(ValueError, match="release assignment"):
        cloud.create_app()
    monkeypatch.setattr(cloud, "installer", lambda host: ("d" * 64, b"fixture"))
    with pytest.raises(ValueError, match="release assignment"):
        cloud.create_app()
    monkeypatch.setenv("DIP_APPROVED_SETUP_SHA256", "d" * 64)
    assert cloud.create_app().state.installer[0] == "d" * 64
    monkeypatch.delenv("DIP_APPROVED_SETUP_SHA256")
    with pytest.raises(ValueError, match="release assignment"):
        cloud.create_app()
    monkeypatch.setattr(cloud, "installer", lambda host: None)
    assert cloud.create_app().state.installer is None


def test_pinned_deployment_cannot_switch_to_lab_origin(isolated, monkeypatch):
    monkeypatch.setenv("DIP_PRIVATE_STORE_REF", "a" * 20)
    with pytest.raises(ValueError, match="approved Workspace host"):
        validate()


def test_offline_private_plan(monkeypatch, synthetic_ca):
    import json
    from pathlib import Path

    from deploy.private_plan import render
    from dip import staging
    from dip.config import managed_store
    from dip.receiver import create_app as receiver_app

    folder = Path("deploy/private")
    plan = json.loads((folder / "example.json").read_text())
    for bad in (
        {"receiver_ref": plan["demo_ref"]},
        {"workspace_ref": "x" * 20},
        {"pooler": "127.0.0.1"},
        {"pooler": "aws-0-eu-west-1.pooler.supabase.com"},
        {"WORKSPACE_PASSWORD": "never"},
    ):
        with pytest.raises(ValueError):
            render(plan | bad)
    services = render(plan)
    assert set(services) == {"dip-workspace", "dip-receiver", "dip-tunnel"}
    assert services.pop("dip-tunnel") == {
        "settings": {},
        "sealed_inputs": ["TUNNEL_TOKEN", "DIP_WORKSPACE_CA_PEM"],
    }
    for name, spec in services.items():
        role = name.removeprefix("dip-")
        railway = json.loads((folder / f"{role}.railway.json").read_text())
        assert railway["build"]["dockerfilePath"] == f"Dockerfile.{role}"
        assert railway["deploy"]["numReplicas"] == 1
        with monkeypatch.context() as env:
            for key in tuple(os.environ):
                if (
                    key.startswith(("DIP_", "PG", "TARGET_", "OBSERVER_", "RAILWAY_"))
                    or key.endswith("_PASSWORD")
                    or key == "DATABASE_URL"
                ):
                    env.delenv(key)
            env.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
            env.setenv("RAILWAY_SERVICE_NAME", name)
            env.setenv("RAILWAY_PRIVATE_DOMAIN", name + ".railway.internal")
            for k, v in spec["settings"].items():
                env.setenv(k, v)
            for k in spec["sealed_inputs"]:
                env.setenv(
                    k, synthetic_ca if k.endswith("CA_PEM") else secrets.token_hex(24)
                )
            if role == "receiver":
                assert staging.validate() == 9443
                receiver_app()
                url = managed_store(role)
            else:
                host, url, _ = validate()
                assert host == "app.dipcloud.dev"
            assert url.username == role + "." + plan["private_ref"]
            assert url.query["sslmode"] == "verify-full"
            env.setenv("RAILWAY_PUBLIC_DOMAIN", "wrong.example.org")
            with pytest.raises(ValueError):
                (staging.validate if role == "receiver" else validate)()

    route, fallback = json.loads((folder / "tunnel.json").read_text())["ingress"]
    assert fallback == {"service": "http_status:404"}
    assert route["hostname"] == "app.dipcloud.dev"
    assert route["service"] == "https://dip-workspace.railway.internal:8443"
    # cloudflared adds X-Forwarded-Host, which the Workspace refuses, when
    # httpHostHeader is set. The original Host already passes unchanged.
    assert route["originRequest"] == {
        "originServerName": "dip-workspace.railway.internal",
        "caPool": "/run/dip-trust/workspace-ca.pem",
        "noTLSVerify": False,
    }
