"""Slop and repetition detection (FP-021, NF-12). Source: `server.js`
`analyzeSlopwordsForText`, `analyzeConfiguredNgramsForText`, `tokenizeSlopText`,
`Utils.normalizeKgramTokens`, `api.js` `getFilteredSlopWords|Regexes|ConfiguredNgrams`,
`defs/slopwords.yaml`.

Rates are parts per million words over the new prose plus the recent story; a finding counts
only when it occurs in the new prose itself (legacy filtered the same way). The lists are per
language; without a list for the campaign language detection is off.
"""

import re
from collections.abc import Sequence
from functools import cache

from pydantic import BaseModel

from app.domain import defs

_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")  # letters in any script (legacy: a-z only)


class SlopLists(BaseModel):
    default_ppm: float
    ngram_ppm: float
    words: dict[str, float]
    ngrams: dict[tuple[str, ...], float]
    regexes: list[tuple[str, re.Pattern[str], float]]  # name, pattern, ppm
    stopwords: frozenset[str]
    forbidden_tropes: list[str]

    model_config = {"arbitrary_types_allowed": True}


class Findings(BaseModel):
    words: list[str] = []
    ngrams: list[str] = []
    regexes: list[str] = []

    @property
    def any(self) -> bool:
        return bool(self.words or self.ngrams or self.regexes)


def tokens(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _ppm(value: object, default: float) -> float:
    return default if value in (None, "default") else float(str(value))


def _regex(source: str) -> re.Pattern[str]:
    """Legacy JS literal `/body/flags` (only `i` matters here)."""
    match = re.fullmatch(r"/(.*)/([a-z]*)", source)
    if not match:
        return re.compile(source)
    body, flags = match.groups()
    return re.compile(body, re.IGNORECASE if "i" in flags else 0)


@cache
def slop_lists(language: str) -> SlopLists | None:
    raw = defs.load_lang("slopwords", language)
    if raw is None:
        return None
    assert isinstance(raw, dict)
    default = float(raw.get("default", 200))
    ngram_default = float(raw.get("ngram_default", 5))
    stop = frozenset(str(w).lower() for w in raw.get("stopwords") or [])
    return SlopLists(
        default_ppm=default,
        ngram_ppm=ngram_default,
        words={str(w).lower(): _ppm(v, default) for w, v in (raw.get("slopwords") or {}).items()},
        ngrams={
            tuple(t for t in tokens(str(n)) if t not in stop): _ppm(v, ngram_default)
            for n, v in (raw.get("ngrams") or {}).items()
        },
        regexes=[
            (str(r["name"]), _regex(str(r["pattern"])), _ppm(r.get("ppm"), default))
            for r in raw.get("regexes") or []
        ],
        stopwords=stop,
        forbidden_tropes=[str(t) for t in raw.get("forbidden_tropes") or []],
    )


def _count(sequence: list[str], gram: tuple[str, ...]) -> int:
    n = len(gram)
    return sum(1 for i in range(len(sequence) - n + 1) if tuple(sequence[i : i + n]) == gram)


def detect(
    prose: str, recent: Sequence[str], lists: SlopLists, custom_words: Sequence[str] = ()
) -> Findings:
    """What is overused: words and n-grams above their ppm, regexes above theirs; only items
    that the new prose contains."""
    window = "\n\n".join([*recent, prose])
    all_tokens = tokens(window)
    if not all_tokens:
        return Findings()
    total = len(all_tokens)
    new_tokens = set(tokens(prose))
    thresholds = dict(lists.words)
    for word in custom_words:
        thresholds.setdefault(word.lower(), lists.default_ppm)
    counts: dict[str, int] = {}
    for token in all_tokens:
        counts[token] = counts.get(token, 0) + 1
    words = sorted(
        w
        for w, allowed in thresholds.items()
        if w in new_tokens and counts.get(w, 0) / total * 1_000_000 > allowed
    )
    content = [t for t in all_tokens if t not in lists.stopwords]
    new_content = [t for t in tokens(prose) if t not in lists.stopwords]
    ngrams = sorted(
        " ".join(gram)
        for gram, allowed in lists.ngrams.items()
        if len(gram) >= 2
        and _count(new_content, gram)
        and _count(content, gram) / total * 1_000_000 > allowed
    )
    regexes = sorted(
        name
        for name, pattern, allowed in lists.regexes
        if pattern.search(prose) and len(pattern.findall(window)) / total * 1_000_000 > allowed
    )
    return Findings(words=words, ngrams=ngrams, regexes=regexes)
