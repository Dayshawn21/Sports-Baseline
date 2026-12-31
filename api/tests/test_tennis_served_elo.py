import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.backtest import tennis_own_elo_check
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex, expected_score
from app.repositories.matches import Match
from app.repositories.players import Player, PlayerElo
from app.services.tennis import predictor
from app.services.tennis.ensemble import served_version, uses_own_elo, version_used_own_elo
from app.services.tennis.served_elo import own_rating, served_ratings

DAY = date(2027, 1, 4)
RESULTS = [(DAY - timedelta(days=60 - i), 1, 2, 1 if i % 3 else 2, "Hard" if i % 2 else "Clay") for i in range(14)]
INDEX = EloIndex(RESULTS)
LISTED = {1: PlayerElo(1, date(2026, 11, 30), 1600.0, 1600.0, None, None),
          2: PlayerElo(2, date(2026, 11, 30), 2000.0, 2000.0, None, None)}


def _match(tour="ATP", p2=2, day=DAY):
    return Match(id=5, match_key="k", match_date=day, start_utc=datetime(2027, 1, 4, 3, tzinfo=timezone.utc), tour=tour,
                 surface="Hard", tournament="Brisbane", round="R32", best_of=3, p1_id=1, p2_id=p2, p1_rank=None,
                 p2_rank=None, winner_id=None, status="scheduled", sofascore_id=None)


class _Registry:
    def predict_ml(self, tour, features):
        return None

    def serves_tour(self, tour):
        return tour in ("ATP", "WTA")


def _predict(match, results=RESULTS):
    players = {i: Player(i, f"P{i}", f"p{i}", "ATP") for i in (1, 2, 3)}
    batch = predictor.PredictionBatch(players, LISTED, {}, {}, {}, {}, {}, {}, {}, HistoryIndex(results), EloIndex(results))
    return batch.build(_Registry(), match)


@pytest.mark.parametrize("tour, ml, version, own", [
    ("ATP", "logit-v1", "ensemble-v4+logit-v1", True),
    ("wta", "logit-v1", "ensemble-v4+logit-v1", True),
    ("CHALLENGER", None, "ensemble-v3+lgbm-none", False),
])
def test_only_atp_and_wta_move_to_our_elo_and_a_new_version(tour, ml, version, own):
    assert served_version(tour, ml) == version
    assert uses_own_elo(tour) is version_used_own_elo(version) is own


@pytest.mark.parametrize("version", ["ensemble-v3+logit-v1", "ensemble-v1", "ensemble-v40+x", "", None])
def test_older_stored_predictions_are_not_credited_with_our_elo(version):
    assert not version_used_own_elo(version)


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_atp_and_wta_forecasts_use_only_our_rating(tour):
    ours = expected_score(INDEX.surface_rating(1, "hard", DAY), INDEX.surface_rating(2, "hard", DAY))
    assert _predict(_match(tour)).p1_elo_prob == pytest.approx(ours)
    assert ours > 0.5 > expected_score(1600, 2000)


def test_challenger_forecasts_are_unchanged():
    assert _predict(_match("CHALLENGER")).p1_elo_prob == pytest.approx(expected_score(1600, 2000))
    assert served_ratings(_match("CHALLENGER"), INDEX, LISTED) is LISTED


def test_a_listed_rating_never_fills_in_for_a_missing_one_of_ours():
    output = _predict(_match(p2=3))
    assert output.p1_elo_prob is None and "p2_elo_missing" in output.quality_flags
    assert set(served_ratings(_match(p2=3), INDEX, {**LISTED, 3: LISTED[2]})) == {1}


def test_same_day_results_do_not_move_the_rating():
    later = [*RESULTS, (DAY, 1, 2, 2, "Hard")]
    assert _predict(_match(), later).p1_elo_prob == _predict(_match()).p1_elo_prob


def test_a_rating_is_dated_by_the_last_result_behind_it():
    rating = own_rating(INDEX, 1, DAY)
    assert rating.as_of_date == RESULTS[-1][0]
    assert own_rating(INDEX, 1, RESULTS[3][0]).as_of_date == RESULTS[2][0]
    assert own_rating(INDEX, 3, DAY) is None


def test_the_served_rating_is_the_one_that_was_scored():
    served, scored = own_rating(INDEX, 1, DAY), tennis_own_elo_check.own_rating(INDEX, 1, DAY)
    assert (served.elo, served.elo_hard, served.elo_clay, served.elo_grass) == (
        scored.elo, scored.elo_hard, scored.elo_clay, scored.elo_grass)


def test_a_stored_report_for_an_older_version_is_not_served_as_the_new_one(monkeypatch):
    from types import SimpleNamespace

    from app.services.tennis import model_reports

    async def stored(*_):
        return SimpleNamespace(model_version="ensemble-v3+logit-v1")

    async def build(_db, version):
        return SimpleNamespace(model_version=version)

    monkeypatch.setattr(model_reports, "_stored", stored)
    monkeypatch.setattr(model_reports, "build_predictions", build)
    served = model_reports.DEFAULT_MODEL_VERSION
    assert served == "ensemble-v4+logit-v1"
    assert asyncio.run(model_reports.get_predictions(None, served)).model_version == served
