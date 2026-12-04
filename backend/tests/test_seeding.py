"""Tests for vtf.core.seeding."""

from __future__ import annotations

import numpy as np

from vtf.core.seeding import derive_seed, make_rng


def test_derive_seed_is_deterministic_and_bounded() -> None:
    s1 = derive_seed(42, "charts", "bar", 0)
    s2 = derive_seed(42, "charts", "bar", 0)
    assert isinstance(s1, int)
    assert s1 == s2
    assert 0 <= s1 < 2**63


def test_derive_seed_distinguishes_label_boundaries() -> None:
    assert derive_seed(42, "a", "bc") != derive_seed(42, "ab", "c")
    assert derive_seed(42, "bar", 0) != derive_seed(43, "bar", 0)


def test_make_rng_is_reproducible() -> None:
    seed = derive_seed(42, "charts", "bar")
    draws_a = make_rng(seed).random(5)
    draws_b = make_rng(seed).random(5)
    assert isinstance(make_rng(seed), np.random.Generator)
    assert np.array_equal(draws_a, draws_b)

    other_draws = make_rng(derive_seed(42, "charts", "line")).random(5)
    assert not np.array_equal(draws_a, other_draws)
