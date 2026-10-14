"""Scripted AI gateway for offline tests (FP-117): answers and errors per purpose, in order.

Like the legacy completion cassette, an unexpected call fails loudly and `assert_consumed`
reports script entries that were never used.
"""

import base64
import json
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import nullcontext
from pathlib import Path

from pydantic import BaseModel

from app.ai import gateway
from app.ai.budget import Budget
from app.ai.gateway import (
    AIEmptyResponse,
    AIError,
    ImageRequest,
    ImageResult,
    Message,
    StructuredRequest,
    StructuredResult,
    TextDelta,
    TextRequest,
    TextResult,
    Usage,
    run_structured,
)

Entry = str | AIError


class FakeGateway:
    def __init__(self, script: Mapping[str, Sequence[Entry]], budget: Budget | None = None):
        self._script = {purpose: list(entries) for purpose, entries in script.items()}
        self._budget = budget
        self.requests: list[TextRequest] = []

    @classmethod
    def from_file(cls, path: Path) -> "FakeGateway":
        """JSON `{purpose: [{"text": "..."} | {"error": "AITimeout"}]}`."""
        raw: dict[str, list[dict[str, str]]] = json.loads(path.read_text(encoding="utf-8"))
        errors: dict[str, type[AIError]] = {
            name: value
            for name, value in vars(gateway).items()
            if isinstance(value, type) and issubclass(value, AIError)
        }
        return cls(
            {
                purpose: [
                    errors[e["error"]]("fake") if "error" in e else e["text"] for e in entries
                ]
                for purpose, entries in raw.items()
            }
        )

    def add(self, purpose: str, *entries: Entry) -> None:
        """More answers for `purpose`, e.g. built from the state a test reached."""
        self._script.setdefault(purpose, []).extend(entries)

    def _next(self, req: TextRequest) -> str:
        with self._budget.slot(req.purpose, req.turn_id) if self._budget else nullcontext():
            return self._pop(req)

    def _pop(self, req: TextRequest) -> str:
        self.requests.append(req)
        entries = self._script.get(req.purpose)
        if not entries:
            raise AssertionError(f"FakeGateway: no scripted answer left for {req.purpose!r}")
        entry = entries.pop(0)
        if isinstance(entry, AIError):
            raise entry
        if not entry.strip():
            raise AIEmptyResponse("fake: empty response")
        return entry

    def _result(self, text: str) -> TextResult:
        usage = Usage(prompt_tokens=None, completion_tokens=None, cost=None)
        return TextResult(
            text=text, provider="fake", model="fake", usage=usage, latency_ms=0, attempts=1
        )

    async def complete_text(self, req: TextRequest) -> TextResult:
        return self._result(self._next(req))

    async def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]:
        text = self._next(req)
        for i in range(0, len(text), 16):
            yield TextDelta(text[i : i + 16])
        yield self._result(text)

    async def complete_structured[T: BaseModel](
        self, req: StructuredRequest[T]
    ) -> StructuredResult[T]:
        return await run_structured(self.complete_text, req)

    @property
    def images_enabled(self) -> bool:
        return "image" in self._script

    async def generate_image(self, req: ImageRequest) -> ImageResult:
        """Scripted entries under `image` are base64 images."""
        text = self._next(TextRequest(purpose="image", messages=(Message("user", req.prompt),)))
        data = base64.b64decode(text)
        return ImageResult(data=data, provider="fake", model="fake", latency_ms=0)

    def assert_consumed(self) -> None:
        left = {purpose: len(entries) for purpose, entries in self._script.items() if entries}
        assert not left, f"FakeGateway: unused scripted answers {left}"
