"""Item modules, implants and spells (FP-180, FP-181, FP-182) after `legacy/docs/mods/
modules.md`, `docs/classes/ActorAttachmentSystem.md` and `modding/ActorActivatableSystem.js`.
The fixture: the hero wears a sword with two crystal slots (the ember crystal in one) and has
the optic implant in; a loose frost crystal x2 and a second implant are in the inventory."""

import pytest
from pydantic import TypeAdapter

from app.ai.proposals import apply_all, apply_changes, module_command
from app.ai.schemas.changes import AnyChange
from app.application.crafting_service import install_module, remove_module, set_implant
from app.domain.characters.actor import max_health
from app.domain.characters.spells import ManaUsage, Spell, SpellRules, SpellText, spell_cost
from app.domain.characters.status_effects import EffectModifier, StatusEffect
from app.domain.combat import resolve
from app.domain.commands import (
    EditSpell,
    Holder,
    InstallImplant,
    MoveThing,
    RemoveImplant,
    SpendNeed,
)
from app.domain.encounter import AttackSpec, TargetSpec
from app.domain.errors import RuleViolation
from app.domain.items.thing import ModuleSlot, Thing
from app.domain.modifiers import external_modifiers
from app.domain.rules.campaign import CampaignRules
from app.domain.state import GameState, invariant_violations
from app.domain.world.profile import ModuleSlotType
from tests.factories import small_state

RULES = CampaignRules()
CHANGE: TypeAdapter[AnyChange] = TypeAdapter(AnyChange)


def _state() -> GameState:
    state = small_state()
    tough = StatusEffect(
        id="tough",
        name="Tough",
        description="Hard skin.",
        attributes=[EffectModifier(target="constitution", amount=4)],
    )
    state.things |= {
        "frost-crystal": Thing(
            id="frost-crystal",
            name="Frost Crystal",
            module_type="crystal",
            attribute_bonuses={"dexterity": 2},
            effects_on_equipper=[tough],
        ),
        "bolt": Thing(
            id="bolt", name="Bolt", gear_slot="hands", module_slots=[ModuleSlot(type="module")]
        ),
        "ear": Thing(
            id="ear", name="Ear Implant", implant_slot="auditory", attribute_bonuses={"wisdom": 1}
        ),
        "eye-2": Thing(id="eye-2", name="Second Eye", implant_slot="ocular"),
    }
    state.actors["hero"].inventory |= {"frost-crystal": 2, "bolt": 1, "ear": 1, "eye-2": 1}
    state.world.module_slot_types.append(ModuleSlotType(id="module", label="Module"))
    return state


# --- modules (FP-180) ----------------------------------------------------------------------


@pytest.mark.feature("FP-180")
def test_installing_splits_one_piece_and_the_bonuses_count_while_equipped() -> None:
    state = _state()
    hero = state.actors["hero"]
    hero.health = max_health(hero, RULES.character, external_modifiers(state, hero)) / 2
    before_ratio = hero.health / max_health(hero, RULES.character, external_modifiers(state, hero))
    after = install_module(state, "sword", "frost-crystal", None, RULES)
    sword = after.things["sword"]
    (piece,) = [m for m in sword.installed_module_ids if m != "ember-crystal"]
    hero = after.actors["hero"]
    assert (
        piece != "frost-crystal"
        and hero.inventory["frost-crystal"] == 1
        and hero.inventory[piece] == 1
    )
    mods = external_modifiers(after, hero)
    assert any(m.target == "dexterity" and m.amount == 2 for m in mods)
    assert any(m.target == "constitution" and m.amount == 4 for m in mods)  # equipper effect
    ratio = hero.health / max_health(hero, RULES.character, mods)
    assert ratio == pytest.approx(before_ratio)
    assert invariant_violations(after) == []


@pytest.mark.feature("FP-180")
@pytest.mark.parametrize(
    ("base", "module", "slot", "code"),
    [
        ("sword", "sword", None, "invalid_action"),  # self-installation
        ("sword", "tea", None, "not_a_module"),
        ("tea", "frost-crystal", None, "no_module_slots"),
        ("bolt", "frost-crystal", None, "slots_full"),  # no crystal slot on the bolt
        ("sword", "frost-crystal", "module", "wrong_slot"),
        ("sword", "ember-crystal", None, "already_installed"),
        ("sword", "ghost", None, "unknown_reference"),
    ],
)
def test_module_install_rules(base: str, module: str, slot: str | None, code: str) -> None:
    with pytest.raises(RuleViolation) as caught:
        install_module(_state(), base, module, slot, RULES)
    assert caught.value.code == code


@pytest.mark.feature("FP-180")
def test_full_slots_and_removal() -> None:
    state = install_module(_state(), "sword", "frost-crystal", None, RULES)  # both slots used
    with pytest.raises(RuleViolation, match="no free 'crystal' slot"):
        install_module(state, "sword", "frost-crystal", None, RULES)
    removed = remove_module(state, "sword", "ember-crystal", RULES)
    assert "ember-crystal" in removed.actors["hero"].inventory
    assert "ember-crystal" not in removed.things["sword"].installed_module_ids
    with pytest.raises(RuleViolation, match="not in"):
        remove_module(removed, "sword", "ember-crystal", RULES)


@pytest.mark.feature("FP-180")
def test_a_module_from_the_floor_moves_to_the_item_holder_and_modules_travel_along() -> None:
    state = _state()
    state.locations["square"].things["frost-crystal"] = state.actors["hero"].inventory.pop(
        "frost-crystal"
    )
    state.things["frost-crystal"].module_type = "module"
    after = install_module(state, "bolt", "frost-crystal", None, RULES)
    (piece,) = after.things["bolt"].installed_module_ids
    assert (
        piece in after.actors["hero"].inventory
        and after.locations["square"].things["frost-crystal"] == 1
    )
    moved = apply_all(
        after,
        [
            MoveThing(
                thing_id="bolt",
                count=1,
                source=Holder(kind="actor", id="hero"),
                target=Holder(kind="actor", id="mira"),
            )
        ],
        RULES,
    )
    assert moved.actors["mira"].inventory.keys() >= {"bolt", piece}  # the module came along
    assert invariant_violations(moved) == []


@pytest.mark.feature("FP-180")
def test_fitted_items_cannot_be_split_or_used_up_for_crafting() -> None:
    from app.domain.items.handling import usable

    state = _state()
    state.actors["hero"].gear = {}
    with pytest.raises(RuleViolation, match="remove the modules"):
        usable(state, "sword")


@pytest.mark.feature("FP-180")
def test_module_proposals_go_through_the_same_rules() -> None:
    change = CHANGE.validate_python(
        {"type": "module_installed", "actor_id": "hero", "base_id": "sword", "module_id": "tea"}
    )
    result = apply_changes(_state(), [change], RULES)
    assert [r.code for r in result.rejected] == ["not_a_module"]
    ok = CHANGE.validate_python(
        {
            "type": "module_installed",
            "actor_id": "hero",
            "base_id": "sword",
            "module_id": "frost-crystal",
        }
    )
    assert apply_changes(_state(), [ok], RULES).rejected == []
    assert module_command(_state(), "sword", "frost-crystal").module_split_id


@pytest.mark.feature("FP-180")
def test_target_effects_of_weapon_and_modules_apply_on_a_hit() -> None:
    state = _state()
    chill = StatusEffect(id="chilled", name="Chilled", description="Slow.", remaining_minutes=5)
    state.things["ember-crystal"].effects_on_target = [chill]
    state.actors["mira"].health = 500
    spec = AttackSpec(
        attacker_id="hero",
        targets=[TargetSpec(target_id="mira")],
        weapon_id="sword",
        attack_skill="Melee Combat",
    )
    for seed in range(30):  # find a hit
        state.rng.state = seed
        outcomes, commands = resolve(state.model_copy(deep=True), spec, RULES, "square")
        if outcomes[0].result.damage > 0:
            break
    after = apply_all(state, commands, RULES)
    assert "chilled" in {e.id for e in after.actors["mira"].status_effects}


# --- implants (FP-181) ---------------------------------------------------------------------


@pytest.mark.feature("FP-181")
def test_implants_slot_duplicate_capacity_and_inventory_sync() -> None:
    state = set_implant(_state(), "ear", True, RULES)
    assert state.actors["hero"].implants["auditory"] == ["ear"]
    with pytest.raises(RuleViolation, match="already implanted|is implanted"):
        set_implant(state, "ear", True, RULES)
    with pytest.raises(RuleViolation, match="full"):  # one per slot by default
        set_implant(state, "eye-2", True, RULES)
    roomy = CampaignRules(implant_capacity=2)
    assert apply_all(state, [InstallImplant(actor_id="hero", item_id="eye-2", capacity=2)], roomy)
    with pytest.raises(RuleViolation, match="not an implant"):
        set_implant(state, "tea", True, RULES)
    given = apply_all(
        state,
        [
            MoveThing(
                thing_id="ear",
                count=1,
                source=Holder(kind="actor", id="hero"),
                target=Holder(kind="actor", id="mira"),
            )
        ],
        RULES,
    )
    assert (
        "auditory" not in given.actors["hero"].implants
        or given.actors["hero"].implants["auditory"] == []
    )
    removed = apply_all(state, [RemoveImplant(actor_id="hero", item_id="ear")], RULES)
    assert (
        "auditory" not in removed.actors["hero"].implants
        and "ear" in removed.actors["hero"].inventory
    )


# --- spells (FP-182) -----------------------------------------------------------------------


@pytest.mark.feature("FP-182")
@pytest.mark.parametrize(("usage", "cost"), [("low", 10), ("medium", 25), ("high", 50)])
@pytest.mark.parametrize("caster_level", [1, 7, 20])
def test_a_spell_costs_its_base_cost_at_any_level(
    usage: str, cost: float, caster_level: int
) -> None:
    """Spells have no level of their own; they grow with the caster, the mana bar does not, so
    the default cost stays the base cost of the usage."""
    spell = Spell(
        id="s", name="S", description="d", mana_usage=ManaUsage(usage), effect_summary="e"
    )
    assert spell_cost(spell, SpellRules(), caster_level) == cost


@pytest.mark.feature("FP-182")
def test_a_custom_cost_formula_sees_the_casters_level_and_the_usage_rank() -> None:
    spell = Spell(
        id="s", name="S", description="d", mana_usage=ManaUsage.MEDIUM, effect_summary="e"
    )
    assert spell_cost(spell, SpellRules(cost_formula="baseCost * level"), 4) == 100
    assert spell_cost(spell, SpellRules(cost_formula="baseCost + usageRank"), 4) == 27


@pytest.mark.feature("FP-182")
def test_mana_is_spent_exactly_and_never_below_zero() -> None:
    state = _state()
    state.actors["hero"].need_bars["mana"] = 30
    after = apply_all(state, [SpendNeed(actor_id="hero", bar_id="mana", amount=25)], RULES)
    assert after.actors["hero"].need_bars["mana"] == 5
    with pytest.raises(RuleViolation, match="less than"):
        apply_all(after, [SpendNeed(actor_id="hero", bar_id="mana", amount=10)], RULES)


@pytest.mark.feature("FP-182")
def test_learning_is_validated() -> None:
    learn = {
        "type": "spell_learned",
        "actor_id": "hero",
        "name": "Frost Touch",
        "description": "Cold hands.",
        "mana_usage": "medium",
        "effect_summary": "Chills a target.",
    }
    result = apply_changes(_state(), [CHANGE.validate_python(learn)], RULES)
    assert [s.name for s in result.state.actors["hero"].spells] == ["Spark", "Frost Touch"]
    again = apply_changes(result.state, [CHANGE.validate_python(learn | {"name": "spark"})], RULES)
    assert [r.code for r in again.rejected] == ["already_known"]
    away = apply_changes(_state(), [CHANGE.validate_python(learn | {"actor_id": "ghost"})], RULES)
    assert [r.code for r in away.rejected] == ["unknown_reference"]


@pytest.mark.feature("FP-182")
def test_a_spell_is_edited_in_place_and_keeps_its_id() -> None:
    text = SpellText(
        name="Ember",
        description="A warm spark.",
        effect_summary="Lights a fire.",
        mana_usage="medium",
    )
    result = apply_all(_state(), [EditSpell(actor_id="hero", spell_id="spark", text=text)], RULES)
    [spell] = result.actors["hero"].spells
    assert (spell.id, spell.name, spell.mana_usage, spell.description) == (
        "spark",
        "Ember",
        ManaUsage.MEDIUM,
        "A warm spark.",
    )


@pytest.mark.feature("FP-182")
def test_an_edited_spell_must_exist_and_keep_a_unique_name() -> None:
    frost = Spell(
        id="frost", name="Frost", description="d", mana_usage=ManaUsage.LOW, effect_summary="e"
    )
    state = _state()
    state.actors["hero"].spells.append(frost)
    clash = SpellText(name="spark", description="d", effect_summary="e", mana_usage="low")
    with pytest.raises(RuleViolation) as twice:
        apply_all(state, [EditSpell(actor_id="hero", spell_id="frost", text=clash)], RULES)
    assert twice.value.code == "already_known"
    with pytest.raises(RuleViolation) as gone:
        apply_all(state, [EditSpell(actor_id="hero", spell_id="ghost", text=clash)], RULES)
    assert gone.value.code == "unknown_reference"
