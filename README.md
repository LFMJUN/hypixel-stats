# hypixel-stats

A small, read-only CLI for looking up Hypixel player statistics in bulk.

Built because I kept needing the same thing: given a list of Minecraft player
names, get their Hypixel network level, rank, and a few gamemode numbers into
a spreadsheet. The existing web tools are great for one-off lookups but don't
do batch, and the raw API response is a 200 KB blob of nested JSON that's
painful to work with by hand.

This tool does three things:

1. **Lookup** — one player, pretty-printed or `--json`
2. **Batch** — a file of names → CSV/JSON, with rate limiting and caching
3. **Derive** — network level, prestige, Bedwars star, and a few ratios the API
   doesn't compute for you

---

## Install

```bash
git clone https://github.com/LFMJUN/hypixel-stats.git
cd hypixel-stats
python -m venv .venv
# Windows: .venv\Scripts\activate    |    POSIX: source .venv/bin/activate
pip install -e .
```

Requires Python 3.10+.

## API key

Get one from the Hypixel developer dashboard:
<https://developer.hypixel.net/dashboard>

Then either:

```bash
export HYPIXEL_API_KEY=xxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx     # POSIX
$env:HYPIXEL_API_KEY = "xxxxx-..."                            # PowerShell
```

or put it in a `.env` file at the repo root (already gitignored):

```
HYPIXEL_API_KEY=xxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

Verify it works:

```bash
hypixel-stats key
```

---

## Usage

### One player

```bash
hypixel-stats player Notch
hypixel-stats player 069a79f444e94726a5befca90e38aaf5 --json
```

```
Notch
  uuid      069a79f444e94726a5befca90e38aaf5
  level     12.34  (prestige 0)
  rank      MVP++
  karma     123456
  bedwars   star 23  wins 41  fkdr 0.87
  skywars   level 5   wins 12  kdr 1.02
```

### Batch

Input file is one name or UUID per line (`#` starts a comment):

```text
# targets.txt
Notch
069a79f444e94726a5befca90e38aaf5
SomeOtherPlayer
```

```bash
hypixel-stats batch targets.txt -o out.csv
hypixel-stats batch targets.txt -o out.json --json
```

The batch runner:

- caps itself at **1 request/second** (Hypixel's published limit is 300 per
  5 minutes; we stay under it)
- retries `429` and `5xx` with exponential backoff, honouring `Retry-After`
- caches every response on disk for **24 hours** so re-runs are free
- resumes — already-cached rows are not re-fetched

Progress goes to stderr, so `-o` can be piped.

### Where the cache lives

```
~/.cache/hypixel-stats/        # POSIX
%LOCALAPPDATA%\hypixel-stats\  # Windows
```

Override with `HYPIXEL_STATS_CACHE=...`. Delete the directory to start fresh.
`--no-cache` disables reading *and* writing for a single run.

---

## What it derives

The API gives raw counters. Two of them need a formula to be useful, and those
formulas are in `hypixel_stats/level.py`:

**Network level** — from `player.networkExp`:

```
exp(level) = 1250 * (level-1)^2 + 8750 * (level-1)
level(exp) = 1 - 3.5 + sqrt(12.25 + 0.0008 * exp)
```

The two are exact inverses, checked at every integer boundary in
`tests/test_level.py`. Some reference values on the curve:

| level | networkExp |
|---|---|
| 1 | 0 |
| 2 | 10,000 |
| 3 | 22,500 |
| 10 | 180,000 |
| 50 | 3,430,000 |
| 100 | 13,117,500 |

Below level 100 this matches in-game exactly. Above 100 Hypixel layers extra
exponential brackets on top of the quadratic, so the formula reads **low**:
a level-200 account comes out as roughly 197, and the gap widens with level.
The raw `networkExp` is always included in `--json` output, so a correction
can be applied downstream if you need one.

**Bedwars star** — from `stats.Bedwars.Experience`, using the community
tier table (500 exp/star up to 400 stars, then 1000, 2000, ...). Accurate to
the first few prestiges; raw `Experience` is included in `--json` output.

**Ratios** — FKDR, KDR, WLR are computed only when the denominator is non-zero.
Missing stats are reported as `null`, never as `0` — a player who has never
played Bedwars is not the same as one with zero wins.

---

## Rate limiting and caching

Both matter for staying inside the API's published limits.

| | |
|---|---|
| Max request rate | 1 req/s (hard-coded, `api.RATE_LIMIT`) |
| Burst | 1 |
| Retry | 3 attempts, 1s → 2s → 4s, respects `Retry-After` |
| Cache TTL | 24h, on disk, per-UUID |
| Cache bypass | `--no-cache` |

Static game data (`/v2/resources/*`) is not fetched at all — this tool only
reads player endpoints.

---

## Scope and limitations

- Only `GET /v2/player` and `GET /v2/status` are used.
- The key is read from your environment; it is never logged or written to
  the cache.
- **Nicknamed players** (`/nick`) cannot be resolved — the API has no mapping.
- **Banned/private profiles** return `player: null`; the tool reports `hidden`
  rather than failing.
- Above level 100 the network level is understated by the quadratic formula (see above).
- Skyblock profiles are not supported — that's a separate API surface and out
  of scope here.

---

## Development

```bash
pip install -e ".[dev]"
pytest -q
```

The test suite runs entirely offline: the level formula is verified against
its inverse, and API behaviour is exercised with `respx`-style fixtures so no
network or key is needed.

## License

MIT — see [LICENSE](LICENSE).
