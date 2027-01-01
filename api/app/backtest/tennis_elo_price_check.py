"""Does ELO add anything to the opening price? Stage 1 of the ELO price check.

Corrects the opening-price result of `tennis_elo_weight_study`, whose matches
were chosen by the closing price. The rule is fixed in
`docs/tennis-elo-price-check-plan.md`. 2023-2025 are already spent as a test,
so this can stop an idea or earn it a live check; nothing fitted here may be served.

Data: Valuebetennis open data (https://www.valuebetennis.com), CC BY 4.0. Each
file must match its recorded hash, and 2026 is never opened.

Run from api/: python -m app.backtest.tennis_elo_price_check [--fit] [--data-dir DIR]
The default prints counts. `--fit` runs once: it reserves the report file before
fitting, so a run that dies after that is spent.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

from app.backtest.tennis_closing_lines import DATA_DIR, ClosingLineCase, build_cases
from app.backtest.tennis_elo_weight_study import (
    STANDARD_ERRORS, STUDY_SEASONS, Weights, check_reproduction, fit_weights, load_matches, study_cases,
    two_input_minus_slope, without_gap_rule,
)
from app.backtest.tennis_elo_weight_study import served_matches as main_matches
from app.backtest.tennis_market_blend_fit import FIT_GROUPS
from app.core.tennis_market_blend_fit import FIT_COEFFICIENTS
from app.services.tennis.ensemble import elo_is_unreliable

SMALLEST_USEFUL_WEIGHT = 0.25
WORTH_LIVE, SMALL, NOT_SHOWN = "worth a live check", "real but small", "not shown"
REPORT_PATH = DATA_DIR.parent / "tennis-elo-price-check" / "report.txt"


def at_open(cases: Sequence[ClosingLineCase]) -> list[ClosingLineCase]:
    """Each match as it stood at the opening price, which replaces the close everywhere."""
    return [
        replace(
            c, market_prob=c.open_prob, blend_prob=None, p1_close_decimal=None, p2_close_decimal=None,
            elo_reliable=c.elo_prob is not None and not elo_is_unreliable(c.elo_prob, c.open_prob, c.prior_matches),
        )
        for c in cases if c.open_prob is not None
    ]


def label(estimate: float, standard_error: float) -> str:
    if estimate - STANDARD_ERRORS * standard_error <= 0:
        return NOT_SHOWN
    return WORTH_LIVE if estimate >= SMALLEST_USEFUL_WEIGHT else SMALL


def counts_report(groups: Mapping[str, Sequence[ClosingLineCase]]) -> str:
    lines = [f"ELO price check, stage 1 - matches in {STUDY_SEASONS[0]}-{STUDY_SEASONS[-1]}, nothing fitted",
             f"  {'group':<11}{'with open':>10}{'main':>8}{'no gap rule':>13}"]
    lines += [f"  {group:<11}{len(cases):>10}{len(main_matches(cases)):>8}{len(without_gap_rule(cases)):>13}"
              for group, cases in groups.items()]
    return "\n".join(lines)


def _weights_line(name: str, w: Weights) -> str:
    return (f"  {name:<18}n={w.n:<7}a (open) {w.market:.3f} +/- {w.market_se:.3f}"
            f"   b (elo) {w.elo:+.3f} +/- {w.elo_se:.3f}")


def _group_report(group: str, cases: Sequence[ClosingLineCase]) -> list[str]:
    used = main_matches(cases)
    main = fit_weights(used)
    margin = STANDARD_ERRORS * main.elo_se
    loss = two_input_minus_slope(used)
    return [
        "", group, _weights_line("MAIN 2023-2025", main),
        f"  -> {label(main.elo, main.elo_se)}; b from {main.elo - margin:+.3f} to {main.elo + margin:+.3f}",
        " Supporting, never decisive",
        *(_weights_line(str(s), fit_weights([c for c in used if c.season == s])) for s in STUDY_SEASONS),
        _weights_line("no 15-point rule", fit_weights(without_gap_rule(cases))),
        f"  two inputs minus price slope, log loss {loss.mean:+.5f} +/- {loss.standard_error or 0.0:.5f}"
        "  (negative favors using ELO)",
    ]


def study_report(groups: Mapping[str, Sequence[ClosingLineCase]]) -> str:
    lines = [
        "Tennis ELO price check, stage 1 - against the opening price; nothing here may be served",
        "  Data: Valuebetennis open data (valuebetennis.com), CC BY 4.0. Pinnacle opening odds.",
        f"  Labels use {STANDARD_ERRORS} standard errors and a smallest useful weight of "
        f"{SMALLEST_USEFUL_WEIGHT}; +/- is one.",
    ]
    for group, cases in groups.items():
        lines += _group_report(group, cases)
    return "\n".join(lines)


def _already_run(path: Path) -> SystemExit:
    return SystemExit(f"The check was already run or reserved; see {path}.")


def _reserve(path: Path) -> TextIO:
    """Claim the only run. Creating the file fails if another run got there first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("x", encoding="utf-8")
    except FileExistsError:
        raise _already_run(path) from None
    handle.write(f"RESERVED {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC before anything was fitted\n")
    handle.flush()
    return handle


def main(argv: Sequence[str] | None = None, report_path: Path = REPORT_PATH) -> None:
    parser = argparse.ArgumentParser(description="Does ELO add anything to the opening price? (read-only)")
    parser.add_argument("--fit", action="store_true", help="run the check once and store its report")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args(argv)
    if args.fit and report_path.exists():
        raise _already_run(report_path)

    cases = build_cases(load_matches(args.data_dir))
    check_reproduction(cases, FIT_COEFFICIENTS)
    opened = at_open(cases)
    groups = {group: study_cases(opened, group) for group in FIT_GROUPS}
    if not args.fit:
        print(counts_report(groups))
        return
    with _reserve(report_path) as file:
        text = study_report(groups)
        file.write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
