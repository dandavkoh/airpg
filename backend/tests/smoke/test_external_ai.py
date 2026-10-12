"""External AI smoke tests (roadmap B4, architecture §7.7): real provider calls.

Run only on purpose and with approval (AGENTS.md §2):

    RUN_EXTERNAL_AI_TESTS=1 uv run pytest -m external_ai -s

The switch is read from the process environment only, never from `.env`, so the normal suite
stays offline. Each test prints `SMOKE ...` lines (latency, tokens) for docs/ai-provider-notes.md.
About 25 calls in total; the per-call pause keeps under free-tier rate limits.
"""

import asyncio
import os
import re
from collections.abc import Iterator
from typing import Literal

import pytest
from pydantic import BaseModel, ConfigDict

from app.ai.gateway import (
    AIError,
    LiteLLMGateway,
    Message,
    StructuredRequest,
    TextDelta,
    TextRequest,
    TextResult,
)
from app.ai.prompts import render
from app.ai.providers import parse_providers
from app.ai.schemas.intent import Intent
from app.core.settings import Settings

pytestmark = [
    pytest.mark.external_ai,
    pytest.mark.anyio,
    pytest.mark.skipif(
        os.environ.get("RUN_EXTERNAL_AI_TESTS") != "1",
        reason="external AI calls need RUN_EXTERNAL_AI_TESTS=1 and approval (AGENTS.md §2)",
    ),
]
PAUSE_SECONDS = 4  # ponytail: fixed pacing, read Retry-After if limits bite


@pytest.fixture(scope="module")
def gateway() -> Iterator[LiteLLMGateway]:
    settings = Settings()
    providers = parse_providers(settings.ai_providers)
    if not providers:
        pytest.skip("no provider configured in AI_PROVIDERS")
    yield LiteLLMGateway(
        providers[:1],  # the test model itself, no fallback
        {},
        timeout=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
    )


def report(name: str, r: TextResult, **extra: object) -> None:
    usage = r.usage
    fields = {
        "model": r.model,
        "latency_ms": r.latency_ms,
        "attempts": r.attempts,
        "prompt_tokens": usage and usage.prompt_tokens,
        "completion_tokens": usage and usage.completion_tokens,
        **extra,
    }
    print(f"SMOKE {name} " + " ".join(f"{k}={v}" for k, v in fields.items()))


def ask(text: str, **kw: object) -> TextRequest:
    return TextRequest(purpose="smoke", messages=(Message("user", text),), **kw)  # type: ignore[arg-type]


async def test_text_reply(gateway: LiteLLMGateway) -> None:
    r = await gateway.complete_text(ask("Reply with the single word: pong", max_tokens=4000))
    report("text", r, reply=r.text.strip()[:40])
    assert "pong" in r.text.lower()


class Weather(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["clear", "rain", "snow", "fog"]
    minutes: int
    summary: str


async def _structured_series(gateway: LiteLLMGateway, n: int, response_format: bool) -> None:
    provider = gateway._providers[0].name
    await gateway._supports_schema(gateway._providers[0])  # probe first, then override
    reported = gateway._schema_support[provider]
    gateway._schema_support[provider] = response_format
    first_try = repaired = failed = 0
    try:
        for i in range(n):
            req = StructuredRequest(
                purpose="smoke",
                messages=(
                    Message(
                        "user",
                        f"Scene {i}: a rainy evening that lasts two and a half hours. "
                        "Describe the weather.",
                    ),
                ),
                schema=Weather,
                max_tokens=4000,
            )
            try:
                res = await gateway.complete_structured(req)
            except AIError as exc:
                failed += 1
                print(f"SMOKE structured_fail response_format={response_format} error={exc.code}")
            else:
                first_try += res.format_attempts == 1
                repaired += res.format_attempts > 1
                report(
                    f"structured[{i}]",
                    res.result,
                    response_format=response_format,
                    format_attempts=res.format_attempts,
                    value=res.value.model_dump(exclude={"summary"}),
                )
            await asyncio.sleep(PAUSE_SECONDS)
    finally:
        gateway._schema_support[provider] = reported
    print(
        f"SMOKE structured_summary response_format={response_format} litellm_supports="
        f"{reported} n={n} first_try={first_try} repaired={repaired} failed={failed}"
    )
    assert failed == 0


async def test_structured_without_response_format(gateway: LiteLLMGateway) -> None:
    await _structured_series(gateway, 10, response_format=False)


async def test_structured_with_response_format(gateway: LiteLLMGateway) -> None:
    await _structured_series(gateway, 5, response_format=True)


async def test_streaming(gateway: LiteLLMGateway) -> None:
    deltas: list[str] = []
    final: TextResult | None = None
    async for item in gateway.stream_text(ask("Count from 1 to 20, separated by spaces.")):
        if isinstance(item, TextDelta):
            deltas.append(item.text)
        else:
            final = item
    assert final is not None
    report("stream", final, deltas=len(deltas))
    assert len(deltas) > 1 and "".join(deltas) in final.text and "20" in final.text


async def test_context_window(gateway: LiteLLMGateway) -> None:
    """A code word at the start of a growing filler; stops at the first failing size."""
    line = "The caravan moved slowly along the dusty road past fields and old stone walls. "
    for target in (8_000, 16_000, 32_000):
        filler = line * (target // 16)  # ~16 tokens per line
        prompt = f"The code word is AMBERFOX.\n\n{filler}\n\nWhat is the code word? One word."
        try:
            r = await gateway.complete_text(ask(prompt, max_tokens=4000))
        except AIError as exc:
            print(f"SMOKE context target={target} error={exc.code} detail={exc.detail}")
            pytest.fail(f"context {target}: {exc.code}")
        report(f"context[{target}]", r, reply=r.text.strip()[:40])
        assert "AMBERFOX" in r.text.upper()
        await asyncio.sleep(PAUSE_SECONDS)


GERMAN_WORDS = re.compile(r"\b(und|der|die|das|nicht|sie|mit|ein|eine|ist)\b", re.IGNORECASE)


async def test_turn_in_german(gateway: LiteLLMGateway) -> None:
    """Campaign language de: narration in German, structured fields canonical (§7.6)."""
    system = render("system.j2", genre="Low fantasy", tone="Grim", language="de", banned_tropes=[])
    base = {
        "preamble": "Eine Solo-Kampagne.",
        "game_state": "Ort: Taverne „Zum rostigen Anker“, 9:00 Uhr morgens. Anwesend: Wirt Tom.",
        "character_name": "Mara",
    }
    action = "Ich setze mich in die Ecke und warte bis Mittag."
    intent_prompt = render(
        "base_context.j2",
        task="tasks/intent.j2",
        present=["Wirt Tom"],
        action=action,
        currency="12 Silber",
        skills=["Schlösser öffnen", "Heimlichkeit", "Überreden"],
        **base,
    )
    res = await gateway.complete_structured(
        StructuredRequest(
            purpose="smoke",
            system=system,
            messages=(Message("user", intent_prompt),),
            schema=Intent,
            max_tokens=4000,
        )
    )
    intent = res.value  # strict validation already enforced int minutes and English enums
    report(
        "turn_de_intent",
        res.result,
        format_attempts=res.format_attempts,
        type=intent.type,
        minutes=intent.minutes,
        reason=intent.reason[:60],
    )
    assert 150 <= intent.minutes <= 210  # 9:00 → 12:00

    await asyncio.sleep(PAUSE_SECONDS)
    narration_prompt = render(
        "base_context.j2",
        task="tasks/narration.j2",
        action=action,
        outcome="success",
        writing_style_notes="Kurze Sätze.",
        mystery_capacity_full=False,
        **base,
    )
    r = await gateway.complete_text(
        TextRequest(
            purpose="smoke",
            system=system,
            messages=(Message("user", narration_prompt),),
            max_tokens=4000,
        )
    )
    german = len(GERMAN_WORDS.findall(r.text))
    report("turn_de_narration", r, german_words=german, start=r.text.strip()[:80])
    assert german >= 5
