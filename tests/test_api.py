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


def test_cloud_requires_ca(monkeypatch, tmp_path):
    from dip.config import database

    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("OBSERVER_PASSWORD", "synthetic-canary")
    monkeypatch.delenv("DIP_CA_FILE", raising=False)
    monkeypatch.setenv("TARGET_HOST", "target.internal")
    with pytest.raises(ValueError, match="DIP_CA_FILE"):
        database("observer")
    ca = tmp_path / "ca.pem"
    ca.touch()
    monkeypatch.setenv("DIP_CA_FILE", str(ca))
    url = database("observer")
    assert url.query["sslmode"] == "verify-full"
    assert "synthetic-canary" not in str(url)


def test_railway_startup_reports_keys_only(monkeypatch):
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "fixture")
    monkeypatch.setenv("STORE_PORT", "synthetic-canary")
    missing = [
        "TARGET_HOST",
        "STORE_HOST",
        "OBSERVER_PASSWORD",
        "RUNTIME_PASSWORD",
        "DIP_CA_FILE",
    ]
    for name in missing:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError) as error, TestClient(create_app()):
        pytest.fail("Unexpected startup")
    message = str(error.value)
    assert all(name in message for name in [*missing, "STORE_PORT"])
    assert "synthetic-canary" not in message
    assert "MIGRATOR_PASSWORD" not in message


def test_migrator_only_needs_store(monkeypatch, tmp_path):
    from dip.config import database

    monkeypatch.setenv("RAILWAY_ENVIRONMENT_ID", "fixture")
    monkeypatch.setenv("STORE_HOST", "store.internal")
    monkeypatch.setenv("MIGRATOR_PASSWORD", "synthetic-canary")
    monkeypatch.delenv("OBSERVER_PASSWORD", raising=False)
    monkeypatch.delenv("RUNTIME_PASSWORD", raising=False)
    ca = tmp_path / "ca.pem"
    ca.touch()
    monkeypatch.setenv("DIP_CA_FILE", str(ca))
    assert database("migrator").database == "telemetry"


def test_postgres_identity_boundaries():
    from dip.adapters.postgres import source_identity

    assert source_identity(160016, 42) == "42"
    assert source_identity(180007, 42) == source_identity(180001, 42)
    assert source_identity(180007, 42) != source_identity(160016, 42)
    assert source_identity(170005, 42) == "17:42"
    with pytest.raises(ProbeError, match="unsupported"):
        source_identity(190000, 42)


def test_cloud_rejects_untrusted_ca_input(monkeypatch):
    from dip.config import ca_file

    monkeypatch.setenv("DIP_CA_PEM", "invalid")
    monkeypatch.delenv("DIP_CA_FILE", raising=False)
    with pytest.raises(ValueError, match="Invalid DIP_CA_PEM"):
        ca_file()
    monkeypatch.setenv("DIP_CA_FILE", "/unused")
    with pytest.raises(ValueError, match="Choose only one"):
        ca_file()


def test_wrong_setup_image_stops_before_start(monkeypatch):
    monkeypatch.setenv("TARGET_ADMIN_PASSWORD", "synthetic-canary")
    with (
        pytest.raises(ValueError, match="Dockerfile.setup") as exc,
        TestClient(create_app()),
    ):
        pytest.fail("unexpected startup")
    assert "synthetic-canary" not in str(exc.value)


def test_aggregate_only_adapter_keeps_rules_inconclusive():
    from uuid import uuid4

    from dip.analysis import STEP, Frame, assess

    source = AggregateOnly(None)
    caps = source.probe()
    snapshot = source.collect(1, caps)
    end = datetime(2026, 1, 1, tzinfo=UTC)
    epoch = uuid4()
    rows = [
        Frame(
            uuid4(),
            end - (24 - i) * STEP,
            i * 15,
            epoch,
            snapshot.restart,
            None,
            None,
            {"scope": caps.scope, "statements": snapshot.statements},
            {},
        )
        for i in range(25)
    ]
    assert assess(rows, end) == (
        {"status": "insufficient", "reason": "unsupported"},
        {},
    )


def test_dashboard_is_local_and_allowlisted(monkeypatch, tmp_path):
    monkeypatch.setattr("dip.main.__file__", str(tmp_path / "main.py"))
    monkeypatch.delenv("DIP_CLOUD", raising=False)
    monkeypatch.delenv("RAILWAY_ENVIRONMENT_ID", raising=False)
    assets = tmp_path / "static"
    assets.mkdir()
    for name in ["index.html", "dashboard.js", "style.css", "private.txt"]:
        (assets / name).write_text(name)
    with TestClient(
        create_app(AggregateOnly(None), lambda: True), base_url="http://localhost"
    ) as client:
        assert client.get("/").text == "index.html"
        assert (
            "frame-ancestors 'none'"
            in client.get("/").headers["content-security-policy"]
        )
        assert client.get("/dashboard.js").text == "dashboard.js"
        assert client.get("/style.css").text == "style.css"
        assert client.post("/").status_code == 405
        assert client.get("/", headers={"host": "foreign.invalid"}).status_code == 400
        assert client.get("/private.txt").status_code == 404
        assert client.get("/static/private.txt").status_code == 404
    for flag in ("DIP_CLOUD", "RAILWAY_ENVIRONMENT_ID"):
        monkeypatch.setenv(flag, "1")
        with TestClient(
            create_app(AggregateOnly(None), lambda: True), base_url="http://localhost"
        ) as client:
            assert client.get("/").status_code == 404
            assert client.get("/dashboard.js").status_code == 404
        monkeypatch.delenv(flag)
