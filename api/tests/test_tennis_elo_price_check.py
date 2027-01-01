"""The opening-price ELO check: the close never matters, and labels hold at their limits."""

import random
from dataclasses import replace
from datetime import date, timedelta
from math import exp

import pytest

from app.backtest import tennis_elo_price_check as check
from app.backtest.tennis_closing_lines import ClosingLineCase, build_cases
from app.backtest.tennis_market_blend_fit import FIT_GROUPS, development_cases, fit_group
from app.core.tennis_market_blend import logit
from app.core.valuebetennis import VbtMatch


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


def _raw_matches() -> list[VbtMatch]:
    """Five seasons for every group, as the season files would load."""
    rng = random.Random(5)
    matches: list[VbtMatch] = []
    for offset, (tour, category) in enumerate((("ATP", "Main tour"), ("WTA", "Main tour"), ("ATP", "Challenger"))):
        for season in range(2021, 2026):
            for _ in range(300):
                p1, p2 = rng.sample(range(offset * 100 + 1, offset * 100 + 31), 2)
                opening, closing = rng.uniform(0.35, 0.65), rng.uniform(0.35, 0.65)
                matches.append(VbtMatch(
                    match_id=len(matches) + 1, tour=tour, category=category, round_code=4,
                    match_date=date(season, 1, 10) + timedelta(days=rng.randrange(300)), season=season,
                    surface="hard", tournament="Test Open", best_of=3, score="6-4 6-4", p1_id=p1, p2_id=p2,
                    winner_id=p1 if rng.random() < opening else p2, completed=True, truncated=False,
                    p1_open=1 / opening, p2_open=1 / (1 - opening), p1_close=1 / closing, p2_close=1 / (1 - closing),
                ))
    return matches


@pytest.fixture
def raw_matches(monkeypatch: pytest.MonkeyPatch) -> list[VbtMatch]:
    matches = _raw_matches()
    cases = build_cases(matches)
    frozen = {g: fit_group(development_cases(cases, g)).coefficients for g in FIT_GROUPS}
    monkeypatch.setattr(check, "FIT_COEFFICIENTS", frozen)
    monkeypatch.setattr(check, "load_matches", lambda folder: matches)
    return matches


def _without_closes(matches: list[VbtMatch], seasons: set[int]) -> list[VbtMatch]:
    """Every other close in these seasons is removed and the rest are made extreme."""
    return [m if m.season not in seasons
            else replace(m, p1_close=None, p2_close=None) if m.match_id % 2
            else replace(m, p1_close=1.05, p2_close=12.0)
            for m in matches]


def test_the_whole_command_ignores_study_season_closes(raw_matches, monkeypatch, tmp_path):
    check.main(["--fit"], report_path=tmp_path / "before.txt")
    moved = _without_closes(raw_matches, {2023, 2024, 2025})
    monkeypatch.setattr(check, "load_matches", lambda folder: moved)
    check.main(["--fit"], report_path=tmp_path / "after.txt")

    def results(name: str) -> str:
        text = (tmp_path / name).read_text(encoding="utf-8")
        return text[text.index("Tennis ELO price check"):]
    assert "CHALLENGER" in results("before.txt")
    assert results("before.txt") == results("after.txt")


def test_changed_2022_closes_stop_the_command_without_spending_the_run(raw_matches, monkeypatch, tmp_path):
    moved = _without_closes(raw_matches, {2022})
    monkeypatch.setattr(check, "load_matches", lambda folder: moved)
    with pytest.raises(SystemExit, match="2022 weights"):
        check.main(["--fit"], report_path=tmp_path / "report.txt")
    assert not (tmp_path / "report.txt").exists()


def test_the_report_is_reserved_before_anything_is_fitted(raw_matches, monkeypatch, tmp_path):
    report = tmp_path / "new" / "report.txt"

    def fit(groups: object) -> str:
        assert "RESERVED" in report.read_text(encoding="utf-8")
        raise RuntimeError("died while fitting")
    monkeypatch.setattr(check, "study_report", fit)
    with pytest.raises(RuntimeError, match="died"):
        check.main(["--fit"], report_path=report)
    with pytest.raises(SystemExit, match="already"):
        check.main(["--fit"], report_path=report)


def test_a_run_that_loses_the_race_never_fits(raw_matches, monkeypatch, tmp_path):
    report = tmp_path / "report.txt"

    def load(folder: object) -> list[VbtMatch]:
        report.write_text("RESERVED by another run", encoding="utf-8")
        return raw_matches
    monkeypatch.setattr(check, "load_matches", load)
    monkeypatch.setattr(check, "study_report", lambda groups: pytest.fail("fitted after losing the race"))
    with pytest.raises(SystemExit, match="already"):
        check.main(["--fit"], report_path=report)
    assert report.read_text(encoding="utf-8") == "RESERVED by another run"
