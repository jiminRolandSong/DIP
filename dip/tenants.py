"""Session reads and separate machine ingest for local and private workspaces."""

import asyncio
import hmac
import os
import re
import secrets
import ssl
import time
from collections import deque
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from time import monotonic
from urllib.parse import parse_qs
from uuid import UUID

import sqlalchemy as sa
from anyio import CapacityLimiter, to_thread
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.middleware.base import RequestResponseEndpoint

from dip import (
    alerts,
    briefing,
    database_health,
    health_view,
    ingest,
    performance,
    personal,
    replay,
    sessions,
)
from dip.adapters import external_ai
from dip.adapters.accounts import Accounts, Identity
from dip.adapters.personal import HostedAccounts, PersonalAccounts
from dip.config import database
from dip.counters import PATH, Latest
from dip.enrollment import manage, page, workspace
from dip.portal import TTL, BrowserGate, fingerprint
from dip.query_advisor import Topic, advise
from dip.query_view import dashboard
from dip.telemetry import HEARTBEAT, SAMPLES, history

COOKIE = "__Host-dip-workspace"
HOST = "localhost:8444"
ROOT = Path(__file__).parent


def form(signup: bool, error: bool = False, invited: bool = False) -> HTMLResponse:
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
    if invited:
        if signup:
            link = '<a href="/login">Sign in instead</a>'
            title = "Join workspace"
            organization = '<label>Owner or invitation code<input type="password" name="invitation" minlength="43" maxlength="43" autocomplete="off" required></label>'
        else:
            link = '<a href="/signup">Use an owner or invitation code</a>'
    hint = (
        "<p>3–32 letters, digits or underscores. Use at least 15 characters for your password.</p>"
        if signup
        else ""
    )
    if signup and invited:
        hint += (
            "<p>Your single-use code determines your Workspace and role. "
            "Owners can rename their Workspace in settings and connect Agents. "
            "Viewers join an existing team. Never enter a database password here.</p>"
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


async def read_form(r: Request) -> dict[str, str] | Response:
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
            max_num_fields=6 if r.scope["path"] == "/alerts" else 3,
            strict_parsing=True,
            keep_blank_values=True,
            errors="strict",
        )
    except ValueError:
        return Response(status_code=400)
    if any(len(v) != 1 for v in values.values()):
        return Response(status_code=400)
    return {k: v[0] for k, v in values.items()}


class Gate(BrowserGate):
    def __init__(self, app):
        super().__init__(app)
        self.attempts: deque[float] = deque()
        self.capacity = CapacityLimiter(2)

    async def authorize(
        self, r: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        host = r.app.state.authority
        hosted = r.app.state.relay is not None
        if r.scope["scheme"] != "https" or r.headers.getlist("host") != [host]:
            return Response(status_code=403)
        if hosted and (
            r.headers.getlist("x-forwarded-proto") != ["https"]
            or "forwarded" in r.headers
            or "x-forwarded-host" in r.headers
        ):
            return Response(status_code=403)
        try:
            if r.scope["path"] in {PATH, HEARTBEAT, SAMPLES}:
                if hosted and r.scope["path"] == PATH:
                    return Response(status_code=404)
                async with asyncio.timeout(6):
                    return await ingest.receive(r, relay=r.app.state.relay)
            if hosted and "authorization" in r.headers:
                return Response(status_code=403)
            if r.method == "POST" and r.headers.getlist("origin") != [
                f"https://{host}"
            ]:
                return Response(status_code=403)
            if hosted:
                async with asyncio.timeout(12):
                    return await self.route(r, call_next)
            return await self.route(r, call_next)
        except (TimeoutError, sa.exc.SQLAlchemyError):
            return Response("Workspace unavailable", 503)

    async def route(self, r: Request, call_next: RequestResponseEndpoint) -> Response:
        path = r.scope["path"]
        accounts: Accounts = r.app.state.accounts
        invited = isinstance(accounts, PersonalAccounts)
        if (
            invited
            and r.scope["query_string"]
            and path in {"/signup", "/login", "/team"}
        ):
            return Response(status_code=400)
        token = r.cookies.get(COOKIE, "")
        digest = fingerprint(token) if re.fullmatch("[A-Za-z0-9_-]{43}", token) else ""
        if r.method == "POST":
            if path in {"/installations", "/alerts"} or (
                invited and path in {"/team", "/review"}
            ):
                if not digest or not await to_thread.run_sync(
                    accounts.identity, digest
                ):
                    return Response(status_code=401)
                if invited and not await to_thread.run_sync(accounts.owner, digest):
                    return Response(status_code=403)
                if r.scope["query_string"]:
                    return Response(status_code=400)
                values = await read_form(r)
                if isinstance(values, Response):
                    return values
                if path == "/review":
                    answer = await to_thread.run_sync(
                        external_ai.review, accounts, digest, values, int(time.time())
                    )
                    return (
                        page(answer)
                        if answer
                        else Response(
                            "Consent expired or evidence changed. Reopen the report.",
                            409,
                        )
                    )
                if path == "/team":
                    return await personal.change(
                        accounts, digest, values, r.app.state.authority
                    )
                if path == "/alerts":
                    return await alerts.configure(accounts, digest, values)
                return await manage(r, digest, values)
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
            return FileResponse(
                ROOT / ("personal.css" if invited else "static/style.css")
            )
        user = await to_thread.run_sync(accounts.identity, digest) if digest else None
        if path in ("/", "/signup", "/login"):
            if path == "/" and not user and r.app.state.relay is not None:
                return personal.landing()
            if not user:
                return form(path == "/signup", invited=invited)
            if invited:
                return await personal.dashboard(
                    accounts,
                    user,
                    digest,
                    r.app.state.relay is not None,
                    r.app.state.installer is not None,
                )
            return workspace(
                user,
                await to_thread.run_sync(accounts.inventory, digest),
                await to_thread.run_sync(accounts.alerts, digest),
            )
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
        values = await read_form(r)
        if isinstance(values, Response):
            return values
        invited = isinstance(accounts, PersonalAccounts)
        expected = {"handle", "password"}
        if signup:
            expected.add("invitation" if invited else "organization")
        if set(values) != expected:
            return Response(status_code=400)
        handle = values["handle"]
        password = values["password"]
        org = None
        if signup and invited:
            if not re.fullmatch("[A-Za-z0-9_-]{43}", values["invitation"]):
                return form(signup, True, invited)
            org = fingerprint(values["invitation"])
        elif signup:
            org = values["organization"].strip()
        if (
            not re.fullmatch("[a-zA-Z0-9_]{3,32}", handle)
            or not 15 <= len(password) <= 128
            or not password.strip()
            or (org is not None and (not 1 <= len(org) <= 64 or not org.isprintable()))
        ):
            return form(signup, True, invited)
        token = secrets.token_urlsafe(32)
        if not await to_thread.run_sync(
            accounts.authenticate,
            handle.lower(),
            password,
            org,
            fingerprint(token),
            limiter=self.capacity,
        ):
            return form(signup, True, invited)
        response = RedirectResponse("/", 303)
        response.set_cookie(
            COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="strict"
        )
        return response


def create_app() -> FastAPI:
    if (
        os.getenv("DIP_CLOUD") != "1"
        or (
            "DIP_STORE_PROFILE" not in os.environ
            and os.getenv("STORE_HOST") != "localhost"
        )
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

    invited = "DIP_PERSONAL" in os.environ
    if invited and (
        os.environ["DIP_PERSONAL"] != "1" or "DIP_STORE_PROFILE" in os.environ
    ):
        raise ValueError("Personal workspace requires local storage")

    return workspace_app(invited=invited, host=HOST)


def workspace_app(
    *,
    invited: bool,
    host: str,
    url: sa.URL | None = None,
    trust: ssl.SSLContext | None = None,
) -> FastAPI:
    if trust is not None and (not invited or url is None):
        raise ValueError("Hosted workspace needs an invitation profile")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        accounts = (
            HostedAccounts(url, pooled=True)
            if trust
            else (PersonalAccounts if invited else Accounts)(database("workspace"))
        )
        app.state.accounts = accounts
        try:
            if trust:
                await to_thread.run_sync(accounts.verify)
            if invited:
                await to_thread.run_sync(accounts.owner, "")
            await to_thread.run_sync(accounts.identity, "")
            async with asyncio.TaskGroup() as tasks:
                task = tasks.create_task(alerts.worker(accounts))
                try:
                    yield
                finally:
                    task.cancel()
        finally:
            accounts.engine.dispose()

    app = FastAPI(openapi_url=None, lifespan=lifespan)
    app.state.installer = None
    app.state.authority = host
    app.state.relay = None
    if trust:
        from dip.gateway import forward

        app.state.relay = partial(forward, trust=trust)
    app.add_middleware(Gate)

    @app.get("/api/v1/me")
    def me(request: Request) -> Identity:
        return request.state.user

    @app.get("/api/v1/installations/latest")
    def latest(request: Request) -> list[Latest]:
        return request.app.state.accounts.latest(request.state.digest)

    @app.get("/api/v2/alerts")
    def notifications(request: Request) -> dict:
        return request.app.state.accounts.alerts(request.state.digest)

    if trust:

        @app.get("/download")
        def guide(request: Request):
            if request.scope["query_string"]:
                return Response(status_code=400)
            if not request.app.state.accounts.owner(request.state.digest):
                return Response(status_code=403)
            return personal.download_guide(request.app.state.installer)

        @app.get("/download/DIP-Setup.exe")
        def download(request: Request):
            if request.scope["query_string"]:
                return Response(status_code=400)
            if not request.app.state.accounts.owner(request.state.digest):
                return Response(status_code=403)
            release = request.app.state.installer
            if not release:
                return Response(status_code=404)
            return Response(
                release[1],
                media_type="application/octet-stream",
                headers={"Content-Disposition": 'attachment; filename="DIP-Setup.exe"'},
            )

        @app.get("/live")
        def live(request: Request):
            if request.scope["query_string"]:
                return Response(status_code=400)
            return personal.live(
                request.app.state.accounts, request.state.user, request.state.digest
            )

    if invited:

        @app.get("/connection/{source}")
        def connection(request: Request, source: UUID):
            if request.scope["query_string"]:
                return Response(status_code=400)
            return personal.connection(
                request.app.state.accounts,
                request.state.digest,
                source,
                request.app.state.relay is not None,
            )

        @app.get("/api/v2/installations/{source}/weekly")
        def weekly(request: Request, source: UUID):
            data = request.app.state.accounts.weekly(request.state.digest, source)
            if data is None:
                raise HTTPException(404, "Report unavailable")
            return briefing.weekly(data)

        def offer(request, ref, info):
            digest = request.state.digest
            if request.app.state.accounts.owner(digest):
                return external_ai.preview(digest, ref, info)
            return ""

        @app.get("/weekly/{source}")
        def weekly_page(request: Request, source: UUID):
            data = weekly(request, source)
            return page(
                briefing.render(
                    data,
                    source,
                    offer(request, ("weekly", source, None), data["insight"]),
                )
            )

        @app.get("/incidents")
        def center(request: Request, status: replay.Filter = "all"):
            return page(replay.center(notifications(request), status))

        def load_incident(request, incident, focus):
            result = request.app.state.accounts.incident(
                request.state.digest, incident, focus, int(time.time())
            )
            if result is None:
                raise HTTPException(404, "Incident unavailable")
            result[1]["insight"] = briefing.explain(result[1])
            return result

        @app.get("/api/v2/incidents/{incident}")
        def replay_data(
            request: Request, incident: UUID, focus: replay.Focus = "onset"
        ):
            return load_incident(request, incident, focus)[1]

        @app.get("/incidents/{incident}")
        def replay_page(
            request: Request, incident: UUID, focus: replay.Focus = "onset"
        ):
            source, data = load_incident(request, incident, focus)
            return page(
                replay.render(
                    data,
                    source,
                    offer(request, ("incident", incident, focus), data["insight"]),
                )
            )

    @app.get("/api/v2/installations/{source}/performance")
    def report(
        request: Request,
        source: UUID,
        end: int | None = None,
        topic: Topic = "investigate",
    ) -> dict:
        now = int(time.time())
        if end is not None and not performance.WINDOW <= end <= now:
            raise HTTPException(400, "Invalid end")
        slot = (end if end is not None else now) // 15 * 15
        start = slot - performance.WINDOW
        rows = request.app.state.accounts.series(
            request.state.digest, source, start - (45 if end is None else 0), slot + 1
        )
        if rows is None:
            raise HTTPException(404, "Installation unavailable")
        stale = False
        if end is None and rows:
            stale = now - rows[-1]["payload"]["observed"] > 45
            if not stale:
                slot = rows[-1]["slot"]
        result = performance.analyze(
            [r for r in rows if r["slot"] >= slot - performance.WINDOW], slot, stale
        )
        result["copilot"] = advise(result, topic)
        return result

    @app.get("/copilot/{source}")
    def copilot(
        request: Request,
        source: UUID,
        end: int | None = None,
        topic: Topic = "investigate",
    ) -> HTMLResponse:
        return page(dashboard(source, report(request, source, end, topic), topic))

    def observations(request: Request, source: UUID, end: int | None, window: int):

        now = int(time.time())
        if end is not None and not now - 604800 <= end <= now:
            raise HTTPException(400, "Invalid end")
        slot = (now if end is None else end) // 15 * 15
        rows = request.app.state.accounts.series(
            request.state.digest, source, slot - window, slot + 1
        )
        if rows is None:
            raise HTTPException(404, "Installation unavailable")
        if any(row["payload"]["engine"] != "postgresql" for row in rows):
            raise HTTPException(422, "PostgreSQL only")
        return rows, slot, now

    @app.get("/api/v2/installations/{source}/sessions")
    def session_report(request: Request, source: UUID, end: int | None = None) -> dict:
        rows, slot, now = observations(request, source, end, sessions.WINDOW)
        return sessions.analyze(rows, slot, now, live=end is None)

    @app.get("/sessions/{source}")
    def session_page(
        request: Request, source: UUID, end: int | None = None
    ) -> HTMLResponse:
        return page(sessions.render(source, session_report(request, source, end)))

    @app.get("/api/v2/installations/{source}/health")
    def health_report(request: Request, source: UUID, end: int | None = None) -> dict:
        rows, slot, now = observations(request, source, end, database_health.WINDOW)
        return database_health.analyze(rows, slot, live=end is None, now=now)

    @app.get("/health/{source}")
    def health(request: Request, source: UUID, end: int | None = None) -> HTMLResponse:
        return page(health_view.render(source, health_report(request, source, end)))

    @app.get("/history/{source}")
    def samples(request: Request, source: UUID) -> HTMLResponse:
        return page(alerts.timeline(metrics(request, source)["items"]))

    @app.get("/api/v2/installations/{source}/metrics")
    def metrics(
        request: Request,
        source: UUID,
        start: int | None = None,
        end: int | None = None,
        cursor: str | None = None,
    ) -> dict:
        digest = request.state.digest

        def signature(a: int, b: int) -> str:
            return hmac.digest(
                digest.encode(), f"{source}:{a}:{b}".encode(), "sha256"
            ).hex()

        if cursor is not None:
            try:
                if start is not None or end is not None or len(cursor) > 100:
                    raise ValueError
                a, b, mac = cursor.split(".")
                start, end = int(a), int(b)
                if not hmac.compare_digest(mac, signature(start, end)):
                    raise ValueError
            except (ValueError, TypeError):
                raise HTTPException(400, "Invalid cursor") from None
        if end is None:
            end = int(time.time()) + 1
        if start is None:
            start = end - 3600
        if not 0 <= start < end <= 4102444800 or end - start > 86400:
            raise HTTPException(400, "Invalid interval")
        rows = request.app.state.accounts.series(digest, source, start, end)
        if rows is None:
            raise HTTPException(404, "Installation unavailable")
        more = None
        if len(rows) > 500:
            after = rows[499]["slot"]
            more = f"{after}.{end}.{signature(after, end)}"
        items = history(rows[:500])
        return {
            "items": items[1:]
            if cursor and items and items[0]["slot"] == start
            else items,
            "cursor": more,
        }

    return app
