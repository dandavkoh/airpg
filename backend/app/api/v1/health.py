from fastapi import APIRouter, Request

from app.application.health import HealthReport, health_report

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    summary="Service health",
    description="Always 200. `status` is `degraded` if the data dir is not writable or "
    "AI_PROVIDERS is invalid; `ai` is `unconfigured` without providers.",
)
def get_health(request: Request) -> HealthReport:
    return health_report(request.app.state.settings)
