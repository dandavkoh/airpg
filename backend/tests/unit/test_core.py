import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.settings import Settings

DOMAIN = Path(__file__).parents[2] / "app" / "domain"
FORBIDDEN_IN_DOMAIN = {"fastapi", "starlette", "litellm", "os", "time", "random"}


def test_settings_defaults_without_env_file() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.allowed_origins == ["http://localhost:5173", "http://127.0.0.1:8080"]
    assert settings.ai_max_calls_per_turn == 6


def test_settings_reads_comma_separated_origins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://a.test, http://b.test")
    assert Settings(_env_file=None).allowed_origins == ["http://a.test", "http://b.test"]


@pytest.mark.parametrize(
    ("name", "value"),
    [("APP_ENV", "prod"), ("AI_MAX_CALLS_PER_TURN", "0"), ("AI_BACKGROUND_ENABLED", "maybe")],
)
def test_settings_reject_invalid_values(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=name.lower()):
        Settings(_env_file=None)


@pytest.mark.feature("TI-01")
def test_domain_does_not_import_io_or_frameworks() -> None:
    files = list(DOMAIN.rglob("*.py"))
    assert files, "app/domain must exist"
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(), str(file))):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = {node.module.split(".")[0]}
            else:
                continue
            assert not roots & FORBIDDEN_IN_DOMAIN, f"{file.name}:{node.lineno} imports {roots}"
