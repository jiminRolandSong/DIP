import json
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest

from deploy import receiver


def test_deploy_guards(tmp_path, monkeypatch):
    project, environment, service_id = uuid4(), uuid4(), uuid4()
    service = {
        "serviceName": "dip-receiver",
        "environmentId": str(environment),
        "numReplicas": 1,
        "startCommand": None,
        "cronSchedule": None,
        "source": None,
        "serviceId": str(service_id),
        "domains": {"customDomains": [], "serviceDomains": []},
    }
    target = {
        "id": str(environment),
        "name": "production",
        "serviceInstances": {"edges": [{"node": service}]},
    }
    project_data = {"id": str(project), "environments": {"edges": [{"node": target}]}}
    runner = Mock()
    monkeypatch.setattr(receiver.subprocess, "run", runner)
    for key in ("RAILWAY_API_TOKEN", "RAILWAY_TOKEN"):
        monkeypatch.delenv(key, raising=False)

    def blocked():
        runner.return_value.stdout = json.dumps(project_data)
        with pytest.raises(ValueError):
            receiver.publish(tmp_path, "test", project, environment)
        assert all(call.args[0][1] == "status" for call in runner.call_args_list)

    blocked()
    runner.assert_not_called()
    monkeypatch.setenv("RAILWAY_TOKEN", "synthetic")
    blocked()
    target["name"] = "staging"
    service["domains"]["customDomains"] = ["example.test"]
    blocked()
    service["domains"]["customDomains"] = []
    runner.return_value.stdout = json.dumps(project_data)
    receiver.publish(tmp_path, "test", project, environment)
    args = runner.call_args.args[0]
    assert args[1] == "up" and str(service_id) in args and str(environment) in args
    assert "synthetic" not in args


def test_preview(monkeypatch, capsys):
    monkeypatch.setattr(receiver, "git", lambda *args: b"100644 synthetic")
    publish = Mock()
    monkeypatch.setattr(receiver, "publish", publish)
    monkeypatch.setattr("sys.argv", ["receiver"])
    receiver.main()
    assert "Staged private receiver" in capsys.readouterr().out
    monkeypatch.setattr(
        "sys.argv",
        [
            "receiver",
            "--apply",
            "--commit",
            "wrong",
            "--project",
            str(uuid4()),
            "--environment",
            str(uuid4()),
        ],
    )
    with pytest.raises(SystemExit):
        receiver.main()
    publish.assert_not_called()


def test_gateway_artifact(monkeypatch, tmp_path):
    monkeypatch.setattr(receiver, "git", lambda *args: b"100644 synthetic")
    receiver.stage(tmp_path, "test", files=receiver.GATEWAY_FILES)
    assert (tmp_path / "Dockerfile").is_file()
    assert (tmp_path / "dip/live/index.html").is_file()
    assert not (tmp_path / "dip/adapters").exists()
    assert not (tmp_path / "dip/receiver.py").exists()
    monkeypatch.setattr("sys.argv", ["receiver", "--apply", "--preview-gateway"])
    with pytest.raises(SystemExit):
        receiver.main()


def test_ingress_artifact(monkeypatch, tmp_path):
    monkeypatch.setattr(receiver, "git", lambda *args: b"100644 synthetic")
    receiver.stage(tmp_path, "test", files=receiver.INGRESS_FILES)
    assert (tmp_path / "Dockerfile").is_file()
    assert {path.name for path in (tmp_path / "dip").glob("*.py")} == {
        "__init__.py",
        "analysis.py",
        "gateway.py",
        "demo_metrics.py",
        "database_health.py",
        "sessions.py",
        "ingress.py",
        "origin.py",
        "performance.py",
        "schedule.py",
        "signing.py",
        "telemetry.py",
    }
    assert not (tmp_path / "dip/adapters").exists()
    publish = Mock()
    monkeypatch.setattr(receiver, "publish", publish)
    monkeypatch.setattr("sys.argv", ["receiver", "--preview-ingress"])
    receiver.main()
    monkeypatch.setattr("sys.argv", ["receiver", "--apply", "--preview-ingress"])
    with pytest.raises(SystemExit):
        receiver.main()
    publish.assert_not_called()


def test_images_copy_the_staged_modules():
    for dockerfile, files in [
        ("Dockerfile.gateway", receiver.GATEWAY_FILES),
        ("Dockerfile.ingress", receiver.INGRESS_FILES),
    ]:
        text = Path(dockerfile).read_text()
        for name in files:
            if name.endswith(".py"):
                assert name in text
        assert "USER 10001:10001" in text
        assert all(
            "@sha256:" in line for line in text.splitlines() if line.startswith("FROM ")
        )
