"""Fresh NFL notes and context caches for one test, on a clock it controls."""
from __future__ import annotations

import pytest

from app.services.nfl import game_notes_cache as cache
from app.services.serial_build_cache import SerialBuildCache


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def install_caches(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    ttls = (cache.CACHE_TTL_SECONDS, cache.FAILURE_TTL_SECONDS)
    monkeypatch.setattr(cache, "_NOTES", SerialBuildCache(
        *ttls, cache.MAX_WEEKS, clock, max_stale_seconds=cache.MAX_STALE_SECONDS))
    monkeypatch.setattr(cache, "_CONTEXTS", SerialBuildCache(
        *ttls, cache.MAX_GAMES, clock, reraise=(cache.NflGameNotFound,), max_stale_seconds=cache.MAX_STALE_SECONDS))
    return clock
