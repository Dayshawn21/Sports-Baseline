from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.repositories.matches import MarketTotal, PlayerMatchLogRow
from app.repositories.players import PlayerRollingStats
from app.repositories.props import Prop
from app.schemas.props import PropLine
from app.services.tennis import prop_enrichment, prop_reasons
from app.services.tennis.player_detail import MatchLogEntry
from app.services.tennis.prop_enrichment import enrich_props, resolve_win_prob
from app.services.tennis.prop_reasons import build_prop_reasons, line_cutoff, log_match, reason_input

FETCHED = datetime(2026, 11, 10, 12, tzinfo=UTC)


def prop(**changes: object) -> Prop:
    base = dict(
        id=7, player_id=812, player_name="A. Player", match_id=55, source="prizepicks",
        stat_type="Aces", line=Decimal("7.5"), odds_type="standard", fetched_at=FETCHED,
        start_time=FETCHED, surface="Clay", best_of=5,
    )
    return Prop(**{**base, **changes})


def line(**changes: object) -> PropLine:
    base = dict(
        id=7, player_id=812, match_id=55, source="prizepicks", stat_type="Aces", odds_type="standard",
        fetched_at=FETCHED, start_time=FETCHED, stat_avg=9.1, matches_count=18,
        opponent_stat_avg=8.4, opponent_matches_count=12, stats_stale=None,
    )
    return PropLine(**{**base, **changes})


def test_reason_input_carries_the_rows_own_numbers():
    data = reason_input(prop(), line(), [])
    assert (data.line, data.projection, data.rolling_matches) == (7.5, 9.1, 18)
    assert (data.opponent_figure, data.opponent_matches) == (8.4, 12)
    assert (data.surface, data.best_of, data.player_linked, data.stats_stale) == ("Clay", 5, True, False)


def test_a_projection_without_an_ok_status_is_not_used():
    assert reason_input(prop(), line(projection_status="missing_stats"), []).projection is None


def test_an_unlinked_player_reads_as_not_linked():
    assert reason_input(prop(player_id=None), line(player_id=None), []).player_linked is False


def test_the_cutoff_is_the_lines_utc_start_day():
    late_evening_in_new_york = datetime(2026, 11, 11, 1, 30, tzinfo=UTC)
    assert line_cutoff(prop(start_time=late_evening_in_new_york)) == date(2026, 11, 11)


def test_a_line_without_a_start_time_cuts_off_at_its_fetch_day():
    assert line_cutoff(prop(start_time=None)) == date(2026, 11, 10)


def test_log_match_keeps_the_player_oriented_score_and_box():
    row = PlayerMatchLogRow(
        match_id=40, match_date=date(2026, 10, 30), tournament="Paris", round="R32", surface="Hard",
        best_of=3, opponent_id=9, opponent_name="B. Rival", opponent_rank=20, won=False, score="4-6 6-7",
    )
    match = log_match(MatchLogEntry(row, None))
    assert (match.match_id, match.score, match.best_of, match.box) == (40, "4-6 6-7", 3, None)


def rolling(player_id: int, **changes: object) -> PlayerRollingStats:
    base = dict(
        player_id=player_id, surface=None, stat_period="last_52w", split_type=None, split_value=None,
        win_rate=0.6, svc_pts_won=0.66, ret_pts_won=0.38, aces_per_game=0.11, df_per_game=0.04, hold_pct=0.82,
        break_pct=0.4, matches_count=23, allowed_aces_per_sp=0.06, computed_at=FETCHED,
    )
    return PlayerRollingStats(**{**base, **changes})


LOADERS = {
    "get_opponent_ids": {(812, 55): 9},
    "get_rolling_stats_batch_all_surfaces": {
        (812, None): rolling(812), (812, "Clay"): rolling(812, surface="Clay", matches_count=14), (9, None): rolling(9),
    },
    "get_prediction_win_probs": {(812, 55): 0.58},
    "get_market_win_probs": {(812, 55): 0.55},
    "get_market_totals": {55: MarketTotal(38.5, -120, 100)},
}


def load_with(monkeypatch, **changes: object) -> list[str]:
    """Stand in for the database, recording each read."""
    calls: list[str] = []

    def reader(name: str, rows: object):
        async def read(*_args: object):
            calls.append(name)
            return rows
        return read

    for name, rows in {**LOADERS, **changes}.items():
        monkeypatch.setattr(prop_enrichment, name, reader(name, rows))
    monkeypatch.setattr(prop_reasons, "match_log", reader("match_log", []))
    return calls


@pytest.mark.parametrize("stat", ["Aces", "Total Games", "Total Games Won", "Fantasy Score", "1st Set Total Games"])
def test_the_drawer_builds_the_boards_own_row_from_one_set_of_reads(monkeypatch, stat):
    calls = load_with(monkeypatch)
    result = asyncio.run(build_prop_reasons(None, prop(stat_type=stat), FETCHED))
    assert sorted(calls) == sorted([*LOADERS, "match_log"])
    assert [result.line] == asyncio.run(enrich_props(None, [prop(stat_type=stat)], now=FETCHED))
    assert result.calculated_at == FETCHED


def test_the_evidence_explains_the_rows_projection(monkeypatch):
    load_with(monkeypatch)
    result = asyncio.run(build_prop_reasons(None, prop(), FETCHED))
    values = {item.key: item.value for item in result.evidence.inputs}
    product = values["ace_rate"] * values["serve_points"] * values["ace_opponent"] * values["ace_court"]
    assert round(product, 2) == result.line.stat_avg
    assert result.evidence.length_source == "book"
    assert result.evidence.match_length == pytest.approx(result.line.projection_inputs["market_total_mean"], abs=0.005)
    assert (result.stats_surface, result.line.matches_count) == ("Clay", 14)


def test_a_thin_surface_sample_is_reported_as_all_surfaces(monkeypatch):
    stats = {**LOADERS["get_rolling_stats_batch_all_surfaces"], (812, "Clay"): rolling(812, surface="Clay", matches_count=4)}
    load_with(monkeypatch, get_rolling_stats_batch_all_surfaces=stats)
    result = asyncio.run(build_prop_reasons(None, prop(), FETCHED))
    assert (result.stats_surface, result.line.matches_count) == (None, 23)


def test_an_unlinked_match_has_a_status_and_no_evidence(monkeypatch):
    load_with(monkeypatch)
    result = asyncio.run(build_prop_reasons(None, replace(prop(), match_id=None), FETCHED))
    assert result.line.projection_status == "missing_match"
    assert (result.evidence.inputs, result.evidence.match_length) == ((), None)


@pytest.mark.parametrize(("forecast", "market", "expected"), [
    ({(1, 2): 0.6}, {(1, 2): 0.5}, (0.6, "forecast")),
    ({}, {(1, 2): 0.5}, (0.5, "market")),
    ({(1, 2): 0.0}, {(1, 2): 0.5}, (0.5, "market")),
    ({}, {}, (None, None)),
])
def test_the_win_chance_prefers_the_forecast_and_names_its_source(forecast, market, expected):
    assert resolve_win_prob((1, 2), forecast, market) == expected


@pytest.mark.parametrize(("invalid", "status", "hours_off", "doubtful"), [
    (False, "scheduled", 0, False),
    (False, "completed", 23, False),
    (True, "completed", 0, False),
    (True, "completed", 12, False),
    (True, "cancelled", 1, False),
    (True, "completed", None, False),
    (True, "completed", 23, True),
    (True, "completed", -23, True),
    (True, "scheduled", 20, True),
    (True, None, None, True),
])
def test_only_a_link_that_may_name_the_wrong_match_is_doubtful(monkeypatch, invalid, status, hours_off, doubtful):
    load_with(monkeypatch)
    match_start = None if hours_off is None else FETCHED + timedelta(hours=hours_off)
    linked = prop(match_link_invalid=invalid, match_status=status, source_start_time=FETCHED, match_start_time=match_start)
    result = asyncio.run(build_prop_reasons(None, linked, FETCHED))
    assert ("doubtful_match" in {note.key for note in result.evidence.notes}) == doubtful


@pytest.mark.parametrize("stat", ["Total Games", "Total Games Won", "Aces", "Break Points Won", "Fantasy Score"])
def test_a_low_book_total_whose_mean_is_rejected_is_not_credited(monkeypatch, stat):
    """17.5 at a 40% over implies about 15 games, under the projection's floor, so the model set the length (C1)."""
    load_with(monkeypatch, get_prediction_win_probs={(812, 55): 0.55}, get_market_totals={55: MarketTotal(17.5, 150, -150)})
    asked = prop(stat_type=stat, surface="Hard", best_of=3)
    result = asyncio.run(build_prop_reasons(None, asked, FETCHED))
    assert result.line.projection_inputs["market_total_mean"] < 17
    assert [result.line] == asyncio.run(enrich_props(None, [asked], now=FETCHED))
    assert result.evidence.length_source == "model"
    assert {"player_hold", "opponent_hold"} <= {item.key for item in result.evidence.inputs}
    assert "unusable_book_total" in {note.key for note in result.evidence.notes}
    if stat == "Total Games":
        assert round(result.evidence.match_length, 2) == result.line.stat_avg


HOUR = timedelta(hours=1)


@pytest.mark.parametrize(("changes", "started"), [
    ({"start_time": FETCHED + HOUR, "source_start_time": FETCHED + HOUR, "match_start_time": FETCHED - HOUR}, True),
    ({"start_time": FETCHED + HOUR, "source_start_time": FETCHED + HOUR, "match_start_time": FETCHED + HOUR}, False),
    ({"start_time": FETCHED + HOUR, "source_start_time": None, "match_start_time": FETCHED}, True),
    ({"start_time": None, "match_status": "completed"}, True),
    ({"start_time": None, "match_status": "live"}, True),
    ({"start_time": None, "match_status": "scheduled"}, False),
    ({"start_time": FETCHED + HOUR, "raw_json": {"attributes": {"in_game": True}}}, True),
])
def test_a_match_counts_as_started_from_its_earliest_start_or_status(monkeypatch, changes, started):
    load_with(monkeypatch)
    result = asyncio.run(build_prop_reasons(None, prop(**changes), FETCHED))
    assert result.match_started is started
