import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dip import main, portal
from dip.release import migrate

HOST = "dashboard.example.org"
ORIGIN = "https://" + HOST


@pytest.fixture
def dashboard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, str]:
    key = secrets.token_urlsafe(32)
    monkeypatch.setenv("DIP_CLOUD", "1")
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", HOST)
    monkeypatch.setenv("DIP_DASHBOARD_SHA256", portal.fingerprint(key))
    (tmp_path / "static").mkdir()
    for file in ("index.html", "style.css", "dashboard.js"):
        (tmp_path / "static" / file).write_text("<body>private-demo</body>")
    monkeypatch.setattr(main, "__file__", str(tmp_path / "main.py"))
    return TestClient(main.create_app(), base_url=ORIGIN, follow_redirects=False), key


def test_portal_authentication(dashboard, monkeypatch: pytest.MonkeyPatch) -> None:
    client, key = dashboard
    assert "Sign in" in client.get("/").text
    for path in (
        "health",
        "metrics",
        "connectivity",
        "queries",
        "findings",
        "openapi.json",
        "ready",
    ):
        assert client.get("/api/v1/" + path).status_code == 401
    assert client.get("/dashboard.js").status_code == 401
    assert client.get("/api/v1/live").json() == {"live": True}
    assert client.get("/", headers={"host": "wrong.example.org"}).status_code == 400
    assert (
        client.get("/", headers={"host": "healthcheck.railway.app"}).status_code == 403
    )
    assert client.get("http://" + HOST + "/").status_code == 403
    assert client.post("/login", data={"key": key}).status_code == 403
    assert (
        client.post(
            "/login", data={"key": key}, headers={"Origin": "https://other.invalid"}
        ).status_code
        == 403
    )
    headers = {"Origin": ORIGIN}
    assert (
        client.post("/login", data={"key": "x" * 280}, headers=headers).status_code
        == 413
    )
    assert (
        client.post("/login", data={"key": "wrong"}, headers=headers).status_code == 401
    )
    login = client.post("/login", data={"key": key}, headers=headers)
    assert login.status_code == 303
    cookie = login.headers["set-cookie"]
    for term in ("__Host-dip", "Secure", "HttpOnly", "SameSite=strict", "Max-Age=1800"):
        assert term in cookie
    assert key not in cookie
    page = client.get("/")
    assert (
        'data-portal="true"' in page.text
        and "no-store" in page.headers["cache-control"]
    )
    assert client.get("/dashboard.js").status_code == 200
    assert client.post("/logout").status_code == 403
    value = client.cookies[portal.COOKIE]
    assert client.post("/logout", headers=headers).status_code == 303
    assert (
        client.get(
            "/dashboard.js", headers={"cookie": portal.COOKIE + "=" + value}
        ).status_code
        == 401
    )
    client.post("/login", data={"key": key}, headers=headers)
    future = portal.monotonic() + portal.TTL + 1
    monkeypatch.setattr(portal, "monotonic", lambda: future)
    assert client.get("/api/v1/metrics").status_code == 401


def test_bounded_attempts(dashboard) -> None:
    client, _ = dashboard
    for _ in range(12):
        assert (
            client.post(
                "/login", headers={"origin": ORIGIN}, data={"key": "invalid"}
            ).status_code
            == 401
        )
    assert client.post("/login", headers={"origin": ORIGIN}).status_code == 429


def test_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RAILWAY_PUBLIC_DOMAIN", HOST)
    with pytest.raises(ValueError):
        portal.settings(True)
    monkeypatch.setenv(
        "DIP_DASHBOARD_SHA256", portal.fingerprint(secrets.token_urlsafe(32))
    )
    with pytest.raises(ValueError):
        portal.settings(False)
    monkeypatch.setenv("DIP_DASHBOARD_HOST", "*.example.org")
    with pytest.raises(ValueError):
        portal.settings(True)
    monkeypatch.setenv("DIP_CLOUD", "1")
    with pytest.raises(ValueError, match="isolated"):
        migrate()
