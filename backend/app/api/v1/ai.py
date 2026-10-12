from fastapi import APIRouter, Request

from app.application.health import AIHealth, ai_health

router = APIRouter(tags=["ai"])


@router.get(
    "/ai/health",
    summary="AI configuration status",
    description="Always 200, never calls a provider. Lists provider names, models and routes; "
    "`errors` holds field paths of invalid settings. Keys and api_base are never returned.",
)
def get_ai_health(request: Request) -> AIHealth:
    return ai_health(request.app.state.settings)
