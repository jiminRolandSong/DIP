import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from fastapi import FastAPI, Response
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from dip.adapters.base import Adapter, Capabilities, ProbeError, Status
from dip.adapters.postgres import Postgres
from dip.config import database
from dip.repository import ready, repository


class Health(BaseModel):
    request_id: UUID
    ready: bool
    repository: Status
    target: Status
    capabilities: Capabilities | None


def create_app(
    adapter: Adapter | None = None, check: Callable[[], bool] | None = None
) -> FastAPI:
    slots = BoundedSemaphore(3)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal adapter, check
        store = None
        if adapter is None:
            adapter = Postgres(database("observer"))
        if check is None:
            store = repository(database("runtime"))

            def check_store() -> bool:
                return ready(store)

            check = check_store
        try:
            yield
        finally:
            adapter.close()
            if store is not None:
                store.dispose()

    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
    )
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["localhost", "127.0.0.1", "healthcheck.railway.app"],
    )

    @app.get("/api/v1/live")
    async def live() -> dict[str, bool]:
        return {"live": True}

    @app.get("/api/v1/health", responses={503: {"model": Health}})
    @app.get("/api/v1/connectivity", responses={503: {"model": Health}})
    def health(response: Response) -> Health:
        assert adapter and check
        request_id = uuid4()
        capabilities = None
        source: Status = "unavailable"
        storage: Status = "unavailable"
        if slots.acquire(blocking=False):
            try:
                if check():
                    storage = "available"
                try:
                    capabilities = adapter.probe()
                    source = capabilities.transactions
                except ProbeError as error:
                    source = error.reason
            finally:
                slots.release()
        ok = source == storage == "available"
        if not ok:
            response.status_code = 503
            logging.getLogger(__name__).warning(
                "probe %s target=%s repository=%s", request_id, source, storage
            )
        response.headers["Cache-Control"] = "no-store"
        return Health(
            request_id=request_id,
            ready=ok,
            repository=storage,
            target=source,
            capabilities=capabilities,
        )

    return app


app = create_app()
