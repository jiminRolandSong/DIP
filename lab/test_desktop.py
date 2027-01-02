"""Portable setup contract. Run on Windows as well to exercise real DPAPI and ACLs."""

import os
import secrets
import ssl
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dip.adapters.base import ProbeError
from dip.remote import Settings
from dip.spool import Spool
from installer import desktop

HOST = "workspace.example.org"
TARGETS = ["Windows", "Docker"] if os.name == "nt" else ["WSL"]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    for k in tuple(os.environ):
        if k.startswith("PG") or k in {
            "DATABASE_URL",
            "OBSERVER_PASSWORD",
            "DIP_AGENT_TOKEN",
        }:
            monkeypatch.delenv(k)
    ca = tmp_path / "target.ca"
    ca.write_text("SYNTHETIC PUBLIC CA")
    adapter = Mock()
    adapter.probe.return_value = SimpleNamespace(
        transactions="available", source_id="synthetic"
    )
    factory = Mock(return_value=adapter)
    monkeypatch.setattr(Settings, "adapter", factory)
    monkeypatch.setattr(ssl, "create_default_context", Mock())
    send = Mock(return_value=0)
    monkeypatch.setattr(desktop, "run_v2", send)
    monkeypatch.setattr(desktop.time, "sleep", lambda _: None)
    return (
        [str(ca), secrets.token_urlsafe(), secrets.token_urlsafe(32)],
        adapter,
        send,
        factory,
    )


@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize(
    ("engine", "port"), [("postgresql", "5432"), ("mysql", "3306")]
)
def test_desktop_lifecycle(setup, tmp_path, target, engine, port):
    secrets_in, adapter, send, _ = setup
    keys = [target, engine, "sample"]
    fields = [*keys, port, "lab", *secrets_in]
    assert desktop.desktop(HOST, ["test", *fields[:-1], ""]) == 0
    assert not (tmp_path / ".dip-desktop").exists() and not send.called
    assert desktop.desktop(HOST, ["connect", *fields]) == 0
    path = desktop.profile_path("sample")
    assert send.call_args.args[3:] == (path, True, engine)
    assert send.call_args.kwargs["endpoint"] == (HOST, 443)
    if os.name == "nt":
        data = (path / "profile").read_bytes()
        assert all(s.encode() not in data for s in secrets_in[1:])
        assert secrets_in[1].encode() in desktop.protect(data, decrypt=True)
        with pytest.raises(ValueError):
            desktop.protect(data[:-1], decrypt=True)
    else:
        assert not path.stat().st_mode & 0o077
    spool = Spool(path, secrets_in[-1])
    assert spool.stats()[0] == 0
    spool.db.close()
    assert desktop.desktop(HOST, ["connect", *fields]) == 4
    assert desktop.desktop("other.example.org", ["run", *keys]) == 4
    if os.name == "nt":
        assert (
            desktop.desktop(
                HOST, ["run", "Windows" if target == "Docker" else "Docker", *keys[1:]]
            )
            == 4
        )
    assert desktop.desktop(HOST, ["run", *keys]) == 0
    assert send.call_args.args[4] is False
    adapter.probe.return_value.source_id = "changed"
    assert desktop.desktop(HOST, ["run", *keys]) == 4
    (path / "target.crt").write_bytes(b"changed")
    assert desktop.desktop(HOST, ["run", *keys]) == 4
    assert send.call_count == 2


def test_reject_before_send(setup):
    values, adapter, send, factory = setup
    fields = [TARGETS[0], "postgresql", "demo", "5432", "shop", *values]
    for index, bad in (
        (0, "Remote"),
        (1, "mssql"),
        (2, "../other"),
        (3, "65536"),
        (4, "bad uri"),
        (7, "bad"),
    ):
        altered = fields.copy()
        altered[index] = bad
        with pytest.raises(ValueError):
            desktop.desktop(HOST, ["connect", *altered])
    assert not factory.called
    adapter.probe.side_effect = ProbeError("denied")
    with pytest.raises(ProbeError):
        desktop.desktop(HOST, ["connect", *fields])
    assert not desktop.profile_path("demo").exists()
    Path(values[0]).write_text("PRIVATE KEY")
    with pytest.raises(ValueError):
        desktop.desktop(HOST, ["test", *fields])
    assert not send.called


def test_refused_grant_reaches_the_wizard(monkeypatch, tmp_path):
    from dip.adapters.postgres import POWERS

    wizard = Path("installer/wizard.go").read_text(encoding="utf-8")
    (tmp_path / "workspace.host").write_text(HOST)
    monkeypatch.setattr(desktop, "__file__", str(tmp_path / "desktop.py"))
    monkeypatch.setattr(desktop.sys, "stdin", Mock())
    desktop.sys.stdin.buffer.readline.return_value = b"[]"
    for index, power in enumerate(POWERS):
        error = ProbeError("denied", grants=(power,))
        monkeypatch.setattr(desktop, "desktop", Mock(side_effect=error))
        assert desktop.main() == 15 + index
        assert f" {15 + index}: tr(" in wizard
    monkeypatch.setattr(desktop, "desktop", Mock(side_effect=ProbeError("denied")))
    assert desktop.main() == 7


@pytest.mark.parametrize("target", TARGETS)
def test_passive_port_hint(setup, target, monkeypatch):
    check = Mock(return_value=True)
    monkeypatch.setattr(desktop, "listener", check)
    request = ["listen", target, "postgresql"]
    for bad in ("0", "65536", "55432", "8444", "localhost:5432"):
        assert desktop.desktop(HOST, request + [bad]) == 3
    check.assert_not_called()
    assert desktop.desktop(HOST, request + ["5432"]) == 11
    check.assert_called_once_with(5432)
    check.return_value = False
    assert desktop.desktop(HOST, request + ["5432"]) == 12
    check.side_effect = OSError
    assert desktop.desktop(HOST, request + ["5432"]) == 13


def test_listener_filter(monkeypatch):
    from io import StringIO

    table = bytes.fromhex("01000000 02000000 7f000001 15380000 00000000 00000000")
    assert desktop.windows_listener(table, 5432)
    assert not desktop.windows_listener(table, 3306)
    assert not desktop.windows_listener(table.replace(b"\x7f", b"\x00"), 5432)
    with pytest.raises(ValueError):
        desktop.windows_listener(table[:-1], 5432)
    monkeypatch.setattr(desktop, "NATIVE", False)
    monkeypatch.setattr(
        Path,
        "open",
        lambda *a, **kw: StringIO(
            "0: 0100007F:1538 remote 0A\n1: 00000000:0CEA remote 0A\n"
        ),
    )
    assert desktop.listener(5432)
    assert not desktop.listener(3306)


def test_failed_delivery_resumes_saved_profile(setup):
    values, adapter, send, _ = setup
    keys = [TARGETS[0], "postgresql", "resume"]
    request = ["connect", *keys, "5432", "lab", *values]
    send.side_effect = [1, 0]
    assert desktop.desktop(HOST, request) == 6
    assert desktop.desktop(HOST, request) == 4
    assert send.call_count == 1
    assert desktop.desktop(HOST, ["run", *keys]) == 0
    first, retry = send.call_args_list
    assert first.args[1] == retry.args[1]
    assert first.args[3] == retry.args[3]
    assert first.args[4] and not retry.args[4]
    assert adapter.close.call_count == 2


def test_bad_ca_stops_before_adapter(setup):
    values, _, send, factory = setup
    Path(values[0]).write_text("PRIVATE KEY")
    with pytest.raises(desktop.InvalidCA):
        desktop.desktop(
            HOST, ["test", TARGETS[0], "mysql", "demo", "3306", "lab", *values]
        )
    assert not factory.called and not send.called


def test_setup_resources():
    import struct

    from installer.resources import MANIFEST, SIZES, resource_object

    data = resource_object()
    machine, sections, _, symbols, count = struct.unpack_from("<HHIII", data)
    assert (machine, sections, count) == (0x8664, 1, 1)
    assert data[symbols : symbols + 5] == b".rsrc"
    assert data.count(b"\x89PNG") == len(SIZES)
    # Current controls and sharp text, without requesting elevation.
    assert MANIFEST in data
    assert b"asInvoker" in MANIFEST and b"PerMonitorV2" in MANIFEST
