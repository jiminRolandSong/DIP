import json
import os
import ssl
import time
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from dip import agent, hosted
from dip.adapters.base import ProbeError
from dip.telemetry import Heartbeat

ENV = {
    "RAILWAY_ENVIRONMENT_NAME": "staging",
    "RAILWAY_SERVICE_NAME": "dip-agent",
    "RAILWAY_VOLUME_MOUNT_PATH": "/var/lib/dip",
    "DIP_ENDPOINT": "https://dip-ingress.example.workers.dev",
    "DIP_AGENT_TOKEN": "a" * 43,
    "TARGET_HOST": "dip-demo-target.railway.internal",
    "OBSERVER_PASSWORD": "observer-canary",
    "DIP_TARGET_CA_PEM": "",
}


def test_settings_keep_database_and_cloud_trust_apart():
    config = hosted.settings(ENV)
    url = config.adapter("x", "/ca").url
    assert url.username == "observer" and url.query["sslmode"] == "verify-full"
    assert url.query["sslrootcert"] == "/ca" and config.database == "lab"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RAILWAY_ENVIRONMENT_NAME", "production"),
        ("RAILWAY_SERVICE_NAME", "DIP"),
        ("RAILWAY_VOLUME_MOUNT_PATH", ""),
        ("RAILWAY_PUBLIC_DOMAIN", "x.up.railway.app"),
        ("RAILWAY_TCP_PROXY_DOMAIN", "x"),
        ("WORKLOAD_PASSWORD", "x"),
        ("RECEIVER_PASSWORD", "x"),
        ("PGOPTIONS", "x"),
        ("DATABASE_URL", "x"),
        ("STORE_HOST", "x"),
        ("DIP_INGRESS_KEY", "x"),
        ("DIP_AGENT_TOKEN", "short"),
        ("OBSERVER_PASSWORD", ""),
        ("DIP_ENDPOINT", "http://dip-ingress.example.workers.dev"),
        ("DIP_ENDPOINT", "https://u:p@example.test"),
        ("TARGET_HOST", "a,b"),
        ("TARGET_HOST", "dip-target.railway.internal"),
        ("TARGET_PORT", "6543"),
        ("TARGET_DATABASE", "telemetry"),
        ("DIP_TARGET_CA_PEM", "-----BEGIN PRIVATE KEY-----"),
    ],
)
def test_refuses_shared_or_public_service(key, value):
    with pytest.raises(ValueError):
        hosted.settings(ENV | {key: value})


@pytest.mark.parametrize("missing", ["DIP_ENDPOINT", "TARGET_HOST"])
def test_missing_setting(missing):
    with pytest.raises(KeyError):
        hosted.settings({k: v for k, v in ENV.items() if k != missing})


def test_only_the_ingress_can_retire_a_credential(monkeypatch):
    connection = MagicMock()
    monkeypatch.setattr(agent, "HTTPSConnection", connection)
    response = connection.return_value.getresponse.return_value
    beat = MagicMock(spec=Heartbeat)
    for status in (200, 401, 403, 404, 429):
        response.status = status
        response.getheader.return_value = None
        assert agent.send(beat, "t", None, marker=hosted.MARKER) == 503
        response.getheader.return_value = "1"
        assert agent.send(beat, "t", None, marker=hosted.MARKER) == status


class Down:
    """A target that never answers. The heartbeat must still go out."""

    def __init__(self):
        self.asked = Event()

    def probe(self):
        self.asked.set()
        raise ProbeError("unavailable")

    def close(self):
        pass


def loop(tmp_path, monkeypatch, status, act):
    sent, reports, target = [], [], Down()
    monkeypatch.setattr(agent, "send", lambda p, *a, **k: sent.append(p) or status)
    stop = Event()

    def report(state):
        reports.append(state)
        act(stop, target)

    code = agent.run_v2(
        target,
        "t" * 43,
        None,
        tmp_path / "q",
        False,
        "postgresql",
        shutdown=stop,
        report=report,
    )
    return code, sent, reports


def finish(stop, target):
    # A poll that began before the stop is completed and queued.
    assert target.asked.wait(3)
    stop.set()


def test_requested_shutdown_is_clean_and_keeps_the_queue(tmp_path, monkeypatch):
    started = time.monotonic()
    code, _, reports = loop(tmp_path, monkeypatch, 503, finish)
    assert code == 0 and time.monotonic() - started < 5
    assert reports[0]["accepted"] is False
    from dip.spool import Spool

    queue = Spool(tmp_path / "q", "t" * 43)
    assert queue.stats()[0] == 1
    queue.db.close()


def test_first_heartbeat_after_a_restart_reports_the_backlog(tmp_path, monkeypatch):
    loop(tmp_path, monkeypatch, 503, finish)
    # Deliveries still fail, so only the queue on disk can supply this number.
    _, _, reports = loop(tmp_path, monkeypatch, 503, finish)
    assert reports[0]["queued"] == 1 and reports[0]["accepted"] is False


def test_revocation_is_a_failure_exit(tmp_path, monkeypatch):
    code, _, _ = loop(tmp_path, monkeypatch, 401, lambda *_: None)
    assert code == 1


def test_health_separates_liveness_from_delivery(tmp_path):
    report = hosted.Reporter(tmp_path)
    state = {"status": "available", "queued": 0, "dropped": 0, "storage_error": False}
    report({**state, "accepted": True})
    delivered = report.delivered
    report({**state, "queued": 9, "accepted": False})
    seen = hosted.health(tmp_path, delivered + 30)
    assert seen["alive"] and seen["delivered_seconds"] == 30 and seen["queued"] == 9
    assert not hosted.health(tmp_path, time.time() + 90)["alive"]
    assert "canary" not in (tmp_path / hosted.HEALTH).read_text()


def test_root_claims_the_mount_then_leaves(tmp_path, monkeypatch):
    calls = []
    fake = SimpleNamespace(getuid=lambda: 0, environ=os.environ)
    for name in ("chown", "setgroups", "setgid", "setuid"):
        setattr(fake, name, lambda *a, name=name: calls.append((name, *a[-1:])))
    monkeypatch.setattr(hosted, "os", fake)
    monkeypatch.setenv("HOME", "/root")
    hosted.drop_root(tmp_path)
    assert os.environ["HOME"] == str(tmp_path)
    assert calls == [
        ("chown", 10001),
        ("setgroups", []),
        ("setgid", 10001),
        ("setuid", 10001),
    ]
    assert tmp_path.stat().st_mode & 0o777 == 0o700


def test_errors_stay_generic(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["hosted"])
    monkeypatch.setattr(os, "environ", ENV | {"PGHOST": "secret-canary"})
    assert hosted.main() == 2
    assert "canary" not in capsys.readouterr().out


def test_system_roots_by_default():
    context = ssl.create_default_context(cadata=None)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert json.dumps(ENV)


def test_disk_reports_are_local_bounded_and_optional(tmp_path, monkeypatch, capsys):
    import sys

    from dip import disk

    monkeypatch.setattr(hosted, "DATA", tmp_path)
    monkeypatch.setattr(sys, "argv", ["hosted", "--disk"])
    assert hosted.main() == 0
    assert json.loads(capsys.readouterr().out)["accounted_bytes"] == 0
    assert not list(tmp_path.iterdir())
    now = [1]
    monkeypatch.setattr(disk.time, "monotonic", lambda: now[0])
    reporter = hosted.Reporter(tmp_path, True)
    for n in (1, 2, 900, 901):
        now[0] = n
        reporter({"accepted": True})
    assert len(capsys.readouterr().out.splitlines()) == 2
    now[0] = 1801
    monkeypatch.setattr(disk, "snapshot", MagicMock(side_effect=OSError("private")))
    reporter({"accepted": True})
    assert hosted.health(tmp_path, time.time())["alive"]
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("flag,enabled", [(None, False), ("true", False), ("1", True)])
def test_demo_metrics_require_explicit_opt_in(tmp_path, monkeypatch, flag, enabled):
    from contextlib import nullcontext

    env = ENV.copy()
    if flag is not None:
        env["DIP_DEMO_METRICS"] = flag
    monkeypatch.setattr(hosted, "installation", lambda *_: nullcontext())
    monkeypatch.setattr(hosted.ssl, "create_default_context", MagicMock())
    run = MagicMock(return_value=0)
    monkeypatch.setattr(hosted, "run_v2", run)
    hosted.run(env, tmp_path, Event(), once=True)
    adapter = run.call_args.args[0]
    assert adapter.health_enabled is enabled
    assert adapter.sessions_enabled is enabled
