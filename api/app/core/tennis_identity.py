"""Spots feed matches that name a real player who did not play.

Livetennis sometimes sends one person's exact name for another person's match, so
the name resolves and nothing looks missing. These rules only say a match is
doubtful; they never say who really played.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

# Two results, because one can itself be a mix-up.
MIN_CIRCUIT_RESULTS = 2
MIN_CIRCUIT_SHARE = 0.9

# Names whose own provider record, id included, repeatedly stood for someone else in
# the 2023-2026 review: Andrej Martin, Brandon Perez and Moyuka Uchijima. Nothing in
# the payload separates those matches from genuine ones. The last three names were never
# seen for their own player: every match was Mingge Xu's, Cleeve Harper's or Evan Zhu's.
MIXED_UP_NAMES = frozenset({
    "andres martin", "benjamin perez", "maiko uchijima",
    "jiayu xu", "patrick harper", "zhaokai zhu",
})


@dataclass(frozen=True)
class Identity:
    name_norm: str
    livetennis_id: int | None
    atp: int = 0
    wta: int = 0

    @property
    def circuit(self) -> str | None:
        """ATP or WTA when the decided matches agree, else None."""
        total = self.atp + self.wta
        if total < MIN_CIRCUIT_RESULTS or max(self.atp, self.wta) / total < MIN_CIRCUIT_SHARE:
            return None
        return "ATP" if self.atp > self.wta else "WTA"


def is_spelling_variant(one: str, other: str) -> bool:
    """Same words in any order, or one name with some of the other's words left out."""
    a, b = (Counter(name.replace("-", " ").split()) for name in (one, other))
    return a <= b or b <= a


class IdentityBook:
    """Known players by normalized name, and which name holds each provider id."""

    def __init__(self, by_name: dict[str, Identity]) -> None:
        self._by_name = by_name
        self._holders = {p.livetennis_id: p.name_norm for p in by_name.values() if p.livetennis_id is not None}

    def _canonical(self, name_norm: str) -> str:
        known = self._by_name.get(name_norm)
        return known.name_norm if known else name_norm

    def remember(self, name_norm: str, livetennis_id: int | None) -> None:
        """Record an accepted name, so a clash within one run is seen too."""
        if livetennis_id is not None:
            self._holders[livetennis_id] = self._canonical(name_norm)

    def doubt(self, p1: tuple[str, int | None], p2: tuple[str, int | None]) -> str | None:
        """Why this match may name the wrong person, or None. Each side is (name_norm, provider id)."""
        for name_norm, livetennis_id in (p1, p2):
            name = self._canonical(name_norm)
            if name in MIXED_UP_NAMES:
                return f"{name} is on the reviewed list of mixed-up names"
            holder = self._holders.get(livetennis_id) if livetennis_id is not None else None
            if holder and not is_spelling_variant(holder, name) and not is_spelling_variant(holder, name_norm):
                return f"{name} arrived with the provider id of {holder}"
        one, other = (self._by_name.get(name_norm) for name_norm, _ in (p1, p2))
        if one and other and one.circuit and other.circuit and one.circuit != other.circuit:
            return f"{one.name_norm} and {other.name_norm} play on different circuits"
        return None
