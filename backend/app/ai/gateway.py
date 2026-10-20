"""AI gateway (architecture §7.2, §7.3): the only module that talks to LiteLLM.

LiteLLM exceptions never leave this module; callers see the `AIError` hierarchy.
"""

import asyncio
import base64
import json
import logging
import os
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AbstractContextManager, nullcontext
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from pydantic import BaseModel, ValidationError

from app.ai.providers import ProviderConfig, Routes, fallback_chain
from app.core.errors import AppError, ErrorCode
from app.core.logging import redact, register_secret
from app.core.progress import report

# No download of the model price list on import: the app makes no calls the user did not configure.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
# LiteLLM's DEV mode runs `load_dotenv()` on import, which searches parent directories for any
# `.env` and copies it, keys included, into os.environ. Settings alone read `.env` (§7.1).
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")
import litellm  # noqa: E402
from litellm.exceptions import NotFoundError, RateLimitError, Timeout  # noqa: E402
from litellm.router import Router  # noqa: E402

if TYPE_CHECKING:
    from app.ai.budget import Budget

litellm.suppress_debug_info = True
# LiteLLM attaches its own plain-text stderr handlers; route its records through our redacting
# JSON handler instead, and only from WARNING up (INFO lines echo provider error text).
for _name in ("LiteLLM", "LiteLLM Router", "LiteLLM Proxy"):
    _logger = logging.getLogger(_name)
    _logger.handlers.clear()
    _logger.setLevel(logging.WARNING)
    _logger.propagate = True
log = logging.getLogger(__name__)


# --- requests and results -------------------------------------------------------------------


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True, kw_only=True)
class TextRequest:
    purpose: str  # routing key (AI_ROUTES) and log field, e.g. "narration", "background"
    messages: Sequence[Message]
    system: str | None = None
    max_tokens: int | None = None
    temperature: float | None = None
    timeout: float | None = None
    turn_id: str | None = None


@dataclass(frozen=True, kw_only=True)
class StructuredRequest[T: BaseModel](TextRequest):
    schema: type[T]
    # format retries with error feedback (architecture §7.3; legacy retryAttempts: 3, S51)
    repair_attempts: int = 3
    # Content rules the schema cannot express (e.g. banned or duplicate names, FP-089):
    # problems found here are repaired like schema errors.
    check: Callable[[T], list[str]] | None = None
    # True: after the last repair the answer is kept despite `check`; the rules then drop
    # what still breaks them (e.g. a banned name must not fail a whole turn).
    soft_check: bool = False


@dataclass(frozen=True, kw_only=True)
class Usage:
    prompt_tokens: int | None
    completion_tokens: int | None
    cost: float | None


@dataclass(frozen=True, kw_only=True)
class TextResult:
    text: str
    provider: str
    model: str
    usage: Usage | None
    latency_ms: int
    attempts: int


@dataclass(frozen=True, kw_only=True)
class StructuredResult[T: BaseModel]:
    value: T
    result: TextResult  # the accepted answer
    format_attempts: int


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True, kw_only=True)
class ImageRequest:
    """FP-130: one picture from the provider routed as `image` (no fallback to text models)."""

    prompt: str
    size: str = "1024x1024"


@dataclass(frozen=True, kw_only=True)
class ImageResult:
    data: bytes  # unchecked: the caller sniffs and stores it
    provider: str
    model: str
    latency_ms: int


# --- errors ---------------------------------------------------------------------------------


class AIError(AppError):
    """Base of all AI failures. `detail` names provider and kind only, never provider text."""

    code, status, title = ErrorCode.AI_UNAVAILABLE, 503, "AI provider unavailable"

    def __init__(self, detail: str):
        super().__init__(self.code, self.status, self.title, detail)


class AIUnavailable(AIError):
    pass


class AITimeout(AIError):
    title = "AI provider timed out"


class AIModelNotFound(AIError):
    title = "AI model not found"


class AIRateLimited(AIError):
    code, status, title = ErrorCode.AI_RATE_LIMITED, 429, "AI provider rate limit"

    def __init__(self, detail: str, retry_after: float | None = None):
        super().__init__(detail)
        self.retry_after = retry_after


class AIEmptyResponse(AIError):
    code, status, title = ErrorCode.AI_INVALID_OUTPUT, 502, "AI returned an empty response"


class AIInvalidOutput(AIError):
    code, status, title = ErrorCode.AI_INVALID_OUTPUT, 502, "AI returned invalid output"

    def __init__(self, detail: str, errors: list[str]):
        super().__init__(detail)
        self.errors = errors  # "path: message", never the offending input


class AICancelled(AIError):
    """The call was cancelled before it finished (e.g. shutdown); nothing was committed."""

    title = "AI call cancelled"


class AIBudgetExceeded(AIError):
    code, status, title = ErrorCode.BUDGET_EXCEEDED, 429, "AI call budget exceeded"


# --- interface ------------------------------------------------------------------------------


class AIGateway(Protocol):
    async def complete_text(self, req: TextRequest) -> TextResult: ...

    def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]: ...

    async def complete_structured[T: BaseModel](
        self, req: StructuredRequest[T]
    ) -> StructuredResult[T]: ...

    @property
    def images_enabled(self) -> bool: ...

    async def generate_image(self, req: ImageRequest) -> ImageResult: ...


# --- structured output (shared by both implementations) -------------------------------------

_SCHEMA_INSTRUCTION = (
    "Reply with exactly one JSON object and nothing else. It must match this JSON schema:\n"
    "{schema}\n"
    "Numbers are JSON numbers, durations are whole minutes, categories are the English enum "
    "values given in the schema. Free-text fields use the narration language."
)
_REPAIR_INSTRUCTION = (
    "Your previous reply could not be used:\n{problems}\n"
    "Reply again with only the corrected JSON object."
)


def extract_json(text: str) -> str:
    """The first complete JSON object in a reply; prose and code fences around it are ignored."""
    decoder = json.JSONDecoder()
    start = text.find("{")
    while start != -1:
        try:
            _, end = decoder.raw_decode(text, start)
        except ValueError:
            start = text.find("{", start + 1)
            continue
        return text[start:end]
    raise ValueError("no JSON object found")


def _problems(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(map(str, e['loc'])) or '(root)'}: {e['msg']}" for e in exc.errors()]


EMPTY_RETRIES = 1  # empty replies asked again per request, besides the repair attempts
PROGRESS_CHARS = 1000  # a progress event per this many characters received


@cache
def _schema_json(schema: type[BaseModel]) -> str:
    return json.dumps(schema.model_json_schema(), ensure_ascii=False)


async def run_structured[T: BaseModel](
    complete_text: Callable[[TextRequest], Awaitable[TextResult]], req: StructuredRequest[T]
) -> StructuredResult[T]:
    """Schema in the system prompt, strict validation, then `repair_attempts` retries that show
    the model its errors (legacy `PromptRetryPolicy`). Strict mode rejects localized values
    such as "1.000" or "2 Stunden" for numbers (TI-15). An empty reply is asked again once
    without counting as a repair (`EMPTY_RETRIES`)."""
    instruction = _SCHEMA_INSTRUCTION.format(schema=_schema_json(req.schema))
    system = "\n\n".join(s for s in (req.system, instruction) if s)
    messages = list(req.messages)
    error: AIError | None = None
    attempt, empty_retries = 0, EMPTY_RETRIES
    while attempt <= req.repair_attempts:
        attempt += 1
        text = ""
        try:
            result = await complete_text(replace(req, system=system, messages=tuple(messages)))
            text = result.text
            value = req.schema.model_validate_json(extract_json(text), strict=True)
            if req.check and (problems := req.check(value)):
                if req.soft_check and attempt == req.repair_attempts + 1:
                    log.warning(
                        "ai_check_unrepaired", extra={"purpose": req.purpose, "errors": problems}
                    )
                    return StructuredResult(value=value, result=result, format_attempts=attempt)
                error = AIInvalidOutput(f"{req.purpose}: content check failed", problems)
            else:
                return StructuredResult(value=value, result=result, format_attempts=attempt)
        except AIEmptyResponse as exc:
            if empty_retries:  # nothing to repair: the same request once more (B8 smoke)
                empty_retries, attempt = empty_retries - 1, attempt - 1
                log.warning("ai_empty_retry", extra={"purpose": req.purpose})
                continue
            error, problems = exc, ["the reply was empty"]
        except ValidationError as exc:
            problems = _problems(exc)
            error = AIInvalidOutput(f"{req.purpose}: schema validation failed", problems)
        except ValueError as exc:  # extract_json found nothing
            problems = [str(exc)]
            error = AIInvalidOutput(f"{req.purpose}: no JSON in reply", problems)
        log.warning(
            "ai_output_invalid",
            extra={"purpose": req.purpose, "attempt": attempt, "errors": problems[:10]},
        )
        if text:
            messages.append(Message("assistant", text))
        problem_list = "\n".join(f"- {p}" for p in problems[:20])
        messages.append(Message("user", _REPAIR_INSTRUCTION.format(problems=problem_list)))
    assert error is not None
    raise error


# --- LiteLLM implementation -----------------------------------------------------------------


def _retry_after(exc: Exception) -> float | None:
    value = (getattr(exc, "litellm_response_headers", None) or {}).get("retry-after")
    try:
        return float(value) if value is not None else None
    except ValueError:
        return None


def _map_error(exc: Exception, provider: str) -> AIError:
    detail = f"{provider}: {type(exc).__name__}"
    if isinstance(exc, Timeout | TimeoutError):
        return AITimeout(detail)
    if isinstance(exc, RateLimitError):
        return AIRateLimited(detail, _retry_after(exc))
    if isinstance(exc, NotFoundError):
        return AIModelNotFound(detail)
    return AIUnavailable(detail)


def _deployment(p: ProviderConfig, timeout: float) -> dict[str, Any]:
    params: dict[str, Any] = {
        "model": p.model,
        "timeout": p.timeout or timeout,
        # Placeholder for keyless self-hosted servers: OpenAI-compatible clients insist on a key,
        # and LiteLLM must never fall back to provider keys from os.environ.
        "api_key": p.api_key.get_secret_value() if p.api_key else "none",
        "drop_params": True,  # unsupported options (e.g. reasoning_effort) are dropped
        # Retries are the router's (AI_MAX_RETRIES). The OpenAI client inside some providers
        # (e.g. nvidia_nim) would retry each attempt twice more: 9 requests instead of 3.
        "max_retries": 0,
        "allowed_openai_params": ["max_retries"],  # else drop_params removes it (nvidia_nim)
        **p.extra,
    }
    if p.api_base:
        params["api_base"] = p.api_base
    return {"model_name": p.name, "litellm_params": params}


class LiteLLMGateway:
    def __init__(
        self,
        providers: list[ProviderConfig],
        routes: Routes,
        *,
        timeout: float,
        max_retries: int,
        budget: "Budget | None" = None,
        debug_dir: Path | None = None,  # AI_DEBUG_LOG_PROMPTS: full prompts, never to stdout
        default_max_tokens: int | None = None,  # AI_MAX_TOKENS: room for reasoning tokens
    ):
        for p in providers:
            if p.api_key:
                register_secret(p.api_key.get_secret_value())
        self._providers, self._routes, self._timeout = providers, routes, timeout
        self._budget, self._debug_dir = budget, debug_dir
        self._default_max_tokens = default_max_tokens
        # Fallback runs here, not in the router, so each provider's concurrency limit applies;
        # LiteLLM's own max_parallel_requests rejects instead of queueing. Cooldowns are off:
        # one failed call must not lock a single-user app out of its only provider.
        self._router = Router(
            model_list=[_deployment(p, timeout) for p in providers],
            num_retries=max_retries,
            disable_cooldowns=True,
        )
        self._limits = {
            p.name: asyncio.Semaphore(p.max_concurrency) for p in providers if p.max_concurrency
        }
        self._schema_support: dict[str, bool] = {}

    def _limit(self, p: ProviderConfig) -> AbstractAsyncContextManager[Any]:
        return self._limits.get(p.name) or nullcontext()

    def _slot(self, req: TextRequest) -> AbstractContextManager[None]:
        return self._budget.slot(req.purpose, req.turn_id) if self._budget else nullcontext()

    def _chain(self, req: TextRequest) -> list[ProviderConfig]:
        if chain := fallback_chain(self._providers, self._routes, req.purpose):
            return chain
        raise AIUnavailable(f"no provider for purpose {req.purpose!r}")

    def _probe(self, p: ProviderConfig) -> bool:
        """Capabilities per LiteLLM (architecture §7.7): returns JSON-schema support and logs
        `extra` options the model does not take, which `drop_params` drops (FP-119)."""
        supported = litellm.get_supported_openai_params(model=p.model) or []
        if unsupported := sorted(set(p.extra) - set(supported)):
            log.warning("ai_params_unsupported", extra={"provider": p.name, "params": unsupported})
        return bool(litellm.supports_response_schema(model=p.model))

    async def _supports_schema(self, p: ProviderConfig) -> bool:
        """Probed once per provider on its first call, off the event loop: for some providers
        (Ollama) LiteLLM asks the model server."""
        if p.name not in self._schema_support:
            try:
                ok = await asyncio.to_thread(self._probe, p)
            except Exception as exc:
                log.warning(
                    "ai_capability_check_failed",
                    extra={"provider": p.name, "error": type(exc).__name__},
                )
                ok = False
            self._schema_support[p.name] = ok
        return self._schema_support[p.name]

    def _kwargs(self, req: TextRequest, p: ProviderConfig) -> dict[str, Any]:
        system = "\n\n".join(s for s in (req.system, p.system_prompt_append) if s)
        messages = [{"role": "system", "content": system}] if system else []
        messages += [{"role": m.role, "content": m.content} for m in req.messages]
        if p.prefill:
            messages.append({"role": "assistant", "content": p.prefill})
        kwargs: dict[str, Any] = {"model": p.name, "messages": messages}
        for name in ("max_tokens", "temperature", "timeout"):
            if (value := getattr(req, name)) is not None:
                kwargs[name] = value
        if "max_tokens" not in kwargs and self._default_max_tokens:
            kwargs["max_tokens"] = self._default_max_tokens
        return kwargs

    def _result(
        self, p: ProviderConfig, response: Any, started: float, attempts: int
    ) -> TextResult:
        text = response.choices[0].message.content or ""
        if p.prefill and not text.startswith(p.prefill):
            text = p.prefill + text
        if not text.strip():
            raise AIEmptyResponse(f"{p.name}: empty response")
        hidden = getattr(response, "_hidden_params", {}) or {}
        retries = (hidden.get("additional_headers") or {}).get("x-litellm-attempted-retries")
        raw_usage = getattr(response, "usage", None)
        usage = Usage(
            prompt_tokens=getattr(raw_usage, "prompt_tokens", None),
            completion_tokens=getattr(raw_usage, "completion_tokens", None),
            cost=hidden.get("response_cost"),
        )
        return TextResult(
            text=text,
            provider=p.name,
            model=p.model,
            usage=usage,
            latency_ms=round((time.perf_counter() - started) * 1000),
            attempts=attempts + int(retries or 0),
        )

    def _failed(self, req: TextRequest, p: ProviderConfig, exc: Exception) -> AIError:
        error = _map_error(exc, p.name)
        log.warning(
            "ai_provider_failed",
            extra={
                "purpose": req.purpose,
                "provider": p.name,
                "error": type(error).__name__,
                "detail": redact(str(exc))[:300],
                "turn_id": req.turn_id,
            },
        )
        return error

    def _log_call(self, req: TextRequest, outcome: str, result: TextResult | None = None) -> None:
        """One metadata line per call (TI-09, FP-125); never prompt or reply text."""
        usage = result.usage if result else None
        log.info(
            "ai_call",
            extra={
                "purpose": req.purpose,
                "turn_id": req.turn_id,
                "outcome": outcome,
                "provider": result.provider if result else None,
                "model": result.model if result else None,
                "prompt_tokens": usage.prompt_tokens if usage else None,
                "completion_tokens": usage.completion_tokens if usage else None,
                "cost": usage.cost if usage else None,
                "latency_ms": result.latency_ms if result else None,
                "attempts": result.attempts if result else None,
            },
        )

    def _debug(self, req: TextRequest, messages: list[dict[str, Any]], reply: str | None) -> None:
        """Full prompt and reply into DATA_DIR/debug (FP-116), only with AI_DEBUG_LOG_PROMPTS."""
        if self._debug_dir is None:
            return
        now = datetime.now(UTC)
        record = {
            "ts": now.isoformat(),
            "purpose": req.purpose,
            "turn_id": req.turn_id,
            "messages": messages,
            "reply": reply,
        }
        self._debug_dir.mkdir(parents=True, exist_ok=True)
        # ponytail: one file per UTC day, no size cap; opt-in debug aid only.
        with (self._debug_dir / f"ai-{now.date().isoformat()}.jsonl").open("a") as f:
            f.write(redact(json.dumps(record, ensure_ascii=False)) + "\n")

    async def complete_text(self, req: TextRequest) -> TextResult:
        with self._slot(req):
            try:
                result = await self._collect(req)
            except AIError as exc:
                self._log_call(req, exc.code)
                raise
            self._log_call(req, "ok", result)
            return result

    async def _collect(self, req: TextRequest) -> TextResult:
        async for item in self._stream(req):
            if isinstance(item, TextResult):
                return item
        raise AIEmptyResponse(f"{req.purpose}: stream ended without a result")  # pragma: no cover

    async def complete_structured[T: BaseModel](
        self, req: StructuredRequest[T]
    ) -> StructuredResult[T]:
        return await run_structured(self.complete_text, req)

    def _image_provider(self) -> ProviderConfig | None:
        name = self._routes.get("image")
        return next((p for p in self._providers if p.name == name), None)

    @property
    def images_enabled(self) -> bool:
        return self._image_provider() is not None

    async def generate_image(self, req: ImageRequest) -> ImageResult:
        """LiteLLM `aimage_generation`; only base64 answers are taken (a URL would make the
        backend fetch from wherever the provider points)."""
        p = self._image_provider()
        if p is None:
            raise AIUnavailable("no image provider routed (AI_ROUTES.image)")
        text_req = TextRequest(purpose="image", messages=())
        started = time.perf_counter()
        with self._slot(text_req):
            async with self._limit(p):
                try:
                    response: Any = await self._router.aimage_generation(
                        prompt=req.prompt,
                        model=p.name,
                        size=req.size,
                        n=1,
                        response_format="b64_json",
                    )
                except Exception as exc:
                    self._log_call(text_req, "error")
                    raise self._failed(text_req, p, exc) from None
        items = getattr(response, "data", None) or []
        encoded = getattr(items[0], "b64_json", None) if items else None
        if not encoded:
            self._log_call(text_req, "ai_empty_response")
            raise AIEmptyResponse(f"{p.name}: no base64 image in the answer")
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise AIInvalidOutput(f"{p.name}: invalid base64 image", ["b64_json"]) from None
        latency = round((time.perf_counter() - started) * 1000)
        log.info("ai_image", extra={"provider": p.name, "model": p.model, "latency_ms": latency})
        return ImageResult(data=data, provider=p.name, model=p.model, latency_ms=latency)

    async def stream_text(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]:
        """Deltas, then the full result. Fallback only before the stream opens; an abort or a
        stall longer than the timeout between chunks raises (the turn is not committed). A
        provider with `"stream": false` answers whole: one delta, then the result."""
        with self._slot(req):
            try:
                async for item in self._stream(req):
                    if isinstance(item, TextResult):
                        self._log_call(req, "ok", item)
                    yield item
            except AIError as exc:
                self._log_call(req, exc.code)
                raise

    async def _stream(self, req: TextRequest) -> AsyncIterator[TextDelta | TextResult]:
        started, attempts = time.perf_counter(), 0
        error: AIError | None = None
        for p in self._chain(req):
            schema_ok = await self._supports_schema(p)  # probes once, logs unsupported options
            async with self._limit(p):
                kwargs = self._kwargs(req, p)
                if schema_ok and isinstance(req, StructuredRequest):
                    kwargs["response_format"] = req.schema
                if not p.stream:  # this provider answers whole (AI_PROVIDERS `stream`)
                    try:
                        whole: Any = await self._router.acompletion(**kwargs)
                    except Exception as exc:  # only the library call is inside this try
                        error = self._failed(req, p, exc)
                        # ponytail: assumes all retries were used; LiteLLM does not report them
                        attempts += 1 + self._router.num_retries
                        self._debug(req, kwargs["messages"], None)
                        continue
                    self._debug(req, kwargs["messages"], whole.choices[0].message.content)
                    result = self._result(p, whole, started, attempts + 1)
                    yield TextDelta(result.text)
                    yield result
                    return
                try:
                    stream = await self._router.acompletion(
                        **kwargs, stream=True, stream_options={"include_usage": True}
                    )
                except Exception as exc:
                    error = self._failed(req, p, exc)
                    attempts += 1 + self._router.num_retries
                    continue
                chunks, received = [], 0
                iterator = aiter(stream)
                while True:
                    try:
                        chunk = await asyncio.wait_for(
                            anext(iterator), req.timeout or p.timeout or self._timeout
                        )
                    except StopAsyncIteration:
                        break
                    except Exception as exc:
                        raise self._failed(req, p, exc) from None
                    chunks.append(chunk)
                    # the final usage chunk has no choices
                    if chunk.choices and (delta := chunk.choices[0].delta.content):
                        received += len(delta)
                        if received // PROGRESS_CHARS > (received - len(delta)) // PROGRESS_CHARS:
                            report("receiving", chars=received)  # TI-14, for slow models
                        yield TextDelta(delta)
                response: Any = litellm.stream_chunk_builder(chunks, messages=kwargs["messages"])
                self._debug(req, kwargs["messages"], response.choices[0].message.content)
                yield self._result(p, response, started, attempts + 1)
                return
        assert error is not None
        raise error
