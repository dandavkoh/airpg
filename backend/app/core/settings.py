"""Backend configuration, read only from environment variables (locally from `.env`)."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import NonNegativeInt, PositiveInt, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    # `../.env` is the repo-root file when started from `backend/`; missing files are ignored.
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    data_dir: Path = Path("data")
    allowed_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8080",
    ]

    # Kept raw: a broken AI_PROVIDERS must not prevent startup (architecture §7.1).
    ai_providers: str = ""
    ai_routes: dict[str, str | None] = {}
    ai_timeout_seconds: PositiveInt = 120
    ai_max_retries: NonNegativeInt = 2
    ai_max_calls_per_turn: PositiveInt = 6
    # Per call. Reasoning models think first: a start region took 8 105 tokens (6 139 of them
    # reasoning) and 227 s on the B4 test model (docs/ai-provider-notes.md, S14 smoke).
    ai_max_tokens: PositiveInt = 16_000
    ai_generation_timeout_seconds: PositiveInt = 600  # world generation; others: ai_timeout
    ai_background_enabled: bool = True
    ai_debug_log_prompts: bool = False

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value
