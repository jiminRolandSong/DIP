"""Machine-only HTTPS receiver. No sessions, v1 paths or forwarded trust."""

import asyncio
import os
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI, Request, Response

from dip.adapters.accounts import Receiver
from dip.config import database
from dip.ingest import receive
from dip.remote import destination
from dip.telemetry import HEARTBEAT, SAMPLES


def create_app() -> FastAPI:
    host, port = destination(os.environ["DIP_RECEIVER_ORIGIN"])
    authority = host if port == 443 else f"{host}:{port}"
    if os.getenv("DIP_CLOUD") != "1" or any(
        k in os.environ
        for k in (
            "TARGET_HOST",
            "OBSERVER_PASSWORD",
            "DIP_AGENT_TOKEN",
            "DATABASE_URL",
            "MIGRATOR_PASSWORD",
            "WORKSPACE_PASSWORD",
            "RUNTIME_PASSWORD",
            "STORE_ADMIN_PASSWORD",
            "TARGET_ADMIN_PASSWORD",
        )
    ):
        raise ValueError("isolated receiver credentials required")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        receiver = Receiver(database("receiver"))
        app.state.accounts = receiver
        try:
            yield
        finally:
            receiver.engine.dispose()

    app = FastAPI(openapi_url=None, lifespan=lifespan, redirect_slashes=False)
    slots = asyncio.Semaphore(16)

    @app.post(HEARTBEAT)
    @app.post(SAMPLES)
    async def accept(request: Request) -> Response:
        headers = request.headers
        if (
            request.scope["scheme"] != "https"
            or headers.getlist("host") != [authority]
            or any(k == "forwarded" or k.startswith("x-forwarded-") for k in headers)
        ):
            return Response(status_code=403)
        if slots.locked():
            return Response(status_code=503)
        try:
            async with slots, asyncio.timeout(6):
                return await receive(request)
        except (TimeoutError, sa.exc.SQLAlchemyError):
            return Response(status_code=503)

    return app
