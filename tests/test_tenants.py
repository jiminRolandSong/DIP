import pytest
from fastapi.testclient import TestClient

from dip.tenants import HOST, create_app

ORIGIN = f"https://{HOST}"


@pytest.fixture
def local(monkeypatch):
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
