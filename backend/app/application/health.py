"""Service health report."""

import os
from typing import Literal

from pydantic import BaseModel

from app import VERSION
from app.ai.providers import AIStatus, ai_status, parse_providers
from app.core.settings import Settings


class HealthReport(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    data_dir_writable: bool
    ai: AIStatus


def health_report(settings: Settings) -> HealthReport:
    writable = settings.data_dir.is_dir() and os.access(settings.data_dir, os.W_OK)
    ai, _ = ai_status(settings.ai_providers, settings.ai_routes)
    ok = writable and ai != "misconfigured"
    return HealthReport(
        status="ok" if ok else "degraded", version=VERSION, data_dir_writable=writable, ai=ai
    )


class AIProviderInfo(BaseModel):
    name: str
    model: str


class AIHealth(BaseModel):
    status: AIStatus
    providers: list[AIProviderInfo]
    routes: dict[str, str | None]
    errors: list[str]


def ai_health(settings: Settings) -> AIHealth:
    """Configuration only: no provider is called, no key or api_base is returned."""
    status, errors = ai_status(settings.ai_providers, settings.ai_routes)
    providers = [] if errors else parse_providers(settings.ai_providers)
    return AIHealth(
        status=status,
        providers=[AIProviderInfo(name=p.name, model=p.model) for p in providers],
        routes=settings.ai_routes,
        errors=errors,
    )
