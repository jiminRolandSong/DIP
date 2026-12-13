from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from dip.adapters.base import Capabilities, ProbeError, Snapshot, Status
from dip.main import create_app


class AggregateOnly:
    closed = False

    def __init__(self, failure: Status | None):
        self.failure = failure

    def probe(self) -> Capabilities:
        if self.failure:
            raise ProbeError(self.failure)
        return Capabilities(
            engine="fixture",
            version=1,
            source_id="1",
            scope="database",
            transactions="available",
            activity="unsupported",
            statements="unsupported",
            wait_attribution="unsupported",
        )

    def collect(self, deadline: float, capabilities: Capabilities) -> Snapshot:
        now = datetime.now(UTC)
        return Snapshot(now, now, None, 2, 0, None, None, "unsupported", "unsupported")

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize(
    "failure,storage",
    [(None, True), ("denied", True), ("timeout", True), (None, False)],
)
def test_health(failure, storage, caplog):
    adapter = AggregateOnly(failure)
    with TestClient(
        create_app(adapter, lambda: storage), base_url="http://localhost"
    ) as client:
        assert client.get("/api/v1/live").json() == {"live": True}
        for route in ["/api/v1/health", "/api/v1/connectivity"]:
            result = client.get(route)
            assert result.status_code == (200 if storage and not failure else 503)
            assert result.json()["target"] == (failure or "available")
            if not failure:
                assert result.json()["capabilities"]["statements"] == "unsupported"
            assert client.post(route).status_code == 405
            assert client.get(route, headers={"Host": "example.org"}).status_code == 400
            assert (
                "access-control-allow-origin"
                not in client.get(
                    route, headers={"Origin": "https://example.org"}
                ).headers
            )
        assert "/api/v1/health" in client.get("/api/v1/openapi.json").json()["paths"]
    assert adapter.closed


def test_cloud_requires_ca(monkeypatch):
    from dip.config import database

    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("OBSERVER_PASSWORD", "synthetic-canary")
    monkeypatch.delenv("DIP_CA_FILE", raising=False)
    with pytest.raises(KeyError):
        database("observer")
    monkeypatch.setenv("DIP_CA_FILE", "/tmp/ca")
    url = database("observer")
    assert url.query["sslmode"] == "verify-full"
    assert "synthetic-canary" not in str(url)
