"""NHL paths of the Ask Lineform tools (77). Services are stubbed with the real response models."""
import asyncio
import datetime as dt
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.schemas.ask import FindInput, GetGameDetailInput, GetModelTrackRecordInput, GetPlayerInput, GetSlateInput, GetTopPropsInput
from app.schemas.nhl import (
    NhlGameDetailResponse, NhlLineOnlyPropsResponse, NhlPlayerPropsResponse, NhlSlateResponse, NhlValidatedPropsResponse,
)
from app.services.ask import tools
from app.services.nhl.context import unavailable_context

# 10 PM Eastern on Dec 27, already Dec 28 in UTC: every NHL date below is the Eastern one.
NOW = dt.datetime(2026, 12, 28, 3, 0, tzinfo=dt.UTC)
TODAY = dt.date(2026, 12, 27)


class FakeDb:
    def __init__(self) -> None:
        self.rollbacks = 0

    async def rollback(self) -> None:
        self.rollbacks += 1


def _run(executor, inp, db=None, production=True):
    ctx = tools.ToolContext(db=db or FakeDb(), registry=None, now=NOW, production=production)
    return asyncio.run(executor(inp, ctx))


def _returns(value):
    async def call(*_args, **_kwargs):
        return value
    return call


async def _unavailable(*_args, **_kwargs):
    raise HTTPException(status_code=503, detail="The NHL slate is unavailable; try again shortly")


def _game(**over) -> dict:
    record = {"wins": 15, "losses": 17, "ot_losses": 7}
    return {
        "game_id": 6, "season": 2026, "week": 13, "game_type": "REG", "game_date": TODAY,
        "start_utc": dt.datetime(2026, 12, 28, 4, 0, tzinfo=dt.UTC), "status": "scheduled",
        "away_team": "PHI", "home_team": "CHI", "away_team_name": "Philadelphia Flyers",
        "home_team_name": "Chicago Blackhawks", "away_score": None, "home_score": None, "end_period": None,
        "away_record": record, "home_record": record, "prop_line_count": 2, "moneyline": None, "spread": None,
        "total": None, "line_movement": [], "context": unavailable_context("PHI", "CHI"),
    } | over


def _stub_slate(monkeypatch, date=TODAY, games=None):
    seen = []

    async def slate(_db, requested, today, *, as_of):
        assert as_of == NOW
        seen.append((requested, today))
        return NhlSlateResponse(
            date=requested or date, previous_date=None, next_date=None, games=[_game()] if games is None else games,
        )

    monkeypatch.setattr(tools, "cached_nhl_slate", slate)
    return seen


def _stub_lines(monkeypatch):
    line = {"player_id": 9, "player_name": "Matvei Michkov", "market": "points"}

    async def lines(_db, _date):
        return {6: [line, line | {"market": "shots_on_goal"}]}

    monkeypatch.setattr(tools.nhl_repo, "get_date_line_only_lines", lines)


class TestSlate:
    def test_todays_games_link_the_date_and_need_no_note(self, monkeypatch):
        seen = _stub_slate(monkeypatch)
        result = _run(tools.get_slate, GetSlateInput(sport="nhl"))
        assert seen == [(None, TODAY)]  # the key the NHL page's own cache uses
        assert result.url == "/nhl?date=2026-12-27" and result.note is None
        assert result.data[0]["matchup"] == "PHI @ CHI" and result.data[0]["url"] == "/nhl/game/6"

    def test_a_day_off_shows_the_next_date_and_says_it_is_not_today(self, monkeypatch):
        _stub_slate(monkeypatch, dt.date(2026, 12, 29))
        result = _run(tools.get_slate, GetSlateInput(sport="nhl"))
        assert result.note == "No NHL games today (2026-12-27). Showing the next date with games, 2026-12-29."
        assert result.url == "/nhl?date=2026-12-29"

    def test_the_offseason_shows_the_last_date_as_the_last(self, monkeypatch):
        _stub_slate(monkeypatch, dt.date(2026, 6, 20))
        result = _run(tools.get_slate, GetSlateInput(sport="nhl"))
        assert "Showing the last date with games, 2026-06-20." in result.note

    def test_a_requested_date_without_games_says_so(self, monkeypatch):
        _stub_slate(monkeypatch, games=[])
        result = _run(tools.get_slate, GetSlateInput(sport="nhl", date=dt.date(2026, 12, 25)))
        assert result.data == [] and result.note == "No NHL games on 2026-12-25."

    def test_a_failed_slate_is_a_note_and_leaves_the_session_usable(self, monkeypatch):
        monkeypatch.setattr(tools, "cached_nhl_slate", _unavailable)
        db = FakeDb()
        result = _run(tools.get_slate, GetSlateInput(sport="nhl"), db)
        assert result.data == [] and result.note == "The NHL slate is unavailable right now."
        assert db.rollbacks == 1

    def test_a_game_past_its_start_says_the_score_is_not_loaded(self, monkeypatch):
        _stub_slate(monkeypatch, games=[_game(start_utc=NOW - dt.timedelta(hours=7)), _game(game_id=7)])
        result = _run(tools.get_slate, GetSlateInput(sport="nhl"))
        assert [g["status"] for g in result.data] == ["started_score_not_loaded", "scheduled"]
        assert "once a day" in result.note

    def test_week_is_refused(self):
        with pytest.raises(ValueError, match="use date for nba, nhl and tennis"):
            GetSlateInput(sport="nhl", week=3)


class TestFind:
    @pytest.mark.parametrize(
        ("query", "kind", "name", "url"),
        [
            ("PHI", "team", "PHI", "/nhl/game/6"),
            ("Philadelphia Flyers", "team", "Philadelphia Flyers", "/nhl/game/6"),
            ("Blackhawks", "team", "Chicago Blackhawks", "/nhl/game/6"),
            ("michkov", "player", "Matvei Michkov", "/nhl/player/9"),
        ],
    )
    def test_teams_and_players_with_a_line_are_found(self, monkeypatch, query, kind, name, url):
        _stub_slate(monkeypatch)
        _stub_lines(monkeypatch)
        rows = _run(tools.find, FindInput(sport="nhl", query=query)).data
        row, *_ = [r for r in rows if r["kind"] == kind]
        assert (row["name"], row["url"], row["game_id"]) == (name, url, 6)

    def test_a_miss_explains_who_is_searchable(self, monkeypatch):
        _stub_slate(monkeypatch)
        _stub_lines(monkeypatch)
        note = _run(tools.find, FindInput(sport="nhl", query="Gretzky")).note
        assert "Nothing named 'Gretzky'" in note and "only when they have a prop line" in note

    def test_a_match_on_another_date_says_which(self, monkeypatch):
        _stub_slate(monkeypatch, dt.date(2026, 12, 29))
        _stub_lines(monkeypatch)
        result = _run(tools.find, FindInput(sport="nhl", query="michkov"))
        assert len(result.data) == 1 and "2026-12-29" in result.note

    def test_a_failed_slate_is_not_reported_as_no_match(self, monkeypatch):
        monkeypatch.setattr(tools, "cached_nhl_slate", _unavailable)
        result = _run(tools.find, FindInput(sport="nhl", query="michkov"))
        assert result.data == [] and result.note == "The NHL slate is unavailable right now."


class TestGameDetail:
    def _stub(self, monkeypatch):
        line = {
            "provider": "prizepicks", "provider_prop_id": "a", "player_id": 9, "player_name": "Matvei Michkov",
            "position": "R", "team": "PHI", "market": "points", "odds_type": "goblin", "line": 0.5, "fetched_at": NOW,
            "gap": 0.3, "p_over": 0.83, "flags": [],
        }
        pick = {"provider_prop_id": "a", "side": "over", "probability": 0.83, "break_even": 0.7576, "margin": 0.0724}
        monkeypatch.setattr(tools, "build_nhl_game", _returns(NhlGameDetailResponse.model_validate(_game(line_history=[]))))
        monkeypatch.setattr(tools, "build_nhl_props", _returns(NhlLineOnlyPropsResponse.model_validate({
            "game_id": 6, "lines": [line, line | {"provider_prop_id": "b", "line": 1.5, "odds_type": "standard"}],
            "projections": [], "adopted_picks": [pick],
        })))

    def test_a_game_carries_its_picks_and_its_other_lines(self, monkeypatch):
        self._stub(monkeypatch)
        result = _run(tools.get_game_detail, GetGameDetailInput(sport="nhl", game_id=6))
        assert result.url == "/nhl/game/6" and result.data["game"]["matchup"] == "PHI @ CHI"
        assert [(p["line"], p["signal"]) for p in result.data["validated_picks"]] == [(0.5, "pick")]
        assert [(p["line"], p["signal"]) for p in result.data["props"]] == [(1.5, "reference_only")]

    def test_a_started_game_says_the_score_is_not_loaded(self, monkeypatch):
        self._stub(monkeypatch)
        started = _game(line_history=[], start_utc=NOW - dt.timedelta(hours=1))
        monkeypatch.setattr(tools, "build_nhl_game", _returns(NhlGameDetailResponse.model_validate(started)))
        result = _run(tools.get_game_detail, GetGameDetailInput(sport="nhl", game_id=6))
        assert result.data["game"]["status"] == "started_score_not_loaded" and "once a day" in result.note

    def test_a_player_filter_is_allowed(self, monkeypatch):
        self._stub(monkeypatch)
        result = _run(tools.get_game_detail, GetGameDetailInput(sport="nhl", game_id=6, player_id=1))
        assert result.data["validated_picks"] == [] and result.data["props"] == []

    def test_an_unknown_game_is_not_found(self, monkeypatch):
        monkeypatch.setattr(tools, "build_nhl_game", _returns(None))
        result = _run(tools.get_game_detail, GetGameDetailInput(sport="nhl", game_id=999))
        assert result.note == "not_found: no nhl game with that id" and result.url is None

    def test_a_failed_build_is_a_note_and_leaves_the_session_usable(self, monkeypatch):
        monkeypatch.setattr(tools, "build_nhl_game", _unavailable)
        db = FakeDb()
        result = _run(tools.get_game_detail, GetGameDetailInput(sport="nhl", game_id=6), db)
        assert result.data is None and result.note == "NHL game detail is unavailable right now."
        assert db.rollbacks == 1


class TestRecord:
    def test_the_stored_copy_is_read_for_the_current_season(self, monkeypatch):
        payload = {
            "season": 2026, "rule": {"min_picks": 200}, "funnel": {},
            "slices": [{"odds_type": "goblin", "side": "over", "verdict": "adopt", "n": 722}],
        }

        async def stored(_db, season, production):
            assert (season, production) == (2026, True)
            return SimpleNamespace(model_dump=lambda mode: payload)

        monkeypatch.setattr(tools.nhl_track_record, "nhl_season", _returns(2026))
        monkeypatch.setattr(tools, "get_nhl_ranking", stored)
        result = _run(tools.get_model_track_record, GetModelTrackRecordInput(sport="nhl"))
        assert result.url == "/nhl/model" and result.note is None
        assert [(s["slice"], s["verdict"], s["url"]) for s in result.data["slices"]] == [
            ("goblin over", "adopt", "/nhl/model")]

    def test_a_missing_copy_in_production_is_a_note_and_never_a_live_build(self, monkeypatch):
        async def live(*_args):
            pytest.fail("built the NHL ranking record live")

        monkeypatch.setattr(tools.nhl_track_record, "get_ranking_record", live)
        monkeypatch.setattr("app.repositories.report_snapshots.get_snapshot", _returns(None))
        result = _run(tools.get_model_track_record, GetModelTrackRecordInput(sport="nhl", season=2024))
        assert result.data is None and result.note == "Lineform has no NHL track record ready for the 2024 season."

    def test_no_loaded_season_is_a_note(self, monkeypatch):
        monkeypatch.setattr(tools.nhl_track_record, "nhl_season", _returns(None))
        result = _run(tools.get_model_track_record, GetModelTrackRecordInput(sport="nhl"))
        assert result.note == "No NHL regular-season games are loaded."


def _pick(player_id: int, **over) -> dict:
    return {
        "provider_prop_id": str(player_id), "side": "over", "probability": 0.8312, "break_even": 0.7576, "margin": 0.0736,
        "game_id": 6, "away_team": "PHI", "home_team": "CHI", "start_utc": dt.datetime(2026, 12, 28, 4, 0, tzinfo=dt.UTC),
        "player_id": player_id, "player_name": f"Player {player_id}", "market": "shots_on_goal", "odds_type": "goblin",
        "line": 1.5,
    } | over


def _stub_picks(monkeypatch, picks, date=TODAY):
    body = NhlValidatedPropsResponse(
        date=date, model_version="nhl-reference-v1", over_probability_version="nhl-pover-v1", picks=picks,
    ).model_dump_json(by_alias=True).encode()

    async def cached(_db, today):
        assert today == TODAY
        return body

    monkeypatch.setattr(tools, "cached_validated_props_json", cached)


class TestTopProps:
    def test_validated_picks_carry_their_break_even(self, monkeypatch):
        _stub_picks(monkeypatch, [_pick(1), _pick(2)])
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl"))
        assert result.url == "/nhl/props" and result.note is None and not result.truncated
        assert [(r["player_id"], r["signal"], r["break_even"]) for r in result.data] == [(1, "pick", 0.758), (2, "pick", 0.758)]

    def test_more_picks_than_the_limit_give_the_full_count(self, monkeypatch):
        _stub_picks(monkeypatch, [_pick(n) for n in range(1, 8)])
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl", limit=3))
        assert len(result.data) == 3 and result.truncated
        assert result.note == "7 validated picks match; showing 3, largest margin first."

    def test_none_is_about_the_date_not_the_sport(self, monkeypatch):
        _stub_picks(monkeypatch, [])
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl"))
        assert result.data == [] and result.note.startswith("No validated NHL picks are open for 2026-12-27.")

    def test_a_market_filter_names_the_market_it_missed(self, monkeypatch):
        _stub_picks(monkeypatch, [_pick(1), _pick(2, market="points")])
        hit = _run(tools.get_top_props, GetTopPropsInput(sport="nhl", market="points"))
        miss = _run(tools.get_top_props, GetTopPropsInput(sport="nhl", market="hits"))
        assert [r["player_id"] for r in hit.data] == [2]
        assert miss.note.startswith("No validated NHL picks are open for hits on 2026-12-27.")

    def test_an_unknown_market_is_an_error_the_model_can_fix(self):
        with pytest.raises(ValueError, match="unknown nhl market 'aces'"):
            GetTopPropsInput(sport="nhl", market="aces")

    def test_a_game_that_started_since_the_copy_was_stored_has_no_pick(self, monkeypatch):
        _stub_picks(monkeypatch, [_pick(1, start_utc=NOW - dt.timedelta(minutes=1))])
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl"))
        assert result.data == [] and "No validated NHL picks are open" in result.note

    def test_another_date_lists_nothing_and_says_which_date_is_covered(self, monkeypatch):
        _stub_picks(monkeypatch, [_pick(1)])
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl", date=dt.date(2026, 12, 20)))
        assert result.data == []
        assert result.note == "Validated NHL picks are listed for 2026-12-27 only, not 2026-12-20."

    def test_picks_for_the_next_game_day_say_they_are_not_todays(self, monkeypatch):
        start = dt.datetime(2026, 12, 30, 0, 0, tzinfo=dt.UTC)
        _stub_picks(monkeypatch, [_pick(1, start_utc=start)], dt.date(2026, 12, 29))
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl"))
        assert len(result.data) == 1 and result.note == "No NHL games today (2026-12-27). These picks are for 2026-12-29."

    def test_an_unavailable_board_is_a_note_and_leaves_the_session_usable(self, monkeypatch):
        monkeypatch.setattr(tools, "cached_validated_props_json", _returns(None))
        db = FakeDb()
        result = _run(tools.get_top_props, GetTopPropsInput(sport="nhl"), db)
        assert result.data == [] and result.note == "NHL validated picks are unavailable right now."
        assert db.rollbacks == 1


class TestPlayer:
    def _stub(self, monkeypatch, date=TODAY, start=dt.datetime(2026, 12, 28, 4, 0, tzinfo=dt.UTC), lines=True):
        adopted = {"provider_prop_id": "a", "side": "over", "probability": 0.83, "break_even": 0.7576, "margin": 0.0724}
        rung = {"line": 0.5, "odds_type": "goblin", "fetched_at": NOW, "gap": 0.3, "p_over": 0.83, "p_under": 0.17,
                "flags": [], "adopted_pick": adopted}
        market = {
            "market": "points", "lines": [rung, rung | {"line": 1.5, "adopted_pick": None}],
            "projection": {"model_version": "nhl-reference-v1", "value": 0.8, "games_in_sample": 20, "gap": None,
                           "p_over": None, "flags": []},
            "recent": [], "opponent_games": [],
        }
        game = {"game_id": 6, "game_type": "REG", "away_team": "PHI", "home_team": "CHI", "start_utc": start, "status": "scheduled"}
        response = NhlPlayerPropsResponse.model_validate({
            "player_id": 9, "name": "Matvei Michkov", "position": "R", "team": "PHI" if lines else None, "date": date,
            "game": game if lines else None, "opponent": "CHI" if lines else None, "injury": {}, "goalies": None,
            "markets": [market] if lines else [],
        })

        async def player(_db, player_id, requested, today, *, as_of):
            assert (player_id, requested, today, as_of) == (9, None, TODAY, NOW)
            return response

        monkeypatch.setattr(tools, "build_nhl_player", player)

    def _get(self, db=None):
        return _run(tools.get_player, GetPlayerInput(sport="nhl", player_id=9), db)

    def test_only_the_adopted_line_is_a_pick(self, monkeypatch):
        self._stub(monkeypatch)
        result = self._get()
        assert result.url == "/nhl/player/9" and result.note is None
        assert [(r["line"], r["signal"]) for r in result.data["markets"][0]["lines"]] == [(0.5, "pick"), (1.5, "reference_only")]

    def test_no_lines_is_said_plainly(self, monkeypatch):
        self._stub(monkeypatch, lines=False)
        assert self._get().note == "Matvei Michkov has no NHL prop lines on 2026-12-27."

    def test_lines_from_another_date_are_not_called_todays(self, monkeypatch):
        self._stub(monkeypatch, date=dt.date(2026, 12, 20), start=dt.datetime(2026, 12, 21, tzinfo=dt.UTC))
        note = self._get().note
        assert "These lines are for 2026-12-20, not today (2026-12-27)." in note and "once a day" in note

    def test_an_unknown_player_is_not_found(self, monkeypatch):
        monkeypatch.setattr(tools, "build_nhl_player", _returns(None))
        assert self._get().note == "not_found: no nhl player with that id"

    def test_a_failed_build_is_a_note_and_leaves_the_session_usable(self, monkeypatch):
        monkeypatch.setattr(tools, "build_nhl_player", _unavailable)
        db = FakeDb()
        assert self._get(db).note == "NHL player lines are unavailable right now." and db.rollbacks == 1
