"""The ELO weight study: recovers known weights, labels at the boundary, reads 2023-2025 only."""

import hashlib
import random
from datetime import date, timedelta
from math import exp

import numpy as np
import pytest

from app.backtest import tennis_elo_weight_study as study
from app.backtest.tennis_closing_lines import ClosingLineCase
from app.backtest.tennis_market_blend_fit import fit_group
from app.core.tennis_market_blend import BlendCoefficients, logit


def _case(market: float, elo: float, won: bool, *, season: int = 2023, tour: str = "WTA", day: int = 0,
          reliable: bool = True, opening: float | None = None, prior: int = 60) -> ClosingLineCase:
    return ClosingLineCase(
        tour=tour, category="Main tour", round_code=4, tournament="Test Open", season=season,
        match_date=date(season, 1, 10) + timedelta(days=day), p1_id=1, p2_id=2, p1_won=won,
        completed=True, truncated=False, elo_prob=elo, market_prob=market,
        open_prob=market if opening is None else opening, blend_prob=market,
        p1_close_decimal=1 / market, p2_close_decimal=1 / (1 - market), elo_reliable=reliable, prior_matches=prior,
    )


def _synthetic(a: float, b: float, n: int, *, seed: int = 7, seasons: tuple[int, ...] = (2023, 2024, 2025),
               **fields: object) -> list[ClosingLineCase]:
    rng = random.Random(seed)
    cases = []
    for i in range(n):
        market, elo = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85)
        z = a * logit(market) + b * logit(elo)
        cases.append(_case(market, elo, rng.random() < 1 / (1 + exp(-z)), season=seasons[i % len(seasons)],
                           day=rng.randrange(300), **fields))  # type: ignore[arg-type]
    return cases


def test_recovers_known_weights():
    fit = study.fit_weights(_synthetic(1.3, -0.3, 20000))
    assert abs(fit.market - 1.3) < 3 * fit.market_se
    assert abs(fit.elo - -0.3) < 3 * fit.elo_se


def test_matches_the_original_fit_and_never_reports_a_smaller_error():
    cases = _synthetic(1.1, 0.1, 4000, seasons=(2022,))
    original, fit = fit_group(cases), study.fit_weights(cases)
    assert fit.elo == pytest.approx(original.coefficients.elo, abs=1e-9)
    assert fit.elo_se >= original.elo_se - 1e-12


def test_related_matches_in_a_week_widen_the_error():
    cases = _synthetic(1.0, 0.0, 1500)
    single = study.fit_weights(cases)
    repeated = study.fit_weights(cases * 4)
    assert repeated.elo == pytest.approx(single.elo, abs=1e-8)
    # Four copies hold no new information: the ordinary error would halve, the weekly one must not.
    assert repeated.elo_se > 0.85 * single.elo_se


def test_labels_at_the_boundary():
    assert study.label(-0.25, 0.1) == study.NEGATIVE
    assert study.label(0.25, 0.1) == study.POSITIVE
    assert study.label(0.0, 0.1) == study.UNCLEAR
    edge = study.STANDARD_ERRORS * 0.1
    assert study.label(-edge, 0.1) == study.UNCLEAR
    assert study.label(edge, 0.1) == study.UNCLEAR


def test_excludes_only_values_outside_the_interval():
    assert study.excludes(-0.1, 0.1, -0.42)
    assert not study.excludes(-0.1, 0.1, -0.3)


def test_only_2023_to_2025_reach_the_study():
    wanted = _synthetic(1.0, 0.2, 300)
    other = [_case(0.9, 0.9, False, season=s) for s in (2022, 2026) for _ in range(200)]
    assert study.study_cases(wanted + other, "WTA") == wanted
    assert study.study_cases(wanted, "ATP") == []


def test_selections_differ_only_by_the_gap_rule_and_history():
    used = _case(0.6, 0.65, True)
    far_apart = _case(0.6, 0.9, True, reliable=False)
    new_player = _case(0.6, 0.65, True, reliable=False, prior=9)
    cases = [used, far_apart, new_player]
    assert study.served_matches(cases) == [used]
    assert study.without_gap_rule(cases) == [used, far_apart]


def test_history_split_is_at_150_matches():
    young, mature = _case(0.6, 0.6, True, prior=149), _case(0.6, 0.6, True, prior=150)
    assert study.by_history([young, mature]) == ([mature], [young])


def test_open_and_close_use_the_same_matches():
    both, no_open = _case(0.6, 0.6, True, opening=0.55), _case(0.6, 0.6, True)
    object.__setattr__(no_open, "open_prob", None)
    assert study.with_open([both, no_open]) == [both]


def test_price_difference_is_zero_when_the_prices_match():
    gap = study.open_minus_close(_synthetic(1.0, 0.2, 900))
    assert gap.estimate == pytest.approx(0.0, abs=1e-9)
    assert gap.standard_error == pytest.approx(0.0, abs=1e-9)


def test_price_difference_finds_elo_helping_only_the_open():
    rng = random.Random(3)
    cases = []
    for _ in range(12000):
        close, elo = rng.uniform(0.15, 0.85), rng.uniform(0.15, 0.85)
        opening = 1 / (1 + exp(-(logit(close) - 0.5 * logit(elo))))
        cases.append(_case(close, elo, rng.random() < close, opening=opening, day=rng.randrange(300)))
    gap = study.open_minus_close(cases)
    assert gap.estimate == pytest.approx(0.5, abs=3 * gap.standard_error + 0.05)
    assert study.label(gap.estimate, gap.standard_error) == study.POSITIVE


def test_each_season_is_predicted_without_its_own_results():
    cases = _synthetic(1.0, 0.2, 900)
    flipped = [c if c.season != 2024 else _case(c.market_prob, c.elo_prob, not c.p1_won, season=2024)  # type: ignore[arg-type]
               for c in cases]
    before, after = study.out_of_season_forecasts(cases), study.out_of_season_forecasts(flipped)
    in_2024 = np.array([c.season == 2024 for c in cases])
    for name in ("slope", "two_input"):
        assert np.allclose(before[name][in_2024], after[name][in_2024])
        assert not np.allclose(before[name][~in_2024], after[name][~in_2024])


def test_stops_when_the_2022_weights_do_not_reproduce():
    cases = _synthetic(1.0, 0.0, 3000, seasons=(2022,))
    fitted = fit_group(cases).coefficients
    study.check_reproduction(cases, {"WTA": fitted}, groups=("WTA",))
    off = BlendCoefficients(fitted.market, fitted.elo + 0.0011)
    with pytest.raises(SystemExit, match="WTA"):
        study.check_reproduction(cases, {"WTA": off}, groups=("WTA",))


def test_a_changed_file_is_refused(tmp_path):
    (tmp_path / "a.csv").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="a.csv"):
        study.verified_bytes(tmp_path, "a.csv", hashlib.sha256(b"original").hexdigest())


def test_the_2026_file_is_never_listed():
    assert sorted(study.season_hashes()) == [f"valuebetennis-matchs-{y}.csv" for y in range(2021, 2026)]


def test_counts_report_holds_no_weight():
    text = study.counts_report({"WTA": _synthetic(1.0, 0.2, 90)})
    assert "WTA" in text and "b (elo)" not in text


def test_a_second_fit_is_refused_before_any_file_is_read(tmp_path):
    report = tmp_path / "report.txt"
    report.write_text("done", encoding="utf-8")
    with pytest.raises(SystemExit, match="already"):
        study.main(["--fit", "--data-dir", str(tmp_path / "missing")], report_path=report)


def test_the_full_report_runs_on_made_up_matches():
    cases = [c for prior in (20, 200) for c in _synthetic(1.2, -0.1, 1200, seed=prior, prior=prior)]
    text = study.study_report({"WTA": cases})
    assert "MAIN 2023-2025" in text and "nothing here may be served" in text
