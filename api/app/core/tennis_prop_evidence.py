"""Which inputs a tennis prop projection used, in plain text (81).

Values come from the projection's own functions, so the drawer cannot describe
a calculation the board did not do. `projection_inputs` is not used: it lists
match length for stats that ignore it.

Pure: no database, no clock.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Literal

from app.core.prop_projection import (
    _SURFACE_ACE_FACTOR,
    _SURFACE_DF_FACTOR,
    TOTALS_DEPENDENT_STATS,
    Matchup,
    ace_matchup,
    break_chance_rates,
    double_fault_matchup,
    downstream_total_games,
    expected_break_point_chances,
    expected_service_points,
    expected_total_games,
    first_set_holds,
    normalize_stat_type,
    serve_hold_with_source,
    usable_market_total,
)
from app.core.tennis_first_set import FIRST_SET_STATS
from app.core.tennis_props import _DOWNSTREAM_GAMES_CALIBRATION

if TYPE_CHECKING:
    from app.repositories.players import PlayerRollingStats

_ALIASES = {"games_won": "total_games_won", "break_points_converted": "break_points_won"}
_WIN_RATE_STATS = frozenset({"total_sets", "total_tie_breaks", "fantasy_score"})
_COURT_STATS = frozenset({"aces", "double_faults", "fantasy_score"})
_OPPONENT_KEYS = frozenset({"opponent_hold", "ace_opponent", "df_opponent", "break_chances"})

LengthSource = Literal["book", "model"]
WinProbSource = Literal["forecast", "market"]
Group = Literal["summary", "detail"]


@dataclass(frozen=True)
class BookLength:
    line: float
    mean: float
    """The average the line implies, which is what the projection reads."""
    priced: bool


@dataclass(frozen=True)
class EvidenceInput:
    stat_type: str
    projection: float | None
    """The board's projection, only when its status is ok."""
    stats: PlayerRollingStats | None
    opponent_stats: PlayerRollingStats | None
    win_prob: float | None
    win_prob_source: WinProbSource | None
    surface: str | None
    best_of: int
    tour: str | None
    book: BookLength | None
    stored_total: float | None = None
    """The book line on file, including one the projection could not use."""
    match_doubtful: bool = False
    """The line may be linked to the wrong match, so its opponent and prices may be another match's."""


@dataclass(frozen=True)
class EvidenceItem:
    key: str
    label: str
    text: str
    group: Group
    value: float | None


@dataclass(frozen=True)
class EvidenceNote:
    key: str
    text: str


@dataclass(frozen=True)
class PropEvidence:
    length_source: LengthSource | None
    match_length: float | None
    formula: str | None
    inputs: tuple[EvidenceItem, ...]
    notes: tuple[EvidenceNote, ...]


@dataclass(frozen=True)
class _Context:
    """One line's inputs, with the stat named and the win chance resolved as the projection does."""

    data: EvidenceInput
    stat: str
    stats: PlayerRollingStats

    @property
    def win_prob(self) -> float | None:
        if self.data.win_prob is None and self.stat in _WIN_RATE_STATS:
            return self.stats.win_rate
        return self.data.win_prob

    @property
    def book(self) -> BookLength | None:
        """The book total only when the projection read it: a low line can imply a mean it rejects."""
        book = self.data.book
        return book if book is not None and usable_market_total(book.mean) else None

    @property
    def length_args(self) -> tuple[PlayerRollingStats, PlayerRollingStats | None, float | None, float | None, int]:
        mean = self.book.mean if self.book else None
        return self.stats, self.data.opponent_stats, self.win_prob, mean, self.data.best_of


def _rate(key: str, label: str, rate: float | None, group: Group) -> EvidenceItem:
    if rate is None:
        return EvidenceItem(key, label, "Unavailable, so counted as zero", group, None)
    return EvidenceItem(key, label, f"{rate:.1%} of serve points", group, rate)


def _serve_points(ctx: _Context, group: Group) -> EvidenceItem:
    points = expected_service_points(*ctx.length_args)
    return EvidenceItem("serve_points", "Expected serve points", f"{points:.1f}", group, points)


def _match_length(ctx: _Context, group: Group) -> EvidenceItem:
    book = ctx.book
    if book is not None:
        text = f"{book.mean:.1f} games on average, from the book's {book.line:g} line"
        if not book.priced:
            text += ", with its missing prices treated as even"
        return EvidenceItem("match_length", "Match length", text, group, book.mean)
    estimate = expected_total_games(*ctx.length_args)
    if ctx.stat == "total_games":
        return EvidenceItem("match_length", "Match length", f"{estimate:.1f} games, the model's estimate", group, estimate)
    used = downstream_total_games(*ctx.length_args)
    text = (f"{used:.1f} games: the model's {estimate:.1f} estimate, "
            f"raised by a fixed {_DOWNSTREAM_GAMES_CALIBRATION - 1:.0%}")
    return EvidenceItem("match_length", "Match length", text, group, used)


def _hold(ctx: _Context, side: Literal["player", "opponent"], group: Group) -> EvidenceItem:
    stats = ctx.stats if side == "player" else ctx.data.opponent_stats
    hold, source = serve_hold_with_source(stats)
    used = hold
    if ctx.stat in FIRST_SET_STATS:
        used = first_set_holds(ctx.stats, ctx.data.opponent_stats, ctx.data.tour)[0 if side == "player" else 1]
    origin = {"serve": "from serve results", "hold_pct": "from hold percentage", "baseline": "the default baseline"}[source]
    text = f"{used:.0%}, {origin}"
    if used != hold:
        text += f", lowered by a fixed {(hold - used) * 100:.1f} points for the weaker server"
    return EvidenceItem(f"{side}_hold", f"{side.title()} hold rate", text, group, used)


def _opponent(ctx: _Context, key: str, label: str, matchup: Matchup, allowed: str, group: Group) -> EvidenceItem:
    if matchup.source == "none":
        why = ("the opponent has no stats" if ctx.data.opponent_stats is None
               else "the opponent has stats, but not the ones this needs")
        return EvidenceItem(key, label, f"{matchup.factor:.2f}×, no adjustment: {why}", group, matchup.factor)
    origin = f"the {allowed} this opponent allows" if matchup.source == "allowed" else "the opponent's return points won"
    text = f"{matchup.factor:.2f}×, from {origin}" + (", held at its limit" if matchup.limited else "")
    return EvidenceItem(key, label, text, group, matchup.factor)


def _court(ctx: _Context, key: str, label: str, factors: dict[str, float], group: Group) -> list[EvidenceItem]:
    surface = (ctx.data.surface or "").title()
    factor = factors.get(surface)
    return [] if factor is None else [EvidenceItem(key, label, f"{factor:.2f}× on {surface.lower()} courts", group, factor)]


def _win_chance(ctx: _Context, group: Group) -> EvidenceItem:
    given = ctx.data.win_prob
    if given is not None:
        origin = "the betting market" if ctx.data.win_prob_source == "market" else "the Lineform forecast"
        text = f"{given:.0%}, from {origin}"
    elif ctx.stat in _WIN_RATE_STATS and ctx.win_prob is not None:
        text = f"Unavailable, so the player's 52-week win rate of {ctx.win_prob:.0%} is used"
    elif ctx.book is not None and ctx.stat != "total_games_won":
        text = "Unavailable, so the book line uses a default spread"
    else:
        text = "Unavailable, so an even match is assumed"
    return EvidenceItem("win_chance", "Win chance", text, group, ctx.win_prob)


def _ace_items(ctx: _Context, group: Group) -> list[EvidenceItem]:
    return [
        _rate("ace_rate", "Ace rate", ctx.stats.aces_per_game, group),
        _serve_points(ctx, group),
        _opponent(ctx, "ace_opponent", "Opponent ace adjustment",
                  ace_matchup(ctx.data.opponent_stats, ctx.data.tour), "aces", group),
        *_court(ctx, "ace_court", "Court ace factor", _SURFACE_ACE_FACTOR, group),
    ]


def _double_fault_items(ctx: _Context, group: Group) -> list[EvidenceItem]:
    return [
        _rate("df_rate", "Double fault rate", ctx.stats.df_per_game, group),
        _serve_points(ctx, group),
        _opponent(ctx, "df_opponent", "Opponent double fault adjustment",
                  double_fault_matchup(ctx.data.opponent_stats, ctx.data.tour), "double faults", group),
        *_court(ctx, "df_court", "Court double fault factor", _SURFACE_DF_FACTOR, group),
    ]


def _holds(ctx: _Context, group: Group) -> list[EvidenceItem]:
    return [_hold(ctx, "player", group), _hold(ctx, "opponent", group)]


def _serve_detail(ctx: _Context) -> list[EvidenceItem]:
    return [_match_length(ctx, "detail"), *_holds(ctx, "detail"), _win_chance(ctx, "detail")]


def _aces(ctx: _Context) -> list[EvidenceItem]:
    return [*_ace_items(ctx, "summary"), *_serve_detail(ctx)]


def _double_faults(ctx: _Context) -> list[EvidenceItem]:
    return [*_double_fault_items(ctx, "summary"), *_serve_detail(ctx)]


def _break_points(ctx: _Context) -> list[EvidenceItem]:
    created, allowed = break_chance_rates(ctx.stats, ctx.data.opponent_stats)
    if created is not None and allowed is not None:
        origin = "averaging both players' rates"
    elif created is not None:
        origin = "from the chances this player creates"
    elif allowed is not None:
        origin = "from the chances this opponent allows"
    else:
        origin = "from the opponent's hold rate"
    conversion = ctx.stats.break_pct
    chances = expected_break_point_chances(*ctx.length_args)
    if ctx.book is None:
        holds = _holds(ctx, "detail")
    else:
        holds = [_hold(ctx, "opponent", "detail")] if created is None and allowed is None else []
    return [
        EvidenceItem("break_conversion", "Break points converted", f"{conversion:.1%}", "summary", conversion),
        EvidenceItem("break_chances", "Expected break chances", f"{chances:.1f}, {origin}", "summary", chances),
        _match_length(ctx, "detail"), *holds, _win_chance(ctx, "detail"),
    ]


def _total_games(ctx: _Context) -> list[EvidenceItem]:
    holds = _holds(ctx, "detail") if ctx.book is None else []
    return [_match_length(ctx, "summary"), *holds, _win_chance(ctx, "detail")]


def _games_won(ctx: _Context) -> list[EvidenceItem]:
    return [_match_length(ctx, "summary"), _win_chance(ctx, "summary"), *_holds(ctx, "detail")]


def _first_set(ctx: _Context) -> list[EvidenceItem]:
    return _holds(ctx, "summary")


def _total_sets(ctx: _Context) -> list[EvidenceItem]:
    return [_win_chance(ctx, "summary")]


def _tie_breaks(ctx: _Context) -> list[EvidenceItem]:
    return [_hold(ctx, "player", "summary"), _win_chance(ctx, "summary")]


def _fantasy(ctx: _Context) -> list[EvidenceItem]:
    faults = [item for item in _double_fault_items(ctx, "detail") if item.key != "serve_points"]
    return [*_games_won(ctx), *_ace_items(ctx, "detail"), *faults]


_STAT_INPUTS: dict[str, Callable[[_Context], list[EvidenceItem]]] = {
    "aces": _aces,
    "double_faults": _double_faults,
    "break_points_won": _break_points,
    "total_games": _total_games,
    "total_games_won": _games_won,
    "total_sets": _total_sets,
    "total_tie_breaks": _tie_breaks,
    "fantasy_score": _fantasy,
    **{stat: _first_set for stat in FIRST_SET_STATS},
}


def _formula(stat: str, items: list[EvidenceItem], projection: float) -> str | None:
    """Only for plain products, whose summary inputs are the factors in order."""
    values = [item.value for item in items if item.group == "summary" and item.value is not None]
    if stat == "break_points_won":
        factors = [f"{values[0]:.1%}", f"{values[1]:.1f}"]
    elif stat in ("aces", "double_faults"):
        factors = [f"{values[0]:.1%}", f"{values[1]:.1f}", *(f"{value:.2f}" for value in values[2:])]
    else:
        return None
    return f"{' × '.join(factors)} = about {projection:.1f}"


def _model_length_note(stored_total: float | None) -> EvidenceNote:
    if stored_total is None:
        return EvidenceNote("no_book_total", "No book total is stored, so match length is the model's own estimate.")
    return EvidenceNote(
        "unusable_book_total",
        f"The book's {stored_total:g} total is too low for the projection to use, so match length is the model's own estimate.",
    )


def _notes(ctx: _Context, items: list[EvidenceItem]) -> tuple[EvidenceNote, ...]:
    found: list[EvidenceNote] = []
    if ctx.data.match_doubtful:
        found.append(EvidenceNote("doubtful_match", "This line may be linked to the wrong match, so these inputs may be wrong."))
    if ctx.stat in TOTALS_DEPENDENT_STATS and ctx.book is None:
        found.append(_model_length_note(ctx.data.stored_total))
    if ctx.stat in _COURT_STATS and (ctx.data.surface or "").title() not in _SURFACE_ACE_FACTOR:
        found.append(EvidenceNote("unknown_court", "The court is unknown, so no court factor was applied."))
    if ctx.data.opponent_stats is None and any(item.key in _OPPONENT_KEYS for item in items):
        found.append(EvidenceNote("no_opponent_stats", "The opponent has no stored stats, so defaults were used for them."))
    if ctx.data.best_of >= 5 and ctx.stat in _WIN_RATE_STATS:
        found.append(EvidenceNote("best_of_five", "This match is best of five, but the set count here assumes best of three."))
    return tuple(found)


def build_evidence(data: EvidenceInput) -> PropEvidence:
    """The inputs behind one projection, or nothing when there is no projection to explain."""
    stat = normalize_stat_type(data.stat_type)
    stat = _ALIASES.get(stat, stat)
    describe = _STAT_INPUTS.get(stat)
    if data.projection is None or data.stats is None or describe is None:
        return PropEvidence(None, None, None, (), ())
    ctx = _Context(data, stat, data.stats)
    items = describe(ctx)
    length = next((item.value for item in items if item.key == "match_length"), None)
    source: LengthSource | None = None if length is None else "book" if ctx.book else "model"
    return PropEvidence(source, length, _formula(stat, items, data.projection), tuple(items), _notes(ctx, items))
