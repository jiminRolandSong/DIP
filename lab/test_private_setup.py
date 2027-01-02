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
    assert {k: [*v, "STORE_HOST"] for k, v in material.items()} == {
        k: [*v, *(["STORE_HOST"] if k == "dip-tunnel" else [])]
        for k, v in private_setup.PUBLISHED.items()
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


REF, DEMO = "a" * 20, "b" * 20
UUID_ = "00000000-0000-0000-0000-000000000001"


class Railway:
    """A signed-in CLI with one project. Optionally fails at the nth write."""

    def __init__(self, fail=None):
        self.fail, self.writes = fail, []
        self.name = "dip-private"
        self.store = {
            "dip-receiver": {"DIP_SUPABASE_REF": REF},
            "dip-workspace": {
                "DIP_SUPABASE_REF": REF,
                "DIP_PRIVATE_STORE_REF": REF,
                "DIP_DEMO_STORE_REF": DEMO,
            },
            "dip-tunnel": {},
        }

    def __call__(self, *args, service=None, value=None):
        if args[0] == "status":
            edges = [{"node": {"name": name}} for name in self.store]
            return json.dumps(
                {
                    "id": UUID_,
                    "name": self.name,
                    "services": {"edges": edges},
                    "environments": {"edges": [{"node": {"name": "staging"}}]},
                }
            )
        if args[:2] == ("variable", "list"):
            return json.dumps(self.store[service])
        assert args[:2] == ("variable", "set") and "--skip-deploys" in args
        if len(self.writes) == self.fail:
            raise ValueError("Railway CLI refused variable set")
        self.writes.append((service, args[2]))
        self.store[service][args[2]] = value
        return ""


class Store:
    """Role state only. Real SQL runs in lab/check_private.py."""

    def __init__(self, monkeypatch, logins=False, broken=False):
        self.logins, self.passwords, self.broken = logins, {}, broken
        monkeypatch.setattr(private_setup, "active", lambda _: self.logins)
        monkeypatch.setattr(private_setup, "inspect", lambda _: True)
        monkeypatch.setattr(private_setup, "activate", self.activate)
        monkeypatch.setattr(private_setup.time, "sleep", lambda _: None)

    def activate(self, admin, passwords):
        self.logins, self.passwords = True, passwords

    def connect(self, role, password):
        if self.broken:
            raise private_setup.psycopg.OperationalError("refused")
        assert self.passwords[role] == password
        return type("Conn", (), {"close": lambda self: None})()


def provision(store, run, **options):
    private_setup.provision(
        None,
        store.connect,
        run,
        host="aws-0-ap-northeast-2.pooler.supabase.com",
        store_ca="ca",
        token=TOKEN,
        **options,
    )


TOTAL = sum(map(len, private_setup.PUBLISHED.values()))


@pytest.mark.parametrize("fail", [0, 1, 6, TOTAL - 1])
@pytest.mark.parametrize("rotate", [False, True])
def test_partial_publication_never_touches_logins(monkeypatch, capsys, fail, rotate):
    store, run = Store(monkeypatch, logins=rotate), Railway(fail)
    with pytest.raises(ValueError):
        provision(store, run, rotate=rotate)
    assert len(run.writes) == fail
    # The switch never happened, so running services keep their passwords.
    assert store.passwords == {} and store.logins is rotate
    out = capsys.readouterr().out
    assert "Database logins were not changed" in out
    assert not any(v in out for g in run.store.values() for v in g.values())
    # The same command finishes the job with one consistent set.
    run.fail = None
    provision(store, run, rotate=rotate)
    assert not private_setup.audit(run)["missing"]
    for role, password in store.passwords.items():
        assert run.store[f"dip-{role}"][f"{role.upper()}_PASSWORD"] == password


def test_apply_never_replaces_credentials(monkeypatch):
    store, run = Store(monkeypatch), Railway()
    provision(store, run)
    writes, passwords = list(run.writes), store.passwords
    for logins in (True, False):  # Live, or locked after an incident.
        store.logins = logins
        with pytest.raises(ValueError, match="already has credentials"):
            provision(store, run)
    # A live login alone is enough, even when settings look incomplete.
    store.logins = True
    with pytest.raises(ValueError, match="already has credentials"):
        provision(store, Railway())
    assert run.writes == writes and store.passwords is passwords


def test_unconfirmed_switch_is_reported(monkeypatch, capsys):
    store, run = Store(monkeypatch, broken=True), Railway()
    with pytest.raises(private_setup.psycopg.OperationalError):
        provision(store, run)
    assert "Run check, then rotate" in capsys.readouterr().out


def test_target_identity():
    def check(change=None, project=UUID_, ref=REF, demo=DEMO):
        run = Railway()
        if change:
            change(run)
        private_setup.identify(run, private_setup.UUID(project), ref, demo)

    check()
    for change in (
        lambda r: setattr(r, "name", "dip-staging"),
        lambda r: setattr(r, "name", "DIP"),
        lambda r: r.store.pop("dip-tunnel"),
        lambda r: r.store.update({"dip-agent": {}}),
        lambda r: r.store["dip-receiver"].update(DIP_SUPABASE_REF=DEMO),
        lambda r: r.store["dip-workspace"].update(DIP_SUPABASE_REF=DEMO),
        lambda r: r.store["dip-workspace"].pop("DIP_DEMO_STORE_REF"),
    ):
        with pytest.raises(ValueError):
            check(change)
    for values in (
        {"project": UUID_[:-1] + "2"},
        {"ref": DEMO, "demo": REF},
        {"ref": DEMO},
        {"demo": REF},
        {"demo": "c" * 20},
    ):
        with pytest.raises(ValueError):
            check(**values)


@pytest.mark.parametrize("action", ["apply", "rotate", "invite", "lock", "check"])
def test_wrong_target_stops_before_any_prompt(monkeypatch, action):
    run = Railway()
    run.name = "dip-staging"

    def forbidden(*_):
        raise AssertionError("Prompted or connected for the wrong target")

    for name in ("getpass", "managed", "locate"):
        monkeypatch.setattr(private_setup, name, forbidden)
    monkeypatch.setattr("builtins.input", forbidden)
    monkeypatch.setattr(private_setup, "railway", lambda _: run)
    monkeypatch.setattr(private_setup.sys.stdin, "isatty", lambda: True, raising=False)
    argv = ["x", action, "--ref", REF, "--demo-ref", DEMO, "--project", UUID_]
    monkeypatch.setattr(private_setup.sys, "argv", argv)
    with pytest.raises(SystemExit, match="not the dedicated dip-private"):
        private_setup.main()
    assert not run.writes


def test_audit_reports_names_only(monkeypatch, capsys):
    store, run = Store(monkeypatch), Railway()
    provision(store, run)
    capsys.readouterr()
    sensitive = {
        f"{service} {name}"
        for service, names in private_setup.PUBLISHED.items()
        for name, secret in names.items()
        if secret
    }
    report = private_setup.audit(run)
    assert set(report["unsealed"]) == sensitive and len(sensitive) == 5
    assert not any(v in json.dumps(report) for v in store.passwords.values())
    for item in sensitive:
        service, name = item.split()
        run.store[service][name] = None  # How the CLI reports a sealed variable.
    assert private_setup.audit(run) == {"missing": [], "unsealed": []}
    del run.store["dip-tunnel"]["TUNNEL_TOKEN"]
    assert private_setup.audit(run)["missing"] == ["dip-tunnel TUNNEL_TOKEN"]


def test_cli_output_is_never_quoted():
    with pytest.raises(ValueError) as refused:
        private_setup.load("RECEIVER_PASSWORD=hunter2")
    assert "hunter2" not in str(refused.value) and not refused.value.__context__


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
