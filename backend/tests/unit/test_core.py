import ast
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.ai.providers import parse_providers, secret_keys
from app.core.settings import Settings

DOMAIN = Path(__file__).parents[2] / "app" / "domain"
FORBIDDEN_IN_DOMAIN = {"fastapi", "starlette", "litellm", "os", "time", "random"}


def test_settings_defaults_without_env_file() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    # the Vite dev server under both host names (README), the Docker stack
    assert settings.allowed_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8080",
    ]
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
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"), str(file))):
            if isinstance(node, ast.Import):
                roots = {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                roots = {node.module.split(".")[0]}
            else:
                continue
            assert not roots & FORBIDDEN_IN_DOMAIN, f"{file.name}:{node.lineno} imports {roots}"


@pytest.mark.feature("TI-13")
def test_tests_never_cut_out_and_run_source_text() -> None:
    """Legacy antipattern: tests sliced functions out of `api.js` and ran them in `vm`."""
    for file in (Path(__file__).parents[1]).rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"), str(file))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            assert name not in {"exec", "eval", "getsource"}, f"{file.name}:{node.lineno} {name}"


@pytest.mark.parametrize(
    ("raw", "keys"),
    [
        (
            '[{"name":"a","model":"m","stream":true,"api_key":"k1"},{"name":"b","model":"m","stream":true}]',
            ["k1"],
        ),
        ('{"api_key":"k2","bogus":1}', ["k2"]),
        ('[{"api_key":3}, "x"]', []),
        ("not json", []),
        ("", []),
    ],
)
def test_secret_keys_are_found_even_in_invalid_provider_lists(raw: str, keys: list[str]) -> None:
    assert secret_keys(raw) == keys


def test_provider_key_is_optional_and_never_printed() -> None:
    [local, remote] = parse_providers(
        '[{"name":"local","model":"ollama/x","stream":true,"api_base":"http://h:11434"},'
        '{"name":"remote","model":"openrouter/x","stream":true,"api_key":"sekrit-value-123"}]'
    )
    assert local.api_key is None
    assert remote.api_key is not None and remote.api_key.get_secret_value() == "sekrit-value-123"
    assert "sekrit-value-123" not in repr(remote)
    with pytest.raises(ValidationError):
        parse_providers('[{"name":"x","model":"m","stream":true,"api_key_env":"SOME_KEY"}]')
