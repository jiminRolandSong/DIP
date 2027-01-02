"""Operator secrets and the connector. Synthetic values, no network or database."""

import json
import ssl
from pathlib import Path

import pytest

from deploy import private_setup
from deploy.private_plan import render as plan
from dip import tunnel

TOKEN = "t" * 60


@pytest.fixture(scope="module")
def material():
    ca = private_setup.certificate("dip-workspace.railway.internal")[0]
    return private_setup.bundle(
        {"receiver": "r" * 40, "workspace": "w" * 40}, ca, TOKEN
    )


@pytest.fixture
def connector(material):
    return material["dip-tunnel"] | {
        "PATH": "/usr/bin",
        "RAILWAY_ENVIRONMENT_NAME": "staging",
        "RAILWAY_SERVICE_NAME": "dip-tunnel",
        "RAILWAY_PRIVATE_DOMAIN": "dip-tunnel.railway.internal",
    }


def test_bundle_matches_reviewed_plan(material):
    services = plan(json.loads(Path("deploy/private/example.json").read_text()))
    assert {k: list(v) for k, v in material.items()} == {
        k: v["sealed_inputs"]
        if k != "dip-tunnel"
        else ["TUNNEL_TOKEN", "DIP_WORKSPACE_CA_PEM"]
        for k, v in (
            (name, services[name])
            for name in ("dip-receiver", "dip-workspace", "dip-tunnel")
        )
    }
    workspace = material["dip-workspace"]
    assert material["dip-receiver"]["RECEIVER_PASSWORD"] not in workspace.values()
    # Distinct trust. The connector and the Workspace receive public CAs only.
    assert (
        workspace["DIP_RECEIVER_CA_PEM"]
        != material["dip-tunnel"]["DIP_WORKSPACE_CA_PEM"]
    )
    for pem in (
        workspace["DIP_RECEIVER_CA_PEM"],
        material["dip-tunnel"]["DIP_WORKSPACE_CA_PEM"],
    ):
        assert "PRIVATE KEY" not in pem


def test_certificates_are_scoped(tmp_path):
    host = "dip-receiver.railway.internal"
    ca, cert, key = private_setup.certificate(host)
    (tmp_path / "cert").write_text(cert)
    (tmp_path / "key").write_text(key)
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(tmp_path / "cert", tmp_path / "key")

    def handshake(trust, name):
        client = ssl.create_default_context(cadata=trust)
        pipes = ssl.MemoryBIO(), ssl.MemoryBIO()
        a = client.wrap_bio(*pipes, server_hostname=name)
        b = server.wrap_bio(*reversed(pipes), server_side=True)
        for _ in range(4):
            for side in (a, b):
                try:
                    side.do_handshake()
                except ssl.SSLWantReadError:
                    pass
        return a.getpeercert()

    assert handshake(ca, host)["subjectAltName"] == (("DNS", host),)
    other = private_setup.certificate(host)[0]
    for trust, name in ((other, host), (ca, "dip-workspace.railway.internal")):
        with pytest.raises(ssl.SSLCertVerificationError):
            handshake(trust, name)


def test_render_managed_branch_only():
    text = Path("deploy/personal.sql").read_text()
    result = private_setup.render(text, {"bootstrap": "a" * 64})
    assert "\\" not in result.replace("'\\\\", "") and ":'" not in result
    assert "'dip.expected_db', 'postgres', true" in result
    assert "VALUES ('" + "a" * 64 + "')" in result
    assert "REVOKE EXECUTE ON FUNCTION tenancy.push(text,boolean,jsonb)" in result
    for bad in ("\\! id", "\\if :{?other}", "\\if :{?managed_workspace}"):
        with pytest.raises(ValueError):
            private_setup.render(bad, {})
    with pytest.raises(ValueError):
        private_setup.render("SELECT :'x'", {"x": "a'; DROP"})


def test_store_assignment(tmp_path):
    for ref, host in (
        ("a" * 19, "aws-0-ap-northeast-2.pooler.supabase.com"),
        ("a" * 20, "aws-0-eu-west-1.pooler.supabase.com"),
        ("a" * 20, "aws-0-ap-northeast-2.pooler.supabase.com.example.org"),
    ):
        with pytest.raises(ValueError):
            private_setup.managed(ref, host, tmp_path)


def test_pooler_detection_stops_on_other_errors(monkeypatch, tmp_path):
    tried = []

    def managed(ref, host, ca):
        def connect(role, password):
            tried.append(host)
            if "aws-0" in host:
                raise private_setup.psycopg.OperationalError("Tenant or user not found")
            if password == "wrong":
                raise private_setup.psycopg.OperationalError("password authentication")
            return type("Conn", (), {"close": lambda self: None})()

        return connect

    monkeypatch.setattr(private_setup, "managed", managed)
    host, _ = private_setup.locate("a" * 20, tmp_path, "right")
    assert host == "aws-1-ap-northeast-2.pooler.supabase.com" == tried[-1]
    tried.clear()
    with pytest.raises(private_setup.psycopg.OperationalError):
        private_setup.locate("a" * 20, tmp_path, "wrong")
    assert len(tried) == 2


def test_secrets_travel_through_stdin(material, monkeypatch, capsys):
    calls = []

    def run(command, **options):
        calls.append((command, options["input"]))
        return type("Done", (), {"returncode": len(calls) > 2, "stdout": ""})()

    monkeypatch.setattr(private_setup.shutil, "which", lambda _: "railway")
    monkeypatch.setattr(private_setup.subprocess, "run", run)
    cli = private_setup.railway("00000000-0000-0000-0000-000000000000")
    with pytest.raises(ValueError) as refused:
        private_setup.publish(cli, material)
    values = [v for group in material.values() for v in group.values()]
    seen = json.dumps([c for c, _ in calls]) + capsys.readouterr().out
    assert calls[0][1] == material["dip-receiver"]["RECEIVER_PASSWORD"]
    assert all("--skip-deploys" in c and "staging" in c for c, _ in calls)
    assert not any(v in seen or v in str(refused.value) for v in values)


def test_connector_isolation(connector):
    token, pem = tunnel.configure(connector)
    assert token == TOKEN and pem == connector["DIP_WORKSPACE_CA_PEM"]
    for change in (
        {"RAILWAY_SERVICE_NAME": "dip-ingress"},
        {"RAILWAY_ENVIRONMENT_NAME": "production"},
        {"RAILWAY_PUBLIC_DOMAIN": "x.up.railway.app"},
        {"RAILWAY_TCP_PROXY_DOMAIN": "x"},
        {"WORKSPACE_PASSWORD": "x"},
        {"DIP_WORKSPACE_KEY_PEM": "x"},
        {"DIP_SUPABASE_REF": "x"},
        {"STORE_HOST": "x"},
        {"CLOUDFLARE_API_TOKEN": "x"},
        {"TUNNEL_ORIGIN_CA_POOL": "x"},
        {"TUNNEL_TOKEN": ""},
        {"DIP_WORKSPACE_CA_PEM": "-----BEGIN PRIVATE KEY-----"},
        {"DIP_WORKSPACE_CA_PEM": "-----BEGIN CERTIFICATE-----\ninvalid"},
    ):
        with pytest.raises(ValueError):
            tunnel.configure(connector | change)


def test_connector_replaces_itself(connector, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(tunnel, "TRUST", tmp_path / "ca.pem")
    monkeypatch.setattr(tunnel.os, "environ", connector)
    monkeypatch.setattr(tunnel.os, "execve", lambda *args: seen.append(args))
    tunnel.main()
    ((path, command, env),) = seen
    assert path == command[0] == "/usr/local/bin/cloudflared"
    assert TOKEN not in command and env["TUNNEL_TOKEN"] == TOKEN
    assert set(env) == {"PATH", "HOME", "SSL_CERT_FILE", "TUNNEL_TOKEN"}
    assert (tmp_path / "ca.pem").read_text() == connector["DIP_WORKSPACE_CA_PEM"]
    route = json.loads(Path("deploy/private/tunnel.json").read_text())["ingress"][0]
    assert route["originRequest"]["caPool"] == "/run/dip-trust/workspace-ca.pem"
    assert route["originRequest"]["noTLSVerify"] is False
