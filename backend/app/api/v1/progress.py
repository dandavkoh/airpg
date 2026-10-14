"""Progress of long generations (TI-14): `app/core/progress.py`."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import StreamingResponse

from app.core.errors import responses
from app.core.progress import ProgressHub
from app.domain.ids import ID_PATTERN

router = APIRouter(prefix="/progress", tags=["progress"])
IDLE_SECONDS = 15 * 60  # longer than the generation timeout of one AI call


def hub(request: Request) -> ProgressHub:
    found: ProgressHub = request.app.state.progress
    return found


Hub = Annotated[ProgressHub, Depends(hub)]
ProgressId = Annotated[
    str | None,
    Query(
        pattern=ID_PATTERN,
        description="Chosen by the client; follow `GET /progress/{progress_id}/events` (TI-14).",
    ),
]


@router.get(
    "/{progress_id}/events",
    summary="Generation progress (SSE)",
    description="TI-14: `progress` events {step, name, chars} of the request that was sent "
    "with this `progress_id` (new game, move into unexplored land): `region`, `location`, "
    "`intro`, `receiving` (characters of a streaming answer), then `done` or `failed`. "
    "Earlier events are replayed; may be opened before the request starts.",
    response_class=StreamingResponse,
    responses={**responses(403), 200: {"content": {"text/event-stream": {}}}},
)
async def progress_events(
    progress: Hub, progress_id: Annotated[str, Path(pattern=ID_PATTERN)]
) -> StreamingResponse:
    async def stream() -> AsyncIterator[str]:
        async for event in progress.follow(progress_id, IDLE_SECONDS):
            yield f"event: progress\ndata: {event.model_dump_json()}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
