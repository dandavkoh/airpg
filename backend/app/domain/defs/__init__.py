"""Game definitions copied from `legacy/defs/*.yaml` (provenance in each file header).

These files ship with the code and are read-only; reading them is not campaign I/O.
Language-dependent lists live in `lang/<code>/` (NF-12, architecture §7.6).
"""

import logging
from functools import cache
from importlib.resources import files

import yaml

log = logging.getLogger(__name__)


@cache
def load(name: str) -> object:
    """Parsed content of `<name>.yaml` in this package."""
    return yaml.safe_load(files(__package__).joinpath(f"{name}.yaml").read_text(encoding="utf-8"))


@cache
def load_lang(name: str, language: str) -> object | None:
    """`lang/<code>/<name>.yaml` for the base code of a BCP-47 tag (`de-AT` -> `de`), or None
    when there is no list for the language: the detector using it is then off, which is
    logged once. English is never a silent fallback (backend/AGENTS.md §4)."""
    code = language.split("-")[0].lower()
    path = files(__package__).joinpath("lang", code, f"{name}.yaml")
    if not path.is_file():
        log.warning("language_list_missing", extra={"list": name, "language": code})
        return None
    loaded: object = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded
