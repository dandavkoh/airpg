"""Progress of long generations (TI-14, B8-10). Legacy showed none; with slow models a new
game takes minutes. A request that generates names a `progress_id`; `track` makes every
`report` inside it (generation steps, characters received from a streaming provider) an event
of that channel. Clients follow `GET /api/v1/progress/{id}/events`, replayed and live, until
`done` or `failed`. Not resumable: a failed new game leaves nothing behind to resume.
"""

import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel

KEEP_CHANNELS = 50


class ProgressEvent(BaseModel):
    step: Literal["factions", "region", "kit", "location", "intro", "receiving", "done", "failed"]
    name: str = ""  # the place being generated (world data, campaign language)
    chars: int = 0  # characters received of the current answer ("receiving")


class _Channel:
    def __init__(self) -> None:
        self.events: list[ProgressEvent] = []
        self.changed = asyncio.Event()

    def add(self, event: ProgressEvent) -> None:
        self.events.append(event)
        self.changed.set()

    @property
    def ended(self) -> bool:
        return bool(self.events) and self.events[-1].step in ("done", "failed")


_current: ContextVar[_Channel | None] = ContextVar("progress", default=None)


def report(step: str, name: str = "", chars: int = 0) -> None:
    """No-op outside `ProgressHub.track`."""
    channel = _current.get()
    if channel is not None:
        channel.add(ProgressEvent.model_validate({"step": step, "name": name, "chars": chars}))


class ProgressHub:
    def __init__(self) -> None:
        self.channels: dict[str, _Channel] = {}

    def _channel(self, progress_id: str) -> _Channel:
        if progress_id not in self.channels:
            for old in list(self.channels)[: max(0, len(self.channels) - KEEP_CHANNELS + 1)]:
                del self.channels[old]
            self.channels[progress_id] = _Channel()
        return self.channels[progress_id]

    @contextmanager
    def track(self, progress_id: str | None) -> Iterator[None]:
        if progress_id is None:
            yield
            return
        channel = self._channel(progress_id)
        token = _current.set(channel)
        try:
            yield
        except BaseException:
            channel.add(ProgressEvent(step="failed"))
            raise
        else:
            channel.add(ProgressEvent(step="done"))
        finally:
            _current.reset(token)

    async def follow(self, progress_id: str, idle_seconds: float) -> AsyncIterator[ProgressEvent]:
        """Every event so far, then new ones; ends with the last step or after
        `idle_seconds` without news."""
        channel, seen = self._channel(progress_id), 0
        while True:
            channel.changed.clear()
            while seen < len(channel.events):
                yield channel.events[seen]
                seen += 1
            if channel.ended:
                return
            try:
                await asyncio.wait_for(channel.changed.wait(), idle_seconds)
            except TimeoutError:
                return
