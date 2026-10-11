"""Service health report."""

import os
from typing import Literal

from pydantic import BaseModel

from app import VERSION
from app.ai.providers import AIStatus, ai_status
from app.core.settings import Settings


class HealthReport(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    data_dir_writable: bool
    ai: AIStatus


def health_report(settings: Settings) -> HealthReport:
    writable = settings.data_dir.is_dir() and os.access(settings.data_dir, os.W_OK)
    ai, _ = ai_status(settings.ai_providers)
    ok = writable and ai != "misconfigured"
    return HealthReport(
        status="ok" if ok else "degraded", version=VERSION, data_dir_writable=writable, ai=ai
    )
