import json
import re
from pathlib import Path
from uuid import UUID

import pytest
import sqlalchemy as sa

from deploy.demo_install import render
from dip import cleanup

IDS = [UUID(int=n) for n in (1, 2, 3)]


@pytest.fixture
def job(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "staging")
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "dip-cleanup")
    for key in ("RAILWAY_PUBLIC_DOMAIN", "RAILWAY_TOKEN", "RAILWAY_API_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(cleanup.signal, "alarm", lambda seconds: None)
    monkeypatch.setattr(cleanup.signal, "signal", lambda *args: None)
    monkeypatch.setattr(cleanup, "managed_store", lambda role: "sqlite://")
    return monkeypatch


@pytest.mark.parametrize(
    "removed,size,code",
    [
        (0, 1, 0),
        (240, 399_999_999, 0),
        (1000, 1, 3),  # A full batch means a backlog.
        (240, 400_000_000, 3),
    ],
)
def test_outcome(job, capsys, removed, size, code):
    job.setattr(cleanup, "prune", lambda engine: (removed, size))
    assert cleanup.main() == code
    report = json.loads(capsys.readouterr().out)
    assert (report["removed"], report["database_bytes"]) == (removed, size)


def test_failure_hides_driver_text(job, capsys):
    def fail(engine):
        error = Exception("host and SQL canary")
        error.sqlstate = "55P03"
        raise sa.exc.OperationalError("canary", {}, error)

    job.setattr(cleanup, "prune", fail)
    assert cleanup.main() == 1
    output = capsys.readouterr().out
    assert "55P03" in output and "canary" not in output


@pytest.mark.parametrize(
    "key,value",
    [
        ("RAILWAY_ENVIRONMENT_NAME", "production"),
        ("RAILWAY_SERVICE_NAME", "dip-receiver"),
        ("RAILWAY_PUBLIC_DOMAIN", "example.test"),
        ("RAILWAY_TOKEN", "x"),
    ],
)
def test_refuses_other_places(job, capsys, key, value):
    job.setenv(key, value)
    job.setattr(cleanup, "prune", lambda engine: pytest.fail("connected"))
    assert cleanup.main() == 2
    assert "refused" in capsys.readouterr().out


def test_console_installer_keeps_the_reviewed_sql():
    text = render(*IDS)
    assert not re.search(r"^\\|:'", text, re.MULTILINE)
    assert text.count("\nBEGIN;\n") == text.count("\nCOMMIT;") == 1
    for value in IDS:
        assert text.count(f"'{value}'") == 1
    guard = Path("deploy/demo_retention_guard.sql").read_text().strip()
    assert guard in text
    assert text.index("SET LOCAL ROLE migrator") < text.index("CREATE TABLE")
    assert text.index(guard[-20:]) < text.index("REVOKE SET OPTION FOR migrator")
