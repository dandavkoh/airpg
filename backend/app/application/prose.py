"""Slop reduction for narration (FP-021, NF-12). Source: `api.js` `applySlopRemoval`, config
`slop_remover_base_attempts` (2).

Detection is a pure function per campaign language; when it finds something, a rewrite call
tries again up to `slop_attempts` times. The last text is always delivered: an AI error or a
still imperfect rewrite never fails the turn.
"""

import logging
from collections.abc import Callable

from app.ai.context import system_prompt, user_prompt
from app.ai.gateway import AIError, AIGateway, Message, TextRequest, TextResult
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.slop import Findings, detect, slop_lists

log = logging.getLogger(__name__)

PURPOSE = "slop"


async def deslop(
    gateway: AIGateway,
    state: GameState,
    prose: str,
    rules: CampaignRules,
    *,
    attempts: int | None = None,
    turn_id: str | None,
    on_call: Callable[[str, TextResult, int], None] | None = None,
) -> tuple[str, Findings | None]:
    lists = slop_lists(state.language)
    if lists is None or not rules.slop_attempts or not prose.strip():
        return prose, None
    attempts = rules.slop_attempts if attempts is None else attempts  # 0: found, not rewritten
    recent = [h.content for h in state.history[-12:] if h.role == "assistant" and h.content]
    first = findings = detect(prose, recent, lists, state.world.custom_slop_words)
    for _ in range(attempts):
        if not findings.any:
            break
        req = TextRequest(
            purpose=PURPOSE,
            system=system_prompt(state.world, state.language),
            messages=[
                Message(
                    "user",
                    user_prompt(
                        "slop_remover",
                        state,
                        prose=prose,
                        words=findings.words,
                        ngrams=findings.ngrams,
                        regexes=findings.regexes,
                        tropes=lists.forbidden_tropes,
                    ),
                )
            ],
            turn_id=turn_id,
        )
        try:
            result = await gateway.complete_text(req)
        except AIError as exc:
            log.warning("slop_rewrite_skipped", extra={"code": exc.code})
            break
        if on_call:
            on_call(PURPOSE, result, 1)
        if result.text.strip():
            prose = result.text.strip()
        findings = detect(prose, recent, lists, state.world.custom_slop_words)
    return prose, first if first.any else None
