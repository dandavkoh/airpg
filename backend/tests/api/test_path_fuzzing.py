"""Path fuzzing over every route (B8, architecture §12, AGENTS.md §7): no path parameter
reaches a file outside DATA_DIR, nothing answers 5xx, nothing is written elsewhere."""

from pathlib import Path

import pytest

from tests.api.test_turns import MakeApp, started

pytestmark = pytest.mark.anyio

SECRET = "TOPSECRET-outside-data-dir"
# Plain "../" never reaches a server: clients resolve dot segments first (RFC 3986), so the
# dots are sent encoded.
HOSTILE = [
    "%2e%2e",
    "%2e%2e/secret.txt",
    "..%2fsecret.txt",
    "%2e%2e%2fsecret.txt",
    "..%5csecret.txt",
    "....//secret.txt",
    "/etc/passwd",
    "C:%5cWindows%5cwin.ini",
    "secret.txt%00.png",
    "%00",
    "a" * 300,
    "%E2%80%AE",  # right-to-left override
    "Ä-ümlaut",
    "UPPER",
    "-leading-dash",
    " space",
]


def _files(root: Path) -> dict[str, int]:
    return {
        str(p): p.stat().st_mtime_ns
        for p in root.rglob("*")
        if p.is_file() and "data" not in p.parts
    }


async def test_hostile_path_parameters_on_every_route(make_app: MakeApp, tmp_path: Path) -> None:
    app, http, cid, _ = await started(make_app)
    (tmp_path / "secret.txt").write_text(SECRET)
    before = _files(tmp_path)
    routes = {k: v for k, v in app.openapi()["paths"].items() if "{" in k}
    assert len(routes) > 40
    calls = 0
    for template, operations in routes.items():
        params = [p.split("}")[0] for p in template.split("{")[1:]]
        for target in params:
            for value in HOSTILE:
                path = template
                for p in params:
                    path = path.replace(f"{{{p}}}", value if p == target else cid)
                for method in operations:
                    response = await http.request(method, path, json={})
                    calls += 1
                    assert response.status_code < 500, (method, path, response.text[:200])
                    assert SECRET not in response.text, (method, path)
    assert calls > 1000
    assert _files(tmp_path) == before  # nothing written or touched outside DATA_DIR
    assert (tmp_path / "data" / "campaigns" / cid).is_dir()  # still there: every call counted
