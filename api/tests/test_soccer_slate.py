import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import settings
from app.core.soccer_records import SoccerResult
from app.db.pool import get_db
from app.routers import soccer as soccer_router
from app.schemas.soccer import SoccerSlateResponse
from app.services.soccer import match_detail as match_detail_service
from app.services.soccer.match_detail import match_detail
from app.services.soccer.slate import assemble_games, prices_shown, records_by_game, slate_games, without_prices

KICK_OFF = datetime(2026, 11, 29, 14, 0, tzinfo=timezone.utc)
SLATE = date(2026, 11, 29)


def _game(game_id: int = 1, **overrides: object) -> dict[str, object]:
    return {
        "game_id": game_id, "competition": "eng.1", "season": 2026, "week": 13, "game_date": SLATE,
        "start_utc": KICK_OFF, "status": "scheduled", "home_score": None, "away_score": None,
        "home_team": "359", "home_team_name": "Arsenal", "away_team": "363", "away_team_name": "Chelsea",
        **overrides,
    }


def _odds(game_id: int = 1, fetched_at: datetime = KICK_OFF - timedelta(hours=3), **overrides: object) -> dict[str, object]:
    return {
        "game_id": game_id, "book": "pinnacle", "market": "moneyline_3way", "first_side": "home",
        "first_odds": 120, "draw_odds": 250, "second_odds": 210,
        "first_market_prob": 0.44, "draw_market_prob": 0.27, "second_market_prob": 0.29,
        "fetched_at": fetched_at, **overrides,
    }


def _result(home: str, away: str, home_score: int, away_score: int, **overrides: object) -> SoccerResult:
    fields: dict[str, object] = {
        "season": 2026, "competition": "eng.1", "game_type": "REG", "game_date": date(2026, 11, 22),
        "status": "final", "home_team": home, "away_team": away,
        "home_score": home_score, "away_score": away_score, **overrides,
    }
    return SoccerResult(**fields)  # type: ignore[arg-type]


def test_a_game_without_rows_reads_no_market_and_zero_records() -> None:
    (game,) = slate_games([_game()], [], {})
    assert game.market is None
    assert (game.home_record.wins, game.home_record.draws, game.home_record.losses) == (0, 0, 0)


def test_the_latest_row_becomes_the_home_draw_away_market() -> None:
    (game,) = slate_games([_game()], [_odds(first_side="away", first_odds=210, second_odds=120,
                                            first_market_prob=0.29, second_market_prob=0.44)], {})
    assert game.market is not None
    assert (game.market.home_odds, game.market.draw_odds, game.market.away_odds) == (120, 250, 210)
    assert game.market.home_probability == pytest.approx(0.44)


def test_records_are_each_teams_own_in_that_competition() -> None:
    results = [
        _result("359", "363", 2, 0), _result("363", "400", 1, 1),
        _result("363", "500", 4, 0, competition="eng.2"),
    ]
    games = [_game()]
    (game,) = slate_games(games, [], records_by_game(games, results))
    assert game.home_record.model_dump() == {"wins": 1, "draws": 0, "losses": 0}
    assert game.away_record.model_dump() == {"wins": 0, "draws": 1, "losses": 1}


def test_the_wire_shape_is_camel_case() -> None:
    (game,) = slate_games([_game()], [_odds()], {})
    wire = game.model_dump(by_alias=True)
    assert {"gameId", "homeTeamName", "homeRecord", "market"} <= wire.keys()
    assert {"homeProbability", "drawOdds", "fetchedAt"} <= wire["market"].keys()


@pytest.mark.parametrize(("api_env", "public", "shown"), [
    ("dev", False, True), ("production", False, False), ("production", True, True), ("Production ", False, False),
])
def test_production_hides_prices_until_the_owner_turns_them_on(api_env: str, public: bool, shown: bool) -> None:
    assert prices_shown(api_env, public) is shown


def test_hiding_prices_empties_every_market() -> None:
    games = slate_games([_game(1), _game(2)], [_odds(1), _odds(2)], {})
    slate = SoccerSlateResponse(date=SLATE, previous_date=None, next_date=None, prices_shown=True, games=games)
    hidden = without_prices(slate)
    assert hidden.prices_shown is False
    assert [game.market for game in hidden.games] == [None, None]
    assert all(game.market is not None for game in slate.games)


def test_match_detail_shows_price_changes_or_nothing_when_hidden() -> None:
    (game,) = slate_games([_game()], [_odds()], {})
    history = [_odds(fetched_at=KICK_OFF - timedelta(hours=12)), _odds(fetched_at=KICK_OFF - timedelta(hours=6)),
               _odds(fetched_at=KICK_OFF - timedelta(hours=3), draw_odds=240)]
    shown = match_detail(game, history, show_prices=True)
    assert [step.draw_odds for step in shown.price_history] == [250, 240]
    hidden = match_detail(game, history, show_prices=False)
    assert (hidden.prices_shown, hidden.market, hidden.price_history) == (False, None, [])


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(soccer_router.router, prefix="/soccer")

    async def no_db():  # type: ignore[no-untyped-def]
        yield None

    app.dependency_overrides[get_db] = no_db
    return TestClient(app)


def test_an_unknown_match_is_a_404(monkeypatch: pytest.MonkeyPatch) -> None:
    async def missing(db, game_id):  # type: ignore[no-untyped-def]
        return None

    monkeypatch.setattr(match_detail_service.soccer_slate, "get_game", missing)
    response = _client().get("/soccer/matches/999")
    assert response.status_code == 404
    assert response.json()["detail"] == "Soccer match 999 not found"


def test_the_match_route_applies_the_production_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    async def one_game(db, game_id):  # type: ignore[no-untyped-def]
        return _game(game_id)

    async def latest(db, game_ids):  # type: ignore[no-untyped-def]
        return [_odds(game_id) for game_id in game_ids]

    async def no_results(db, seasons):  # type: ignore[no-untyped-def]
        return []

    async def history(db, game_id):  # type: ignore[no-untyped-def]
        raise AssertionError("history must not be read while prices are hidden")

    repo = match_detail_service.soccer_slate
    monkeypatch.setattr(repo, "get_game", one_game)
    monkeypatch.setattr(repo, "get_latest_three_way", latest)
    monkeypatch.setattr(repo, "get_final_results", no_results)
    monkeypatch.setattr(repo, "get_three_way_history", history)
    monkeypatch.setattr(settings, "api_env", "production")
    monkeypatch.setattr(settings, "soccer_prices_public", False)
    body = _client().get("/soccer/matches/7").json()
    assert (body["gameId"], body["pricesShown"], body["market"], body["priceHistory"]) == (7, False, None, [])


def test_the_slate_reads_nothing_for_an_empty_date() -> None:
    assert asyncio.run(assemble_games(None, [])) == []  # type: ignore[arg-type]
