"""Error codes and RFC 9457 Problem Details responses (architecture §9.1)."""

import logging
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """Stable error codes. Add new ones, never rename."""

    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    ORIGIN_NOT_ALLOWED = "origin_not_allowed"
    HTTP_ERROR = "http_error"
    CONFLICT = "conflict"
    PENDING_CHOICE = "pending_choice"
    INVALID_ACTION = "invalid_action"
    AI_UNAVAILABLE = "ai_unavailable"
    AI_INVALID_OUTPUT = "ai_invalid_output"
    AI_RATE_LIMITED = "ai_rate_limited"
    CAMPAIGN_CORRUPT = "campaign_corrupt"
    BUDGET_EXCEEDED = "budget_exceeded"
    INTERNAL_ERROR = "internal_error"
    GAME_MASTER_REQUIRED = "game_master_mode_required"
    UPLOAD_TOO_LARGE = "upload_too_large"
    UNSUPPORTED_MEDIA = "unsupported_media"
    IMAGES_DISABLED = "images_disabled"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    CANCELLED = "cancelled"


_HTTP_CODES = {404: ErrorCode.NOT_FOUND, 405: ErrorCode.METHOD_NOT_ALLOWED}


class AppError(Exception):
    """Base for domain and application errors; mapped to Problem Details."""

    def __init__(
        self,
        code: ErrorCode,
        status: int,
        title: str,
        detail: str | None = None,
        field_errors: list[dict[str, object]] | None = None,
    ):
        super().__init__(title)
        self.code, self.status, self.title, self.detail = code, status, title, detail
        self.field_errors = field_errors  # the 422 `errors`: loc, msg, type


def problem(
    request: Request,
    status: int,
    code: ErrorCode,
    title: str,
    detail: str | None = None,
    errors: list[dict[str, object]] | None = None,
) -> JSONResponse:
    body: dict[str, object] = {
        "type": "about:blank",
        "title": title,
        "status": status,
        "code": code,
    }
    if detail:
        body["detail"] = detail
    if errors is not None:
        body["errors"] = errors
    body["request_id"] = getattr(request.state, "request_id", None)
    return JSONResponse(body, status_code=status, media_type="application/problem+json")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        return problem(request, exc.status, exc.code, exc.title, exc.detail, exc.field_errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        title = HTTPStatus(exc.status_code).phrase
        code = _HTTP_CODES.get(exc.status_code, ErrorCode.HTTP_ERROR)
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail != title else None
        return problem(request, exc.status_code, code, title, detail)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Only loc, msg and type (for translation): echoing the input could leak secrets.
        errors: list[dict[str, object]] = [
            {"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()
        ]
        return problem(request, 422, ErrorCode.VALIDATION_ERROR, "Validation failed", errors=errors)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        log.error("unhandled_error", exc_info=exc, extra={"request_id": request_id})
        return problem(request, 500, ErrorCode.INTERNAL_ERROR, "Internal Server Error")


class Problem(BaseModel):
    """RFC 9457 Problem Details as returned by every error (architecture §9.1)."""

    type: str = "about:blank"
    title: str
    status: int
    code: ErrorCode
    detail: str | None = None
    errors: list[dict[str, object]] | None = None
    request_id: str | None = None


_DESCRIPTIONS = {
    403: "Origin not allowed (`origin_not_allowed`) or the game master mode is off "
    "(`game_master_mode_required`).",
    404: "Not found (`not_found`).",
    409: "Conflict (`conflict`): exists, busy, or read-only.",
    422: "Validation failed (`validation_error`) or the action breaks a rule (`invalid_action`).",
    413: "The upload (`upload_too_large`) or the request body (`payload_too_large`) is too large.",
    415: "Not an accepted image (`unsupported_media`).",
    429: "Call budget or provider rate limit (`budget_exceeded`, `ai_rate_limited`).",
    500: "Unexpected error or corrupt campaign data (`internal_error`, `campaign_corrupt`).",
    502: "The AI answered with unusable output (`ai_invalid_output`).",
    503: "No AI provider configured or reachable (`ai_unavailable`), or no image provider "
    "(`images_disabled`).",
}


def responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` for the given error statuses."""
    return {s: {"model": Problem, "description": _DESCRIPTIONS[s]} for s in statuses}
