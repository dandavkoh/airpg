"""Name bans and duplicates for generated names (FP-089). Source: `defs/banned_*.yaml`,
`DuplicateNameUtils.js`, `server.js` `getBannedNpcWords`.

The lists are English (copied from legacy); for any other campaign language there is no list
and the ban check is off (backend/AGENTS.md §4: no silent English fallback). Duplicates are
checked in every language.
"""

import re
from collections.abc import Iterable
from functools import cache
from typing import Literal

from app.domain import defs

NameKind = Literal["npc", "location", "item"]
_LISTS = {
    "npc": ("banned_npc_names", "banned_npc_names"),
    "location": ("banned_location_names", "banned_location_names"),
    "item": ("banned_items", "banned_items"),
}


def normalize(name: str) -> str:
    """Legacy `normalizeDuplicateName` with `ignorePunctuation`: case, spacing, punctuation and
    a leading "the" do not make a name different."""
    text = re.sub(r"[^\w\s]|_", " ", name).lower()
    return re.sub(r"^the\s+", "", " ".join(text.split()))


@cache
def banned_patterns(
    kind: NameKind, language: str
) -> tuple[tuple[str, re.Pattern[str]], ...] | None:
    """(entry, whole-word pattern) pairs, or None when no list exists for the language."""
    if language.split("-")[0].lower() != "en":
        return None
    file, key = _LISTS[kind]
    raw = defs.load(file)
    assert isinstance(raw, dict)
    words = [w for w in raw.get(key) or [] if isinstance(w, str) and w.strip()]
    patterns = [(w, re.compile(rf"\b{re.escape(w.strip())}\b", re.IGNORECASE)) for w in words]
    for regex in raw.get("banned_item_regexes") or []:
        source = str(regex).strip("/")  # legacy JS literal `/.../`
        patterns.append((source, re.compile(source)))
    return tuple(patterns)


def name_problems(
    kind: NameKind, names: Iterable[str], taken: Iterable[str], language: str
) -> list[str]:
    """Readable problems for the repair prompt; empty when every name is usable."""
    patterns = banned_patterns(kind, language) or ()
    seen = {normalize(n) for n in taken}
    problems = []
    for name in names:
        hit = next((entry for entry, p in patterns if p.search(name)), None)
        if hit:
            problems.append(
                f"{kind} name {name!r} uses the banned word {hit!r}; choose a different name"
            )
        key = normalize(name)
        if key in seen:
            problems.append(f"{kind} name {name!r} is already used; choose a different name")
        seen.add(key)
    return problems
