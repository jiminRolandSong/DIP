import tomllib
from pathlib import Path

import pytest

from dip.preflight import main
from lab.agent_io_trial import replay


def test_setup(tmp_path, capsys):
    root = tmp_path / "profile"
    args = [
        str(root),
        "--init",
        "--host",
        "db.test",
        "--database",
        "demo",
        "--endpoint",
        "https://receiver.test",
    ]
    assert main(args) == 0
    assert root.stat().st_mode & 0o077 == 0
    assert tomllib.loads((root / "agent.toml").read_text())["engine"] == "postgresql"
    assert main(args) == 2
    assert main([str(root)]) == 2
    assert main(args[:-1] + ["http://private.test"]) == 2
    assert "private.test" not in capsys.readouterr().out
    assert not (root / "queue.sqlite").exists()


@pytest.mark.parametrize("mode,expected", [("outage", 3), ("both", 0)])
def test_queue(tmp_path, mode, expected):
    if not Path("/proc/self/io").exists():
        pytest.skip("Linux process accounting required")
    result = replay(tmp_path, mode, 3)
    assert result["queued"] == expected
    assert result["files"]["queue"]["allocated_bytes"] > 0


def test_status_is_local_and_redacted(tmp_path, capsys):
    import json

    from dip.cli import main as cli
    from dip.hosted import Reporter

    data = tmp_path / "data"
    data.mkdir(mode=0o700)
    (tmp_path / "profile").mkdir(mode=0o700)
    report = Reporter(data)
    args = ["status", str(tmp_path)]
    assert cli(args) == 1
    capsys.readouterr()
    report(
        {
            "accepted": True,
            "storage_error": False,
            "status": "available",
            "private": "hidden",
        }
    )
    assert cli(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert "private" not in result and result["collection"] == "available"
    report({"accepted": True, "status": "denied", "storage_error": False})
    assert cli(args) == 1


def test_run_uses_bound_queue(tmp_path, monkeypatch):
    from unittest.mock import MagicMock

    from dip import cli
    from dip.remote import Settings

    settings = Settings(
        engine="postgresql",
        database="demo",
        host="db.test",
        port=5432,
        endpoint="https://receiver.test",
    )
    data = tmp_path / "data"
    profile = tmp_path / "profile"
    data.mkdir(mode=0o700)
    profile.mkdir(mode=0o700)
    for name in ("agent.toml", "token", "password", "cloud.crt", "target.crt"):
        (profile / name).touch()
    adapter = MagicMock()
    monkeypatch.setattr(cli, "load", lambda _: (settings, "test", None, adapter))
    worker = MagicMock(return_value=0)
    monkeypatch.setattr(cli, "run_v2", worker)
    assert cli.main(["run", str(tmp_path)]) == 0
    assert worker.call_args.kwargs["endpoint"] == ("receiver.test", 443)
    assert worker.call_args.args[3] == data
    assert (data / "owner.lock").exists()
    adapter.probe.assert_called_once()
    adapter.close.assert_called_once()
