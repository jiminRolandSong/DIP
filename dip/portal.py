"""Single-operator HTTPS dashboard. State is bounded and local to one worker."""

import hashlib
import hmac
import logging
import os
import re
import secrets
from collections import deque
from pathlib import Path
from time import monotonic
from urllib.parse import parse_qs

from fastapi import Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

COOKIE = "__Host-dip"
TTL = 1800
LOGIN = Path(__file__).with_name("login.html")
audit = logging.getLogger("uvicorn.error")


def settings(cloud: bool) -> tuple[str, str] | None:
    host = os.getenv("DIP_DASHBOARD_HOST") or os.getenv("RAILWAY_PUBLIC_DOMAIN", "")
    digest = os.getenv("DIP_DASHBOARD_SHA256", "")
    if not host and not any(
        name in os.environ for name in ("DIP_DASHBOARD_SHA256", "DIP_DASHBOARD_HOST")
    ):
        return None
    if (
        not cloud
        or not re.fullmatch("[0-9a-f]{64}", digest)
        or len(host) > 253
        or ("." not in host and host != "localhost")
        or host == "healthcheck.railway.app"
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in host.split(".")
        )
    ):
        raise ValueError("Expected cloud dashboard hostname and DIP_DASHBOARD_SHA256")
    return host, digest


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class BrowserGate(BaseHTTPMiddleware):
    async def authorize(
        self, r: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        raise NotImplementedError

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await self.authorize(request, call_next)
        response.headers.update(
            {
                "Cache-Control": "private, no-store",
                "Referrer-Policy": "same-origin",
                "X-Content-Type-Options": "nosniff",
                "Strict-Transport-Security": "max-age=31536000",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response


class Portal(BrowserGate):
    def __init__(self, app, host: str, digest: str):
        super().__init__(app)
        self.host = host
        self.digest = digest
        self.sessions: dict[str, float] = {}
        self.attempts: deque[float] = deque()

    async def authorize(
        self, r: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        path = r.scope["path"]
        host = r.headers.get("host", "").lower()
        if r.method == "GET" and (
            path == "/api/v1/live"
            or (
                path == "/api/v1/ready"
                and host.split(":")[0]
                in {"localhost", "127.0.0.1", "healthcheck.railway.app"}
            )
        ):
            return await call_next(r)
        if (
            host != self.host
            and not (
                self.host == "localhost" and re.fullmatch(r"localhost:[0-9]{1,5}", host)
            )
        ) or (
            r.scope["scheme"] != "https"
            and r.headers.getlist("x-forwarded-proto") != ["https"]
        ):
            return Response(status_code=403)
        now = monotonic()
        self.sessions = {k: v for k, v in self.sessions.items() if v > now}
        sid = fingerprint(r.cookies.get(COOKIE, ""))
        if r.method == "POST":
            if r.headers.getlist("origin") != ["https://" + host]:
                return Response(status_code=403)
            if path == "/logout":
                self.sessions.pop(sid, None)
                out = RedirectResponse("/", 303)
                out.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
                audit.info("dashboard logout")
                return out
            if path == "/login":
                return await self.login(r, now, sid)
        if r.method != "GET":
            return Response(status_code=405)
        if path == "/style.css" or sid in self.sessions:
            return await call_next(r)
        if path == "/":
            return HTMLResponse(LOGIN.read_text().replace("<!--error-->", ""))
        return Response(status_code=401)

    async def login(self, r: Request, now: float, sid: str) -> Response:
        while self.attempts and now - self.attempts[0] >= 60:
            self.attempts.popleft()
        if len(self.attempts) >= 12:
            return Response(
                "Too many attempts. Retry in one minute.",
                429,
                headers={"Retry-After": "60"},
            )
        self.attempts.append(now)
        if r.headers.get("content-type") != "application/x-www-form-urlencoded":
            return Response(status_code=415)
        body = bytearray()
        async for chunk in r.stream():
            if len(body) + len(chunk) > 256:
                return Response(status_code=413)
            body.extend(chunk)
        try:
            values = parse_qs(
                body.decode("ascii"), max_num_fields=1, strict_parsing=True
            )
            key = values.get("key", [""])[0]
        except ValueError:
            key = ""
        if not re.fullmatch("[A-Za-z0-9_-]{43}", key) or not hmac.compare_digest(
            fingerprint(key), self.digest
        ):
            audit.warning("dashboard sign-in rejected")
            return HTMLResponse(
                LOGIN.read_text().replace(
                    "<!--error-->", '<p role="alert">Invalid access key.</p>'
                ),
                401,
            )
        self.sessions.pop(sid, None)
        if len(self.sessions) >= 8:
            self.sessions.pop(next(iter(self.sessions)))
        token = secrets.token_urlsafe(32)
        self.sessions[fingerprint(token)] = monotonic() + TTL
        out = RedirectResponse("/", 303)
        out.set_cookie(
            COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="strict"
        )
        audit.info("dashboard sign-in accepted")
        return out
