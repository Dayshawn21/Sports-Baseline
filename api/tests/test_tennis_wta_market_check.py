import asyncio
from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from typing import cast

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.backtest import tennis_wta_market_check as command
from app.core import tennis_wta_market_check as rule
from app.core.tennis_grading import PairedDifference
from app.repositories import predictions as repo
from app.repositories.predictions import MatchResult, ServedCheckRow

START = date(2027, 1, 4)
LATE = START + timedelta(days=60)
PIN = "ensemble-v4+logit-v1"
_ids = iter(range(1, 100_000))


def _row(day: int, status: str = "completed", version: str = PIN, ensemble: float | None = 0.66,
         market: float | None = 0.60, repeat: bool = False) -> ServedCheckRow:
    start = datetime.combine(START + timedelta(days=day), time(14), tzinfo=timezone.utc)
    return ServedCheckRow(next(_ids), "WTA", start, status, version, ensemble, market, None, repeat)


@pytest.fixture
def small_floors(monkeypatch):
    monkeypatch.setattr(command, "MIN_MATCHES", 3)
    monkeypatch.setattr(command, "MIN_DAYS", 2)


def _sample(rows, as_of=LATE, finished=None):
    played = {r.match_id: True for r in rows if r.status == "completed"}
    return command.build_sample(rows, START, as_of, {**played, **(finished or {})})


def test_the_registered_constants():
    assert (rule.CHECK_VERSION, rule.PINNED_VERSION) == ("wta-market-only-check-v1", PIN)
    assert (rule.MIN_MATCHES, rule.MIN_DAYS, rule.MARGIN, rule.STANDARD_ERRORS) == (1200, 30, 0.005, 2.0)
    assert rule.DEADLINE == date(2027, 12, 31)
    # The rule reached master on 2026-12-31 at 18:00 UTC.
    assert command.START_DAY == date(2027, 1, 1)


@pytest.mark.parametrize(("mean", "expected"), [(0.001, "adopt"), (0.00101, "keep served"), (-0.02, "adopt")])
def test_the_gate_at_its_limit(mean, expected):
    assert rule.verdict(PairedDifference(1200, mean, 0.002)) == expected


@pytest.mark.parametrize("se", [None, float("nan")])
def test_the_gate_needs_a_finite_error(se):
    with pytest.raises(ValueError):
        rule.verdict(PairedDifference(1200, 0.0, se))


def test_the_sample_locks_on_the_whole_first_day_reaching_both_floors(small_floors):
    sample = _sample([_row(0), _row(1), _row(1), _row(1), _row(2)])
    assert sample.locked_on == START + timedelta(days=1)
    assert (len(sample.included), sample.days, sample.status) == (4, 2, "sample full")


def test_the_day_floor_holds_with_enough_matches(small_floors):
    assert _sample([_row(0)] * 5).status == "accruing"


def test_equal_forecasts_count_but_unpriced_matches_do_not(small_floors):
    sample = _sample([_row(0, ensemble=0.60), _row(0, market=None), _row(0, ensemble=None)])
    assert len(sample.included) == 1


def test_rows_before_the_start_are_ignored(small_floors):
    sample = _sample([_row(-1, version="ensemble-v3+logit-v1"), _row(0)])
    assert (len(sample.included), sample.interrupted_on) == (1, None)


def test_repeats_and_retirements_are_left_out_and_counted(small_floors):
    sample = _sample([_row(0), _row(0, repeat=True), _row(0, status="retired"), _row(0, status="cancelled")])
    assert (len(sample.included), sample.repeats, sample.excluded) == (1, 1, 2)


def test_a_completed_match_with_an_unfinished_score_is_left_out(small_floors):
    rows = [_row(0), _row(0)]
    sample = _sample(rows, finished={rows[0].match_id: False})
    assert (sample.included, sample.excluded) == ([rows[1]], 1)


def test_a_completed_match_with_no_winner_holds_its_day_then_drops(small_floors):
    row = _row(0)
    held = command.build_sample([row], START, START + timedelta(days=13), {})
    released = command.build_sample([row], START, START + timedelta(days=14), {})
    assert (held.stop_reason, released.never_resolved) == ("unresolved match", 1)


def test_an_unresolved_match_holds_every_later_day_for_fourteen_days(small_floors):
    rows = [_row(0, status="scheduled"), _row(1), _row(2), _row(3)]
    held = _sample(rows, START + timedelta(days=13))
    assert (held.included, held.stopped_on, held.stop_reason) == ([], START, "unresolved match")
    released = _sample(rows, START + timedelta(days=14))
    assert (released.never_resolved, released.locked_on) == (1, START + timedelta(days=3))


def test_a_day_waits_for_the_settlement_lag(small_floors):
    rows = [_row(0), _row(0), _row(1)]
    assert _sample(rows, START + timedelta(days=4)).stop_reason == "not yet mature"
    assert _sample(rows, START + timedelta(days=5)).locked_on == START + timedelta(days=1)


def test_a_new_served_version_ends_the_check_before_the_sample_fills(small_floors):
    # Even an unpriced match shows that the served version moved.
    rows = [_row(0), _row(1), _row(2, version="ensemble-v7+logit-v1", market=None), _row(3), _row(4)]
    sample = _sample(rows)
    assert (sample.interrupted_on, len(sample.included)) == (START + timedelta(days=2), 2)
    assert sample.status == "ended: served version changed, no verdict"


def test_a_version_change_after_the_lock_does_not_undo_it(small_floors):
    rows = [_row(0), _row(1), _row(1), _row(2, version="ensemble-v7+logit-v1")]
    assert _sample(rows).status == "sample full"


def test_the_deadline_ends_an_unfilled_check(small_floors, monkeypatch):
    monkeypatch.setattr(command, "DEADLINE", START + timedelta(days=1))
    rows = [_row(0), _row(1), _row(2)]
    assert _sample(rows, START + timedelta(days=4)).status == "accruing"
    late = _sample(rows, START + timedelta(days=5))
    assert (len(late.included), late.status) == (2, "ended: deadline passed, no verdict")


def test_the_deadline_day_itself_can_fill_the_sample(small_floors, monkeypatch):
    monkeypatch.setattr(command, "DEADLINE", START + timedelta(days=1))
    assert _sample([_row(0), _row(1), _row(1)]).status == "sample full"


class _Rows:
    def fetchall(self):
        return []


class _Session:
    statement = ""

    async def execute(self, statement, params=None):
        self.statement = " ".join(str(statement).split())
        return _Rows()


def test_the_count_query_returns_no_result():
    session = _Session()
    asyncio.run(repo.get_served_check_rows(cast(AsyncSession, session), "WTA", datetime(2027, 1, 4, tzinfo=timezone.utc)))
    statement = session.statement
    # Repeats are found by whether a copy has a winner at all, never by who won.
    assert "winner_id =" not in statement and "= m.winner_id" not in statement
    returned = statement.split(" NOT (")[0]
    assert not any(word in returned for word in ("winner", "score", "close"))
    assert "generated_at < m.start_utc" in statement


@pytest.fixture
def stored(monkeypatch, small_floors):
    """A fake database. `log` records each read after the forecasts, in order."""
    state = SimpleNamespace(rows=[], unfinished=set(), log=[], fail_on_results=False)

    class _Db:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def execute(self, statement):
            assert "READ ONLY" in str(statement)

    async def rows(db, tour, since):
        assert (tour, since) == ("WTA", datetime(2027, 1, 4, tzinfo=timezone.utc))
        return state.rows

    async def finished(db, ids):
        return {i: i not in state.unfinished for i in ids}

    async def closing(db, ids):
        state.log.append(("closing", sorted(ids)))
        return {}

    async def results(db, ids):
        state.log.append(("results", sorted(ids)))
        if state.fail_on_results:
            raise ConnectionError("lost the database")
        return {i: MatchResult(True, True) for i in ids}

    async def graded(db):
        raise AssertionError("loads every tour's winners")

    import app.db.pool as pool
    monkeypatch.setattr(pool, "SessionLocal", lambda: _Db())
    monkeypatch.setattr(repo, "get_served_check_rows", rows)
    monkeypatch.setattr(repo, "get_finished_flags", finished, raising=False)
    monkeypatch.setattr(repo, "get_closing_market_probs", closing, raising=False)
    monkeypatch.setattr(repo, "get_match_results", results)
    monkeypatch.setattr(repo, "get_graded_predictions", graded)
    monkeypatch.setattr(command, "START_DAY", START)
    return state


def _run(score, path, as_of=LATE):
    return asyncio.run(command.run(score, as_of, path))


def test_nothing_runs_until_the_start_day_is_recorded(stored, monkeypatch, tmp_path):
    monkeypatch.setattr(command, "START_DAY", None)
    path = tmp_path / "score.txt"
    assert "not started" in _run(False, path)
    with pytest.raises(SystemExit, match="not started"):
        _run(True, path)
    assert stored.log == []


def test_counting_reads_no_outcome(stored, tmp_path):
    stored.rows = [_row(0), _row(1), _row(2)]
    path = tmp_path / "score.txt"
    assert "COUNTS ONLY" in _run(False, path)
    assert stored.log == [] and not path.exists()


def test_an_early_score_reads_no_outcome_and_reserves_nothing(stored, tmp_path):
    stored.rows = [_row(0), _row(1)]
    path = tmp_path / "score.txt"
    with pytest.raises(SystemExit, match="accruing"):
        _run(True, path)
    assert stored.log == [] and not path.exists()


def test_retirements_are_settled_before_any_outcome_is_read(stored, tmp_path):
    # F-109: three matches look complete, but one was a retirement.
    stored.rows = [_row(0), _row(1), _row(2)]
    stored.unfinished = {stored.rows[1].match_id}
    path = tmp_path / "score.txt"
    assert "counted 2/3" in _run(False, path)
    with pytest.raises(SystemExit, match="accruing"):
        _run(True, path)
    assert stored.log == [] and not path.exists()


def test_a_second_score_is_refused_before_any_outcome_is_read(stored, tmp_path):
    stored.rows = [_row(0), _row(1), _row(2)]
    path = tmp_path / "score.txt"
    path.write_text("first")
    with pytest.raises(SystemExit, match="already"):
        _run(True, path)
    assert stored.log == [] and path.read_text() == "first"


def test_the_run_is_reserved_before_outcomes_and_a_crash_cannot_be_retried(stored, tmp_path):
    stored.rows = [_row(0), _row(1), _row(2)]
    stored.fail_on_results = True
    path = tmp_path / "score.txt"
    with pytest.raises(ConnectionError):
        _run(True, path)
    assert "RESERVED" in path.read_text(encoding="utf-8")
    stored.log.clear()
    with pytest.raises(SystemExit, match="already"):
        _run(True, path)
    assert stored.log == []


def test_a_run_that_loses_the_reservation_reads_no_outcome(stored, monkeypatch, tmp_path):
    stored.rows = [_row(0), _row(1), _row(2)]
    path = tmp_path / "score.txt"

    async def closing(db, ids):
        path.write_text("another run")
        return {}

    monkeypatch.setattr(repo, "get_closing_market_probs", closing)
    with pytest.raises(SystemExit, match="already"):
        _run(True, path)
    assert stored.log == [] and path.read_text() == "another run"


def test_the_score_is_market_minus_served_and_is_saved(stored, tmp_path):
    # p1 won every match and the served forecast was higher on p1, so the market did worse.
    stored.rows = [_row(0), _row(1), _row(2, ensemble=0.61)]
    path = tmp_path / "check" / "score.txt"
    report = _run(True, path)
    assert "VERDICT: keep served" in report
    assert "market minus served  +0.06" in report
    assert path.read_text(encoding="utf-8").endswith(report)


def test_scoring_reads_only_the_locked_matches(stored, tmp_path):
    # F-110: day 2 is settled and eligible, but the sample locked on day 1.
    locked = [_row(0), _row(1), _row(1)]
    stored.rows = [*locked, _row(1, repeat=True), _row(1, market=None), _row(2), _row(59)]
    _run(True, tmp_path / "score.txt")
    ids = sorted(r.match_id for r in locked)
    assert stored.log == [("closing", ids), ("results", ids)]


def test_neither_support_query_returns_an_outcome():
    for load in (repo.get_finished_flags, repo.get_closing_market_probs):
        session = _Session()
        assert asyncio.run(load(cast(AsyncSession, session), [1])) == {}
        assert "= ANY(:ids)" in session.statement
        assert "winner_id =" not in session.statement and "p1_id" not in session.statement
