"""Hidden characters and perception (FP-052). Source: `api.js`
`runAutomaticHiddenNpcChecksForCurrentPlayer`, `buildHiddenNpcOpposedPlausibility`,
`getHidePerceptionCheckSettings`; scenarios HIDE-1..8.

Hiding and noticing are opposed checks with the world profile's attributes and skills
(`hiding_*`, `perception_*`); without them dexterity/stealth and wisdom/perception are used.
A hidden character is left out of the scene and of every prompt; the dead are never hidden.
"""

from app.domain.characters.actor import Actor, check_side
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from app.domain.rules.checks import CheckResult, CheckSide, resolve_opposed_check
from app.domain.state import GameState


def sense_side(state: GameState, actor: Actor, rules: CampaignRules, *, hiding: bool) -> CheckSide:
    """The actor's stealth (`hiding`) or perception values for a check."""
    world = state.world
    attribute = (world.hiding_attribute if hiding else world.perception_attribute) or (
        "dexterity" if hiding else "wisdom"
    )
    skill = (world.hiding_skill if hiding else world.perception_skill) or (
        "stealth" if hiding else "perception"
    )
    return check_side(
        actor,
        rules.character,
        skill=skill if skill in state.skills else None,
        attribute=attribute if attribute in actor.attributes else None,
        modifiers=external_modifiers(state, actor),
    )


def contest(
    state: GameState, rules: CampaignRules, npc: Actor, *, npc_hides: bool, die: int | None = None
) -> CheckResult:
    """The player's perception against the character's hiding (`npc_hides`: the character
    is the one rolling, HIDE-4). `die` sets the roller's d20 (FP-005). Uses `state.rng`."""
    player = state.actors[state.player_id]
    scene = state.locations[player.location_id or ""]
    seeker = sense_side(state, player, rules, hiding=False)
    hider = sense_side(state, npc, rules, hiding=True)
    side, opponent = (hider, seeker) if npc_hides else (seeker, hider)
    return resolve_opposed_check(
        rules.checks, state.rng, level=scene.base_level, side=side, opponent=opponent, die=die
    )


def hidden_here(state: GameState) -> list[Actor]:
    here = state.actors[state.player_id].location_id
    return [
        a
        for a in state.actors.values()
        if a.is_npc and a.hidden_from_player and not a.is_dead and a.location_id == here
    ]
