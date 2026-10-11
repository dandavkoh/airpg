"""Game definitions copied from `legacy/defs/*.yaml` (provenance in each file header).

These files ship with the code and are read-only; reading them is not campaign I/O.
"""

from functools import cache
from importlib.resources import files

import yaml


@cache
def load(name: str) -> object:
    """Parsed content of `<name>.yaml` in this package."""
    return yaml.safe_load(files(__package__).joinpath(f"{name}.yaml").read_text(encoding="utf-8"))
