from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest

from deploy import railway


def test_only_digest_sent_by_stdin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = tmp_path / "key"
    monkeypatch.setattr(railway, "KEY", key)
    run = Mock()
    monkeypatch.setattr(railway.subprocess, "run", run)
    monkeypatch.delenv("RAILWAY_TOKEN", raising=False)
    with pytest.raises(ValueError):
        railway.publish(tmp_path, "abc", uuid4(), uuid4())
    run.assert_not_called()
    monkeypatch.setenv("RAILWAY_TOKEN", "synthetic")
    railway.publish(tmp_path, "abc", uuid4(), uuid4())
    status, config, deploy = run.call_args_list
    assert "status" in status.args[0]
    assert "--skip-deploys" in config.args[0] and "--stdin" in config.args[0]
    assert config.kwargs["input"] == railway.credential(key)
    assert key.read_text() not in str(run.call_args_list)
    assert "up" in deploy.args[0] and "--new" not in deploy.args[0]
    key.chmod(0o644)
    with pytest.raises(ValueError):
        railway.credential(key)
