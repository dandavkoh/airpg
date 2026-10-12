"""Shared field types for persisted models: length-bounded text and the campaign language.

Free text is campaign-language narrative (names, descriptions). The limits are generous
upper bounds derived from the 28 legacy saves (longest description 3121 characters, longest
world-profile instruction 7502, longest chat entry ~137k) – they stop runaway input, not prose.
"""

from typing import Annotated

from pydantic import Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Label = Annotated[str, StringConstraints(max_length=200)]
Text = Annotated[str, StringConstraints(max_length=10_000)]
LongText = Annotated[str, StringConstraints(max_length=50_000)]

# BCP-47 language tag, e.g. "en", "de", "fr-CA" (architecture §7.6, TI-15).
Language = Annotated[str, StringConstraints(pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")]

Level = Annotated[int, Field(ge=1)]
Count = Annotated[int, Field(ge=1)]
Minutes = Annotated[int, Field(ge=0)]
