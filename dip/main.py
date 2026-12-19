import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import BoundedSemaphore
from uuid import UUID, uuid4

import sqlalchemy as sa
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from dip.adapters.base import Adapter, Capabilities, ProbeError, Status
from dip.adapters.postgres import Postgres
from dip.collector import Collector
from dip.config import database, validate_cloud
from dip.history import Freshness, freshness, router
from dip.insights import router as insights
from dip.monitoring import scrape
from dip.portal import Portal, settings
from dip.repository import ready, repository


class Health(BaseModel):
    multi_engine: bool = False
    targets: list[str] | None = None
    freshness: dict[str, Freshness] | None = None
    failure_count: int = 0
    last_failure: dict | None = None
    last_cleanup: datetime | None = None
    request_id: UUID
    ready: bool
    repository: Status
    target: Status
    capabilities: Capabilities | None


def create_app(
    adapter: Adapter | None = None,
    check: Callable[[], bool] | None = None,
    *,
    alias: str = "primary",
) -> FastAPI:
    v2 = os.getenv("DIP_V2") == "1"
    slots = BoundedSemaphore(3)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal adapter, check
        store = None
        if adapter is None and check is None:
            if any(
                os.getenv(k)
                for k in (
                    "TARGET_ADMIN_PASSWORD",
                    "STORE_ADMIN_PASSWORD",
                    "MIGRATOR_PASSWORD",
                    "DATABASE_URL",
                    "PGPASSWORD",
                    "WORKLOAD_PASSWORD",
                )
            ):
                raise ValueError(
                    "Operator credentials detected in API image. Verify Dockerfile.setup and service variables."
                )
            validate_cloud("observer", "runtime")
        if adapter is None:
            if alias == "mysql":
                from dip.adapters.mysql import MySQL

                adapter = MySQL()
            else:
                adapter = Postgres(database("observer"))
        if check is None:
            store = repository(database("runtime"))

            def check_store() -> bool:
                return ready(store)

            check = check_store
            app.state.store = store
            app.state.collector = Collector(adapter, store, alias)
            app.state.collector.thread.start()
        try:
            yield
        finally:
            if store is not None:
                app.state.collector.stop.set()
                app.state.collector.thread.join(timeout=12)
            adapter.close()
            if store is not None:
                store.dispose()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.state.alias = alias
    app.include_router(router)
    app.include_router(insights)
    cloud = bool(os.getenv("DIP_CLOUD") or os.getenv("RAILWAY_ENVIRONMENT_ID"))
    portal = settings(cloud)
    hosts = ["localhost", "127.0.0.1", "healthcheck.railway.app"]
    if portal:
        hosts.append(portal[0])
        app.add_middleware(Portal, host=portal[0], digest=portal[1])
    if not cloud and os.getenv("DIP_MONITORING") == "1":
        hosts.append("dip-scrape")
        app.add_api_route("/metrics", scrape, methods=["GET"], include_in_schema=False)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    assets = Path(__file__).with_name("static")
    if portal and not all(
        (assets / name).is_file()
        for name in ("index.html", "dashboard.js", "style.css")
    ):
        raise ValueError("Missing dashboard build")
    if (assets / "index.html").is_file() and (not cloud or portal):

        @app.get("/", include_in_schema=False)
        def dashboard() -> Response:
            if portal:
                return HTMLResponse(
                    (assets / "index.html")
                    .read_text()
                    .replace("<body>", '<body data-portal="true">')
                )
            return FileResponse(
                assets / "index.html",
                headers={
                    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
                    "Cache-Control": "no-store",
                },
            )

        @app.get("/dashboard.js", include_in_schema=False)
        def script() -> FileResponse:
            return FileResponse(
                assets / "dashboard.js", headers={"Cache-Control": "no-cache"}
            )

        @app.get("/style.css", include_in_schema=False)
        def stylesheet() -> FileResponse:
            return FileResponse(
                assets / "style.css", headers={"Cache-Control": "no-cache"}
            )

    @app.exception_handler(RequestValidationError)
    async def invalid_input(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": {"code": "invalid_input", "request_id": str(uuid4())}},
        )

    @app.get("/api/v1/live")
    async def live() -> dict[str, bool]:
        return {"live": True}

    @app.get("/api/v1/health", responses={503: {"model": Health}})
    @app.get("/api/v1/connectivity", responses={503: {"model": Health}})
    def health(request: Request, response: Response) -> Health:
        assert adapter and check
        request_id = uuid4()
        capabilities = None
        ages = None
        worker = getattr(app.state, "collector", None)
        source: Status = "unavailable"
        storage: Status = "unavailable"
        if slots.acquire(blocking=False):
            try:
                if check():
                    storage = "available"
                    if worker:
                        try:
                            ages = freshness(app.state.store, datetime.now(UTC), alias)
                        except sa.exc.SQLAlchemyError:
                            storage = "unavailable"
                try:
                    capabilities = adapter.probe()
                    source = capabilities.transactions
                except ProbeError as error:
                    source = error.reason
            finally:
                slots.release()
        ok = source == storage == "available"
        if ages and ages["transactions"].stale:
            ok = False
        if not ok:
            response.status_code = 503
            logging.getLogger(__name__).warning(
                "probe %s target=%s repository=%s", request_id, source, storage
            )
        response.headers["Cache-Control"] = "no-store"
        return Health(
            multi_engine=v2,
            targets=getattr(request.state, "targets", None),
            freshness=ages,
            failure_count=worker.failures if worker else 0,
            last_failure=worker.last_error if worker else None,
            last_cleanup=worker.last_cleanup if worker else None,
            request_id=request_id,
            ready=ok,
            repository=storage,
            target=source,
            capabilities=capabilities,
        )

    @app.get("/api/v1/ready")
    def readiness(request: Request, response: Response) -> dict[str, bool]:
        return {"ready": health(request, response).ready}

    return app


def workspace() -> FastAPI:
    primary = create_app()
    if os.getenv("DIP_V2") != "1":
        if os.getenv("DIP_V2") or Path("/run/dip-access").exists():
            raise ValueError("Invalid local workspace mode")
        return primary
    if os.getenv("DIP_CLOUD") or os.getenv("RAILWAY_ENVIRONMENT_ID"):
        raise ValueError("DIP_V2 is local only")
    mysql = create_app(alias="mysql")
    from dip.copilot import copilot
    from dip.plans import comparison
    from dip.users import Access

    for service in (primary, mysql):
        service.add_middleware(Access)
        service.add_api_route("/api/v1/copilot", copilot, methods=["GET"])

    mysql.add_api_route("/api/v1/plan", comparison, methods=["GET"])

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with (
            primary.router.lifespan_context(primary),
            mysql.router.lifespan_context(mysql),
        ):
            yield

    root = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    root.mount("/mysql", mysql)
    root.mount("/", primary)
    return root


app = workspace()
