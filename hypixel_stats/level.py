"""Hypixel network level and Bedwars star formulas.

The Hypixel API returns raw counters (``networkExp``, ``Bedwars.Experience``).
Turning those into the numbers people actually quote requires two formulas,
both of which live here so they can be unit-tested in isolation.
"""
from __future__ import annotations

import math

# ---------------------------------------------------------------- network level

# Hypixel's level curve below 100 is linear in a transformed domain:
#
#   exp_for_level(L) = 1250 * (L - 1) ** 2 + 8750 * (L - 1)
#
# Solving for L gives the inverse used by every stats site. These are exact
# inverses of each other -- see tests/test_level.py::test_inverse.

_EXP_A = 1250.0
_EXP_B = 8750.0


def exp_for_level(level: float) -> float:
    """Exp required to *reach* ``level`` (level 1 == 0 exp)."""
    n = level - 1.0
    return _EXP_A * n * n + _EXP_B * n


def level_for_exp(exp: int | float | None) -> float:
    """Invert :func:`exp_for_level`.

    ``exp == 0`` maps to level 1 (a brand-new account), not 0, so that this
    stays a true inverse of :func:`exp_for_level`. Missing/negative input is
    floored at 1.0 as well -- Hypixel never reports a sub-1 level.

    The result is continuous; callers usually want :func:`display_level`.
    """
    if exp is None or exp <= 0:
        return 1.0
    # L = 1 - B/(2A) + sqrt( (B/(2A))**2 + exp/A )
    #   = 1 - 3.5 + sqrt(12.25 + exp/1250)
    out = 1.0 - (_EXP_B / (2.0 * _EXP_A)) + math.sqrt(
        (_EXP_B / (2.0 * _EXP_A)) ** 2 + exp / _EXP_A
    )
    return out


def display_level(exp: int | float | None) -> int:
    """Whole-number level, the way the in-game sidebar shows it.

    Floored rather than rounded: the sidebar shows 99 until you actually
    cross into 100.
    """
    return max(1, int(level_for_exp(exp)))


def prestige(level: int) -> int:
    """Network prestige bracket (every 100 levels)."""
    return max(0, level // 100)


# ---------------------------------------------------------------- bedwars star

# Community-derived tier table. Experience needed per star increases at each
# prestige (100 stars). Exact values for the first few brackets; beyond 1000
# stars the game uses the last bracket repeatedly.
_BW_BRACKETS: tuple[tuple[int, int], ...] = (
    # (stars_in_bracket, exp_per_star)
    (100, 500),    # 0     - 100
    (100, 1000),   # 100   - 200
    (100, 2000),   # 200   - 300
    (100, 3500),   # 300   - 400
    (100, 5000),   # 400   - 500
    (100, 5000),   # 500   - 600
    (100, 5000),   # 600   - 700
    (100, 5000),   # 700   - 800
    (100, 5000),   # 800   - 900
    (100, 5000),   # 900   - 1000
)


def bedwars_star(exp: int | float | None) -> int:
    """Bedwars star level from raw ``Bedwars.Experience``.

    Walks the tier table, subtracting each bracket's cost until the remaining
    exp no longer covers a full star. Anything above bracket 10 keeps costing
    5000 exp/star, which matches the in-game behaviour.
    """
    if not exp or exp <= 0:
        return 0
    remaining = float(exp)
    star = 0
    for count, per_star in _BW_BRACKETS:
        bracket_cost = count * per_star
        if remaining >= bracket_cost:
            remaining -= bracket_cost
            star += count
            continue
        star += int(remaining // per_star)
        return star
    # Past the table: 5000 exp per star, forever.
    star += int(remaining // 5000)
    return star


def bedwars_prestige(star: int) -> str:
    """Human-facing Bedwars prestige name for a star count."""
    brackets = [
        (0, "Stone"), (100, "Iron"), (200, "Gold"), (300, "Diamond"),
        (400, "Emerald"), (500, "Sapphire"), (600, "Ruby"), (700, "Crystal"),
        (800, "Opal"), (900, "Amethyst"), (1000, "Rainbow"),
    ]
    name = "Stone"
    for threshold, label in brackets:
        if star >= threshold:
            name = label
    return name


# ---------------------------------------------------------------- ratios

def ratio(num: int | float | None, den: int | float | None) -> float | None:
    """Safe division: ``None`` when the denominator is missing or zero.

    This matters more than it looks -- a player who never played a gamemode
    has ``None`` for both counters, and reporting that as ``0.00`` FKDR is
    wrong (it implies they played and lost).
    """
    if num is None or not den:
        return None
    return round(float(num) / float(den), 2)
