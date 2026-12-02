import datetime as dt
import random

import pytest

from app.backtest.soccer_closing_lines import ClosingRow
from app.backtest.soccer_team_strength import (
    PREREGISTRATION_COMMIT,
    Case,
    build_cases,
    check_score_season,
    context_lines,
    frozen_blend,
    develop,
    develop_report,
    pick_grid_point,
    score,
    score_command,
    score_report,
)
from app.core.soccer_rating import RatedMatch
from app.core import soccer_rating_backtest as rule
from app.core.soccer_rating_backtest import RatingParams, rating_grid
from app.core.soccer_records import SoccerResult

TEAMS = [str(i) for i in range(6)]


def _history(seed: int = 5) -> tuple[list[SoccerResult], list[ClosingRow]]:
    rng = random.Random(seed)
    results, closing = [], []
    for season in (2021, 2022, 2023):
        day = dt.date(season, 8, 7)
        for home in TEAMS:
            for away in TEAMS:
                if home == away:
                    continue
                strength = int(home) - int(away)
                hs = max(0, rng.randint(0, 3) + (1 if strength > 2 else 0))
                as_ = rng.randint(0, 2)
                results.append(SoccerResult(season, "eng.1", "REG", day, "final", home, away, hs, as_))
                if season > 2021:
                    closing.append(ClosingRow(
                        "eng.1", season, day, home, away, home, away, hs, as_,
                        (rng.uniform(1.6, 3.5), rng.uniform(3.0, 3.8), rng.uniform(2.0, 4.5)),
                    ))
                day += dt.timedelta(days=2)
    return results, closing


def test_preregistration_commit_is_pinned():
    assert PREREGISTRATION_COMMIT == "632f6574c742fe4afff7415c0b221ad0d00d0d0d"


@pytest.mark.parametrize("season", [2021, 2022, 2023])
def test_development_seasons_need_no_flag(season):
    check_score_season(season, holdout=False, holdout_spent=None)


@pytest.mark.parametrize("season", [2020, 2024, 2025, 2026])
def test_other_seasons_are_refused_without_the_flag(season):
    with pytest.raises(ValueError):
        check_score_season(season, holdout=False, holdout_spent=None)


def test_the_flag_accepts_2024_only():
    check_score_season(2024, holdout=True, holdout_spent=None)
    for season in (2022, 2023, 2025, 2026):
        with pytest.raises(ValueError):
            check_score_season(season, holdout=True, holdout_spent=None)


def test_the_flag_is_refused_once_the_holdout_is_spent():
    with pytest.raises(ValueError):
        check_score_season(2024, holdout=True, holdout_spent="2026-12-02")


def test_build_cases_joins_on_both_teams_and_devigs_the_close():
    rated = [
        RatedMatch("eng.1", 2022, dt.date(2022, 8, 6), "1", "2", (0.5, 0.3, 0.2), 0, 0),
        RatedMatch("eng.1", 2022, dt.date(2022, 8, 6), "3", "4", (0.4, 0.3, 0.3), 1, 0),
    ]
    closing = [
        ClosingRow("eng.1", 2022, dt.date(2022, 8, 6), "A", "B", "1", "2", 1, 0, (2.0, 4.0, 4.0)),
        ClosingRow("eng.1", 2022, dt.date(2022, 8, 6), "C", "D", "3", "4", 1, 1, None),
    ]
    cases = build_cases(rated, closing)
    assert len(cases) == 1
    assert cases[0].market == pytest.approx((0.5, 0.25, 0.25))
    assert cases[0].model == (0.5, 0.3, 0.2)
    assert cases[0].prices == (2.0, 4.0, 4.0)


def test_pick_takes_the_lowest_loss_and_the_earlier_point_on_a_tie():
    grid = rating_grid()
    rows = [(grid[0], 10, 1.05), (grid[1], 10, 1.01), (grid[2], 10, 1.01)]
    assert pick_grid_point(rows) == grid[1]


def test_develop_scores_the_grid_fits_and_gates_on_a_small_history():
    results, closing = _history()
    grid = rating_grid()[:4]
    outcome = develop(results, closing, grid)
    assert [row[0] for row in outcome.grid_rows] == list(grid)
    assert all(row[1] == 60 for row in outcome.grid_rows)
    assert outcome.pick in grid
    assert outcome.fit.n == 60
    text = develop_report(outcome)
    assert PREREGISTRATION_COMMIT in text
    assert "IN-SAMPLE" in text
    assert "development gate" in text.lower()


def test_develop_never_reads_a_holdout_result():
    results, closing = _history()
    results.append(SoccerResult(2024, "eng.1", "REG", dt.date(2024, 8, 6), "final", "1", "2", 1, 0))
    with pytest.raises(ValueError):
        develop(results, closing, rating_grid()[:1])


def _cases(n: int) -> list[Case]:
    rng = random.Random(9)
    cases = []
    for i in range(n):
        market = (0.45, 0.28, 0.27)
        model = (0.5, 0.25, 0.25)
        cases.append(Case("eng.1" if i % 2 else "esp.1", 2024, i % 60, market, model, (2.1, 3.4, 3.5), rng.choice((0, 0, 1, 2))))
    return cases


def test_score_insufficient_computes_no_difference():
    outcome = score(_cases(10), weights=(1.0, 0.5), holdout=True)
    assert outcome.verdict == "insufficient"
    assert outcome.difference is None
    assert "insufficient" in score_report(outcome, mismatches=0, joined=10)


def test_score_gives_a_verdict_on_the_holdout_only():
    holdout = score(_cases(1200), weights=(1.0, 0.5), holdout=True)
    assert holdout.verdict in ("adopt", "reject")
    assert holdout.difference is not None and holdout.difference.n == 1200
    development = score(_cases(1200), weights=(1.0, 0.5), holdout=False)
    assert development.verdict is None
    assert "IN-SAMPLE" in score_report(development, mismatches=0, joined=1200)


def test_context_lines_cover_each_slice():
    text = "\n".join(context_lines(_cases(200), (1.0, 0.5)))
    for label in ("esp.1", "eng.1", "first five weeks", "Brier", "calibration", "flat-stake ROI"):
        assert label in text


def test_rating_params_used_by_the_harness_are_the_core_type():
    assert isinstance(rating_grid()[0], RatingParams)


def test_frozen_development_result():
    assert rule.SOCCER_RATING_PARAMS == RatingParams(k=0.02, carry=1.0, promoted_offset=0.30, rho=-0.10)
    assert rule.SOCCER_POOL_WEIGHTS == (1.1930, -0.1114)
    assert rule.SOCCER_POOL_FIT_N == 3573
    assert rule.SOCCER_DEVELOPMENT_GATE_PASSED is False
    assert rule.HOLDOUT_SPENT is None


def test_scoring_is_refused_after_a_failed_development_gate():
    with pytest.raises(ValueError, match="no candidate"):
        frozen_blend()


def test_the_score_command_refuses_a_spent_holdout_before_any_read(monkeypatch, tmp_path):
    import asyncio

    monkeypatch.setattr(rule, "HOLDOUT_SPENT", "2026-12-02")
    with pytest.raises(ValueError, match="never read again"):
        asyncio.run(score_command(tmp_path, 2024, True))

