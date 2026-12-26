"""Serving must encode missing inputs the way training did."""
import math
from datetime import date
from types import SimpleNamespace

from app.ml.feature_contract import NO_DEFAULT_FEATURES
from app.services.tennis.feature_builder import build_features


def _match(p1_rank: int | None, p2_rank: int | None) -> SimpleNamespace:
    return SimpleNamespace(
        id=1, tour="ATP", surface="Hard", tournament="Test Open", round="R32",
        best_of=3, match_date=date(2026, 9, 25), p1_id=1, p2_id=2,
        p1_rank=p1_rank, p2_rank=p2_rank,
    )


def _player(birth_date: date | None) -> SimpleNamespace:
    return SimpleNamespace(birth_date=birth_date)


def _features(match: SimpleNamespace, p1: SimpleNamespace, p2: SimpleNamespace) -> dict:
    feat, _ = build_features(
        match=match, p1=p1, p2=p2, p1_elo=None, p2_elo=None,
        p1_stats=None, p2_stats=None, p1_surf_stats=None, p2_surf_stats=None,
        h2h_p1_wins=0, h2h_p2_wins=0, h2h_surf_p1_wins=0, h2h_surf_p2_wins=0,
    )
    return feat


class TestMissingInputsStayMissing:
    def test_unknown_rank_and_age_are_absent_not_zero(self):
        feat = _features(_match(None, 20), _player(None), _player(date(2000, 1, 1)))
        assert "d_rank_log" not in feat
        assert "d_age" not in feat

    def test_missing_elo_is_absent_not_zero(self):
        feat = _features(_match(10, 20), _player(None), _player(None))
        assert "d_elo" not in feat
        assert "d_surface_elo" not in feat

    def test_known_inputs_are_still_computed(self):
        feat = _features(_match(10, 20), _player(date(2000, 1, 1)), _player(date(2000, 1, 1)))
        assert feat["d_rank_log"] == math.log(20) - math.log(10)
        assert feat["d_age"] == 0.0

    def test_contract_names_the_features_training_leaves_unknown(self):
        assert {"d_rank_log", "d_age", "d_elo", "d_surface_elo"} <= NO_DEFAULT_FEATURES
