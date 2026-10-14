"""Plot notes of the background plot prompts (FP-024). Source: `api.js` plot summary
(`:10651`), plot expander (`:10734`), plot analysis (`:11298`), tonal-scale evaluation;
`defs/unified_tonal_scale.yaml`.

One background answer keeps a running summary, possible next beats and the tone per axis
of the unified tonal scale (1-5). The narrator sees them; they change nothing else.
"""

from pydantic import BaseModel, Field

from app.domain.fields import Label, Text


class PlotNotes(BaseModel):
    summary: Text = ""
    upcoming: list[Text] = Field(default=[], max_length=5)
    tone: dict[Label, int] = {}  # tonal scale axis -> level 1-5
    turn: int = Field(0, ge=0)  # the turn the notes were written after
