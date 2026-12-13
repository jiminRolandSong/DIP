from datetime import UTC, datetime
from unittest.mock import MagicMock, Mock

import pytest
from fastapi.testclient import TestClient

from dip.collector import Collector
from dip.main import create_app
from dip.monitoring import exposition


@pytest.mark.parametrize("flag", [None, "DIP_CLOUD", "RAILWAY_ENVIRONMENT_ID"])
def test_private_by_default(monkeypatch, flag):
    monkeypatch.delenv("DIP_MONITORING", raising=False)
    if flag:
        monkeypatch.setenv("DIP_MONITORING", "1")
        monkeypatch.setenv(flag, "1")
    with TestClient(
        create_app(Mock(), lambda: True), base_url="http://localhost"
    ) as client:
        assert client.get("/metrics").status_code == 404
        assert client.get("/metrics", headers={"host": "dip-scrape"}).status_code == 400


def test_scrape_is_bounded_and_offline(monkeypatch):
    monkeypatch.setenv("DIP_MONITORING", "1")
    adapter, store = Mock(), Mock()
    app = create_app(adapter, lambda: True)
    worker = Collector(adapter, store)
    with TestClient(app, base_url="http://dip-scrape") as client:
        assert client.get("/metrics").status_code == 503
        app.state.collector = worker
        worker.last_error = {"reason": "PRIVATE_CANARY"}
        worker.failures = 123
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "version=0.0.4" in response.headers["content-type"]
        assert "dip_collector_fresh 0" in response.text
        assert "last_success" not in response.text
        worker.last_commit = (10.0, 0.25)
        monkeypatch.setattr("dip.monitoring.monotonic", lambda: 40.0)
        body = client.get("/metrics").text
        assert "PRIVATE_CANARY" not in body and "{" not in body
        assert [line for line in body.splitlines() if not line.startswith("#")] == [
            "dip_collector_fresh 1",
            "dip_collector_failures_total 123",
            "dip_collector_last_success_age_seconds 30.000000",
            "dip_collector_last_success_duration_seconds 0.250000",
        ]
        assert "dip_collector_fresh 0" in exposition(worker, 40.001)
        assert client.post("/metrics").status_code == 405
        assert not adapter.mock_calls and not store.mock_calls
        del app.state.collector


def test_failed_commit_never_refreshes_success(monkeypatch):
    worker = Collector(Mock(), Mock())
    worker.last_commit = (1.0, 0.5)
    conn = MagicMock()
    conn.execute.return_value.first.return_value = None
    monkeypatch.setattr("dip.collector.register", Mock())
    monkeypatch.setattr("dip.collector.persist", Mock())
    conn.begin.return_value.__exit__.side_effect = RuntimeError("rollback")
    with pytest.raises(RuntimeError, match="rollback"):
        worker.cycle(conn, datetime.now(UTC))
    assert worker.last_commit == (1.0, 0.5)
