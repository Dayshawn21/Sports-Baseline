from datetime import date, datetime, timedelta, timezone

import pytest

from app.backtest import tennis_challenger_elo_check
from app.core.tennis_elo import TennisEloRating
from app.ml.asof_features import HistoryIndex
from app.ml.elo_history import EloIndex, expected_score
from app.repositories.matches import Match
from app.repositories.players import Player, PlayerElo
from app.repositories.tennis_elo import SOURCE, TennisEloSnapshot
from app.services.tennis import predictor
from app.services.tennis.ensemble import (
    CHALLENGER_ELO_VERSION, CHALLENGER_FALLBACK_VERSION, ELO_MAX_MARKET_GAP, OWN_ELO_VERSION, served_version,
)
from app.services.tennis.served_elo import MAX_LISTED_AGE_DAYS, served_ratings

LISTED_ON = date(2026, 11, 30)
DAY = date(2027, 1, 5)
LISTED = {1: PlayerElo(1, LISTED_ON, 1600.0, 1600.0, None, None), 2: PlayerElo(2, LISTED_ON, 2000.0, 2000.0, None, None)}
# Even money, so a rating 15 points away from it is still trusted.
EVEN = {5: {"book": "draftkings", "p1_odds": -110, "p2_odds": -110, "line": None,
            "fetched_at": datetime(2027, 1, 5, 1, tzinfo=timezone.utc), "row_id": 1}}


def _snapshot(player_id, elo, matches=30, namespace="ATP"):
    at = datetime(2027, 1, 4, 14, tzinfo=timezone.utc)
    return TennisEloSnapshot(
        player_id=player_id, source=SOURCE, as_of_date=at.date(),
        rating=TennisEloRating(elo, elo - 20, None, None, matches, matches, 0, 0), provider_namespace=namespace,
        provider_player_id=f"A{player_id}", computed_at=at, source_downloaded_at=at, replay_cutoff=at.date(),
        method_version=SOURCE, manifest_sha256="a" * 64)


def _rated(**second):
    return {1: _snapshot(1, 1560.0), 2: _snapshot(2, 1500.0, **second)}


def _match(tour="CHALLENGER", day=DAY):
    return Match(id=5, match_key="k", match_date=day, start_utc=datetime(2027, 1, 5, 3, tzinfo=timezone.utc), tour=tour,
                 surface="Hard", tournament="Noumea", round="R32", best_of=3, p1_id=1, p2_id=2, p1_rank=None,
                 p2_rank=None, winner_id=None, status="scheduled", sofascore_id=None)


class _Registry:
    def predict_ml(self, tour, features):
        return None

    def serves_tour(self, tour):
        return False


def _predict(rated=None, odds=None, listed=LISTED, match=None, tours=("CHALLENGER", "CHALLENGER"), results=()):
    players = {i: Player(i, f"P{i}", f"p{i}", tour) for i, tour in enumerate(tours, 1)}
    batch = predictor.PredictionBatch(players, listed, {}, {}, {}, {}, odds or {}, {}, {}, HistoryIndex(results), EloIndex(results),
                                      rated=_rated() if rated is None else rated)
    return batch.build(_Registry(), match or _match())


def test_mens_challenger_reads_tennismylife_and_gets_its_own_version():
    output = _predict()
    assert output.p1_win_prob == output.p1_elo_prob == pytest.approx(expected_score(1560, 1500))
    assert served_version(output.ensemble_version, None) == "ensemble-v5+lgbm-none"


def test_every_source_has_its_own_version():
    versions = {OWN_ELO_VERSION, CHALLENGER_ELO_VERSION, CHALLENGER_FALLBACK_VERSION}
    assert versions == {"ensemble-v4", "ensemble-v5", "ensemble-v6"}


def test_the_ten_match_gate_counts_the_matches_behind_the_rating():
    # Neither player has a stored result here, which would gate a rating counted the old way.
    output = _predict(odds=EVEN)
    assert "elo_unreliable" not in output.quality_flags
    assert output.ensemble_weights["elo"] > 0 and output.p1_win_prob != pytest.approx(0.5)


def test_a_rating_far_from_the_price_is_still_ignored():
    far = {1: _snapshot(1, 1900.0), 2: _snapshot(2, 1500.0)}
    output = _predict(far, EVEN)
    assert output.p1_elo_prob - 0.5 > ELO_MAX_MARKET_GAP
    assert "elo_unreliable" in output.quality_flags and output.p1_win_prob == pytest.approx(0.5)


NO_GOOD_RATING = [
    pytest.param({}, ("CHALLENGER", "CHALLENGER"), id="neither rated"),
    pytest.param({1: _snapshot(1, 1560.0)}, ("CHALLENGER", "CHALLENGER"), id="one rated"),
    pytest.param(_rated(matches=9), ("CHALLENGER", "CHALLENGER"), id="nine matches"),
    pytest.param(_rated(namespace="WTA"), ("CHALLENGER", "CHALLENGER"), id="women by the source"),
    pytest.param(_rated(), ("CHALLENGER", "WTA"), id="women by our label"),
]


@pytest.mark.parametrize("rated, tours", NO_GOOD_RATING)
def test_without_a_good_rating_a_priced_match_is_the_market_alone(rated, tours):
    output = _predict(rated, EVEN, tours=tours)
    assert (output.p1_win_prob, output.p1_elo_prob, output.ensemble_weights) == (pytest.approx(0.5), None, {"market": 1.0})
    assert output.ensemble_version == CHALLENGER_FALLBACK_VERSION


@pytest.mark.parametrize("rated, tours", NO_GOOD_RATING)
def test_without_a_good_rating_or_price_the_old_list_answers_until_february(rated, tours):
    last, first = _match(day=date(2027, 1, 31)), _match(day=date(2027, 2, 1))
    assert (last.match_date - LISTED_ON).days == MAX_LISTED_AGE_DAYS == 62
    results = [(LISTED_ON - timedelta(days=i), 1, 2, 2, "Hard") for i in range(12)]
    output = _predict(rated, match=last, tours=tours, results=results)
    assert output.p1_win_prob == pytest.approx(expected_score(1600, 2000))
    assert output.ensemble_version == CHALLENGER_FALLBACK_VERSION
    gone = _predict(rated, match=first, tours=tours, results=results)
    assert gone.p1_win_prob is None and gone.p2_win_prob is None and "elo_missing" in gone.quality_flags


def test_one_old_rating_is_enough_to_hide_the_win_chance():
    listed = {**LISTED, 1: PlayerElo(1, date(2027, 1, 30), 1600.0, 1600.0, None, None)}
    results = [(LISTED_ON - timedelta(days=i), 1, 2, 2, "Hard") for i in range(12)]
    assert _predict({}, listed=listed, match=_match(day=date(2027, 1, 31)), results=results).p1_win_prob is not None
    assert _predict({}, listed=listed, match=_match(day=date(2027, 2, 1)), results=results).p1_win_prob is None


@pytest.mark.parametrize("tour", ["ATP", "WTA"])
def test_atp_and_wta_never_read_the_challenger_ratings(tour):
    results = [(DAY - timedelta(days=i), 1, 2, 2, "Hard") for i in range(1, 12)]
    players = {i: Player(i, f"P{i}", f"p{i}", tour) for i in (1, 2)}
    batch = predictor.PredictionBatch(players, LISTED, {}, {}, {}, {}, {}, {}, {}, HistoryIndex(results),
                                      EloIndex(results), rated=_rated())
    output = batch.build(_Registry(), _match(tour))
    assert output.p1_elo_prob < 0.5 and output.ensemble_version == OWN_ELO_VERSION


def test_the_switch_uses_the_rule_that_was_scored():
    served = served_ratings(_match(), EloIndex([]), {}, _rated(matches=10), ("CHALLENGER", "CHALLENGER"), priced=True)
    assert served.min_matches == tennis_challenger_elo_check.MIN_RATED_MATCHES == 10
    assert served.version == CHALLENGER_ELO_VERSION
