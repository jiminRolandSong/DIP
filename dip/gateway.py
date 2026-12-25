"""Single synthetic installation, bounded live view, no database credentials."""

import asyncio
import hashlib
import hmac
import http.client
import ipaddress
import os
import re
import ssl
from collections import deque
from pathlib import Path
from time import monotonic, time

import uvicorn
from anyio import to_thread
from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from dip.origin import hostname
from dip.telemetry import HEARTBEAT, SAMPLES, Heartbeat, Sample

SECURITY = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=86400",
}


class Feed:
    """Only already accepted scalar measurements can enter this projection."""

    def __init__(self):
        self.beat = None
        self.points = deque(maxlen=40)

    def record(self, event: Heartbeat | Sample):
        if isinstance(event, Heartbeat):
            self.beat = max(self.beat or 0, event.observed)
        else:
            ok = event.status == "available" and event.activity == "available"
            self.points.append(
                (
                    event.observed,
                    event.active if ok else None,
                    event.waits if ok else None,
                )
            )

    def snapshot(self, now: int) -> dict:
        points = sorted(
            (p for p in self.points if p[0] > now - 600), key=lambda p: p[0]
        )
        return {
            "heartbeat": max(0, now - self.beat)
            if self.beat and self.beat > now - 600
            else None,
            "points": [[max(0, now - t), active, waits] for t, active, waits in points],
        }


def forward(path: str, body: bytes, auth: str, trust: ssl.SSLContext) -> int:
    conn = http.client.HTTPSConnection(
        "dip-receiver.railway.internal", 9443, context=trust, timeout=2
    )
    try:
        conn.request(
            "POST",
            path,
            body,
            {"Content-Type": "application/json", "Authorization": auth},
        )
        code = conn.getresponse().status
        return (
            code if code in {200, 201, 401, 409, 413, 415, 422, 428, 429, 503} else 502
        )
    except (OSError, http.client.HTTPException):
        return 502
    finally:
        conn.close()


def address(value: str) -> str:
    if "%" in value:
        raise ValueError("Scoped address")
    ip = ipaddress.ip_address(value)
    if ip.is_unspecified or ip.is_multicast:
        raise ValueError("Invalid unicast address")
    return str(getattr(ip, "ipv4_mapped", None) or ip)


def create_app(host: str, digest: str, trust: ssl.SSLContext, peers: str) -> Starlette:
    trusted = {address(item.strip()) for item in peers.split(",")}
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Expected the SHA-256 fingerprint of a synthetic installation")
    feed = Feed()
    reads, writes = deque(), deque()
    slots = asyncio.Semaphore(8)
    assets = {
        path: (Path(__file__).parent / "live" / file).read_bytes()
        for path, file in [
            ("/", "index.html"),
            ("/live.css", "live.css"),
            ("/live.js", "live.js"),
        ]
    }

    async def handle(request: Request) -> Response:
        h = request.headers
        sources = h.getlist("x-forwarded-for")
        if not request.client or len(sources) != 1 or "forwarded" in h:
            return Response(status_code=403)
        try:
            if address(request.client.host) not in trusted:
                return Response(status_code=403)
            source = address(sources[0])
        except ValueError:
            return Response(status_code=403)
        path = request.scope["path"]
        if h.getlist("host") != [host] or h.getlist("x-forwarded-proto") != ["https"]:
            return Response(status_code=403)
        if request.scope["raw_path"] != path.encode() or request.scope["query_string"]:
            return Response(status_code=404)
        post = request.method == "POST"
        bucket = writes if post else reads
        now = monotonic()
        while bucket and bucket[0][0] <= now - 1:
            bucket.popleft()
        if len(bucket) >= (12 if post else 40) or sum(
            ip == source for _, ip in bucket
        ) >= (8 if post else 16):
            return Response(status_code=429)
        bucket.append((now, source))
        if not post:
            if path == "/live.json":
                return JSONResponse(feed.snapshot(int(time())), headers=SECURITY)
            mime = {
                "/": "text/html",
                "/live.css": "text/css",
                "/live.js": "text/javascript",
            }
            return Response(assets[path], media_type=mime[path], headers=SECURITY)

        auth = h.getlist("authorization")
        if (
            "cookie" in h
            or "origin" in h
            or len(auth) != 1
            or not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth[0])
            or not hmac.compare_digest(
                hashlib.sha256(auth[0][7:].encode()).hexdigest(), digest
            )
        ):
            return Response(status_code=401)
        if h.getlist("content-type") != ["application/json"] or "content-encoding" in h:
            return Response(status_code=415)
        if slots.locked():
            return Response(status_code=503)
        try:
            async with slots, asyncio.timeout(5):
                data = bytearray()
                async for chunk in request.stream():
                    if len(data) + len(chunk) > (2048 if path == HEARTBEAT else 20480):
                        return Response(status_code=413)
                    data.extend(chunk)
                event = (
                    Heartbeat if path == HEARTBEAT else Sample
                ).model_validate_json(data)
                status = await to_thread.run_sync(
                    forward, path, bytes(data), auth[0], trust
                )
                if status == 201:
                    feed.record(event)
                return Response(status_code=status)
        except ValidationError:
            return Response(status_code=422)
        except (TimeoutError, ClientDisconnect):
            return Response(status_code=503)

    app = Starlette(
        routes=[
            *(Route(path, handle, methods=["GET"]) for path in (*assets, "/live.json")),
            *(Route(path, handle, methods=["POST"]) for path in (HEARTBEAT, SAMPLES)),
        ]
    )
    app.router.redirect_slashes = False
    return app


def main() -> None:
    env = os.environ
    host = hostname(env["RAILWAY_PUBLIC_DOMAIN"])
    ca = env["DIP_RECEIVER_CA_PEM"]
    if (
        env.get("RAILWAY_ENVIRONMENT_NAME") != "staging"
        or env.get("RAILWAY_SERVICE_NAME") != "dip-gateway"
        or not host.endswith(".up.railway.app")
        or "PRIVATE KEY" in ca
        or any(
            k.endswith("_PASSWORD")
            or k
            in {
                "DATABASE_URL",
                "DIP_AGENT_TOKEN",
                "DIP_RECEIVER_KEY_PEM",
                "RAILWAY_TCP_PROXY_DOMAIN",
                "RAILWAY_TOKEN",
                "RAILWAY_API_TOKEN",
                "SUPABASE_SERVICE_ROLE_KEY",
                "STORE_HOST",
                "TARGET_HOST",
                "PGPASSWORD",
            }
            for k in env
        )
    ):
        raise ValueError("Expected an isolated staging gateway")
    trust = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    trust.load_verify_locations(cadata=ca)
    app = create_app(host, env["DIP_DEMO_SHA256"], trust, env["DIP_EDGE_PEERS"])
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(env["PORT"]),
        proxy_headers=False,
        access_log=False,
        server_header=False,
        ws="none",
        limit_concurrency=64,
        timeout_keep_alive=4,
    )


if __name__ == "__main__":
    main()
