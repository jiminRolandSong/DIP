import os
import socket

import pytest
from fastapi.testclient import TestClient

from dip.tenants import HOST, create_app

ORIGIN = f"https://{HOST}"


@pytest.fixture
def local(monkeypatch):
    # Hosted runners can inherit PostgreSQL credentials. Only the negative
    # tests below should introduce conflicting settings into this fixture.
    for key in tuple(os.environ):
        if (
            key.startswith(("RAILWAY_", "DIP_", "PG"))
            or key.endswith("_PASSWORD")
            or key == "DATABASE_URL"
        ):
            monkeypatch.delenv(key)
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("STORE_HOST", "localhost")


@pytest.mark.parametrize(
    "key",
    [
        "STORE_HOST",
        "RAILWAY_ENVIRONMENT_ID",
        "MIGRATOR_PASSWORD",
        "RUNTIME_PASSWORD",
        "OBSERVER_PASSWORD",
        "DATABASE_URL",
        "PGPASSWORD",
        "POSTGRES_PASSWORD",
        "DIP_DASHBOARD_SHA256",
        "DIP_AGENT_TOKEN",
    ],
)
def test_refuses_mixed_profiles(local, monkeypatch, key):
    monkeypatch.setenv(key, "unexpected")
    with pytest.raises(ValueError, match="isolated"):
        create_app()


def test_gate_before_database(local):
    app = create_app()
    app.state.accounts = object()
    client = TestClient(app, base_url=ORIGIN)
    assert client.get("/api/v1/me").status_code == 401
    assert client.get("/", headers={"Host": "invalid"}).status_code == 403
    assert (
        client.get(
            f"http://{HOST}/", headers={"X-Forwarded-Proto": "https"}
        ).status_code
        == 403
    )
    assert client.post("/signup").status_code == 403
    assert client.post("/logout", headers={"Origin": "null"}).status_code == 403
    headers = {"Origin": ORIGIN}
    assert client.post("/login", headers=headers, json={}).status_code == 415
    headers["Content-Type"] = "application/x-www-form-urlencoded"
    for body in (
        "handle=x&handle=y&password=z",
        "handle=a&password=%FF",
        "password=x&handle=y&organization_id=z",
    ):
        assert client.post("/login", headers=headers, content=body).status_code == 400
    assert (
        client.post("/signup", headers=headers, content="x" * 3073).status_code == 413
    )
    response = client.post(
        "/signup", headers=headers, content="handle=abc&password=x&organization=y"
    )
    assert response.status_code == 401
    assert "no-store" in response.headers["cache-control"]
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]


def test_enrollment_gate(local):
    import secrets
    from unittest.mock import Mock

    from dip.tenants import COOKIE

    app = create_app()
    accounts = Mock()
    app.state.accounts = accounts
    client = TestClient(app, base_url=ORIGIN)
    path = "/installations"
    headers = {"Origin": ORIGIN}
    form = {"action": "register", "label": "db-1"}
    assert client.post(path, data=form, headers=headers).status_code == 401
    client.cookies.set(COOKIE, secrets.token_urlsafe(32))
    assert client.post(path, data=form).status_code == 403
    assert (
        client.post(path + "?label=other", data=form, headers=headers).status_code
        == 400
    )
    for fields in (
        {"organization_id": "other"},
        {"label": "postgres://example"},
        {"password": "x"},
        {"label": "a" * 49},
        {"action": "rotate"},
    ):
        assert client.post(path, data=form | fields, headers=headers).status_code == 400
    accounts.manage.assert_not_called()
    accounts.identity.return_value = None
    assert client.post(path, data=form, headers=headers).status_code == 401


def test_agent_freshness():
    from uuid import uuid4

    from dip.adapters.accounts import Installation
    from dip.enrollment import card

    point = Installation(uuid4(), "demo", uuid4(), 150, 0, 0)
    assert "Recent" in card(point, 195)
    assert "Stale" in card(point, 196)
    assert "0 commits" in card(point, 195)


@pytest.mark.skipif(
    not hasattr(socket, "AF_UNIX"), reason="Requires Unix domain sockets"
)
def test_socket_candidates_are_passive_and_bounded(tmp_path):
    from dip.onboard import candidates

    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(tmp_path / ".s.PGSQL.5432"))
        (tmp_path / ".s.PGSQL.5433").symlink_to(tmp_path / ".s.PGSQL.5432")
        (tmp_path / ".s.PGSQL.5434").touch()
        (tmp_path / ".s.PGSQL.5432.lock").write_text("private")
        assert candidates([tmp_path, tmp_path]) == ([5432], False)
        assert candidates([tmp_path / "missing"]) == ([], False)
        assert candidates([tmp_path / ".s.PGSQL.5434"]) == ([], True)


def test_first_sample_requires_fresh_delivery_and_observation():
    from dataclasses import replace
    from datetime import UTC, datetime
    from uuid import uuid4

    from dip.adapters.accounts import Installation
    from dip.personal import connection_state

    item = Installation(uuid4(), "lab", uuid4(), 150, 0, 0)
    stream = {
        "beat_at": datetime.fromtimestamp(160, UTC).isoformat(),
        "fresh_slot": 150,
        "beat": {
            "status": "available",
            "storage_error": False,
            "queued": 0,
            "dropped": 0,
        },
    }
    assert connection_state(item, stream, 170)[1] == "Sample verified"
    assert connection_state(item, None, 170)[1] == "Waiting for agent"
    assert connection_state(item, stream, 159)[1] == "Heartbeat stale"
    assert connection_state(item, stream, 206)[1] == "Heartbeat stale"
    assert connection_state(item, stream, 196)[1] == "Check sample freshness"
    assert (
        connection_state(item, dict(stream, fresh_slot=None), 170)[1]
        == "Check sample freshness"
    )
    assert (
        connection_state(replace(item, slot=None), stream, 170)[1]
        == "Waiting for sample"
    )
    for change, state in [
        ({"queued": 1}, "Delivery needs attention"),
        ({"dropped": 1}, "Delivery needs attention"),
        ({"status": "denied"}, "Observation unavailable"),
        ({"status": "starting"}, "Agent starting"),
        ({"storage_error": True}, "Storage error"),
    ]:
        assert (
            connection_state(item, dict(stream, beat=stream["beat"] | change), 170)[1]
            == state
        )


@pytest.mark.parametrize(
    "choice,doctor,expected",
    [
        ("no", 0, []),
        ("CHECK", 2, ["install", "doctor"]),
        ("CHECK", 0, ["install", "doctor"]),
    ],
)
@pytest.mark.skipif(
    os.name != "posix", reason="Terminal setup checks POSIX file ownership"
)
def test_guided_setup_never_implicitly_sends(
    tmp_path, monkeypatch, choice, doctor, expected
):
    from pathlib import Path
    from types import SimpleNamespace

    from dip import onboard

    (tmp_path / "ready").touch()
    ca = tmp_path / "target.crt"
    ca.touch()
    replies = iter(["5432", "demo", str(ca), choice, "skip"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    monkeypatch.setattr(onboard, "hidden", lambda _: "x" * 43)
    monkeypatch.setattr(onboard, "discover", lambda: None)
    calls = []

    def command(argv, check):
        assert "x" * 43 not in str(argv)
        calls.append(argv[1])
        if argv[1] == "install":
            for flag in ("--token-file", "--password-file"):
                assert Path(argv[argv.index(flag) + 1]).stat().st_mode & 0o077 == 0
        return SimpleNamespace(returncode=doctor if argv[1] == "doctor" else 0)

    monkeypatch.setattr(onboard.subprocess, "run", command)
    onboard.attach(tmp_path, "demo")
    assert calls == expected
    assert {p.name for p in tmp_path.iterdir()} == {"ready", "target.crt"}
    with pytest.raises(ValueError):
        onboard.attach(tmp_path, "../bad")
