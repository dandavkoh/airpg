"""Prompt context from the game state (architecture §7.5): system prompt and the rendered
`<gameState>` block. Entities appear with their ids, which structured answers must use."""

from typing import Any

from app.ai.prompts import render
from app.domain import defs
from app.domain.characters.actor import Actor, max_health
from app.domain.characters.needs import default_need_bars, is_active, threshold
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.world.clock import clock
from app.domain.world.profile import WorldProfile

HISTORY_ENTRIES = 12  # ponytail: fixed recent window; summaries replace it in B6 (FP-023)


def banned_tropes() -> list[str]:
    raw = defs.load("banned_tropes")
    assert isinstance(raw, dict)
    return [str(t) for t in raw.get("banned_tropes") or []]


def system_prompt(world: WorldProfile, language: str) -> str:
    return render(
        "system.j2",
        genre=world.genre,
        tone=world.tone,
        language=language,
        banned_tropes=banned_tropes(),
        extra_instructions=world.writing_style_notes,
    )


def user_prompt(task: str, state: GameState, **context: Any) -> str:
    return render(
        "base_context.j2",
        task=f"tasks/{task}.j2",
        preamble=state.world.context_preamble,
        game_state=game_state(state),
        **context,
    )


def _needs(player: Actor) -> list[dict[str, object]]:
    """Need bars with the sentence of their current threshold (FP-039, legacy prompt text)."""
    bars = default_need_bars().bars
    views: list[dict[str, object]] = []
    for bar_id, value in player.need_bars.items():
        bar = bars.get(bar_id)
        if bar is None or not is_active(bar, player, in_party=False, was_in_party=False):
            continue
        level = threshold(bar, value)
        views.append(
            {
                "id": bar_id,
                "name": bar.name,
                "value": round(value),
                "max": bar.max,
                "sentence": level.sentence.replace("%CHARACTER%", player.name) if level else "",
                "effect": level.effect if level else "",
            }
        )
    return views


def game_state(state: GameState, rules: CampaignRules | None = None) -> str:
    rules = rules or CampaignRules()
    player = state.actors[state.player_id]
    here = state.locations.get(player.location_id or "")
    present = [
        a
        for a in state.actors.values()
        if here and a.location_id == here.id and a.id != player.id and not a.hidden_from_player
    ]
    exits = [
        (e, state.locations[e.to_location_id])
        for e in state.exits.values()
        if here and e.from_location_id == here.id
    ]
    equipped = set(player.gear.values())
    return render(
        "game_state.j2",
        state=state,
        world=state.world,
        player=player,
        player_max_health=max_health(player, rules.character),
        location=here,
        region=state.regions.get(here.region_id) if here else None,
        present=present,
        exits=exits,
        equipped=equipped,
        history=state.history[-HISTORY_ENTRIES:],
        clock=clock(state.calendar, state.time),
        needs=_needs(player),
        open_quests=[q for q in state.quests.values() if not q.completed],
    )
