"""Loopback-only workspace with session reads and separate machine ingest."""

import os
import re
import secrets
from collections import deque
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from time import monotonic, time
from urllib.parse import parse_qs

import sqlalchemy as sa
from anyio import CapacityLimiter, to_thread
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.middleware.base import RequestResponseEndpoint

from dip import ingest
from dip.adapters.accounts import Accounts, Identity
from dip.config import database
from dip.counters import PATH, Latest
from dip.portal import TTL, BrowserGate, fingerprint

COOKIE = "__Host-dip-workspace"
HOST = "localhost:8444"
ROOT = Path(__file__).parent


def page(content: str, status: int = 200) -> HTMLResponse:
    return HTMLResponse(
        (ROOT / "accounts.html").read_text().replace("<!--panel-->", content), status
    )


def form(signup: bool, error: bool = False) -> HTMLResponse:
    title = "Create workspace" if signup else "Sign in"
    action = "/signup" if signup else "/login"
    organization = (
        """<label>Organization<input name="organization" maxlength="64" required></label>"""
        if signup
        else ""
    )
    link = (
        '<a href="/">Sign in instead</a>'
        if signup
        else '<a href="/signup">Create workspace</a>'
    )
    hint = (
        "<p>3–32 letters, digits or underscores. Use at least 15 characters for your password.</p>"
        if signup
        else ""
    )
    alert = (
        '<p role="alert">Unable to continue. Check your details and try again.</p>'
        if error
        else ""
    )
    return page(
        f"""
        <h1>{title}</h1>
        <form method="post" action="{action}">
        {organization}
        <label>Username<input name="handle" autocomplete="username" pattern="[a-zA-Z0-9_]{{3,32}}" required></label>
        <label>Password<input type="password" name="password" autocomplete="{"new" if signup else "current"}-password" minlength="15" maxlength="128" required></label>
        {hint}{alert}
        <button>{title} →</button></form>{link}
    """,
        401 if error else 200,
    )


def workspace(user: Identity, points: list[Latest]) -> HTMLResponse:
    panel = "<h2>No databases connected</h2><p>Agent enrollment is not available yet. Keep database credentials inside your network.</p>"
    if points:
        panel = "<h2>PostgreSQL · Transaction totals</h2>"
        for point in points:
            captured = datetime.fromtimestamp(point.slot, UTC).strftime(
                "%Y-%m-%d %H:%M:%S UTC"
            )
            state = "Stale" if time() - point.slot > 45 else "Recent"
            panel += f"""<article>
              <p>Installation {point.installation_id} · {state}</p>
              <strong>{point.commits:,} commits · {point.rollbacks:,} rollbacks</strong>
              <p>Sample window starting {captured}</p></article>"""
    return page(f"""
        <h1>{escape(user.organization)}</h1>
        <p>Signed in as @{escape(user.handle)} · Owner</p>
        {panel}
        <form method="post" action="/logout"><button>Sign out</button></form>
    """)


class Gate(BrowserGate):
    def __init__(self, app):
        super().__init__(app)
        self.attempts: deque[float] = deque()
        self.capacity = CapacityLimiter(2)

    async def authorize(
        self, r: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if r.scope["scheme"] != "https" or r.headers.getlist("host") != [HOST]:
            return Response(status_code=403)
        try:
            if r.scope["path"] == PATH:
                return await ingest.receive(r)
            if r.method == "POST" and r.headers.getlist("origin") != [
                f"https://{HOST}"
            ]:
                return Response(status_code=403)
            return await self.route(r, call_next)
        except sa.exc.SQLAlchemyError:
            return Response("Workspace unavailable", 503)

    async def route(self, r: Request, call_next: RequestResponseEndpoint) -> Response:
        path = r.scope["path"]
        accounts: Accounts = r.app.state.accounts
        token = r.cookies.get(COOKIE, "")
        digest = fingerprint(token) if re.fullmatch("[A-Za-z0-9_-]{43}", token) else ""
        if r.method == "POST":
            if path == "/logout":
                if digest:
                    await to_thread.run_sync(accounts.logout, digest)
                response = RedirectResponse("/", 303)
                response.delete_cookie(
                    COOKIE, secure=True, httponly=True, samesite="strict"
                )
                return response
            if path in ("/login", "/signup"):
                return await self.login(r, accounts, path == "/signup")
            return Response(status_code=404)
        if r.method != "GET":
            return Response(status_code=405)
        if path == "/style.css":
            return FileResponse(ROOT / "static/style.css")
        user = await to_thread.run_sync(accounts.identity, digest) if digest else None
        if path in ("/", "/signup"):
            if not user:
                return form(path == "/signup")
            return workspace(user, await to_thread.run_sync(accounts.latest, digest))
        if not user:
            return Response(status_code=401)
        r.state.user = user
        r.state.digest = digest
        return await call_next(r)

    async def login(self, r: Request, accounts: Accounts, signup: bool) -> Response:
        now = monotonic()
        while self.attempts and now - self.attempts[0] >= 60:
            self.attempts.popleft()
        if len(self.attempts) >= 20:
            return Response(status_code=429, headers={"Retry-After": "60"})
        self.attempts.append(now)
        if r.headers.get("content-type") != "application/x-www-form-urlencoded":
            return Response(status_code=415)
        body = bytearray()
        async for part in r.stream():
            if len(body) + len(part) > 3072:
                return Response(status_code=413)
            body.extend(part)
        try:
            values = parse_qs(
                body.decode("ascii"),
                max_num_fields=3,
                strict_parsing=True,
                keep_blank_values=True,
                errors="strict",
            )
        except ValueError:
            return Response(status_code=400)
        expected = {"handle", "password"}
        if signup:
            expected.add("organization")
        if set(values) != expected or any(len(v) != 1 for v in values.values()):
            return Response(status_code=400)
        handle = values["handle"][0]
        password = values["password"][0]
        org = values["organization"][0].strip() if signup else None
        if (
            not re.fullmatch("[a-zA-Z0-9_]{3,32}", handle)
            or not 15 <= len(password) <= 128
            or not password.strip()
            or (org is not None and (not 1 <= len(org) <= 64 or not org.isprintable()))
        ):
            return form(signup, True)
        token = secrets.token_urlsafe(32)
        if not await to_thread.run_sync(
            accounts.authenticate,
            handle.lower(),
            password,
            org,
            fingerprint(token),
            limiter=self.capacity,
        ):
            return form(signup, True)
        response = RedirectResponse("/", 303)
        response.set_cookie(
            COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="strict"
        )
        return response


def create_app() -> FastAPI:
    if (
        os.getenv("DIP_CLOUD") != "1"
        or os.getenv("STORE_HOST") != "localhost"
        or any(
            k.startswith("RAILWAY_")
            or k
            in {"DATABASE_URL", "PGPASSWORD", "DIP_DASHBOARD_SHA256", "DIP_AGENT_TOKEN"}
            or (
                k.endswith("_PASSWORD")
                and k != "WORKSPACE_PASSWORD"
                and k.startswith(
                    (
                        "OBSERVER_",
                        "RUNTIME_",
                        "MIGRATOR_",
                        "STORE_",
                        "TARGET_",
                        "POSTGRES_",
                        "WORKLOAD_",
                    )
                )
            )
            for k in os.environ
        )
    ):
        raise ValueError("Expected an isolated local account lab")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        accounts = Accounts(database("workspace"))
        app.state.accounts = accounts
        try:
            await to_thread.run_sync(accounts.identity, "")
            yield
        finally:
            accounts.engine.dispose()

    app = FastAPI(openapi_url=None, lifespan=lifespan)
    app.add_middleware(Gate)

    @app.get("/api/v1/me")
    def me(request: Request) -> Identity:
        return request.state.user

    @app.get("/api/v1/installations/latest")
    def latest(request: Request) -> list[Latest]:
        return request.app.state.accounts.latest(request.state.digest)

    return app
