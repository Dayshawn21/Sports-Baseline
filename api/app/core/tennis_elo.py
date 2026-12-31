"""Pure results contracts for the TennisMyLife ELO experiment."""
from __future__ import annotations

import hashlib
import json
import re
from bisect import bisect_left
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Literal

from app.core.tennis_grading import is_completed_score
from app.ml.elo_history import EloIndex, expected_score

Family = Literal["ATP", "CHALLENGER", "ATP_QUALI", "WTA"]
Namespace = Literal["ATP", "WTA"]
PlayerKey = tuple[Namespace, str]
Exclusion = Literal["doubles", "exhibition", "outside scope", "walkover", "retirement", "unfinished"]
PROVIDER_DATE_NOTE = (
    "Provider dates may be tournament-week dates, not played dates; "
    "historical lookups do not prove pre-match availability."
)

_LEVELS: dict[Family, frozenset[str]] = {
    "ATP": frozenset({"A", "250", "500", "M", "G", "D", "O", "F"}),
    "CHALLENGER": frozenset({"C"}),
    "ATP_QUALI": frozenset({"A", "250", "500", "M", "G"}),
    "WTA": frozenset({"A", "250", "500", "1000", "G", "D", "O", "F", "W"}),
}
_ROUNDS = {r: i for i, r in enumerate(("Q1", "Q2", "Q3", "RR", "R128", "R64", "R32", "R16", "QF", "SF", "BR", "F"))}
REQUIRED_COLUMNS = frozenset({
    "tourney_id", "tourney_name", "tourney_date", "tourney_level", "match_num",
    "round", "surface", "winner_id", "winner_name", "loser_id", "loser_name",
    "score", "best_of",
})
_SET = re.compile(r"(\d{1,2})-(\d{1,2})(?:\(\d+\))?")
_SET_TOKEN = re.compile(r"(?:\d{1,2}-\d{1,2}(?:\(\d+\))?|\[\d{1,2}-\d{1,2}\])")


class TennisEloContractError(ValueError):
    """An unverified source shape must stop ingestion rather than drop valid history."""


@dataclass(frozen=True)
class ExcludedMatch:
    reason: Exclusion


@dataclass(frozen=True)
class TennisEloMatch:
    namespace: Namespace
    family: Family
    event_id: str
    match_number: int
    provider_date: date
    round: str
    level: str
    surface: str | None
    winner_id: str
    winner_name: str
    loser_id: str
    loser_name: str
    tournament: str
    score: str
    best_of: int

    @property
    def source_key(self) -> str:
        identity = (self.namespace, self.family, self.event_id, self.round, self.match_number)
        return hashlib.sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()

    @property
    def winner_key(self) -> tuple[Namespace, str]:
        return self.namespace, self.winner_id

    @property
    def loser_key(self) -> tuple[Namespace, str]:
        return self.namespace, self.loser_id

    @property
    def sort_key(self) -> tuple[date, Namespace, Family, str, int, int]:
        return (self.provider_date, self.namespace, self.family, self.event_id,
                _ROUNDS[self.round], self.match_number)


def _text(row: Mapping[str, str | None], column: str) -> str:
    value = (row[column] or "").strip()
    if not value:
        raise ValueError(f"Empty TennisMyLife ELO field: {column}")
    return value


def _identity(row: Mapping[str, str | None]) -> tuple[str, str, int, date]:
    winner_id, loser_id = _text(row, "winner_id"), _text(row, "loser_id")
    if not all(re.fullmatch(r"[A-Za-z0-9]+", pid) for pid in (winner_id, loser_id)):
        raise ValueError("Invalid TennisMyLife player ID")
    if winner_id == loser_id:
        raise ValueError("TennisMyLife result has identical participant IDs")
    number, date_text = _text(row, "match_num"), _text(row, "tourney_date")
    if not re.fullmatch(r"\d+", number) or int(number) < 1:
        raise ValueError("Invalid TennisMyLife match_num")
    if not re.fullmatch(r"\d{8}", date_text):
        raise ValueError("Invalid TennisMyLife tourney_date")
    return winner_id, loser_id, int(number), datetime.strptime(date_text, "%Y%m%d").date()


def _score_exclusion(score: str, best_of: int) -> ExcludedMatch | None:
    tokens = score.upper().split()
    if any(t in {"W/O", "WO", "WALKOVER"} for t in tokens):
        return ExcludedMatch("walkover")
    if any(t in {"RET", "RET.", "RETIRED"} for t in tokens):
        return ExcludedMatch("retirement")
    if not tokens or any(t in {"DEF", "DEF.", "ABD", "ABN", "ABANDONED", "CANCELLED"} for t in tokens):
        return ExcludedMatch("unfinished")
    if not all(_SET_TOKEN.fullmatch(t) for t in tokens):
        raise ValueError(f"Malformed TennisMyLife score: {score}")
    if not is_completed_score(score, best_of):
        return ExcludedMatch("unfinished")
    winner_sets = sum(int(m[1]) > int(m[2]) for m in _SET.finditer(score))
    if winner_sets != best_of // 2 + 1:
        raise ValueError("TennisMyLife score disagrees with winner-first orientation")
    return None


def parse_row(row: Mapping[str, str | None], family: Family) -> TennisEloMatch | ExcludedMatch:
    """Malformed contracts raise; intentionally excluded results carry a reason."""
    if family not in _LEVELS:
        raise TennisEloContractError(f"Unknown TennisMyLife family: {family}")
    missing = REQUIRED_COLUMNS.difference(row)
    if missing:
        raise TennisEloContractError(f"Missing TennisMyLife ELO columns: {', '.join(sorted(missing))}")
    if any("/" in (row[k] or "") or "&" in (row[k] or "")
           for k in ("winner_id", "winner_name", "loser_id", "loser_name")):
        return ExcludedMatch("doubles")
    level = _text(row, "tourney_level").upper()
    if level == "E":
        return ExcludedMatch("exhibition")
    if level in {"125", "ITF", "S", "15", "25", "60", "80", "100"}:
        return ExcludedMatch("outside scope")
    if level not in _LEVELS[family]:
        raise TennisEloContractError(f"Unverified TennisMyLife level {level!r} in {family}")
    # The audited W label is Charleston's second 2021 WTA 250, not WTA 125.
    if level == "W" and _text(row, "tourney_id") != "2021-2033":
        raise TennisEloContractError("Unverified TennisMyLife W-level event")
    if family == "WTA" and level == "A" and _text(row, "tourney_id") not in {"2025-1082", "2025-2084"}:
        raise TennisEloContractError("Unverified TennisMyLife WTA A-level event")
    winner_id, loser_id, match_number, provider_date = _identity(row)
    round_name = _text(row, "round").upper()
    qualifying = round_name in {"Q1", "Q2", "Q3"}
    if round_name not in _ROUNDS or qualifying != (family == "ATP_QUALI"):
        raise TennisEloContractError(f"Unverified TennisMyLife round {round_name!r} in {family}")
    best_of_text = _text(row, "best_of")
    if best_of_text not in {"3", "5"}:
        raise ValueError("TennisMyLife best_of must be 3 or 5")
    best_of = int(best_of_text)
    score = " ".join((row["score"] or "").split())
    excluded = _score_exclusion(score, best_of)
    if excluded is not None:
        return excluded
    return TennisEloMatch(
        namespace="WTA" if family == "WTA" else "ATP", family=family,
        event_id=_text(row, "tourney_id"), match_number=match_number,
        provider_date=provider_date, round=round_name, level=level,
        surface={"hard": "hard", "clay": "clay", "grass": "grass"}.get((row["surface"] or "").strip().lower()),
        winner_id=winner_id, winner_name=_text(row, "winner_name"),
        loser_id=loser_id, loser_name=_text(row, "loser_name"),
        tournament=_text(row, "tourney_name"), score=score, best_of=best_of,
    )


IDENTITY_VERSION = "tennis-elo-identities-v5"
IDENTITY_COLUMNS = ("namespace", "raw_provider_id", "canonical_provider_id", "status", "evidence")
OVERRIDE_COLUMNS = ("namespace", "canonical_provider_id", "local_player_id", "status", "evidence")
CORRECTION_COLUMNS = ("namespace", "event_id", "round", "player_name", "wrong_provider_id",
                      "canonical_provider_id", "status", "evidence")
_PROVIDER_ID = re.compile(r"[A-Za-z0-9]+")
CorrectionKey = tuple[Namespace, str, str, str, str]


@dataclass(frozen=True)
class IdentityRegistry:
    """Reviewed provider-identity crosswalk; only verified rows take effect."""
    canonical: Mapping[PlayerKey, str] = field(default_factory=dict)
    local_overrides: Mapping[PlayerKey, int] = field(default_factory=dict)
    proposed: int = 0
    version: str = IDENTITY_VERSION
    row_corrections: Mapping[CorrectionKey, str] = field(default_factory=dict)


def _registry_row(row: Mapping[str, str | None], columns: tuple[str, ...]) -> dict[str, str]:
    if tuple(row) != columns:
        raise TennisEloContractError(f"ELO identity registry columns must be {', '.join(columns)}")
    values = {k: (row[k] or "").strip() for k in columns}
    if values["namespace"] not in {"ATP", "WTA"} or values["status"] not in {"verified", "proposed"}:
        raise TennisEloContractError(f"Invalid ELO identity registry row: {values}")
    if not values["evidence"] or not _PROVIDER_ID.fullmatch(values["canonical_provider_id"]):
        raise TennisEloContractError(f"ELO identity registry row lacks evidence or a valid ID: {values}")
    return values


def _parse_corrections(rows: Iterable[Mapping[str, str | None]]) -> tuple[dict[CorrectionKey, str], int]:
    """An ID the provider put on the wrong player's row cannot be aliased: its owner still uses it."""
    corrections: dict[CorrectionKey, str] = {}
    seen: set[CorrectionKey] = set()
    for row in rows:
        values = _registry_row(row, CORRECTION_COLUMNS)
        wrong, right = values["wrong_provider_id"], values["canonical_provider_id"]
        key: CorrectionKey = ("ATP" if values["namespace"] == "ATP" else "WTA", values["event_id"],
                              values["round"], values["player_name"], wrong)
        if (not values["event_id"] or not values["player_name"] or values["round"] not in _ROUNDS
                or not _PROVIDER_ID.fullmatch(wrong) or wrong == right or key in seen):
            raise TennisEloContractError(f"Invalid or duplicate ELO row correction: {key}")
        seen.add(key)
        if values["status"] == "verified":
            corrections[key] = right
    return corrections, len(seen) - len(corrections)


def parse_identity_registry(
    identities: Iterable[Mapping[str, str | None]], overrides: Iterable[Mapping[str, str | None]],
    corrections: Iterable[Mapping[str, str | None]] = (),
) -> IdentityRegistry:
    """Reject chains, duplicates and cross-namespace keys rather than guess a resolution."""
    canonical: dict[PlayerKey, str] = {}
    seen: set[PlayerKey] = set()
    proposed = 0
    for row in identities:
        values = _registry_row(row, IDENTITY_COLUMNS)
        ns = "ATP" if values["namespace"] == "ATP" else "WTA"
        raw = values["raw_provider_id"]
        if not _PROVIDER_ID.fullmatch(raw) or raw == values["canonical_provider_id"] or (ns, raw) in seen:
            raise TennisEloContractError(f"Invalid or duplicate ELO identity alias: {ns}:{raw}")
        seen.add((ns, raw))
        if values["status"] == "proposed":
            proposed += 1
        else:
            canonical[(ns, raw)] = values["canonical_provider_id"]
    if any((ns, target) in seen for (ns, _raw), target in canonical.items()):
        raise TennisEloContractError("ELO identity registry canonical IDs must not themselves be aliases")
    local: dict[PlayerKey, int] = {}
    for row in overrides:
        values = _registry_row(row, OVERRIDE_COLUMNS)
        key: PlayerKey = ("ATP" if values["namespace"] == "ATP" else "WTA", values["canonical_provider_id"])
        if not re.fullmatch(r"[1-9]\d*", values["local_player_id"]) or key in local or key in seen:
            raise TennisEloContractError(f"Invalid or duplicate ELO local override: {key}")
        if values["status"] == "proposed":
            proposed += 1
            continue
        local[key] = int(values["local_player_id"])
    if len(set(local.values())) != len(local):
        raise TennisEloContractError("Two ELO local overrides target one local player")
    row_corrections, proposed_corrections = _parse_corrections(corrections)
    return IdentityRegistry(canonical, local, proposed + proposed_corrections, row_corrections=row_corrections)


IDENTITY_CONTRACT = "tennis-elo-identity-contract-v1"
AMENDMENT_COLUMNS = ("namespace", "kind", "provider_id", "target", "effective_from", "evidence")


@dataclass(frozen=True)
class IdentityAmendment:
    """A verified registry row appended after activation; it can only add, never alter."""
    namespace: Namespace
    kind: Literal["alias", "override"]
    provider_id: str
    target: str
    effective_from: date
    evidence: str

    @property
    def key(self) -> PlayerKey:
        return self.namespace, self.provider_id


def _amendment(row: Mapping[str, str | None]) -> IdentityAmendment:
    if tuple(row) != AMENDMENT_COLUMNS:
        raise TennisEloContractError(f"ELO identity amendment columns must be {', '.join(AMENDMENT_COLUMNS)}")
    values = {k: (row[k] or "").strip() for k in AMENDMENT_COLUMNS}
    target = re.compile(r"[1-9]\d*") if values["kind"] == "override" else _PROVIDER_ID
    if (values["namespace"] not in {"ATP", "WTA"} or values["kind"] not in {"alias", "override"}
            or not _PROVIDER_ID.fullmatch(values["provider_id"]) or not target.fullmatch(values["target"])
            or not values["evidence"] or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", values["effective_from"])):
        raise TennisEloContractError(f"Invalid ELO identity amendment: {values}")
    return IdentityAmendment(
        "ATP" if values["namespace"] == "ATP" else "WTA",
        "alias" if values["kind"] == "alias" else "override",
        values["provider_id"], values["target"], date.fromisoformat(values["effective_from"]), values["evidence"],
    )


def parse_amendments(rows: Iterable[Mapping[str, str | None]]) -> tuple[IdentityAmendment, ...]:
    amendments = tuple(_amendment(row) for row in rows)
    if any(a.effective_from > b.effective_from for a, b in zip(amendments, amendments[1:])):
        raise TennisEloContractError("ELO identity amendments must be appended in effective_from order")
    return amendments


def check_amendments(base: IdentityRegistry, amendments: tuple[IdentityAmendment, ...], activated_on: date) -> None:
    """Contract v1: every amendment adds a new key and leaves every base mapping untouched."""
    if base.proposed:
        raise TennisEloContractError("An amendable identity base must have no proposed rows")
    aliases = set(base.canonical) | {a.key for a in amendments if a.kind == "alias"}
    canonicals = {(ns, t) for (ns, _), t in base.canonical.items()}
    overridden, targeted = set(base.local_overrides), set(base.local_overrides.values())
    seen: set[PlayerKey] = set()
    for a in amendments:
        if a.effective_from <= activated_on:
            raise TennisEloContractError(f"ELO identity amendment must take effect after activation: {a.key}")
        if a.kind == "alias":
            if (a.key in seen or a.key in base.canonical or a.key in canonicals or a.key in overridden
                    or a.target == a.provider_id or (a.namespace, a.target) in aliases):
                raise TennisEloContractError(f"ELO identity amendment would alter or chain a mapping: {a.key}")
            seen.add(a.key)
            canonicals.add((a.namespace, a.target))
        else:
            if a.key in overridden or a.key in aliases or int(a.target) in targeted:
                raise TennisEloContractError(f"ELO identity amendment would alter a local override: {a.key}")
            overridden.add(a.key)
            targeted.add(int(a.target))


def effective_registry(
    base: IdentityRegistry, amendments: tuple[IdentityAmendment, ...], day: date,
) -> IdentityRegistry:
    """The registry a snapshot for `day` replays with: base plus amendments already in effect."""
    active = [a for a in amendments if a.effective_from <= day]
    canonical = {**base.canonical, **{a.key: a.target for a in active if a.kind == "alias"}}
    local = {**base.local_overrides, **{a.key: int(a.target) for a in active if a.kind == "override"}}
    return replace(base, canonical=canonical, local_overrides=local)


def amendments_sha256(amendments: tuple[IdentityAmendment, ...]) -> str:
    rows = [[a.namespace, a.kind, a.provider_id, a.target, a.effective_from.isoformat(), a.evidence]
            for a in amendments]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def extends_prefix(amendments: tuple[IdentityAmendment, ...], count: int, digest: str) -> bool:
    """True when the first `count` amendments are exactly the ones a stored row recorded."""
    return count <= len(amendments) and amendments_sha256(amendments[:count]) == digest


@dataclass(frozen=True)
class EffectiveIdentity:
    """The registry one UTC day replays with; amendment fields are None while the contract is unpinned."""
    registry: IdentityRegistry
    amendment_count: int | None = None
    amendments_sha256: str | None = None


def resolve_identity(
    base: IdentityRegistry, amendments: tuple[IdentityAmendment, ...], day: date, *,
    contract: str | None, activated_on: date | None,
) -> EffectiveIdentity:
    """Without a pinned contract any amendment would silently change a bytes-pinned experiment."""
    if contract is None:
        if amendments:
            raise TennisEloContractError("ELO identity amendments require a pinned identity contract")
        return EffectiveIdentity(base)
    if contract != IDENTITY_CONTRACT:
        raise TennisEloContractError(f"Unknown ELO identity contract: {contract}")
    if amendments and activated_on is None:
        raise TennisEloContractError("ELO identity amendments before activation belong in the base registry")
    if activated_on is not None:
        check_amendments(base, amendments, activated_on)
    active = tuple(a for a in amendments if a.effective_from <= day)
    return EffectiveIdentity(effective_registry(base, amendments, day), len(active), amendments_sha256(active))


def normalize_identities(match: TennisEloMatch, registry: IdentityRegistry) -> TennisEloMatch:
    def resolve(name: str, provider_id: str) -> str:
        row = (match.namespace, match.event_id, match.round, name, provider_id)
        corrected = registry.row_corrections.get(row, provider_id)
        return registry.canonical.get((match.namespace, corrected), corrected)

    winner = resolve(match.winner_name, match.winner_id)
    loser = resolve(match.loser_name, match.loser_id)
    if winner == loser:
        raise TennisEloContractError(f"Identity normalization made a self-match: {match.source_key}")
    if (winner, loser) == (match.winner_id, match.loser_id):
        return match
    return replace(match, winner_id=winner, loser_id=loser)


def deduplicate(matches: Iterable[TennisEloMatch]) -> list[TennisEloMatch]:
    """Keep the first identical copy; contradictions stop the whole input batch."""
    unique: dict[str, TennisEloMatch] = {}
    for match in matches:
        previous = unique.get(match.source_key)
        if previous is not None and previous != match:
            raise ValueError(f"Conflicting TennisMyLife match: {match.source_key}")
        unique.setdefault(match.source_key, match)
    return sorted(unique.values(), key=lambda m: m.sort_key)


@dataclass(frozen=True)
class TennisEloRating:
    overall: float
    hard: float | None
    clay: float | None
    grass: float | None
    overall_matches: int
    hard_matches: int
    clay_matches: int
    grass_matches: int


class TennisEloReplay:
    """26c's unchanged math over deterministic provider-date-ordered results."""

    def __init__(self, matches: Iterable[TennisEloMatch]) -> None:
        ordered = deduplicate(matches)
        self.matches_count = len(ordered)
        self.players = tuple(sorted({key for m in ordered for key in (m.winner_key, m.loser_key)}))
        self._ids = {key: i for i, key in enumerate(self.players)}
        self._dates: dict[tuple[PlayerKey, str | None], list[date]] = {}
        replay_rows: list[tuple[date, int, int, int, str | None]] = []
        for match in ordered:
            winner, loser = self._ids[match.winner_key], self._ids[match.loser_key]
            replay_rows.append((match.provider_date, min(winner, loser), max(winner, loser),
                                winner, match.surface))
            for key in (match.winner_key, match.loser_key):
                self._dates.setdefault((key, None), []).append(match.provider_date)
                if match.surface in {"hard", "clay", "grass"}:
                    self._dates.setdefault((key, match.surface), []).append(match.provider_date)
        self._elo = EloIndex(replay_rows)

    def _count(self, player: PlayerKey, surface: str | None, before: date) -> int:
        return bisect_left(self._dates.get((player, surface), []), before)

    def rating(self, player: PlayerKey, before: date) -> TennisEloRating | None:
        """Ratings/counts from provider dates strictly before the cutoff."""
        player_id = self._ids.get(player)
        if player_id is None:
            return None
        overall = self._elo.rating(player_id, before)
        if overall is None:
            return None
        return TennisEloRating(
            overall=overall,
            hard=self._elo.surface_rating(player_id, "hard", before),
            clay=self._elo.surface_rating(player_id, "clay", before),
            grass=self._elo.surface_rating(player_id, "grass", before),
            overall_matches=self._count(player, None, before),
            hard_matches=self._count(player, "hard", before),
            clay_matches=self._count(player, "clay", before),
            grass_matches=self._count(player, "grass", before),
        )

    def probability(
        self, p1: PlayerKey, p2: PlayerKey, surface: str | None, before: date,
    ) -> float | None:
        """Use surface ratings only when both exist; otherwise use both overall."""
        if p1 == p2:
            raise ValueError("ELO probability requires distinct players")
        first, second = self.rating(p1, before), self.rating(p2, before)
        if first is None or second is None:
            return None
        surfaces = {"hard": (first.hard, second.hard), "clay": (first.clay, second.clay),
                    "grass": (first.grass, second.grass)}
        r1, r2 = surfaces.get((surface or "").strip().lower(), (None, None))
        if r1 is None or r2 is None:
            r1, r2 = first.overall, second.overall
        return expected_score(r1, r2)

    def audit_summary(self) -> str:
        return f"Replay: {self.matches_count} matches, {len(self.players)} players. {PROVIDER_DATE_NOTE}"
