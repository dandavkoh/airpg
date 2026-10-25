"""New game (FP-047, NF-12): validated character creation and the state skeleton the world is
generated into. Source: `api.js` `POST /api/new-game`, `attribute-skill-allocator.js`.

Point spending uses the same bounds as every other write path (BUG-07).
"""

from app.domain.characters.actor import (
    SKILL_BASELINE,
    Actor,
    max_health,
    new_actor,
    set_attribute,
    set_skill,
)
from app.domain.characters.needs import default_need_bars, init_need_bars
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spec import CharacterSpec
from app.domain.errors import RuleViolation
from app.domain.fields import Language
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.dice import Rng
from app.domain.state import GameState
from app.domain.world.profile import StartProfile

PLAYER_ID = "player"


def skeleton(
    start: StartProfile,
    character: CharacterSpec | None,
    *,
    language: Language | None,
    seed: int,
    rules: CampaignRules,
) -> GameState:
    """Player, world profile, calendar, factions and skills; no places yet. Raises
    `RuleViolation` for invalid point spending."""
    profile = start.profile
    registry = SkillRegistry.default(profile.default_skills)
    player = new_player(start, character, rules, registry)
    init_need_bars(player, default_need_bars())
    return GameState(
        language=language or profile.language,
        world=profile,
        calendar=start.calendar,
        time=start.start_time,
        rng=Rng.from_seed(seed),
        player_id=PLAYER_ID,
        actors={PLAYER_ID: player},
        locations={},
        regions={},
        factions={f.id: f for f in profile.default_factions},
        skills=registry.skills,
    )


def _cheapest_first(wanted: dict[str, int], current: dict[str, int], base: int) -> list[str]:
    """Lowerings first: they free the points a raise listed before them may need."""
    return sorted(wanted, key=lambda key: wanted[key] - current.get(key, base))


def new_player(
    start: StartProfile,
    character: CharacterSpec | None,
    rules: CampaignRules,
    registry: SkillRegistry,
) -> Actor:
    """The player character from the choices (default: the profile's template). A
    `RuleViolation` names the field it is about."""
    profile = start.profile
    character = character or start.character
    if character is None:
        if not profile.default_player_name:
            raise RuleViolation("character_required", "this world profile has no character")
        character = CharacterSpec(name=profile.default_player_name)
    player = new_actor(
        rules.character, registry, id=PLAYER_ID, name=character.name, level=profile.starting_level
    )
    player.description = character.description or profile.default_player_description
    player.class_name, player.race = character.class_name, character.race
    player.gender, player.currency = character.gender, profile.starting_currency
    try:
        for key in _cheapest_first(character.attributes, player.attributes, 0):
            field: tuple[str, ...] = ("attributes", key)
            set_attribute(player, rules.character, registry, key, character.attributes[key])
        for key in _cheapest_first(character.skills, player.skills, SKILL_BASELINE):
            field = ("skills", key)
            set_skill(player, rules.character, registry, key, character.skills[key])
    except RuleViolation as exc:
        raise RuleViolation(exc.code, str(exc), field) from exc
    player.health = max_health(player, rules.character)
    return player
