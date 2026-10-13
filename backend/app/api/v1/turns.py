from typing import Annotated

from fastapi import APIRouter, Depends, Path, Request, status
from fastapi.responses import StreamingResponse

from app.application.turn_service import TurnRecord, TurnRequest, TurnService
from app.core.errors import responses
from app.domain.ids import ID_PATTERN

router = APIRouter(prefix="/campaigns/{campaign_id}/turns", tags=["turns"])


def turns(request: Request) -> TurnService:
    service: TurnService = request.app.state.turns
    return service


Service = Annotated[TurnService, Depends(turns)]
CampaignId = Annotated[str, Path(pattern=ID_PATTERN)]
TurnId = Annotated[str, Path(pattern=ID_PATTERN)]


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Play a turn",
    description="Free-text action (FP-001). Starts the turn and returns it with status "
    "`running`; follow it via `GET …/events` (SSE) or poll `GET …/turns/{turn_id}`. "
    "Repeating a `client_turn_id` returns that turn instead of playing again. A normal turn "
    "makes three AI calls (interpret, narrate, extract); a rejected action one (FP-002).",
    responses=responses(404, 409, 422),
)
async def start_turn(service: Service, campaign_id: CampaignId, request: TurnRequest) -> TurnRecord:
    return await service.start(campaign_id, request)


@router.get(
    "/{turn_id}",
    summary="Get a turn",
    description="The turn log entry: intent, roll, narration, applied and rejected changes, "
    "AI call metadata, or the error of a failed turn. This is the truth after a reconnect.",
    responses=responses(404),
)
def get_turn(service: Service, campaign_id: CampaignId, turn_id: TurnId) -> TurnRecord:
    return service.get(campaign_id, turn_id)


@router.get(
    "/{turn_id}/events",
    summary="Turn events (SSE)",
    description="`text/event-stream` with `status` {phase}, `roll` {check, die, total, dc, "
    "outcome}, `narration_delta` {text}, then `turn_completed` {turn} or `turn_failed` "
    "{code, title}. Earlier events are replayed; a finished turn sends its final event only. "
    "A heartbeat comment every 15 s.",
    response_class=StreamingResponse,
    responses={**responses(403, 404), 200: {"content": {"text/event-stream": {}}}},
)
async def turn_events(
    service: Service, campaign_id: CampaignId, turn_id: TurnId
) -> StreamingResponse:
    service.get(campaign_id, turn_id)  # 404 before the stream starts
    return StreamingResponse(
        service.events(campaign_id, turn_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
