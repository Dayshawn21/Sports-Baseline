from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from app.backtest import tennis_match_length as fit
from app.backtest.tennis_match_length import (
    CURRENT_SD, LengthMatch, Losses, bias_rows, choose, clustered_difference, cross_validated, fit_candidate,
    fold_of, game_log_loss, length_match, parse_matches, real_holds,
)
from app.core.valuebetennis import VbtMatch

VBT = VbtMatch(
    match_id=1, tour="WTA", category="Main tour", round_code=5, match_date=date(2022, 5, 1), season=2022,
    tournament="Rome", surface="clay", best_of=3, p1_id=1, p2_id=2, winner_id=1, score="6-4 6-7(3) 6-2",
    completed=True, truncated=False, p1_open=2.0, p2_open=2.0, p1_close=None, p2_close=None,
)


def test_a_match_reads_its_length_and_the_favorites_chance() -> None:
    match = length_match(replace(VBT, p1_open=3.0, p2_open=1.5))

    assert match is not None
    assert (match.games, match.sets, match.tie_breaks) == (31, 3, 1)
    assert match.win_prob == pytest.approx(2 / 3)
    assert match.cell == ("WTA", "clay")


@pytest.mark.parametrize("change", [
    {"category": "Challenger"}, {"round_code": 3}, {"best_of": 5}, {"completed": False}, {"truncated": True},
    {"p1_open": None}, {"surface": None},
])
def test_matches_outside_the_rule_are_left_out(change: dict) -> None:
    assert length_match(replace(VBT, **change)) is None


def test_only_the_2022_season_is_accepted() -> None:
    with pytest.raises(ValueError, match="2022"):
        length_match(replace(VBT, season=2021))


def test_real_holds_pool_service_games_by_surface_and_skip_best_of_five() -> None:
    row = {
        "surface": "Clay", "best_of": "3", "w_SvGms": "10", "l_SvGms": "10",
        "w_bpFaced": "4", "w_bpSaved": "3", "l_bpFaced": "8", "l_bpSaved": "4",
    }

    assert real_holds([row, {**row, "best_of": "5", "w_bpFaced": "9"}, {**row, "w_SvGms": ""}]) == {"clay": 0.75}


def test_game_log_loss_interpolates_between_win_probs() -> None:
    pmf = np.zeros((2, 40))
    pmf[0, 20], pmf[1, 20] = 0.2, 0.4

    loss = game_log_loss(pmf, np.array([0.50, 0.60]), np.array([0.55]), np.array([20]))

    assert loss == pytest.approx([-np.log(0.3)])


def _losses(tours: list[str], best: dict[str, float], tournaments: list[str] | None = None) -> Losses:
    """Quadratic losses whose minimum sits at each tour's own value."""
    probability, log_odds = np.array([0.10, 0.14, 0.18, 0.22]), np.array([0.6, 0.9, 1.2])
    tour = np.array(tours)
    return Losses(
        tour, np.array(tournaments or [str(i) for i in range(len(tours))]),
        {"probability": probability, "log-odds": log_odds},
        {
            "probability": np.array([[(v - best[t]) ** 2 for t in tours] for v in probability]),
            "log-odds": np.array([[(v - 5 * best[t]) ** 2 for t in tours] for v in log_odds]),
        },
    )


def test_each_candidate_fits_what_its_name_says() -> None:
    losses = _losses(["ATP"] * 5 + ["WTA"] * 5, {"ATP": 0.11, "WTA": 0.24})
    everyone = np.ones(10, dtype=bool)

    assert fit_candidate("A", losses, everyone) == {"ATP": CURRENT_SD, "WTA": CURRENT_SD}
    assert fit_candidate("B", losses, everyone) == pytest.approx({"ATP": 0.10, "WTA": 0.22})
    assert fit_candidate("C", losses, everyone) == pytest.approx({"ATP": 0.9, "WTA": 0.9})
    assert fit_candidate("D", losses, everyone) == pytest.approx({"ATP": 0.6, "WTA": 1.2})


def test_folds_keep_a_tournament_together_and_never_score_their_own_fit() -> None:
    tournaments = [f"T{i}" for i in range(40) for _ in range(3)]
    losses = _losses(["WTA"] * 120, {"WTA": 0.18}, tournaments)
    fitted_on: list[np.ndarray] = []

    scored = cross_validated("C", losses, on_fit=fitted_on.append)

    assert {fold_of(t) for t in tournaments} == {0, 1, 2, 3, 4}
    assert len(fitted_on) == 5 and not np.isnan(scored).any()
    for train in fitted_on:
        assert not set(losses.tournament[train]) & set(losses.tournament[~train])


def test_clustered_difference_counts_tournaments_not_matches() -> None:
    values = np.array([0.1, -0.1, 0.3, -0.3])

    _, alone = clustered_difference(values, np.array(["a", "b", "c", "d"]))
    mean, together = clustered_difference(np.repeat(values, 10), np.repeat(["a", "b", "c", "d"], 10))

    assert mean == pytest.approx(0.0)
    assert together == pytest.approx(alone)


def _scored(**means: float) -> dict[str, np.ndarray]:
    wobble = np.tile([0.05, -0.05], 50)
    return {name: np.full(100, mean) + (wobble if name != "A" else 0) * (1 if name == "C" else -1)
            for name, mean in means.items()}


TOURNAMENTS = np.array([f"T{i}" for i in range(100)])


def test_the_lowest_loss_wins_when_c_is_clearly_behind() -> None:
    assert choose(_scored(A=3.0, B=2.9, C=2.98, D=2.95), TOURNAMENTS) == "B"


def test_c_wins_within_one_standard_error_of_the_best() -> None:
    assert choose(_scored(A=3.0, B=2.9, C=2.905, D=2.95), TOURNAMENTS) == "C"


def test_todays_setting_scoring_best_means_no_correction() -> None:
    assert choose(_scored(A=2.9, B=2.95, C=2.9001, D=2.95), TOURNAMENTS) is None


def test_bias_rows_group_by_tour_then_surface() -> None:
    matches = [
        LengthMatch("WTA", "clay", "Rome", 0.6, 20, 2, 0), LengthMatch("WTA", "hard", "Miami", 0.6, 30, 3, 1),
    ]
    model = {"games": np.array([21.0, 30.0]), "sets": np.array([2.2, 2.6]), "tie_breaks": np.array([0.2, 0.3])}

    rows = {row.label: row for row in bias_rows(matches, model)}

    assert list(rows) == ["WTA", "WTA clay", "WTA hard"]
    assert rows["WTA"].n == 2
    assert rows["WTA"].games == pytest.approx(0.5)
    assert rows["WTA clay"].sets == pytest.approx(0.2)


def test_a_row_from_another_season_is_dropped_before_its_score_is_parsed(monkeypatch: pytest.MonkeyPatch) -> None:
    parsed: list[str] = []
    monkeypatch.setattr(fit, "parse_row", lambda row: parsed.append(row["score"]))
    contents = b"\xef\xbb\xbfdate;score\n2022-05-01;6-4 6-4\n2021-05-01;7-6 7-6\n;6-0 6-0\n"

    assert parse_matches(contents, 2022) == []
    assert parsed == ["6-4 6-4"]
