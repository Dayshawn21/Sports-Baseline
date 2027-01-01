"""The opening-price ELO check: the close never matters, and labels hold at their limits."""

import random
from dataclasses import replace
from datetime import date, timedelta
from math import exp

import pytest

from app.backtest import tennis_elo_price_check as check
from app.backtest.tennis_closing_lines import ClosingLineCase
from app.core.tennis_market_blend import logit


def _case(opening: float | None, elo: float | None, won: bool, *, close: float | None = 0.5, season: int = 2023,
          tour: str = "WTA", day: int = 0, prior: int = 60) -> ClosingLineCase:
    return ClosingLineCase(
        tour=tour, category="Main tour", round_code=4, tournament="Test Open", season=season,
        match_date=date(season, 1, 10) + timedelta(days=day), p1_id=1, p2_id=2, p1_won=won,
        completed=True, truncated=False, elo_prob=elo, market_prob=close, open_prob=opening, blend_prob=None,
        p1_close_decimal=1.9, p2_close_decimal=1.9, elo_reliable=False, prior_matches=prior,
    )


def _synthetic(a: float, b: float, n: int) -> list[ClosingLineCase]:
    rng = random.Random(11)
    cases = []
    for i in range(n):
        opening = rng.uniform(0.2, 0.8)
        elo = opening + rng.uniform(-0.14, 0.14)
        z = a * logit(opening) + b * logit(elo)
        cases.append(_case(opening, elo, rng.random() < 1 / (1 + exp(-z)), season=2023 + i % 3,
                           day=rng.randrange(300), close=rng.uniform(0.2, 0.8)))
    return cases


def test_matches_are_chosen_by_the_opening_price():
    near_open = _case(0.60, 0.70, True, close=0.40)
    near_close = _case(0.40, 0.70, True, close=0.60)
    used = check.main_matches(check.at_open([near_open, near_close]))
    assert [c.market_prob for c in used] == [0.60]


def test_the_gap_and_history_limits_match_the_served_rule():
    def used(**fields: object) -> int:
        return len(check.main_matches(check.at_open([_case(0.5, won=True, **fields)])))  # type: ignore[arg-type]
    assert used(elo=0.649) == 1
    assert used(elo=0.651) == 0
    assert used(elo=0.55, prior=10) == 1
    assert used(elo=0.55, prior=9) == 0


def test_a_match_needs_an_open_but_not_a_close():
    assert check.at_open([_case(None, 0.5, True)]) == []
    no_close = check.at_open([_case(0.5, 0.5, True, close=None)])
    assert len(check.study_cases(no_close, "WTA")) == 1


def test_the_closing_price_cannot_change_any_result():
    cases = _synthetic(1.0, 0.2, 1500)
    moved = [replace(c, market_prob=None if i % 2 else 0.9, p1_close_decimal=None, elo_reliable=bool(i % 3))
             for i, c in enumerate(cases)]
    assert check.study_report({"WTA": check.at_open(moved)}) == check.study_report({"WTA": check.at_open(cases)})


def test_recovers_a_known_weight_against_the_open():
    fit = check.fit_weights(check.main_matches(check.at_open(_synthetic(0.7, 0.4, 20000))))
    assert abs(fit.elo - 0.4) < 3 * fit.elo_se


def test_labels_at_their_boundaries():
    assert check.label(0.25, 0.05) == check.WORTH_LIVE
    assert check.label(0.2499, 0.05) == check.SMALL
    assert check.label(check.STANDARD_ERRORS * 0.15, 0.15) == check.NOT_SHOWN
    assert check.label(0.30, 0.20) == check.NOT_SHOWN
    assert check.label(-0.40, 0.05) == check.NOT_SHOWN


def test_counts_hold_no_weight():
    text = check.counts_report({"WTA": check.at_open(_synthetic(1.0, 0.2, 90))})
    assert "WTA" in text and "b (elo)" not in text


def test_a_second_fit_is_refused_before_any_file_is_read(tmp_path):
    report = tmp_path / "report.txt"
    report.write_text("done", encoding="utf-8")
    with pytest.raises(SystemExit, match="already"):
        check.main(["--fit", "--data-dir", str(tmp_path / "missing")], report_path=report)
