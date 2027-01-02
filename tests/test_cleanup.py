import json

import pytest
import sqlalchemy as sa

from dip import cleanup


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
