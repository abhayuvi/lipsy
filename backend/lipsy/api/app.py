"""FastAPI application factory. Serves the JSON API and the built React UI."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..config import Settings, load_settings
from ..logging_setup import log, setup_logging
from ..pipeline.orchestrator import Orchestrator
from ..pipeline.store import JobStore
from ..pipeline.worker import Worker
from .routes import router

logger = logging.getLogger("lipsy.api")
LOCAL_HOSTS = ["localhost", "127.0.0.1", "testserver"]


def create_app(settings: Settings | None = None, start_worker: bool = True) -> FastAPI:
    settings = settings or load_settings()
    setup_logging(settings.jobs_dir / "_server", "server")
    store = JobStore(settings.jobs_dir)
    worker = Worker(Orchestrator(store, settings))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if start_worker:
            worker.start()
        log(logger, "server ready", jobs_dir=str(settings.jobs_dir))
        yield
        if start_worker:
            worker.stop()

    app = FastAPI(title="lipsy", version="0.1.0", lifespan=lifespan)
    app.state.settings, app.state.store, app.state.worker = settings, store, worker

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next):
        # There is no login, so refuse writes sent by other websites in the user's browser.
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin and (
            urlsplit(origin).hostname not in LOCAL_HOSTS
        ):
            return JSONResponse({"detail": "Cross-origin request refused"}, status_code=403)
        started = time.perf_counter()
        response = await call_next(request)
        log(logger, "request", level=logging.DEBUG if request.method == "GET" else logging.INFO,
            method=request.method, path=request.url.path, status=response.status_code,
            ms=round((time.perf_counter() - started) * 1000, 1))
        return response

    # Blocks DNS-rebinding attacks against the local server.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    app.include_router(router, prefix="/api")
    if settings.frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="ui")
    return app
