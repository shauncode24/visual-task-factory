"""Tests for vtf.plugins.charts.generator."""

from __future__ import annotations

from itertools import combinations

import pytest

from vtf.core.schemas import Difficulty, ProfileSpec
from vtf.core.seeding import make_rng
from vtf.plugins.charts import generator as gen

SUBTYPES = ["bar", "grouped_bar", "line", "pie"]
CHARACTERISTICS = [c for c in gen.CHECKERS if c not in gen.TRENDS]


def compatible(names: tuple[str, ...]) -> bool:
    try:
        gen.check_compatible(names)
    except ValueError:
        return False
    return True


def test_pools_are_large_unique_and_short() -> None:
    for pool in gen.CATEGORY_POOLS.values():
        assert len(pool) >= 20
        assert len(set(pool)) == len(pool)
        assert max(map(len, pool)) <= 9


def test_sample_categories() -> None:
    picked = gen.sample_categories(make_rng(1), 16, gen.PRODUCTS)
    assert len(set(picked)) == 16
    months = gen.sample_categories(make_rng(1), 6, gen.MONTHS, ordered=True)
    start = gen.MONTHS.index(months[0])
    assert months == list(gen.MONTHS[start : start + 6])
    with pytest.raises(ValueError):
        gen.sample_categories(make_rng(1), 99, gen.PRODUCTS)


@pytest.mark.parametrize("distribution", ["uniform", "normal", "skewed", "clustered"])
def test_value_samplers_respect_bounds(distribution: str) -> None:
    values = gen.sample_values(make_rng(3), 2000, distribution, 10, 90)
    assert min(values) >= 10 and max(values) <= 90
    assert all(v.is_integer() for v in values)


@pytest.mark.parametrize("name", CHARACTERISTICS)
def test_applier_makes_its_checker_true(name: str) -> None:
    for seed in range(50):
        rng = make_rng(seed)
        values = gen.sample_values(rng, 8)
        original = list(values)
        changed = gen._APPLIERS[name](values, rng)
        assert gen.CHECKERS[name](changed)
        assert values == original  # returns a copy


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("zero_value", [1.0, 2.0]),
        ("negative_value", [0.0, 2.0]),
        ("duplicate_value", [1.0, 2.0]),
        ("near_identical_values", [50.0, 80.0]),
        ("one_extreme_value", [50.0, 80.0]),
        ("outlier", [10.0, 50.0, 80.0]),
        ("tied_max", [3.0, 3.0, 5.0]),
        ("increasing", [3.0, 2.0, 4.0]),
        ("decreasing", [3.0, 2.0, 4.0]),
        ("fluctuating", [1.0, 2.0, 3.0, 4.0]),
        ("cyclic", [1.0, 3.0, 2.0, 4.0, 3.0, 5.0]),
    ],
)
def test_checkers_reject_data_without_the_characteristic(name: str, values: list) -> None:
    assert not gen.CHECKERS[name](values)


@pytest.mark.parametrize("trend", gen.TRENDS)
def test_trend_generators(trend: str) -> None:
    for n in range(6, 17):
        for seed in range(20):
            assert gen.CHECKERS[trend](gen.generate_trend(make_rng(seed), n, trend))


def test_every_compatible_pair_and_trend_is_verified() -> None:
    combos = [(c,) for c in gen.CHECKERS]
    combos += [c for c in combinations(gen.CHECKERS, 2) if compatible(c)]
    for combo in combos:
        profile = ProfileSpec(characteristics=list(combo))
        for seed in range(3):
            values = gen.build_series(seed, 12, profile, (8.0, 15.0))
            assert all(gen.CHECKERS[c](values) for c in combo), combo


def test_contradictions_and_impossible_requests_raise() -> None:
    for pair in (["increasing", "decreasing"], ["tied_max", "one_extreme_value"]):
        with pytest.raises(ValueError):
            gen.build_series(1, 12, ProfileSpec(characteristics=pair))
    crowded = ["zero_value", "negative_value", "duplicate_value", "near_identical_values"]
    with pytest.raises(ValueError, match="50 tries"):
        gen.build_series(1, 4, ProfileSpec(characteristics=crowded))


def test_difficulty_table_covers_every_subtype_and_level() -> None:
    assert set(gen.DIFFICULTY_TABLE) == set(SUBTYPES)
    for levels in gen.DIFFICULTY_TABLE.values():
        assert set(levels) == set(Difficulty)


@pytest.mark.parametrize("subtype", SUBTYPES)
@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_sample_spec_is_valid_and_reproducible(subtype: str, difficulty: Difficulty) -> None:
    level = gen.DIFFICULTY_TABLE[subtype][difficulty]
    for seed in range(30):
        spec = gen.sample_spec(subtype, difficulty, ProfileSpec(), seed)
        assert spec == gen.sample_spec(subtype, difficulty, ProfileSpec(), seed)
        assert level.categories[0] <= len(spec.categories) <= level.categories[1]
        assert level.series[0] <= len(spec.series) <= level.series[1]
        for values in spec.series.values():
            assert all(v >= 0 for v in values)
            if subtype != "line":  # line series are offset, which shrinks the % gap
                assert gen.has_unique_max(values, level.gap_pct[0])
            else:
                assert values.count(max(values)) == 1
        if subtype == "pie":
            values = next(iter(spec.series.values()))
            assert 3 <= len(values) <= 8
            assert min(values) / sum(values) >= 0.04
        else:
            assert spec.y_max > max(max(v) for v in spec.series.values())
    assert gen.sample_spec(subtype, difficulty, ProfileSpec(), 1) != gen.sample_spec(
        subtype, difficulty, ProfileSpec(), 2
    )


@pytest.mark.parametrize("trend", gen.TRENDS)
@pytest.mark.parametrize("difficulty", [Difficulty.MEDIUM, Difficulty.HARD])
def test_line_specs_follow_the_trend_in_every_series(
    trend: str, difficulty: Difficulty
) -> None:
    for seed in range(20):
        spec = gen.sample_spec("line", difficulty, ProfileSpec(characteristics=[trend]), seed)
        assert all(gen.CHECKERS[trend](v) for v in spec.series.values())


def test_pie_rejects_unsuitable_characteristics() -> None:
    for name in ("zero_value", "negative_value", "increasing"):
        with pytest.raises(ValueError):
            gen.sample_spec("pie", Difficulty.EASY, ProfileSpec(characteristics=[name]), 1)


@pytest.mark.parametrize("gap", [50, 35, 25, 18, 12, 8, 5, 3, 2, 1])
def test_top2_gap_knob_is_exact(gap: float) -> None:
    for seed in range(40):
        spec = gen.sample_spec(
            "bar", Difficulty.MEDIUM, ProfileSpec(), seed, knobs={"top2_gap_pct": gap}
        )
        values = sorted(next(iter(spec.series.values())), reverse=True)
        assert len(values) == 6
        assert (values[0] - values[1]) * 100 == gap * values[0]
        assert values[2] < values[1]


@pytest.mark.parametrize("load", [4, 6, 8, 10, 12, 14, 16, 20])
def test_category_load_knob(load: int) -> None:
    spec = gen.sample_spec(
        "bar", Difficulty.EASY, ProfileSpec(), 5, knobs={"category_load": load}
    )
    values = sorted(next(iter(spec.series.values())), reverse=True)
    assert len(spec.categories) == load
    assert (values[0] - values[1]) * 100 == 15 * values[0]


def test_unknown_or_misplaced_knob_raises() -> None:
    with pytest.raises(ValueError):
        gen.sample_spec("bar", Difficulty.EASY, ProfileSpec(), 1, knobs={"nope": 1})
    with pytest.raises(ValueError):
        gen.sample_spec("pie", Difficulty.EASY, ProfileSpec(), 1, knobs={"category_load": 6})


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_argmax_is_unique_over_200_seeds(difficulty: Difficulty) -> None:
    minimum = gen.DIFFICULTY_TABLE["bar"][difficulty].gap_pct[0]
    for seed in range(200):
        spec = gen.sample_spec("bar", difficulty, ProfileSpec(), seed)
        assert gen.has_unique_max(next(iter(spec.series.values())), minimum)
