from collections.abc import Callable

import pytest
from pydantic import ValidationError

from app.domain.errors import RuleViolation
from app.domain.items.thing import ModuleSlot, Thing
from app.domain.state import GameState, invariant_violations
from app.domain.story.trackers import Tracker
from app.domain.world.calendar import Calendar
from app.domain.world.exits import Exit
from app.domain.world.time import GameTime
from tests.factories import small_state


def _violations(change: Callable[[GameState], object]) -> list[str]:
    state = small_state()
    change(state)
    return invariant_violations(state)


@pytest.mark.feature("TI-15")
def test_small_state_is_consistent_and_survives_a_json_roundtrip() -> None:
    state = small_state()
    assert invariant_violations(state) == []
    again = GameState.model_validate_json(state.model_dump_json(), strict=True)
    assert again == state
    assert again.actors["mira"].pending_abilities[4][0].name == "Cold Tolerance"


@pytest.mark.feature("FP-069")
def test_game_time_is_day_index_plus_minute_and_only_moves_forward() -> None:
    t = GameTime.from_total_minutes(58 * 1440 + 1438)
    assert (t.day_index, t.minute, t.total_minutes) == (58, 1438, 84958)
    assert t.plus(3) == GameTime(day_index=59, minute=1)
    with pytest.raises(RuleViolation, match="elapsed minutes"):
        t.plus(-1)
    with pytest.raises(ValidationError):
        GameTime(day_index=0, minute=1440)


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize("bad", ['"2 Stunden"', '"10:30"', '"1.000"', '"600"', "600.5"])
def test_stored_state_is_read_strictly_so_localized_numbers_never_slip_in(bad: str) -> None:
    """Lax pydantic would read "1.000" as 1 (German thousands separator = 1000). Stored
    state is therefore always validated with `strict=True` (persistence does the same)."""
    raw = small_state().model_dump_json().replace('"minute":600', f'"minute":{bad}', 1)
    assert raw != small_state().model_dump_json()
    with pytest.raises(ValidationError):
        GameState.model_validate_json(raw, strict=True)
    assert GameState.model_validate_json(small_state().model_dump_json(), strict=True)


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize("tag", ["en", "de", "fr-CA", "zh-Hant-TW"])
def test_campaign_language_is_a_bcp47_tag(tag: str) -> None:
    assert GameState.model_validate(small_state().model_dump() | {"language": tag}).language == tag


@pytest.mark.feature("TI-15")
@pytest.mark.parametrize("tag", ["", "english", "de_DE", "e"])
def test_invalid_language_tags_are_rejected(tag: str) -> None:
    with pytest.raises(ValidationError, match="language"):
        GameState.model_validate(small_state().model_dump() | {"language": tag})


@pytest.mark.feature("FP-070")
def test_calendar_references_are_indices_that_must_exist() -> None:
    calendar = small_state().calendar.model_dump()
    calendar["months"][0]["season"] = 9
    with pytest.raises(ValidationError, match="unknown season"):
        Calendar.model_validate(calendar)
    calendar = small_state().calendar.model_dump()
    calendar["holidays"][0]["day"] = 31
    with pytest.raises(ValidationError, match="does not exist"):
        Calendar.model_validate(calendar)


@pytest.mark.feature("FP-060")
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (lambda s: setattr(s.actors["hero"], "location_id", "nowhere"), "unknown location"),
        (lambda s: setattr(s.locations["kitchen"], "region_id", "nowhere"), "unknown region"),
        (lambda s: setattr(s, "player_id", "mira"), "not a player actor"),
        (lambda s: s.actors.update(ghost=s.actors["mira"]), "has id 'mira'"),
        (lambda s: setattr(s.actors["mira"], "faction_id", "nobody"), "unknown faction"),
        (lambda s: s.quests["broth"].__setattr__("giver_id", "nobody"), "unknown actor"),
        (lambda s: s.mystery_threads["arrival"].box_ids.append("x"), "unknown mystery box"),
    ],
)
def test_references_must_exist(change: Callable[[GameState], object], expected: str) -> None:
    assert any(expected in p for p in _violations(change))


@pytest.mark.feature("FP-061")
def test_region_hierarchy_must_not_cycle() -> None:
    def cycle(s: GameState) -> None:
        s.regions["village"].parent_region_id = "cellars"

    assert any("cycle" in p for p in _violations(cycle))


@pytest.mark.feature("FP-063")
def test_bidirectional_exits_need_their_reverse_except_towards_a_stub() -> None:
    assert _violations(lambda s: s.exits.pop("e2")) == [
        "exit e1: bidirectional but the reverse exit is missing"
    ]
    # e3 leads to an unexpanded stub: its reverse appears on expansion (FP-062)
    assert _violations(lambda s: None) == []
    loop = Exit(id="e9", from_location_id="cellar", to_location_id="nowhere", name="Hole")
    assert any("unknown location" in p for p in _violations(lambda s: s.exits.update(e9=loop)))


def _put_chest_into_its_own_content(s: GameState) -> None:
    pouch = s.things["coin-pouch"]
    pouch.is_container = True
    pouch.contents["chest"] = 1
    del s.locations["square"].things["chest"]


@pytest.mark.feature("FP-080")
@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            lambda s: s.locations["kitchen"].things.update(tea=1),
            "held by actor hero and location kitchen",
        ),
        (lambda s: s.actors["hero"].inventory.pop("tea"), "held by nobody"),
        (lambda s: _put_chest_into_its_own_content(s), "inside itself"),
        (lambda s: s.actors["hero"].gear.update({"left-hand": "tea"}), "does not fit"),
        (lambda s: s.actors["hero"].gear.update({"head": "chest"}), "not in the inventory"),
    ],
)
def test_every_thing_has_exactly_one_holder(
    change: Callable[[GameState], object], expected: str
) -> None:
    assert any(expected in p for p in _violations(change))


@pytest.mark.feature("FP-180")
def test_module_rules() -> None:
    def second_install(s: GameState) -> None:
        s.things["shard"] = Thing(id="shard", name="Shard", module_type="crystal")
        s.actors["hero"].inventory["shard"] = 1
        s.things["sword"].installed_module_ids.append("shard")
        s.things["sword"].installed_module_ids.append("eye")

    assert any("installed 'eye' is not a module" in p for p in _violations(second_install))

    def held_elsewhere(s: GameState) -> None:
        del s.actors["hero"].inventory["ember-crystal"]
        s.locations["square"].things["ember-crystal"] = 1

    assert any("held elsewhere" in p for p in _violations(held_elsewhere))
    assert any(
        "unknown module slot type" in p
        for p in _violations(
            lambda s: s.things["sword"].module_slots.append(ModuleSlot(type="rune"))
        )
    )
    with pytest.raises(ValidationError, match="module slots itself"):
        Thing(
            id="x",
            name="X",
            gear_slot="hands",
            module_type="crystal",
            module_slots=[ModuleSlot(type="crystal")],
        )
    with pytest.raises(ValidationError, match="only equippable items"):
        Thing(id="x", name="X", module_slots=[ModuleSlot(type="crystal")])
    with pytest.raises(ValidationError, match="more modules than module slots"):
        Thing(id="x", name="X", gear_slot="hands", installed_module_ids=["a"])


@pytest.mark.feature("FP-181")
def test_implants_stay_in_the_inventory_and_fit_their_slot() -> None:
    assert any(
        "not an implant for 'spinal'" in p
        for p in _violations(lambda s: s.actors["hero"].implants.update(spinal=["eye"]))
    )
    assert any(
        "not in the inventory" in p
        for p in _violations(lambda s: s.actors["hero"].inventory.pop("eye"))
    )


def test_only_containers_have_contents() -> None:
    with pytest.raises(ValidationError, match="only containers"):
        Thing(id="x", name="X", contents={"y": 1})


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "countdown"},
        {"kind": "progress", "value": 1},
        {"kind": "text", "text": "a", "value": 2},
    ],
)
def test_tracker_value_must_match_its_kind(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="needs exactly"):
        Tracker.model_validate({"id": "t", "name": "T", "updated": {}} | fields)


def test_loading_an_inconsistent_state_fails() -> None:
    data = small_state().model_dump()
    data["actors"]["hero"]["location_id"] = "nowhere"
    with pytest.raises(ValidationError, match="invariant violation"):
        GameState.model_validate(data)


def test_copies_share_the_frozen_history_entries_but_not_the_list() -> None:
    """B8 performance: a deep copy shares the immutable entries; appending to the copy
    leaves the original alone, and an entry cannot be changed in place."""
    state = small_state()
    copy = state.model_copy(deep=True)
    assert copy.history[0] is state.history[0] and copy.history is not state.history
    copy.history.append(copy.history[0].model_copy(update={"id": "new-entry"}))
    assert len(state.history) == len(copy.history) - 1
    assert copy.actors["hero"] is not state.actors["hero"]
    with pytest.raises(ValidationError):
        state.history[0].content = "rewritten"  # type: ignore[misc]
