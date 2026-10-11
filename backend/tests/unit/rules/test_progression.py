import pytest

from app.domain.characters.actor import Actor, CharacterRules, max_health, new_actor
from app.domain.characters.skills import SkillRegistry
from app.domain.errors import RuleViolation
from app.domain.rules.progression import award_experience, scale_xp

RULES = CharacterRules()


def actor(id: str = "hero", level: int = 1, is_npc: bool = False) -> Actor:
    return new_actor(RULES, SkillRegistry(), id=id, name=id.title(), level=level, is_npc=is_npc)


@pytest.mark.feature("FP-035")
def test_level_one_award_is_unscaled_and_overflow_rolls_over_at_two_thirds() -> None:
    hero = actor()
    [award] = award_experience(hero, RULES, 100)
    assert award.levels_gained == 1
    assert (hero.level, hero.experience) == (2, 0)
    hero = actor()
    award_experience(hero, RULES, 99)
    award_experience(hero, RULES, 21)
    assert hero.level == 2
    assert hero.experience == pytest.approx(40 / 3)


@pytest.mark.feature("FP-035")
def test_awards_above_level_one_are_divided_by_level_over_two() -> None:
    hero = actor(level=4)
    [award] = award_experience(hero, RULES, 80)
    assert (award.applied, hero.experience, hero.level) == (40, 40, 4)


@pytest.mark.feature("FP-035")
def test_raw_awards_bypass_scaling_cap_and_rollover() -> None:
    hero = actor(level=4)
    award_experience(hero, RULES, 80, raw=True)
    assert hero.experience == 80
    hero = actor()
    [award] = award_experience(hero, RULES, 250, raw=True)
    assert (award.levels_gained, hero.level, hero.experience) == (2, 3, 50)
    award_experience(hero, RULES, -500, raw=True)
    assert hero.experience == 0


@pytest.mark.feature("BUG-03")
def test_regression_xp_is_scaled_exactly_once() -> None:
    assert scale_xp(80, 4) == 40
    assert scale_xp(80, 1) == 80
    assert scale_xp(0, 5) == 0


@pytest.mark.feature("BUG-03")
@pytest.mark.parametrize("amount", [-1, 100.5, 10_000])
def test_regression_gameplay_xp_is_capped(amount: float) -> None:
    with pytest.raises(RuleViolation) as info:
        award_experience(actor(), RULES, amount)
    assert info.value.code == "xp_out_of_range"


@pytest.mark.feature("FP-035")
def test_party_members_get_the_original_award_scaled_by_their_own_level() -> None:
    leader = actor("leader", level=4)
    same = actor("same", level=4, is_npc=True)
    low = actor("low", level=2, is_npc=True)
    outsider = actor("outsider", level=2, is_npc=True)
    leader.party_member_ids = ["same", "low", "leader"]
    awards = award_experience(leader, RULES, 100, party=[same, low, outsider])
    assert [a.actor_id for a in awards] == ["leader", "same", "low"]
    assert (leader.experience, same.experience) == (50, 50)
    assert low.level == 3 and low.experience == 0  # 100 / (2 / 2) = 100 -> level-up
    assert outsider.experience == 0


@pytest.mark.feature("FP-035")
def test_npc_awards_are_not_shared() -> None:
    npc = actor("npc", is_npc=True)
    friend = actor("friend", is_npc=True)
    npc.party_member_ids = ["friend"]
    assert len(award_experience(npc, RULES, 50, party=[friend])) == 1
    assert friend.experience == 0


@pytest.mark.feature("FP-035")
def test_level_up_heals_fully() -> None:
    hero = actor()
    hero.health = 1
    award_experience(hero, RULES, 100)
    assert hero.health == max_health(hero, RULES) == 30


@pytest.mark.feature("BUG-07")
def test_regression_xp_never_levels_beyond_the_level_cap() -> None:
    hero = actor(level=20)
    award_experience(hero, RULES, 500, raw=True)
    assert (hero.level, hero.experience) == (20, 500)
