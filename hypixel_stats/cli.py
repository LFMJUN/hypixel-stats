"""CLI entry point: ``hypixel-stats <command>``."""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any, Iterable

from .api import ApiError, Client, cache_dir
from .model import CSV_COLUMNS, summarize


def _load_dotenv() -> None:
    """Read KEY=VALUE lines from `.env` if present. No third-party dependency."""
    p = Path.cwd() / ".env"
    if not p.is_file():
        return
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip().strip("'\""))
    except OSError:
        pass


def _read_targets(path: Path) -> list[str]:
    """One name/UUID per line; `#` comments and blanks skipped; order preserved."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(line)
    return out


def _fmt(v: Any) -> str:
    return "" if v is None else str(v)


# ---------------------------------------------------------------- commands

def cmd_key(args: argparse.Namespace) -> int:
    with Client(args.key, use_cache=False) as c:
        try:
            body = c.status()
        except ApiError as e:
            print(f"key check failed: {e}", file=sys.stderr)
            return 1
    online = body.get("playerCount")
    print("key OK")
    print(f"  players online : {online}")
    print(f"  cache dir      : {cache_dir()}")
    return 0


def cmd_player(args: argparse.Namespace) -> int:
    with Client(args.key, use_cache=not args.no_cache, verbose=args.verbose) as c:
        try:
            body = c.player(args.query)
        except ApiError as e:
            print(f"lookup failed: {e}", file=sys.stderr)
            return 1
    body["_query"] = args.query
    rec = summarize(body)

    if args.json:
        print(json.dumps(rec, indent=2, ensure_ascii=False))
        return 0

    if rec.get("hidden"):
        print(f"{args.query}: {rec['note']}")
        return 0

    print(rec["name"])
    print(f"  uuid      {rec['uuid']}")
    print(f"  level     {rec['level']}  (exact {rec['level_exact']}, prestige {rec['level_prestige']})")
    print(f"  rank      {rec['rank'] or 'default'}")
    print(f"  karma     {_fmt(rec['karma'])}")
    if rec["bw_star"]:
        print(f"  bedwars   star {rec['bw_star']} ({rec['bw_prestige']})  "
              f"wins {_fmt(rec['bw_wins'])}  fkdr {_fmt(rec['bw_fkdr'])}")
    if rec["sw_level"] or rec["sw_wins"]:
        print(f"  skywars   level {_fmt(rec['sw_level'])}  "
              f"wins {_fmt(rec['sw_wins'])}  kdr {_fmt(rec['sw_kdr'])}")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    targets = _read_targets(Path(args.input))
    if not targets:
        print(f"no targets in {args.input}", file=sys.stderr)
        return 1

    records: list[dict[str, Any]] = []
    errors = 0
    with Client(args.key, use_cache=not args.no_cache, verbose=args.verbose) as c:
        for i, q in enumerate(targets, 1):
            print(f"[{i}/{len(targets)}] {q}", file=sys.stderr, end="", flush=True)
            try:
                body = c.player(q)
            except ApiError as e:
                errors += 1
                print(f"  ERR {e}", file=sys.stderr)
                records.append({"query": q, "found": False, "hidden": True,
                                "note": f"error: {e}"})
                continue
            body["_query"] = q
            rec = summarize(body)
            records.append(rec)
            if rec.get("hidden"):
                print(f"  hidden", file=sys.stderr)
            else:
                print(f"  {rec['name']}  lvl {rec['level']}", file=sys.stderr)

    out = Path(args.out)
    if args.json:
        # Union of all keys so hidden rows don't lose columns.
        out.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        with out.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, extrasaction="ignore")
            w.writeheader()
            for r in records:
                w.writerow({k: r.get(k) for k in CSV_COLUMNS})

    ok = sum(1 for r in records if r.get("found"))
    print(f"\n{ok}/{len(records)} resolved, {errors} errors -> {out}", file=sys.stderr)
    return 0 if ok else 1


# ---------------------------------------------------------------- parser

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="hypixel-stats",
        description="Read-only Hypixel player stats lookup with batch mode.",
    )
    ap.add_argument("--key", default=None,
                    help="API key (default: $HYPIXEL_API_KEY or .env)")
    ap.add_argument("--verbose", "-v", action="store_true",
                    help="log cache hits and retries to stderr")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("key", help="verify the API key and show cache location")
    p.set_defaults(func=cmd_key)

    p = sub.add_parser("player", help="look up one player")
    p.add_argument("query", help="player name or UUID")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_player)

    p = sub.add_parser("batch", help="look up many players from a file")
    p.add_argument("input", help="file with one name or UUID per line")
    p.add_argument("-o", "--out", default="out.csv", help="output path")
    p.add_argument("--json", action="store_true", help="write JSON instead of CSV")
    p.add_argument("--no-cache", action="store_true")
    p.set_defaults(func=cmd_batch)

    return ap


def main(argv: list[str] | None = None) -> int:
    _load_dotenv()
    ap = build_parser()
    args = ap.parse_args(argv)
    if not args.key:
        args.key = os.environ.get("HYPIXEL_API_KEY", "")
    if not args.key:
        print("error: no API key. Set HYPIXEL_API_KEY or pass --key.\n"
              "       Get one at https://developer.hypixel.net/dashboard",
              file=sys.stderr)
        return 2
    if not hasattr(args, "no_cache"):
        args.no_cache = False
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
