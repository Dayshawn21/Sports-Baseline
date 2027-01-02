"""Pure parsing of TennisMyLife CSV rows into player-oriented box scores."""
from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime


_REQUIRED_COLUMNS = frozenset({
    "tourney_id", "tourney_name", "tourney_date", "surface", "round", "score",
    "winner_name", "loser_name",
    "w_ace", "w_df", "w_SvGms", "w_bpSaved", "w_bpFaced",
    "l_ace", "l_df", "l_SvGms", "l_bpSaved", "l_bpFaced",
})

# Optional: a file without them still holds good box scores.
SERVE_FIELDS = frozenset({"svpt", "1stIn", "1stWon", "2ndWon"})


@dataclass(frozen=True)
class ServePoints:
    """One player's serve in one match. Stored whole or not at all."""

    service_points: int
    first_serves_in: int
    first_serve_points_won: int
    second_serve_points_won: int


@dataclass(frozen=True)
class StoredServePoints:
    """Serve points as the research lookup returns them, with the row they came from."""

    stats_id: int
    points: ServePoints
    source: str
    copies: tuple[int, ...] = ()
    """Every stored copy of the same box score holding these values, `stats_id` included."""


@dataclass(frozen=True)
class TmlBoxScore:
    player_name: str
    tour: str
    source_match_key: str
    match_date: date
    surface: str | None
    result: str
    aces: int | None
    double_faults: int | None
    service_games: int | None
    break_points_faced: int | None
    break_points_saved: int | None
    break_chances_created: int | None
    break_points_converted: int | None
    opponent_name: str
    round: str
    tournament: str | None
    score: str | None
    serve: ServePoints | None = None


@dataclass(frozen=True)
class PlayerNameIndex:
    canonical: Mapping[tuple[str, str], int]
    aliases: Mapping[str, int]


# Men first seen in a Challenger draw keep that label on their player row.
LOCAL_TOURS: Mapping[str, tuple[str, ...]] = {"ATP": ("ATP", "CHALLENGER"), "WTA": ("WTA",)}


def resolve_name(index: PlayerNameIndex, name_norm: str, tour: str) -> int | None:
    """Resolve a normalized name by the tour's local labels, then by globally unique alias."""
    for label in LOCAL_TOURS[tour.upper()]:
        player_id = index.canonical.get((name_norm, label))
        if player_id is not None:
            return player_id
    return index.aliases.get(name_norm)


def _optional_int(value: str | None) -> int | None:
    try:
        number = float(value) if value is not None else float("nan")
        return int(number) if number.is_integer() and number >= 0 else None
    except (ValueError, OverflowError):
        return None


# The SMALLINT limit. One larger value would abort the whole load.
MAX_SERVE_POINTS = 32767


def _serve_points(row: Mapping[str, str | None], side: str) -> ServePoints | None:
    total, first_in, first_won, second_won = (
        _optional_int(row.get(f"{side}_{field}")) for field in ("svpt", "1stIn", "1stWon", "2ndWon")
    )
    if total is None or first_in is None or first_won is None or second_won is None:
        return None
    # The source writes 0 serve points for a match it did not record, even beside real aces.
    if not 0 < total <= MAX_SERVE_POINTS:
        return None
    if first_in > total or first_won > first_in or second_won > total - first_in:
        return None
    return ServePoints(total, first_in, first_won, second_won)


def _required_text(row: Mapping[str, str | None], column: str) -> str:
    value = (row[column] or "").strip()
    if not value:
        raise ValueError(f"Empty TennisMyLife field: {column}")
    return value


def _parse_side(row: Mapping[str, str | None], tour: str, winner: bool) -> TmlBoxScore | None:
    side, opponent_side = ("w", "l") if winner else ("l", "w")
    aces = _optional_int(row[f"{side}_ace"])
    double_faults = _optional_int(row[f"{side}_df"])
    service_games = _optional_int(row[f"{side}_SvGms"])
    if aces is None and double_faults is None and service_games is None:
        return None
    player_name = _required_text(row, "winner_name" if winner else "loser_name")
    opponent = _required_text(row, "loser_name" if winner else "winner_name")
    tourney_id = _required_text(row, "tourney_id")
    round_name = _required_text(row, "round")
    key = f"tml-v1|{tourney_id}|{round_name}|{opponent.lower()}"
    chances_created = _optional_int(row[f"{opponent_side}_bpFaced"])
    opponent_saved = _optional_int(row[f"{opponent_side}_bpSaved"])
    converted = None
    if chances_created is not None and opponent_saved is not None:
        converted = max(chances_created - opponent_saved, 0)
    surface = (row["surface"] or "").strip()
    return TmlBoxScore(
        player_name=player_name,
        tour=tour,
        source_match_key=hashlib.sha256(key.encode("utf-8")).hexdigest(),
        match_date=datetime.strptime(_required_text(row, "tourney_date"), "%Y%m%d").date(),
        surface=surface if surface in {"Hard", "Clay", "Grass"} else None,
        result="W" if winner else "L",
        aces=aces,
        double_faults=double_faults,
        service_games=service_games,
        break_points_faced=_optional_int(row[f"{side}_bpFaced"]),
        break_points_saved=_optional_int(row[f"{side}_bpSaved"]),
        break_chances_created=chances_created,
        break_points_converted=converted,
        opponent_name=opponent,
        round=round_name,
        tournament=(row["tourney_name"] or "").strip() or None,
        score=(row["score"] or "").strip() or None,
        serve=_serve_points(row, side),
    )


def require_columns(columns: Iterable[str]) -> None:
    missing = _REQUIRED_COLUMNS.difference(columns)
    if missing:
        raise ValueError(f"Missing TennisMyLife columns: {', '.join(sorted(missing))}")


def missing_serve_columns(columns: Iterable[str]) -> list[str]:
    return sorted({f"{side}_{field}" for side in "wl" for field in SERVE_FIELDS}.difference(columns))


def parse_rows(rows: Iterable[Mapping[str, str | None]], tour: str) -> list[TmlBoxScore]:
    """Keep each side with stats; malformed columns or identity fields raise ValueError."""
    stats: list[TmlBoxScore] = []
    for row in rows:
        require_columns(row)
        if (row["score"] or "").strip().upper() in {"W/O", "WO", "WALKOVER"}:
            continue
        for winner in (True, False):
            stat = _parse_side(row, tour, winner)
            if stat is not None:
                stats.append(stat)
    return stats


def may_be_unpublished(path: str, today: date) -> bool:
    """TennisMyLife adds a year's files after its first events; past January a gap is a real fault."""
    return today.month == 1 and path.rsplit("/", 1)[-1].startswith(str(today.year))
