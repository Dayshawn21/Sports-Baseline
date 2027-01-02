import asyncio
import csv
import hashlib
from datetime import date
from io import StringIO
from pathlib import Path

import pytest
import httpx

from app.ingest import tennismylife
from app.core.tennismylife import PlayerNameIndex, ServePoints
from app.ingest.tennismylife import Counts, SourceFile, collect_rows, source_files

TODAY = date(2026, 10, 20)
SOURCE = SourceFile("ATP", "ATP", "2026.csv")
INDEX = PlayerNameIndex(canonical={
    ("sebastian baez", "ATP"): 11, ("jaume munar", "ATP"): 22,
}, aliases={})


@pytest.fixture
def rows() -> list[dict[str, str]]:
    path = Path(__file__).parent / "fixtures" / "tennismylife.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _csv(rows: list[dict[str, str]]) -> str:
    contents = StringIO()
    writer = csv.DictWriter(contents, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    return contents.getvalue()


def test_files_cover_all_families_with_yearly_files_before_the_three_ongoing_files():
    files = source_files(date(2026, 9, 29), TODAY)
    assert [file.path for file in files] == [
        "2026.csv", "2026_challenger.csv", "atp_quali/2026_atp_quali.csv", "2026_wta.csv",
        "ongoing_tourneys.csv", "challenger_ongoing_tourneys.csv", "wta_ongoing_tourneys.csv",
    ]
    assert [file.tour for file in files] == ["ATP", "ATP", "ATP", "WTA", "ATP", "ATP", "WTA"]


def test_since_adds_earlier_years_and_keeps_ongoing_files_once():
    files = source_files(date(2024, 12, 20), TODAY)
    assert len(files) == 15
    assert files[0].path == "2024.csv" and files[4].path == "2025.csv" and files[8].path == "2026.csv"
    assert sum(file.path == "ongoing_tourneys.csv" for file in files) == 1


def test_cutoff_is_inclusive_and_counts_old_rows_as_read(rows):
    counts, pending = Counts(), {}
    collect_rows(_csv(rows[:1]), SOURCE, date(2026, 1, 2), INDEX, pending, counts)
    assert (counts.rows_read, counts.rows_kept, counts.unique) == (1, 1, 2)
    assert {stat.player_id for _, stat in pending.values()} == {11, 22}
    old_counts, old_pending = Counts(), {}
    collect_rows(_csv(rows[:1]), SOURCE, date(2026, 1, 3), INDEX, old_pending, old_counts)
    assert (old_counts.rows_read, old_counts.rows_kept) == (1, 0)
    assert old_pending == {}


def test_yearly_copy_wins_and_other_players_with_the_same_key_are_kept(rows):
    counts, pending = Counts(), {}
    collect_rows(_csv(rows[:1]), SOURCE, date(2026, 1, 1), INDEX, pending, counts)
    ongoing = dict(rows[0], w_ace="99", l_ace="99")
    collect_rows(_csv([ongoing]), SourceFile("ATP", "ATP", "ongoing_tourneys.csv"),
                 date(2026, 1, 1), INDEX, pending, counts)
    assert (len(pending), counts.unique, counts.duplicates) == (2, 2, 2)
    assert sorted(stat.aces for _, stat in pending.values()) == [0, 7]


def test_bad_rows_no_stats_and_unknown_players_are_skipped_and_counted(rows, caplog):
    bad = dict(rows[0], tourney_date="20260230")
    counts, pending = Counts(), {}
    collect_rows(_csv([bad, rows[3], rows[4], rows[1], rows[0]]), SOURCE,
                 date(2026, 1, 1), INDEX, pending, counts)
    assert (counts.rows_read, counts.rows_kept, counts.bad_rows) == (5, 4, 1)
    assert (counts.no_stats, counts.unknown, counts.unique, counts.stored) == (4, 2, 2, 0)
    assert "Skipping 2026.csv row 2" in caplog.text
    assert len(pending) == 2


def test_unknown_side_does_not_prevent_storing_a_known_opponent(rows):
    counts, pending = Counts(), {}
    index = PlayerNameIndex(canonical={("sebastian baez", "ATP"): 11}, aliases={})
    collect_rows(_csv(rows[:1]), SOURCE, date(2026, 1, 1), index, pending, counts)
    assert (counts.unknown, counts.unique) == (1, 1)
    (family, stat), = pending.values()
    assert (family, stat.player_id, stat.opponent_name, stat.aces, stat.double_faults) == (
        "ATP", 11, "Jaume Munar", 0, 2,
    )


def test_challenger_labelled_player_gets_his_box_score(rows):
    counts, pending = Counts(), {}
    index = PlayerNameIndex(canonical={("sebastian baez", "CHALLENGER"): 11}, aliases={})
    collect_rows(_csv(rows[:1]), SourceFile("CHALLENGER", "ATP", "2026_challenger.csv"),
                 date(2026, 1, 1), index, pending, counts)
    assert (counts.unknown, counts.unique) == (1, 1)
    assert [stat.player_id for _, stat in pending.values()] == [11]


def _patch_run(rows, monkeypatch, fail_download=False):
    writes, sessions = [], []

    class Session:
        commits = 0

        async def __aenter__(self):
            sessions.append(self)
            return self

        async def __aexit__(self, *_args):
            pass

        async def commit(self):
            self.commits += 1

    async def index(_db):
        return INDEX

    async def download(_client, _path):
        if fail_download and _path == "wta_ongoing_tourneys.csv":
            raise httpx.ConnectError("download failed")
        return _csv(rows[:1])

    async def write(_db, stats, *, source):
        writes.append((stats, source))

    monkeypatch.setattr(tennismylife, "SessionLocal", Session)
    monkeypatch.setattr(tennismylife, "get_player_name_index", index)
    monkeypatch.setattr(tennismylife, "_download", download)
    monkeypatch.setattr(tennismylife, "upsert_player_match_stats", write)
    monkeypatch.setattr(tennismylife, "BATCH_SIZE", 1)
    return writes, sessions


@pytest.mark.parametrize("dry_run", [True, False])
def test_run_dry_run_never_writes_and_real_run_batches_deduplicated_rows(rows, monkeypatch, dry_run):
    writes, sessions = _patch_run(rows, monkeypatch)
    counts = asyncio.run(tennismylife.run(date(2026, 1, 1), dry_run=dry_run))
    if dry_run:
        assert len(sessions) == 1 and sessions[0].commits == 0
        assert writes == [] and sum(c.stored for c in counts.values()) == 0
    else:
        assert len(sessions) == 2 and sessions[1].commits == 1
        assert len(writes) == 2 and all(len(stats) == 1 and source == "tennismylife" for stats, source in writes)
        assert sum(c.stored for c in counts.values()) == 2


def test_a_failed_last_download_aborts_before_any_write(rows, monkeypatch):
    writes, sessions = _patch_run(rows, monkeypatch, fail_download=True)
    with pytest.raises(httpx.ConnectError, match="download failed"):
        asyncio.run(tennismylife.run(date(2026, 1, 1)))
    assert writes == [] and len(sessions) == 1 and sessions[0].commits == 0


@pytest.mark.parametrize("today,missing,status,ok", [
    (date(2027, 1, 1), "2027", 404, True),
    (date(2027, 1, 1), "2027", 403, False),
    (date(2027, 1, 1), "2026", 404, False),
    (date(2027, 1, 1), "ongoing_tourneys", 404, False),
    (date(2027, 2, 1), "2027", 404, False),
])
def test_only_an_unpublished_new_year_file_in_january_is_skipped(rows, monkeypatch, caplog, today, missing, status, ok):
    writes, _ = _patch_run(rows, monkeypatch)

    class Today(date):
        @classmethod
        def today(cls):
            return today

    async def download(_client, path):
        if missing in path:
            request = httpx.Request("GET", tennismylife.BASE_URL + path)
            raise httpx.HTTPStatusError("missing", request=request, response=httpx.Response(status, request=request))
        return _csv(rows[:1])

    monkeypatch.setattr(tennismylife, "date", Today)
    monkeypatch.setattr(tennismylife, "_download", download)
    if ok:
        asyncio.run(tennismylife.run(date(2026, 1, 1)))
        assert len(writes) == 2 and "2027_wta.csv" in caplog.text
    else:
        with pytest.raises(httpx.HTTPStatusError):
            asyncio.run(tennismylife.run(date(2026, 1, 1)))
        assert writes == []


def test_download_drops_a_byte_order_mark():
    async def fetch() -> str:
        transport = httpx.MockTransport(lambda _: httpx.Response(200, content=b"\xef\xbb\xbftourney_id,surface\n"))
        async with httpx.AsyncClient(transport=transport) as client:
            return await tennismylife._download(client, "2026_wta.csv")

    assert asyncio.run(fetch()) == "tourney_id,surface\n"


@pytest.mark.parametrize("dry_run", [True, False])
def test_a_file_missing_a_column_fails_the_run_after_the_readable_files_are_stored(rows, monkeypatch, dry_run):
    writes, sessions = _patch_run(rows, monkeypatch)

    async def download(_client, path):
        contents = _csv(rows[:1])
        return contents.replace("tourney_id", "event_id", 1) if path == "2026_wta.csv" else contents

    monkeypatch.setattr(tennismylife, "_download", download)
    with pytest.raises(RuntimeError, match=r"2026_wta\.csv.*tourney_id"):
        asyncio.run(tennismylife.run(date(2026, 1, 1), dry_run=dry_run))
    assert len(writes) == (0 if dry_run else 2)
    assert dry_run or sessions[1].commits == 1


def test_a_file_missing_a_column_is_reported_even_without_recent_rows(rows):
    renamed = _csv(rows[:1]).replace("tourney_id", "event_id", 1)
    with pytest.raises(ValueError, match="tourney_id"):
        collect_rows(renamed, SOURCE, date(2026, 12, 1), INDEX, {}, Counts())


def test_a_file_without_rows_or_header_is_accepted(rows):
    counts = Counts()
    for contents in ("", _csv(rows[:1]).splitlines()[0] + "\n"):
        collect_rows(contents, SOURCE, date(2026, 1, 1), INDEX, {}, counts)
    assert counts.rows_read == 0


def test_serve_points_reach_the_stored_row_and_are_counted(rows):
    counts, pending = Counts(), {}
    collect_rows(_csv([dict(rows[0], l_svpt="0")]), SOURCE, date(2026, 1, 1), INDEX, pending, counts)
    assert {stat.player_id: stat.serve for _, stat in pending.values()} == {11: ServePoints(71, 46, 27, 15), 22: None}
    assert (counts.unique, counts.serve_points) == (2, 1)


def test_a_file_without_serve_columns_warns_and_still_gives_box_scores(rows, caplog):
    counts, pending = Counts(), {}
    collect_rows(_csv(rows[:1]).replace("w_svpt", "w_points", 1), SOURCE, date(2026, 1, 1), INDEX, pending, counts)
    assert (counts.unique, counts.serve_points) == (2, 1)
    assert "2026.csv has no serve columns: w_svpt" in caplog.text


def test_until_is_inclusive_and_limits_rows_and_yearly_files(rows):
    for until, unique in ((date(2026, 1, 2), 2), (date(2026, 1, 1), 0)):
        counts, pending = Counts(), {}
        collect_rows(_csv(rows[:1]), SOURCE, date(2025, 12, 1), INDEX, pending, counts, until=until)
        assert (len(pending), counts.unique) == (unique, unique)


def test_a_reload_that_ends_last_year_never_asks_for_this_years_file(rows, monkeypatch):
    _patch_run(rows, monkeypatch)
    asked = []

    async def download(_client, path):
        asked.append(path)
        return _csv(rows[:1])

    monkeypatch.setattr(tennismylife, "_download", download)
    asyncio.run(tennismylife.run(date(2025, 12, 1), until=date(2025, 12, 31), dry_run=True))
    assert [path for path in asked if "20" in path] == [
        "2025.csv", "2025_challenger.csv", "atp_quali/2025_atp_quali.csv", "2025_wta.csv"]


def test_each_read_file_logs_the_hash_of_its_contents(rows, monkeypatch, caplog):
    _patch_run(rows, monkeypatch)
    caplog.set_level("INFO")
    asyncio.run(tennismylife.run(date(2026, 1, 1), dry_run=True))
    digest = hashlib.sha256(_csv(rows[:1]).encode()).hexdigest()
    assert f"Read 2026_wta.csv sha256={digest}" in caplog.text


@pytest.mark.parametrize("argv", [["--since", "2026-01-05", "--until", "2026-01-04"], ["--until", "2999-01-01"]])
def test_a_backwards_or_future_end_date_is_refused(argv, capsys):
    with pytest.raises(SystemExit):
        tennismylife.parse_args(argv, date(2026, 1, 10))
    assert "--until" in capsys.readouterr().err


def test_the_daily_run_keeps_an_event_dated_after_today(rows, monkeypatch):
    # Qualifying is played before the event's own start date.
    _patch_run(rows, monkeypatch)

    class Today(date):
        @classmethod
        def today(cls):
            return cls(2026, 1, 1)

    monkeypatch.setattr(tennismylife, "date", Today)
    counts = asyncio.run(tennismylife.run(date(2025, 12, 11), dry_run=True))
    assert sum(c.unique for c in counts.values()) == 2
    assert tennismylife.parse_args([], date(2026, 1, 1)) == (date(2025, 12, 11), None, False)
