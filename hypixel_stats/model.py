"""Turn a raw ``/v2/player`` body into a flat record."""
from __future__ import annotations

from typing import Any

from .level import bedwars_prestige, bedwars_star, display_level, level_for_exp, prestige, ratio


def _dig(d: dict[str, Any] | None, *keys: str) -> Any:
    """Nested dict access that tolerates missing intermediate keys."""
    cur: Any = d
    for k in keys:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def summarize(body: dict[str, Any]) -> dict[str, Any]:
    """Flatten one API response.

    Returns a record with a stable key set so CSV output never has ragged rows.
    Missing values are ``None``, never ``0`` -- see ``level.ratio`` for why.
    """
    p = body.get("player")

    if not p:
        # Banned, nicked, or never joined. Distinct from "not found" upstream.
        return {
            "query": body.get("_query", ""),
            "uuid": None,
            "name": None,
            "found": False,
            "hidden": True,
            "note": "player hidden or never joined Hypixel",
        }

    exp = p.get("networkExp")
    lvl_float = level_for_exp(exp)
    lvl = display_level(exp)

    bw = _dig(p, "stats", "Bedwars")
    bw_exp = bw.get("Experience") if isinstance(bw, dict) else None
    bw_star = bedwars_star(bw_exp)

    sw = _dig(p, "stats", "SkyWars")
    sw_level = _dig(sw, "level") if isinstance(sw, dict) else None

    return {
        "query": body.get("_query", ""),
        "uuid": p.get("uuid"),
        "name": p.get("displayname"),
        "found": True,
        "hidden": False,
        # Hypixel network level
        "level": lvl,
        "level_exact": round(lvl_float, 2),
        "level_prestige": prestige(lvl),
        "network_exp": exp,
        # Cosmetic rank (MVP++, YOUTUBE, staff...). None == default rank.
        "rank": p.get("rank") or p.get("newPackageRank") or p.get("monthlyPackageRank"),
        "karma": p.get("karma"),
        # Bedwars
        "bw_star": bw_star,
        "bw_prestige": bedwars_prestige(bw_star),
        "bw_exp": bw_exp,
        "bw_wins": _dig(bw, "wins_bedwars"),
        "bw_losses": _dig(bw, "losses_bedwars"),
        "bw_kills": _dig(bw, "kills_bedwars"),
        "bw_deaths": _dig(bw, "deaths_bedwars"),
        "bw_final_kills": _dig(bw, "final_kills_bedwars"),
        "bw_final_deaths": _dig(bw, "final_deaths_bedwars"),
        "bw_fkdr": ratio(_dig(bw, "final_kills_bedwars"), _dig(bw, "final_deaths_bedwars")),
        "bw_wlr": ratio(_dig(bw, "wins_bedwars"), _dig(bw, "losses_bedwars")),
        # SkyWars
        "sw_level": sw_level,
        "sw_wins": _dig(sw, "wins"),
        "sw_kills": _dig(sw, "kills"),
        "sw_deaths": _dig(sw, "deaths"),
        "sw_kdr": ratio(_dig(sw, "kills"), _dig(sw, "deaths")),
        # Meta
        "first_login": p.get("firstLogin"),
        "last_login": p.get("lastLogin"),
        "last_logout": p.get("lastLogout"),
    }


# Column order for CSV output. Keep in sync with summarize().
CSV_COLUMNS = [
    "query", "name", "uuid",
    "level", "level_exact", "level_prestige", "network_exp",
    "rank", "karma",
    "bw_star", "bw_prestige", "bw_wins", "bw_losses",
    "bw_kills", "bw_deaths", "bw_final_kills", "bw_final_deaths",
    "bw_fkdr", "bw_wlr",
    "sw_level", "sw_wins", "sw_kills", "sw_deaths", "sw_kdr",
    "first_login", "last_login", "last_logout",
    "found", "hidden",
]
