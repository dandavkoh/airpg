"""Parsing of AI_PROVIDERS and AI_ROUTES (architecture §7.1). Each entry carries its own optional
`api_key`; there are no provider-specific variables or rules."""

import json
from collections.abc import Mapping
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    TypeAdapter,
    ValidationError,
)

AIStatus = Literal["unconfigured", "configured", "misconfigured"]


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1)
    model: str = Field(min_length=1)
    api_base: str | None = None
    api_key: SecretStr | None = None  # optional: self-hosted servers often need none
    timeout: PositiveFloat | None = None
    max_concurrency: PositiveInt | None = None
    # Required, no default (user decision 2026-10-15). true: streamed, the timeout measures
    # silence, so slow models keep their connection (some endpoints end idle requests after
    # ~5 min). false: whole answers, for servers that cannot stream; the live narration then
    # arrives in one piece.
    stream: bool
    # FP-119: handled by the gateway; everything in `extra` goes to LiteLLM (e.g. temperature).
    system_prompt_append: str | None = None
    prefill: str | None = None
    extra: dict[str, JsonValue] = {}


def _unique_names(providers: list[ProviderConfig]) -> list[ProviderConfig]:
    names = [p.name for p in providers]
    if dupes := sorted({n for n in names if names.count(n) > 1}):
        raise ValueError(f"duplicate provider names: {', '.join(dupes)}")
    return providers


_PROVIDER_LIST = TypeAdapter(Annotated[list[ProviderConfig], AfterValidator(_unique_names)])
Routes = Mapping[str, str | None]


def parse_providers(raw: str) -> list[ProviderConfig]:
    return _PROVIDER_LIST.validate_json(raw) if raw.strip() else []


def secret_keys(raw: str) -> list[str]:
    """Every `api_key` string in the raw JSON, even if the list is otherwise invalid, so the
    log redaction can mask it."""
    try:
        data = json.loads(raw) if raw.strip() else []
    except ValueError:
        return []
    entries = data if isinstance(data, list) else [data]
    return [
        e["api_key"] for e in entries if isinstance(e, dict) and isinstance(e.get("api_key"), str)
    ]


def route_errors(providers: list[ProviderConfig], routes: Routes) -> list[str]:
    names = {p.name for p in providers}
    return [
        f"AI_ROUTES.{purpose}" for purpose, name in routes.items() if name and name not in names
    ]


def ai_status(raw: str, routes: Routes | None = None) -> tuple[AIStatus, list[str]]:
    """Status plus offending field paths. Never returns input values."""
    try:
        providers = parse_providers(raw)
    except ValidationError as exc:
        paths = [".".join(str(p) for p in ("AI_PROVIDERS", *e["loc"])) for e in exc.errors()]
        return "misconfigured", paths
    if errors := route_errors(providers, routes or {}):
        return "misconfigured", errors
    return ("configured" if providers else "unconfigured"), []


def fallback_chain(
    providers: list[ProviderConfig], routes: Routes, purpose: str
) -> list[ProviderConfig]:
    """Providers to try for a purpose: the routed one first, then the rest in list order.
    An unrouted purpose uses the list order; a purpose routed to `null` is disabled."""
    if purpose not in routes:
        return list(providers)
    primary = routes[purpose]
    if primary is None:
        return []
    return sorted(providers, key=lambda p: p.name != primary)
