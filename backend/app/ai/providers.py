"""Parsing of AI_PROVIDERS (architecture §7.1). Each entry carries its own optional `api_key`;
there are no provider-specific variables or rules."""

import json
from typing import Literal

from pydantic import (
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
    extra: dict[str, JsonValue] = {}


_PROVIDER_LIST = TypeAdapter(list[ProviderConfig])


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


def ai_status(raw: str) -> tuple[AIStatus, list[str]]:
    """Status plus offending field paths. Never returns input values."""
    try:
        providers = parse_providers(raw)
    except ValidationError as exc:
        paths = [".".join(str(p) for p in ("AI_PROVIDERS", *e["loc"])) for e in exc.errors()]
        return "misconfigured", paths
    return ("configured" if providers else "unconfigured"), []
