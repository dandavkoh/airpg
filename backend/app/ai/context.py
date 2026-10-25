"""Prompt context from the game state (architecture §7.5): system prompt and the rendered
`<gameState>` block. Entities appear with their ids, which structured answers must use."""

from typing import Any

from app.ai.prompts import render
from app.domain import defs
from app.domain.characters.actor import Actor, max_health
from app.domain.characters.dispositions import dispositions, label
from app.domain.characters.needs import default_need_bars, is_active, threshold
from app.domain.characters.spells import spell_cost
from app.domain.combat import is_hostile
from app.domain.items.load import load
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState
from app.domain.story.factions import reached_tier
from app.domain.story.history import HistoryEntry
from app.domain.story.lorebooks import matching
from app.domain.story.mysteries import active_threads
from app.domain.story.trackers import tracker_lines
from app.domain.world.clock import clock
from app.domain.world.location import WeatherExposure
from app.domain.world.profile import WorldProfile
from app.domain.world.vehicles import aboard
from app.domain.world.weather import LocalWeather, local_weather

HISTORY_ENTRIES = 12  # raw entries in the prompt; older story comes as scene summaries (FP-023)


def banned_tropes(language: str) -> list[str]:
    """FP-022 in the campaign language; none without a list for it (NF-12)."""
    raw = defs.load_lang("banned_tropes", language)
    if raw is None:
        return []
    assert isinstance(raw, dict)
    return [str(t) for t in raw.get("banned_tropes") or []]


def system_prompt(world: WorldProfile, language: str) -> str:
    return render(
        "system.j2",
        genre=world.genre,
        tone=world.tone,
        language=language,
        banned_tropes=banned_tropes(language),
        extra_instructions=world.writing_style_notes,
        tonal_scale=tonal_scale(world),
    )


def tonal_scale(world: WorldProfile) -> str:
    """The profile's tonal scale as named levels (legacy `unifiedTonalScale`); the nearest
    level of each set axis, empty without any."""
    raw = defs.load("unified_tonal_scale")
    assert isinstance(raw, dict)
    lines = []
    for axis, value in world.tonal_scale.model_dump().items():
        if value is None:
            continue
        spec = raw["axes"][axis]
        levels = spec["levels"]
        level = levels[min(max(round(value), 1), len(levels)) - 1]
        lines.append(
            f"- {spec['title']} ({spec['framing']}): {level['name']}. {level['description']}"
        )
    return "Keep the story on this tonal scale:\n" + "\n".join(lines) if lines else ""


def user_prompt(task: str, state: GameState, **context: Any) -> str:
    return scene_prompt(task, state, None, **context)


def scene_prompt(task: str, state: GameState, at: str | None, **context: Any) -> str:
    """`at`: show this location as the scene instead of the player's (offscreen events)."""
    return render(
        "base_context.j2",
        task=f"tasks/{task}.j2",
        preamble=state.world.context_preamble,
        character_instructions=state.world.character_instructions,
        game_state=game_state(state, at=at),
        lore=lore(state, at, str(context.get("action", ""))),
        **context,
    )


def lore(state: GameState, at: str | None, action: str) -> list[str]:
    """FP-075: lorebook entries for the scene (legacy context: action, place, region and the
    characters present)."""
    if not state.lorebooks:
        return []
    here = state.locations.get(at or state.actors[state.player_id].location_id or "")
    region = state.regions.get(here.region_id) if here else None
    names = [
        a.name
        for a in state.actors.values()
        if here and a.location_id == here.id and not a.hidden_from_player
    ]
    text = " ".join([action, here.name if here else "", region.name if region else "", *names])
    rules = state.rules or CampaignRules()
    return [e.content for e in matching(list(state.lorebooks.values()), text, rules.lore_tokens)]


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


HIDDEN_KINDS = frozenset(
    {"admin", "gm-prompt", "gm-answer", "while-away"}
)  # FP-010, FP-162, FP-028


def game_state(state: GameState, rules: CampaignRules | None = None, at: str | None = None) -> str:
    rules = rules or state.rules or CampaignRules()
    player = state.actors[state.player_id]
    here = state.locations.get(at or player.location_id or "")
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
    vehicle = state.locations.get(aboard(state, here.id if here else None) or "")
    return render(
        "game_state.j2",
        vehicle=vehicle,
        state=state,
        world=state.world,
        player=player,
        player_max_health=max_health(player, rules.character),
        location=here,
        region=state.regions.get(here.region_id) if here else None,
        present=present,
        hostile={a.id for a in present if is_hostile(state, a)},
        feelings={a.id: _feelings(a, player.id) for a in present},
        recall=rules.max_memories_to_recall,
        standing_labels={
            f.id: reached_tier(f.reputation_tiers, player.faction_standings.get(f.id, 0))
            for f in state.factions.values()
        },
        exits=exits,
        equipped=equipped,
        installed={m for t in state.things.values() for m in t.installed_module_ids},
        implanted={i for ids in player.implants.values() for i in ids},
        spell_costs={
            a.id: {sp.id: spell_cost(sp, rules.spells, a.level) for sp in a.spells}
            for a in [player, *present]
        },
        mana_bar=rules.spells.need_bar,
        # the player's spell limit without `forget_to_learn`: the story teaches none (FP-182)
        spells_full=bool(rules.max_spells)
        and len(player.spells) >= rules.max_spells
        and not rules.forget_to_learn,
        history=recent_history(state),
        summaries=state.scenes[-rules.max_scene_summaries :],
        guidance=state.player_guidance,
        clock=clock(state.calendar, state.time),
        weather=local_weather(state.regions, here)
        if here
        else LocalWeather(exposure=WeatherExposure.NONE),
        needs=_needs(player),
        load=load(state, player, rules.character),
        open_quests=[q for q in state.quests.values() if not q.completed],
        trackers=tracker_lines(state.trackers.values(), state.time),
        mystery_threads=active_threads(state)[: rules.max_mystery_threads],
        plot=state.plot,
    )


def recent_history(state: GameState) -> list[HistoryEntry]:
    """The newest entries not yet covered by a scene summary, at most `HISTORY_ENTRIES`;
    game master entries that are hidden from the story (`@@`, admin tools) are left out."""
    entries = state.history
    if state.scenes:
        end = state.scenes[-1].end_entry_id
        ids = [h.id for h in entries]
        if end in ids:
            entries = entries[ids.index(end) + 1 :]
    return [h for h in entries if h.kind not in HIDDEN_KINDS][-HISTORY_ENTRIES:]


def _feelings(actor: Actor, target_id: str) -> list[str]:
    """Non-neutral disposition axes as their threshold labels (FP-040)."""
    values = actor.dispositions.get(target_id, {})
    return [
        f"{kind}: {label(kind, v)}"
        for kind, v in values.items()
        if v and kind in dispositions().types
    ]


# (direction, magnitude) of a `need` change, and the bar's trigger list for it
_NEED_TRIGGERS = (
    ("increase", "small", "small_increase"),
    ("increase", "medium", "medium_increase"),
    ("increase", "large", "large_increase"),
    ("increase", "all", "fill_completely"),
    ("decrease", "small", "small_decrease"),
    ("decrease", "medium", "medium_decrease"),
    ("decrease", "large", "large_decrease"),
    ("decrease", "all", "empty_completely"),
)


def need_triggers(player: Actor) -> list[dict[str, object]]:
    """For the extraction prompt: what moves each of the player's bars and by how much
    (legacy `need-bar-definitions`); time alone moves them by itself."""
    bars = default_need_bars().bars
    views: list[dict[str, object]] = []
    for bar_id in player.need_bars:
        bar = bars.get(bar_id)
        if bar is None or not is_active(bar, player, in_party=False, was_in_party=False):
            continue
        rules = [
            {"direction": d, "magnitude": m, "triggers": getattr(bar, key)}
            for d, m, key in _NEED_TRIGGERS
            if getattr(bar, key)
        ]
        views.append(
            {"id": bar_id, "name": bar.name, "description": bar.description, "rules": rules}
        )
    return views


def disposition_types() -> list[dict[str, object]]:
    """For the extraction prompt: what moves each axis (legacy `npc-memories`, events)."""
    raw = defs.load("dispositions")
    assert isinstance(raw, dict)
    return [
        {
            "key": key,
            "description": conf.get("description", ""),
            "up": conf.get("move_up", []),
            "down": [*conf.get("move_down", []), *conf.get("move_way_down", [])],
        }
        for key, conf in raw["dispositions"].items()
    ]
