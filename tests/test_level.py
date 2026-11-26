"""Offline tests for the level formulas."""
from __future__ import annotations

import math

import pytest

from hypixel_stats.level import (
    bedwars_prestige,
    bedwars_star,
    display_level,
    exp_for_level,
    level_for_exp,
    prestige,
    ratio,
)


@pytest.mark.parametrize("level", [1, 2, 5, 10, 25, 50, 99, 100])
def test_inverse(level: float) -> None:
    """level_for_exp() must invert exp_for_level() exactly."""
    exp = exp_for_level(level)
    assert level_for_exp(exp) == pytest.approx(level, abs=1e-9)


def test_inverse_roundtrip_on_exp() -> None:
    """exp -> level -> exp must round-trip. exp=0 is the level-1 anchor."""
    for exp in (0, 1_000, 50_000, 500_000, 5_000_000):
        back = exp_for_level(level_for_exp(exp))
        assert back == pytest.approx(exp, abs=1e-6)


def test_level_zero_guards() -> None:
    """Zero/missing exp is a brand-new account: level 1, not 0."""
    assert level_for_exp(None) == 1.0
    assert level_for_exp(0) == 1.0
    assert level_for_exp(-5) == 1.0
    assert display_level(None) == 1


def test_display_level_known_points() -> None:
    # exp_for_level(L) = 1250*(L-1)^2 + 8750*(L-1), so:
    #   L=1 -> 0        L=2 -> 10000      L=3 -> 22500      L=10 -> 180000
    assert exp_for_level(1) == 0
    assert exp_for_level(2) == 10000
    assert exp_for_level(3) == 22500
    assert exp_for_level(10) == 180000

    assert display_level(0) == 1
    assert display_level(9999) == 1
    assert display_level(10000) == 2
    assert display_level(22499) == 2
    assert display_level(22500) == 3


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5, 10, 20, 50])
def test_display_level_boundary_is_exact(level: int) -> None:
    """At each integer boundary the float must not land just below it.

    This is the bug the first version had: level_for_exp(8750) returned
    1.8874 because the caller expected 8750 to mean level 2, when the
    formula actually puts level 2 at 10000. Keeping display_level exact at
    every boundary stops that class of mistake from resurfacing.
    """
    exact = exp_for_level(level)
    assert display_level(int(exact)) == level
    if level > 1:
        assert display_level(int(exact) - 1) == level - 1


def test_prestige() -> None:
    assert prestige(0) == 0
    assert prestige(99) == 0
    assert prestige(100) == 1
    assert prestige(250) == 2


# ---------------------------------------------------------------- bedwars

def test_bedwars_zero() -> None:
    assert bedwars_star(None) == 0
    assert bedwars_star(0) == 0
    assert bedwars_star(-100) == 0


def test_bedwars_first_bracket() -> None:
    # 0-100 stars cost 500 exp each.
    assert bedwars_star(500) == 1
    assert bedwars_star(49_999) == 99
    assert bedwars_star(50_000) == 100


def test_bedwars_second_bracket() -> None:
    # 100-200 stars cost 1000 exp each: 50_000 (bracket 1) + 1000 == 101.
    assert bedwars_star(51_000) == 101


def test_bedwars_prestige_names() -> None:
    assert bedwars_prestige(0) == "Stone"
    assert bedwars_prestige(150) == "Iron"
    assert bedwars_prestige(1050) == "Rainbow"


# ---------------------------------------------------------------- ratio

def test_ratio_none_denominator() -> None:
    """Missing denominator must be None, not 0.0 -- see level.ratio docstring."""
    assert ratio(10, 0) is None
    assert ratio(10, None) is None
    assert ratio(None, 5) is None


def test_ratio_computes() -> None:
    assert ratio(10, 4) == 2.5
    assert ratio(0, 4) == 0.0
