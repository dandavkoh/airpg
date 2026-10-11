import re
from typing import Annotated

from pydantic import StringConstraints

ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,63}$"

Id = Annotated[str, StringConstraints(pattern=ID_PATTERN)]


def slugify(text: str) -> str:
    """`"Sleight of Hand"` -> `"sleight-of-hand"`; result matches `ID_PATTERN` or is empty."""
    return re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")[:64]
