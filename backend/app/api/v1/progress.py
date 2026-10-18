"""Progress of long generations (TI-14): `app/core/progress.py`."""

import asyncio
import contextlib
from collections.abc import AsyncIterator, Coroutine
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import StreamingResponse

from app.core.errors import AppError, ErrorCode, responses
from app.core.progress import ProgressEvent, ProgressHub
from app.domain.ids import ID_PATTERN

router = APIRouter(prefix="/progress", tags=["progress"])
IDLE_SECONDS = 15 * 60  # longer than the generation timeout of one AI call
CLIENT_CLOSED_REQUEST = 499  # nginx's status for a request the client gave up on


async def unless_disconnected[T](request: Request, work: Coroutine[Any, Any, T]) -> T:
    """Runs `work` and cancels it when the client goes away: aborting a long generation
    stops it instead of letting it finish unseen (TI-14). The body is read already, so the
    next message is the disconnect (`is_disconnected()` misses it behind the HTTP middleware)."""
    task = asyncio.create_task(work)
    gone = asyncio.ensure_future(request.receive())
    await asyncio.wait({task, gone}, return_when=asyncio.FIRST_COMPLETED)
    gone.cancel()
    if task.done() or gone.cancelled() or gone.result().get("type") != "http.disconnect":
        return await task
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    # nobody reads it; a response keeps the middleware from reporting a missing one
    raise AppError(ErrorCode.CANCELLED, CLIENT_CLOSED_REQUEST, "Cancelled", "the client left")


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
    responses={
        **responses(403),
        200: {
            "model": ProgressEvent,  # the `data` of each event
            "content": {"text/event-stream": {}},
        },
    },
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
