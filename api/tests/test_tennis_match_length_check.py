import hashlib
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from app.backtest import tennis_match_length_check as check
from app.backtest.tennis_match_length import LengthMatch
from app.core.valuebetennis import VbtMatch

CLUBS = [f"T{i % 40}" for i in range(400)]


def _match(tour: str, tournament: str, games: int = 22) -> LengthMatch:
    return LengthMatch(tour, "hard", tournament, 0.6, games, 2, 0)


def _evidence(loss_gap: dict[str, float], games_bias: dict[str, dict[str, float]], **other: float) -> check.Evidence:
    """400 matches a tour whose errors alternate around the given means."""
    wobble = np.tile([0.5, -0.5], 400)
    tours = np.repeat(["ATP", "WTA"], 400)
    clusters = np.array([f"{tour} {club}" for tour, club in zip(tours, CLUBS * 2)])

    def spread(by_tour: dict[str, float]) -> np.ndarray:
        return np.array([by_tour[tour] for tour in tours]) + wobble

    def errors(name: str) -> dict[str, np.ndarray]:
        same = {"sets": other.get("sets", 0.0), "tie_breaks": other.get("tie_breaks", 0.0)}
        return {"games": spread(games_bias[name])} | {
            stat: spread({"ATP": value, "WTA": value}) for stat, value in same.items()
        }

    return check.Evidence(tours, clusters, spread(loss_gap), {"A": errors("A"), "C": errors("C")})


GOOD_BIAS = {"A": {"ATP": -0.15, "WTA": 0.63}, "C": {"ATP": 0.07, "WTA": 0.16}}


def _passed(evidence: check.Evidence) -> list[bool]:
    return [condition.passed for condition in check.judge(evidence)]


def test_a_smaller_bias_without_a_clear_accuracy_loss_passes() -> None:
    assert _passed(_evidence({"ATP": 0.0, "WTA": 0.0}, GOOD_BIAS)) == [True, True, True]


def test_a_clear_accuracy_loss_in_one_tour_fails_only_that_rule() -> None:
    assert _passed(_evidence({"ATP": -0.5, "WTA": 0.2}, GOOD_BIAS)) == [True, False, True]


def test_a_clear_overall_accuracy_loss_fails() -> None:
    assert _passed(_evidence({"ATP": 0.2, "WTA": 0.2}, GOOD_BIAS))[0] is False


def test_opposite_errors_do_not_cancel_in_the_bias_comparison() -> None:
    bias = {"A": {"ATP": 0.1, "WTA": 0.1}, "C": {"ATP": -0.2, "WTA": 0.2}}

    assert _passed(_evidence({"ATP": 0.0, "WTA": 0.0}, bias)) == [False, True, True]


@pytest.mark.parametrize("other", [{"sets": 0.3}, {"tie_breaks": -0.3}])
def test_a_set_or_tiebreak_bias_past_its_limit_fails(other: dict[str, float]) -> None:
    assert _passed(_evidence({"ATP": 0.0, "WTA": 0.0}, GOOD_BIAS, **other)) == [True, True, False]


def test_a_games_bias_past_its_limit_in_one_tour_fails() -> None:
    bias = {"A": {"ATP": 1.0, "WTA": 1.0}, "C": {"ATP": 0.0, "WTA": 0.6}}

    assert _passed(_evidence({"ATP": 0.0, "WTA": 0.0}, bias)) == [True, True, False]


def test_a_limit_widens_to_two_standard_errors() -> None:
    assert check.bias_limit("games", 0.05) == 0.25
    assert check.bias_limit("games", 0.20) == pytest.approx(0.40)
    assert check.bias_limit("sets", 0.01) == 0.05


@pytest.mark.parametrize(("tour", "tournament", "kept"), [
    ("WTA", "WTA French Open - Paris", False), ("WTA", "WTA Wimbledon - London", False),
    ("WTA", "WTA U.S. Open - New York", True), ("ATP", "ATP Rome", True),
])
def test_only_the_two_wta_slams_are_left_out_of_2021(tour: str, tournament: str, kept: bool) -> None:
    assert check.is_included(_match(tour, tournament)) is kept


VBT = VbtMatch(
    match_id=1, tour="WTA", category="Main tour", round_code=5, match_date=date(2021, 5, 1), season=2021,
    tournament="Rome", surface="clay", best_of=3, p1_id=1, p2_id=2, winner_id=1, score="6-4 6-7(3) 6-2",
    completed=True, truncated=False, p1_open=2.0, p2_open=2.0, p1_close=None, p2_close=None,
)


def test_a_score_no_tiebreak_set_can_produce_is_left_out() -> None:
    from app.backtest.tennis_match_length import length_match

    assert length_match(VBT, season=2021) is not None
    for score in ("6-4 3-6 9-7", "6-4", "6-4 4-6 6-3 6-2"):
        assert length_match(replace(VBT, score=score), season=2021) is None


@pytest.fixture
def stubbed(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The run's steps in order, with no data file and no model behind them."""
    steps: list[str] = []
    monkeypatch.setattr(check, "verify_files", lambda _: steps.append("files") or b"verified")
    monkeypatch.setattr(check, "prepare", lambda _: steps.append("model") or {})
    monkeypatch.setattr(check, "load_test_matches", lambda _: steps.append("scores") or [])
    monkeypatch.setattr(check, "score_lines", lambda *_: ["VERDICT: PASS"])
    return steps


def test_the_report_is_reserved_before_any_score_is_read(
    stubbed: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    path = tmp_path / "score.txt"
    monkeypatch.setattr(
        check, "load_test_matches", lambda _: stubbed.append(f"scores, reserved={path.exists()}") or [],
    )

    report = check.score_once(tmp_path, path)

    assert stubbed == ["files", "model", "scores, reserved=True"]
    saved = path.read_text(encoding="utf-8")
    assert saved.startswith("RESERVED") and saved.endswith("VERDICT: PASS\n")
    assert report.endswith("VERDICT: PASS\n")


def test_a_second_run_is_refused_before_anything_is_read(stubbed: list[str], tmp_path: Path) -> None:
    path = tmp_path / "score.txt"
    path.write_text("RESERVED\n", encoding="utf-8")

    with pytest.raises(SystemExit, match="already"):
        check.score_once(tmp_path, path)
    assert stubbed == []


def test_a_crash_after_scores_are_read_still_spends_the_run(
    stubbed: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    path = tmp_path / "score.txt"

    def crash(*_: object) -> list[str]:
        raise RuntimeError("boom")

    monkeypatch.setattr(check, "score_lines", crash)
    with pytest.raises(RuntimeError):
        check.score_once(tmp_path, path)
    with pytest.raises(SystemExit, match="already"):
        check.score_once(tmp_path, path)


def test_a_problem_before_scores_are_read_leaves_the_run_available(
    stubbed: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    def missing(_: Path) -> bytes:
        raise ValueError("the stored file changed")

    monkeypatch.setattr(check, "verify_files", missing)
    with pytest.raises(ValueError):
        check.score_once(tmp_path, tmp_path / "score.txt")
    assert not (tmp_path / "score.txt").exists()


def test_the_scored_bytes_are_the_verified_ones(
    stubbed: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    scored: list[bytes] = []
    monkeypatch.setattr(check, "load_test_matches", lambda contents: scored.append(contents) or [])

    check.score_once(tmp_path, tmp_path / "score.txt")

    assert scored == [b"verified"]


def test_verification_returns_the_bytes_it_hashed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    odds = tmp_path / "odds.csv"
    odds.write_bytes(b"date;score\n")
    monkeypatch.setattr(check, "odds_path", lambda *_: odds)
    monkeypatch.setattr(check, "load_holds", lambda *_: {})

    with pytest.raises(ValueError, match="odds file changed"):
        check.verify_files(tmp_path)
    monkeypatch.setattr(check, "ODDS_FILE_SHA256", hashlib.sha256(b"date;score\n").hexdigest())
    assert check.verify_files(tmp_path) == b"date;score\n"
