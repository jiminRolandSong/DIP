import tomllib
from pathlib import Path

import pytest

from lab.agent_io_trial import replay
from lab.postgres_preflight import main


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
