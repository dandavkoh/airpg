"""App factory: wiring of settings, logging, error handling, middleware and routers."""

import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request, Response

from app import VERSION
from app.ai.providers import ai_status, secret_keys
from app.api.v1 import ai, health
from app.core.errors import ErrorCode, install_error_handlers, problem
from app.core.logging import configure_logging, register_secret, request_id_var
from app.core.settings import Settings

log = logging.getLogger(__name__)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or Settings()

    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        extra = {"data_dir": str(settings.data_dir), "error": str(exc)}
        log.warning("data_dir_unavailable", extra=extra)
    for key in secret_keys(settings.ai_providers):
        register_secret(key)
    status, paths = ai_status(settings.ai_providers, settings.ai_routes)
    if status == "misconfigured":
        log.warning("ai_providers_invalid", extra={"fields": paths})

    app = FastAPI(
        title="AI RPG",
        version=VERSION,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    install_error_handlers(app)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid4().hex
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        status_code = 500
        try:
            origin = request.headers.get("origin")
            # Browsers always send Origin on cross-site mutations; non-browser clients may omit it.
            if (
                request.method not in _SAFE_METHODS
                and origin is not None
                and origin not in settings.allowed_origins
            ):
                response: Response = problem(
                    request, 403, ErrorCode.ORIGIN_NOT_ALLOWED, "Origin not allowed"
                )
            else:
                response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                },
            )
            request_id_var.reset(token)

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(ai.router, prefix="/api/v1")
    return app


app = create_app()
