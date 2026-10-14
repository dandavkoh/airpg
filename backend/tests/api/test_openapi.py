"""The OpenAPI contract (TI-07, architecture §9.1): complete descriptions and no drift from the
committed `backend/openapi.json`. After an intended API change, regenerate and commit it:

    uv run python -m tests.api.test_openapi
"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest

from app.core.settings import Settings
from app.main import create_app

pytestmark = pytest.mark.feature("TI-07")
EXPORT = Path(__file__).parents[2] / "openapi.json"


def schema() -> dict[str, Any]:
    with TemporaryDirectory() as data_dir:
        settings = Settings(_env_file=None, data_dir=Path(data_dir), ai_providers="")  # type: ignore[call-arg]
        return create_app(settings).openapi()


def operations() -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (path, method, op)
        for path, item in schema()["paths"].items()
        for method, op in item.items()
    ]


def test_every_route_is_versioned_and_described() -> None:
    for path, method, op in operations():
        assert path.startswith("/api/v1/"), path
        assert op.get("summary"), f"{method} {path} has no summary"
        assert op.get("responses"), f"{method} {path} has no responses"


def test_mutations_and_ai_routes_document_their_errors() -> None:
    for path, method, op in operations():
        if method in {"post", "put", "patch", "delete"}:
            assert set(op["responses"]) - {"200", "201", "202", "204"}, f"{method} {path}"


def test_the_exported_schema_matches_the_code() -> None:
    assert json.loads(EXPORT.read_text(encoding="utf-8")) == schema(), (
        "regenerate backend/openapi.json"
    )


if __name__ == "__main__":
    EXPORT.write_text(json.dumps(schema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
