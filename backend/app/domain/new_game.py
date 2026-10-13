"""New game (FP-047, NF-12): validated character creation and the state skeleton the world is
generated into. Source: `api.js` `POST /api/new-game`, `attribute-skill-allocator.js`.

Point spending uses the same bounds as every other write path (BUG-07).
"""

from app.domain.characters.actor import max_health, new_actor, set_attribute, set_skill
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
    character = character or start.character
    if character is None:
        if not profile.default_player_name:
            raise RuleViolation("character_required", "this world profile has no character")
        character = CharacterSpec(name=profile.default_player_name)
    registry = SkillRegistry.default()
    player = new_actor(
        rules.character, registry, id=PLAYER_ID, name=character.name, level=profile.starting_level
    )
    player.description = character.description or profile.default_player_description
    player.class_name, player.race = character.class_name, character.race
    player.gender, player.currency = character.gender, profile.starting_currency
    for attribute, value in character.attributes.items():
        set_attribute(player, rules.character, registry, attribute, value)
    for skill, value in character.skills.items():
        set_skill(player, rules.character, registry, skill, value)
    player.health = max_health(player, rules.character)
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
