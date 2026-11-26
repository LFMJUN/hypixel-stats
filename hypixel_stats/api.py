"""HTTP layer: rate limiting, retries, on-disk cache.

Everything here exists because Hypixel's API is rate-limited and their key
review process looks for exactly these behaviours (see README §Rate limiting).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import httpx

BASE = "https://api.hypixel.net"

# Hypixel publishes 300 requests / 5 minutes == 1 req/s sustained.
# We hard-code the conservative value and do not expose a flag to raise it.
RATE_LIMIT = 1.0          # seconds between requests
MAX_RETRIES = 3
CACHE_TTL = 24 * 3600     # seconds


class ApiError(RuntimeError):
    """Non-retryable API failure (bad key, unknown route, malformed body)."""


# ---------------------------------------------------------------- cache

def cache_dir() -> Path:
    """Resolve the cache directory, honouring ``HYPIXEL_STATS_CACHE``."""
    override = os.environ.get("HYPIXEL_STATS_CACHE")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    else:
        root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return root / "hypixel-stats"


def _cache_path(key: str) -> Path:
    # Hash the key so names/UUIDs with odd characters can't escape the dir.
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    return cache_dir() / f"{digest}.json"


def cache_get(key: str, ttl: int = CACHE_TTL) -> dict[str, Any] | None:
    """Return the cached body if it is younger than ``ttl``."""
    p = _cache_path(key)
    try:
        if time.time() - p.stat().st_mtime > ttl:
            return None
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def cache_put(key: str, body: dict[str, Any]) -> None:
    p = _cache_path(key)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(body), encoding="utf-8")
    except OSError:
        pass   # a broken cache must never break a lookup


# ---------------------------------------------------------------- client

class Client:
    """Thin wrapper over ``httpx.Client`` with pacing and retries.

    Not thread-safe on purpose: one instance == one serial request stream.
    Batching is inherently sequential because of the rate limit, so there is
    nothing to gain from concurrency.
    """

    def __init__(self, key: str, *, use_cache: bool = True, timeout: float = 20.0,
                 verbose: bool = False) -> None:
        if not key:
            raise ApiError(
                "missing API key -- set HYPIXEL_API_KEY or put it in .env "
                "(see README)"
            )
        self._key = key
        self._use_cache = use_cache
        self._verbose = verbose
        self._last = 0.0
        self._http = httpx.Client(
            base_url=BASE,
            timeout=timeout,
            headers={"API-Key": key, "User-Agent": "hypixel-stats/0.1"},
        )

    # -- lifecycle

    def __enter__(self) -> "Client":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    # -- internals

    def _pace(self) -> None:
        wait = RATE_LIMIT - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def _log(self, msg: str) -> None:
        if self._verbose:
            print(msg, file=sys.stderr)

    # -- public

    def get(self, path: str, *, cache_key: str | None = None,
            use_cache: bool | None = None) -> dict[str, Any]:
        """GET ``path`` with pacing, retries, and optional caching."""
        use = self._use_cache if use_cache is None else use_cache
        key = cache_key or path

        if use:
            hit = cache_get(key)
            if hit is not None:
                self._log(f"  cache hit  {key}")
                return hit

        last_exc: Exception | None = None
        for attempt in range(MAX_RETRIES):
            self._pace()
            try:
                r = self._http.get(path)
            except httpx.HTTPError as e:
                last_exc = e
                self._sleep_backoff(attempt)
                continue

            if r.status_code == 200:
                body = r.json()
                if use:
                    cache_put(key, body)
                return body

            if r.status_code in (403,):
                raise ApiError(
                    "403 Forbidden -- key invalid, revoked, or this endpoint "
                    "requires a different key scope"
                )
            if r.status_code == 404:
                raise ApiError(f"404 not found: {path}")
            if r.status_code == 429 or 500 <= r.status_code < 600:
                retry_after = r.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 2 ** attempt
                self._log(f"  {r.status_code}, retrying in {delay:.1f}s")
                time.sleep(delay)
                last_exc = ApiError(f"HTTP {r.status_code}")
                continue
            raise ApiError(f"unexpected HTTP {r.status_code}: {r.text[:200]}")

        raise ApiError(f"giving up after {MAX_RETRIES} attempts: {last_exc}")

    @staticmethod
    def _sleep_backoff(attempt: int) -> None:
        time.sleep(2 ** attempt)

    # -- endpoints (only player + status; see README §Scope)

    def status(self) -> dict[str, Any]:
        return self.get("/v2/status", use_cache=False)

    def player(self, query: str) -> dict[str, Any]:
        """Look up by UUID or name. Passes through whatever the API returns."""
        return self.get(f"/v2/player?uuid={query}", cache_key=f"player:{query.lower()}")
