"""Why the served tennis blend gives ELO a negative weight: a read-only study.

The rule is fixed in `docs/tennis-elo-weight-study-plan.md`. It refits 26d's
formula on 2023-2025, which are already spent as a test, to explain the 2022
weights. Nothing fitted here may be served.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0. Each
season file must match the hash recorded by study 75. 2026 is never opened.

Run from api/: python -m app.backtest.tennis_elo_weight_study [--fit] [--data-dir DIR]
The default prints counts and checks the 2022 weights. `--fit` runs the study
once and stores its report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd

from app.backtest.tennis_closing_lines import DATA_DIR, DEVELOPMENT_SEASONS, ClosingLineCase, build_cases
from app.backtest.tennis_market_blend_fit import (
    FIT_GROUPS, development_cases, fit_group, in_group, newton_logistic,
)
from app.core.tennis_grading import PairedDifference, paired_loss_difference
from app.core.tennis_market_blend import BlendCoefficients, logit
from app.core.tennis_market_blend_fit import FIT_COEFFICIENTS
from app.core.valuebetennis import VbtMatch, parse_row
from app.services.tennis.ensemble import ELO_MIN_PRIOR_MATCHES

STUDY_SEASONS = (2023, 2024, 2025)
LAST_SEASON = max(STUDY_SEASONS)
STANDARD_ERRORS = 2.4
REPRODUCTION_TOLERANCE = 0.001
MATURE_MATCHES = 150
NEGATIVE, POSITIVE, UNCLEAR = "negative weight holds up", "ELO adds something", "no clear weight"
HASHES_PATH = Path(__file__).parent / "data" / "tennis_model_comparison_settings.json"
REPORT_PATH = DATA_DIR.parent / "tennis-elo-weight-study" / "report.txt"

Price = Callable[[ClosingLineCase], float | None]


def close_price(case: ClosingLineCase) -> float | None:
    return case.market_prob


def open_price(case: ClosingLineCase) -> float | None:
    return case.open_prob


@dataclass(frozen=True)
class Weights:
    n: int
    market: float
    elo: float
    market_se: float
    elo_se: float


@dataclass(frozen=True)
class Gap:
    estimate: float
    standard_error: float


def season_hashes() -> dict[str, str]:
    recorded = json.loads(HASHES_PATH.read_text(encoding="utf-8"))["B"]["inputs"]
    return {name: digest for name, digest in recorded.items() if int(name[-8:-4]) <= LAST_SEASON}


def verified_bytes(folder: Path, name: str, digest: str) -> bytes:
    contents = (folder / name).read_bytes()
    if hashlib.sha256(contents).hexdigest() != digest:
        raise SystemExit(f"{name} does not match its recorded hash; nothing was fitted.")
    return contents


def load_matches(folder: Path) -> list[VbtMatch]:
    matches: list[VbtMatch] = []
    for name, digest in sorted(season_hashes().items()):
        contents = BytesIO(verified_bytes(folder, name, digest))
        frame = pd.read_csv(contents, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)
        matches += [m for m in map(parse_row, frame.to_dict("records")) if m is not None]
    return matches


def study_cases(cases: Sequence[ClosingLineCase], group: str) -> list[ClosingLineCase]:
    return [c for c in cases if c.season in STUDY_SEASONS and in_group(c, group)]


def served_matches(cases: Sequence[ClosingLineCase]) -> list[ClosingLineCase]:
    """Matches where the app would use ELO."""
    return [c for c in cases if c.elo_reliable]


def without_gap_rule(cases: Sequence[ClosingLineCase]) -> list[ClosingLineCase]:
    return [c for c in cases if c.prior_matches >= ELO_MIN_PRIOR_MATCHES]


def with_open(cases: Sequence[ClosingLineCase]) -> list[ClosingLineCase]:
    return [c for c in cases if c.open_prob is not None]


def by_history(cases: Sequence[ClosingLineCase]) -> tuple[list[ClosingLineCase], list[ClosingLineCase]]:
    """(both players with a long history, the rest)"""
    return ([c for c in cases if c.prior_matches >= MATURE_MATCHES],
            [c for c in cases if c.prior_matches < MATURE_MATCHES])


def _inputs(cases: Sequence[ClosingLineCase], price: Price) -> np.ndarray:
    return np.array([[logit(price(c)), logit(c.elo_prob)] for c in cases])  # type: ignore[arg-type]


def _outcomes(cases: Sequence[ClosingLineCase]) -> np.ndarray:
    return np.array([c.p1_won for c in cases], dtype=float)


def _weekly_se(influence: np.ndarray, cases: Sequence[ClosingLineCase]) -> np.ndarray:
    """Standard errors that let matches in one calendar week be related."""
    weeks = [c.match_date.isocalendar()[:2] for c in cases]
    index = {week: i for i, week in enumerate(dict.fromkeys(weeks))}
    totals = np.zeros((len(index), influence.shape[1]))
    np.add.at(totals, [index[w] for w in weeks], influence)
    return np.sqrt((totals ** 2).sum(axis=0) * len(index) / (len(index) - 1))


def _fit(cases: Sequence[ClosingLineCase], price: Price) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(weights, covariance, each match's influence on the weights)"""
    x, y = _inputs(cases, price), _outcomes(cases)
    beta, information = newton_logistic(x, y)
    covariance = np.linalg.inv(information)
    residual = y - 1 / (1 + np.exp(-x @ beta))
    return beta, covariance, (x * residual[:, None]) @ covariance


def fit_weights(cases: Sequence[ClosingLineCase], price: Price = close_price) -> Weights:
    beta, covariance, influence = _fit(cases, price)
    se = np.maximum(np.sqrt(np.diag(covariance)), _weekly_se(influence, cases))
    return Weights(len(cases), float(beta[0]), float(beta[1]), float(se[0]), float(se[1]))


def open_minus_close(cases: Sequence[ClosingLineCase]) -> Gap:
    """ELO's weight against the open minus against the close, on the same matches."""
    opened, _, open_influence = _fit(cases, open_price)
    closed, _, close_influence = _fit(cases, close_price)
    se = _weekly_se(open_influence - close_influence, cases)
    return Gap(float(opened[1] - closed[1]), float(se[1]))


def label(estimate: float, standard_error: float) -> str:
    margin = STANDARD_ERRORS * standard_error
    if estimate + margin < 0:
        return NEGATIVE
    return POSITIVE if estimate - margin > 0 else UNCLEAR


def excludes(estimate: float, standard_error: float, value: float) -> bool:
    return abs(value - estimate) > STANDARD_ERRORS * standard_error


def out_of_season_forecasts(cases: Sequence[ClosingLineCase]) -> dict[str, np.ndarray]:
    """Each season forecast by weights fitted on the other study seasons."""
    x, y, seasons = _inputs(cases, close_price), _outcomes(cases), np.array([c.season for c in cases])
    forecasts = {"slope": np.zeros(len(cases)), "two_input": np.zeros(len(cases))}
    for season in STUDY_SEASONS:
        held_out = seasons == season
        for name, columns in (("slope", x[:, :1]), ("two_input", x)):
            beta, _ = newton_logistic(columns[~held_out], y[~held_out])
            forecasts[name][held_out] = 1 / (1 + np.exp(-columns[held_out] @ beta))
    return forecasts


def two_input_minus_slope(cases: Sequence[ClosingLineCase]) -> PairedDifference:
    forecasts = out_of_season_forecasts(cases)
    return paired_loss_difference(
        forecasts["two_input"].tolist(), forecasts["slope"].tolist(), [c.p1_won for c in cases])


def check_reproduction(
    cases: Sequence[ClosingLineCase], frozen: Mapping[str, BlendCoefficients], groups: Sequence[str] = FIT_GROUPS,
) -> None:
    for group in groups:
        fitted = fit_group(development_cases(cases, group)).coefficients
        off = max(abs(fitted.market - frozen[group].market), abs(fitted.elo - frozen[group].elo))
        if off > REPRODUCTION_TOLERANCE:
            raise SystemExit(f"{group}: the 2022 weights are off by {off:.4f}; the study was not run.")


def counts_report(groups: Mapping[str, Sequence[ClosingLineCase]]) -> str:
    lines = [f"ELO weight study - matches in {STUDY_SEASONS[0]}-{STUDY_SEASONS[-1]}, no study weight fitted",
             f"  {'group':<11}{'priced':>8}{'ELO used':>10}{'no gap rule':>13}{'with open':>11}{f'{MATURE_MATCHES}+ history':>14}"]
    for group, cases in groups.items():
        used = served_matches(cases)
        lines.append(f"  {group:<11}{len(cases):>8}{len(used):>10}{len(without_gap_rule(cases)):>13}"
                     f"{len(with_open(used)):>11}{len(by_history(used)[0]):>14}")
    return "\n".join(lines)


def _weights_line(name: str, w: Weights) -> str:
    return (f"  {name:<22}n={w.n:<7}a (market) {w.market:.3f} +/- {w.market_se:.3f}"
            f"   b (elo) {w.elo:+.3f} +/- {w.elo_se:.3f}")


def _group_report(group: str, cases: Sequence[ClosingLineCase]) -> list[str]:
    used, served = served_matches(cases), FIT_COEFFICIENTS[group].elo
    main = fit_weights(used)
    margin = STANDARD_ERRORS * main.elo_se
    excluded = "excludes" if excludes(main.elo, main.elo_se, served) else "does not exclude"
    opened = with_open(used)
    gap, loss = open_minus_close(opened), two_input_minus_slope(used)
    mature, young = by_history(used)
    return [
        "", group, _weights_line("MAIN 2023-2025", main),
        f"  -> {label(main.elo, main.elo_se)}; b from {main.elo - margin:+.3f} to {main.elo + margin:+.3f}, "
        f"which {excluded} the 2022 weight {served:+.3f}",
        " Supporting, never decisive",
        *(_weights_line(str(s), fit_weights([c for c in used if c.season == s])) for s in STUDY_SEASONS),
        f"  two inputs minus market slope, log loss {loss.mean:+.4f} +/- {loss.standard_error or 0.0:.4f}"
        "  (negative favors using ELO)",
        _weights_line("no 15-point rule", fit_weights(without_gap_rule(cases))),
        _weights_line("against the open", fit_weights(opened, open_price)),
        _weights_line("against the close", fit_weights(opened)),
        f"  b, open minus close {gap.estimate:+.3f} +/- {gap.standard_error:.3f}",
        _weights_line(f"both {MATURE_MATCHES}+ matches", fit_weights(mature)),
        _weights_line(f"under {MATURE_MATCHES} matches", fit_weights(young)),
    ]


def study_report(groups: Mapping[str, Sequence[ClosingLineCase]]) -> str:
    lines = [
        "Tennis ELO weight study - explains the 2022 weights; nothing here may be served",
        "  Data: Valuebetennis open data (valuebetennis.com), CC BY 4.0. Pinnacle odds.",
        f"  Labels use {STANDARD_ERRORS} standard errors; +/- is one.",
    ]
    for group, cases in groups.items():
        lines += _group_report(group, cases)
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, report_path: Path = REPORT_PATH) -> None:
    parser = argparse.ArgumentParser(description="Why ELO gets a negative weight (read-only)")
    parser.add_argument("--fit", action="store_true", help="run the study once and store its report")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args(argv)
    if args.fit and report_path.exists():
        raise SystemExit(f"The study has already run; its report is {report_path}.")

    cases = build_cases(load_matches(args.data_dir))
    check_reproduction(cases, FIT_COEFFICIENTS)
    print(f"{sorted(DEVELOPMENT_SEASONS)[0]} weights reproduced within {REPRODUCTION_TOLERANCE}.")
    groups = {group: study_cases(cases, group) for group in FIT_GROUPS}
    if not args.fit:
        print(counts_report(groups))
        return
    text = study_report(groups)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8") as file:
        file.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
