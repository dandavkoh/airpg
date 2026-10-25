"""Every value a world profile offers reaches the game: prompts, rules or display."""

import pytest

from app.ai.context import game_state, scene_prompt, system_prompt
from app.ai.prompts import render
from app.application.campaign_service import scene
from app.application.images import image_prompt
from app.domain.characters.skills import SkillRegistry
from app.domain.characters.spec import CharacterSpec
from app.domain.new_game import skeleton
from app.domain.rules.campaign import CampaignRules
from app.domain.world.profile import StartProfile, TonalScale
from app.persistence.migrations import migrate
from tests.factories import small_state

pytestmark = pytest.mark.feature("FP-076")


def test_the_tonal_scale_of_the_profile_reaches_the_system_prompt() -> None:
    state = small_state()
    assert "Idealism" not in system_prompt(state.world, "en")
    state.world.tonal_scale = TonalScale(idealism=4, grit=1.4)
    shown = system_prompt(state.world, "en")
    assert "Idealism (How the universe treats hope): Hopeful" in shown
    assert "Grit (How the world looks and feels): Pristine" in shown
    assert "Focus" not in shown  # unset axes stay out


def test_setting_values_reach_every_scene() -> None:
    state = small_state()
    state.world.difficulty = "harsh"
    state.world.currency_notes = "A loaf costs 2 pennies."
    shown = game_state(state)
    assert "<difficulty>harsh</difficulty>" in shown
    assert "<currencyNotes>A loaf costs 2 pennies.</currencyNotes>" in shown
    for season in state.calendar.seasons:
        season.day_length_minutes = 540
    assert '<season daylight_minutes="540">' in game_state(state)


def test_class_race_gender_and_personality_reach_every_scene() -> None:
    state = small_state()
    hero, mira = state.actors["hero"], state.actors["mira"]
    hero.class_name, hero.race, hero.gender = "Ranger", "Elf", "female"
    mira.race, mira.personality.traits = "Human", "Gruff, generous"
    shown = game_state(state)
    assert "<class>Ranger</class>" in shown and "<race>Elf</race>" in shown
    assert "<gender>female</gender>" in shown
    assert "Human" in shown and "    Personality: Gruff, generous" in shown


def test_custom_module_and_implant_names_are_used_in_the_scene() -> None:
    state = small_state()
    hero = state.actors["hero"]
    hero.implants = {"head": ["sword"]}
    state.world.implant_label, state.world.module_label = "Cyberware", "Materia"
    shown = game_state(state)
    assert "(Cyberware)" in shown and "(implant)" not in shown
    view = scene(state, CampaignRules())
    assert (view.implant_label, view.module_label) == ("Cyberware", "Materia")
    state.world.implant_label, state.world.module_label = "Implant", "Module"
    view = scene(state, CampaignRules())
    assert (view.implant_label, view.module_label) == (None, None)  # the UI's own words


@pytest.mark.parametrize("task", ["npc_details", "expand_location", "hostile_arrival"])
def test_character_instructions_reach_the_prompts_that_create_characters(task: str) -> None:
    state = small_state()
    state.world.character_instructions = "Everyone owns a goat."
    context = {
        "npc_details": {"npcs": [state.actors["mira"]]},
        "expand_location": {
            "location": state.locations["store-door"],
            "origin": state.locations["square"],
            "existing_exits": [],
            "attributes": ["strength"],
            "gear_slots": ["hands"],
            "important_left": 0,
        },
        "hostile_arrival": {"location": state.locations["square"], "count": 1, "faction": None},
    }[task]
    prompt = scene_prompt(task, state, None, abilities_per_level=3, **context)
    assert "Everyone owns a goat." in prompt


def test_character_instructions_stay_out_of_other_prompts() -> None:
    state = small_state()
    state.world.character_instructions = "Everyone owns a goat."
    assert "goat" not in scene_prompt("question", state, None, question="Who?")


def test_the_starting_location_type_shapes_the_start_region() -> None:
    state = small_state()
    state.world.starting_location_type = "harbor town"
    shown = render(
        "base_context.j2",
        task="tasks/start_region.j2",
        game_state="",
        player=state.actors["hero"],
        world=state.world,
        region_name="the starting region",
        region_description="",
        entered_from=None,
        seasons=[],
    )
    assert "Starting location type: harbor town" in shown


def test_the_profiles_skills_replace_the_built_in_ones() -> None:
    assert "sailing" not in SkillRegistry.default().skills
    state = small_state()
    world = state.world.model_copy(update={"default_skills": ["Sailing", "Knots"]})
    start = StartProfile(profile=world, calendar=state.calendar)
    made = skeleton(start, CharacterSpec(name="Ana"), language=None, seed=1, rules=CampaignRules())
    assert set(made.skills) == {"sailing", "knots"}
    assert set(made.actors["player"].skills) == {"sailing", "knots"}


def test_the_image_prefix_of_the_kind_comes_first() -> None:
    world = small_state().world.model_copy(
        update={
            "image_prefix_character": "Oil painting.",
            "image_prefix_item": "Product shot.",
            "image_prefix_location": "Wide angle.",
            "image_prefix_scenery": "Landscape.",
        }
    )
    assert image_prompt(world, "actor", " A farmer. ") == "Oil painting.\n\nA farmer."
    assert image_prompt(world, "thing", "A cup.") == "Product shot.\n\nA cup."
    assert image_prompt(world, "location", "A hall.") == "Wide angle.\n\nA hall."
    assert image_prompt(world, "exit", "A road.") == "Landscape.\n\nA road."
    assert image_prompt(world, "faction", "A banner.") == "A banner."  # no prefix for it
    assert len(image_prompt(world, "actor", "x" * 5000)) == 2000


@pytest.mark.feature("FP-102")
def test_version_1_saves_lose_the_unused_faction_count_rule() -> None:
    raw = small_state().model_dump(mode="json") | {"schema_version": 1}
    raw["rules"] = CampaignRules().model_dump(mode="json") | {"faction_count": 7}
    migrated = migrate(raw)
    assert "faction_count" not in migrated["rules"]
    assert CampaignRules.model_validate(migrated["rules"]) == CampaignRules()
    assert migrate(raw | {"rules": None})["rules"] is None
