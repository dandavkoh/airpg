import re
from collections.abc import Container
from typing import Annotated

from pydantic import StringConstraints

ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"

Id = Annotated[str, StringConstraints(pattern=ID_PATTERN)]


def slugify(text: str) -> str:
    """`"Sleight of Hand"` -> `"sleight-of-hand"`; result matches `ID_PATTERN` or is empty."""
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")[:64]


def new_id(name: str, taken: Container[str], fallback: str = "entity") -> str:
    """A fresh id derived from `name`: `"Old Map"` -> `old-map`, then `old-map-2`, ..."""
    base = slugify(name) or fallback
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        suffix = f"-{n}"
        candidate = base[: 64 - len(suffix)].rstrip("-") + suffix
    return candidate
