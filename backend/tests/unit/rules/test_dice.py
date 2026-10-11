import pytest

from app.domain.rules.dice import DiceError, Rng, roll


@pytest.mark.feature("TI-04")
def test_same_seed_gives_same_sequence() -> None:
    a, b = Rng.from_seed(42), Rng.from_seed(42)
    assert [a.randint(1, 20) for _ in range(50)] == [b.randint(1, 20) for _ in range(50)]


@pytest.mark.feature("TI-04")
def test_state_roundtrips_through_json_and_continues_identically() -> None:
    rng = Rng.from_seed(7)
    rng.randint(1, 6)
    restored = Rng.model_validate_json(rng.model_dump_json())
    assert [rng.randint(1, 100) for _ in range(10)] == [restored.randint(1, 100) for _ in range(10)]


@pytest.mark.feature("TI-04")
def test_d20_covers_all_faces_roughly_uniformly() -> None:
    rng = Rng.from_seed(1)
    counts = [0] * 21
    for _ in range(20_000):
        counts[rng.randint(1, 20)] += 1
    assert counts[0] == 0
    assert all(800 < c < 1200 for c in counts[1:])


def test_randint_rejects_empty_range() -> None:
    with pytest.raises(ValueError):
        Rng.from_seed(1).randint(5, 4)


@pytest.mark.feature("TI-04")
@pytest.mark.parametrize(
    ("notation", "low", "high"),
    [("1d20", 1, 20), ("d6", 1, 6), ("3d6", 3, 18), ("2d10+5", 7, 25), ("1d4 - 1", 0, 3)],
)
def test_roll_totals_stay_in_range(notation: str, low: int, high: int) -> None:
    rng = Rng.from_seed(3)
    for _ in range(200):
        result = roll(notation, rng)
        assert low <= result.total <= high
        assert result.total == sum(result.kept) + result.modifier


def test_keep_and_drop_select_the_right_dice() -> None:
    rng = Rng.from_seed(9)
    for notation, pick in [("4d6kh3", max), ("4d6kl1", min)]:
        result = roll(notation, rng)
        assert len(result.rolls) == 4
        assert pick(result.rolls) in result.kept
    dropped = roll("4d6dl1", rng)
    assert sorted(dropped.kept) == sorted(dropped.rolls)[1:]
    dropped_high = roll("4d6dh1", rng)
    assert sorted(dropped_high.kept) == sorted(dropped_high.rolls)[:-1]


@pytest.mark.parametrize(
    "notation", ["", "d", "1d0", "0d6", "1d6x", "1d6kh5", "101d6", "1d1001", "2d"]
)
def test_bad_notation_is_rejected(notation: str) -> None:
    with pytest.raises(DiceError):
        roll(notation, Rng.from_seed(1))


def test_randint_rejects_ranges_wider_than_64_bits_instead_of_hanging() -> None:
    rng = Rng.from_seed(1)
    with pytest.raises(ValueError):
        rng.randint(0, 1 << 64)
    assert 0 <= rng.randint(0, (1 << 64) - 1) < 1 << 64
