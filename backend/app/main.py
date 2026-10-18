"""App factory: wiring of settings, logging, error handling, middleware and routers."""

import logging
import time
from collections.abc import Awaitable, Callable
from functools import cache
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from pydantic import ValidationError

from app import VERSION
from app.ai.budget import Budget
from app.ai.gateway import AIGateway, LiteLLMGateway
from app.ai.providers import ai_status, parse_providers, route_errors, secret_keys
from app.api.v1 import admin, ai, campaigns, health, images, progress, story, turns, world_profiles
from app.application.campaign_service import CampaignService, invalid
from app.application.images import ImageService
from app.application.turn_service import TurnService
from app.core.errors import ErrorCode, install_error_handlers, problem
from app.core.logging import configure_logging, register_secret, request_id_var
from app.core.progress import ProgressHub
from app.core.settings import Settings
from app.domain.errors import RuleViolation
from app.persistence.images import ImageStore
from app.persistence.repository import JsonCampaignRepository, SettingsRepository

log = logging.getLogger(__name__)

_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


MAX_BODY_BYTES = 16 * 1024 * 1024  # B8 review: large lorebook imports fit, uploads cap at 10 MiB


def build_gateway(settings: Settings, budget: Budget) -> AIGateway | None:
    """The LiteLLM gateway, or None while AI_PROVIDERS is empty or invalid (AI routes then
    answer 503 `ai_unavailable`; the rest of the API works)."""
    try:
        providers = parse_providers(settings.ai_providers)
    except ValidationError:
        return None
    if not providers or route_errors(providers, settings.ai_routes):
        return None
    return LiteLLMGateway(
        providers,
        settings.ai_routes,
        timeout=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
        budget=budget,
        debug_dir=settings.data_dir / "debug" if settings.ai_debug_log_prompts else None,
        default_max_tokens=settings.ai_max_tokens,
    )


def create_app(
    settings: Settings | None = None,
    *,
    gateway: AIGateway | None = None,
    budget: Budget | None = None,
) -> FastAPI:
    """`gateway`/`budget` replace the configured ones (tests use FakeGateway)."""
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
    app.state.budget = budget or Budget(
        settings.ai_max_calls_per_turn, settings.ai_background_enabled
    )
    app.state.campaigns = CampaignService(
        JsonCampaignRepository(settings.data_dir),
        SettingsRepository(settings.data_dir),
        # Built on first AI use: LiteLLM may contact a self-hosted server while constructing.
        (lambda: gateway) if gateway else cache(lambda: build_gateway(settings, app.state.budget)),
        generation_timeout=settings.ai_generation_timeout_seconds,
    )
    app.state.turns = TurnService(
        app.state.campaigns,
        app.state.budget.end_turn,
        background=app.state.budget.background_enabled,
        max_calls=app.state.budget.max_calls_per_turn,
    )
    app.state.images = ImageService(app.state.campaigns, ImageStore(settings.data_dir))
    app.state.progress = ProgressHub()
    install_error_handlers(app)

    @app.exception_handler(RuleViolation)
    async def _rule_violation(request: Request, exc: RuleViolation) -> Response:
        error = invalid(exc)
        return problem(
            request, error.status, error.code, error.title, error.detail, error.field_errors
        )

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
            # The turn event stream is checked too (backend/AGENTS.md §9).
            guarded = request.method not in _SAFE_METHODS or request.url.path.endswith("/events")
            length = request.headers.get("content-length", "")
            if guarded and origin is not None and origin not in settings.allowed_origins:
                response: Response = problem(
                    request, 403, ErrorCode.ORIGIN_NOT_ALLOWED, "Origin not allowed"
                )
            elif length.isdigit() and int(length) > MAX_BODY_BYTES:
                # ponytail: declared length only; a chunked body without it is read whole,
                # cap the reverse proxy too (phase I) if that matters
                response = problem(
                    request, 413, ErrorCode.PAYLOAD_TOO_LARGE, "Request body too large"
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
    app.include_router(world_profiles.router, prefix="/api/v1")
    app.include_router(campaigns.router, prefix="/api/v1")
    app.include_router(turns.router, prefix="/api/v1")
    app.include_router(admin.router, prefix="/api/v1")
    app.include_router(story.router, prefix="/api/v1")
    app.include_router(images.router, prefix="/api/v1")
    app.include_router(progress.router, prefix="/api/v1")
    return app


app = create_app()
