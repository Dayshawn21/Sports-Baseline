"""football-data.co.uk Pinnacle closing prices joined to stored soccer results (23e).

Files are a free keyless download, kept in a gitignored folder and never
republished (23a's terms rule). `--count` prints coverage only: no outcome,
probability or loss. Holdout seasons get row and join counts, never a score
comparison, which waits for the one holdout run.

Usage: python -m app.backtest.soccer_closing_lines [--download] [--data-dir DIR]
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import io
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.soccer_names import soccer_team_id
from app.core.soccer_rating_backtest import (
    COMPETITIONS,
    DEVELOPMENT_SEASONS,
    HOLDOUT_SEASON,
    SOCCER_RATING_FIRST_SEASON,
)
from app.core.soccer_records import SoccerResult

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "football-data"
BASE_URL = "https://www.football-data.co.uk/mmz4281"
FILE_CODES: dict[str, str] = {"eng.1": "E0", "esp.1": "SP1", "ger.1": "D1", "ita.1": "I1", "fra.1": "F1"}
CLOSING_COLUMNS = ("PSCH", "PSCD", "PSCA")
_REQUIRED_COLUMNS = ("Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", *CLOSING_COLUMNS)
# The seasons with full Pinnacle closing prices; the warm-up season needs results only.
CLOSING_SEASONS: tuple[int, ...] = (*DEVELOPMENT_SEASONS, HOLDOUT_SEASON)
DOWNLOAD_PAUSE_SECONDS = 1.0
LIST_LIMIT = 20

FixtureKey = tuple[str, int, str, str]


@dataclass(frozen=True)
class ClosingRow:
    competition: str
    season: int
    match_date: dt.date
    home_name: str
    away_name: str
    home_id: str
    away_id: str
    home_goals: int
    away_goals: int
    close: tuple[float, float, float] | None
    """Pinnacle's closing home, draw and away decimal prices; None unless all three are above 1.0."""


class SkipCounts(Counter[str]):
    def __init__(self) -> None:
        super().__init__()
        self.unmapped: set[str] = set()


@dataclass
class JoinResult:
    matched: list[tuple[ClosingRow, SoccerResult]] = field(default_factory=list)
    unjoined: list[ClosingRow] = field(default_factory=list)
    finals_without_row: list[SoccerResult] = field(default_factory=list)
    score_mismatches: list[tuple[ClosingRow, SoccerResult]] = field(default_factory=list)


def season_code(season: int) -> str:
    return f"{season % 100:02d}{(season + 1) % 100:02d}"


def _file_code(competition: str) -> str:
    if competition not in FILE_CODES:
        raise ValueError(f"no football-data.co.uk file for competition {competition!r}")
    return FILE_CODES[competition]


def file_url(competition: str, season: int) -> str:
    return f"{BASE_URL}/{season_code(season)}/{_file_code(competition)}.csv"


def local_path(data_dir: Path, competition: str, season: int) -> Path:
    return data_dir / season_code(season) / f"{_file_code(competition)}.csv"


def decode_csv(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _closing_prices(row: Mapping[str, str | None], skips: SkipCounts) -> tuple[float, float, float] | None:
    cells = [(row.get(column) or "").strip() for column in CLOSING_COLUMNS]
    if not all(cells):
        skips["missing_close"] += 1
        return None
    prices = tuple(float(cell) for cell in cells)
    if min(prices) <= 1.0:
        skips["close_at_or_below_one"] += 1
        return None
    return prices[0], prices[1], prices[2]


def parse_closing_file(text: str, competition: str, season: int) -> tuple[list[ClosingRow], SkipCounts]:
    """Rows whose two team names map to ESPN ids; a fixture listed twice is a data error."""
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in _REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        raise ValueError(f"{competition} {season}: file lacks columns {missing}")
    rows: list[ClosingRow] = []
    skips = SkipCounts()
    seen: set[tuple[str, str]] = set()
    for raw in reader:
        home_name = (raw.get("HomeTeam") or "").strip()
        away_name = (raw.get("AwayTeam") or "").strip()
        if not home_name and not away_name:
            continue
        home_id, away_id = soccer_team_id(home_name), soccer_team_id(away_name)
        if home_id is None or away_id is None:
            skips["unmapped_name"] += 1
            skips.unmapped.update(n for n, i in ((home_name, home_id), (away_name, away_id)) if i is None)
            continue
        if (home_id, away_id) in seen:
            raise ValueError(f"{competition} {season}: {home_name} v {away_name} appears twice")
        seen.add((home_id, away_id))
        rows.append(ClosingRow(
            competition, season, dt.datetime.strptime(raw["Date"].strip(), "%d/%m/%Y").date(),
            home_name, away_name, home_id, away_id, int(raw["FTHG"]), int(raw["FTAG"]),
            _closing_prices(raw, skips),
        ))
    return rows, skips


def _key(competition: str, season: int, home: str, away: str) -> FixtureKey:
    return competition, season, home, away


def join_closing_rows(rows: Iterable[ClosingRow], results: Iterable[SoccerResult]) -> JoinResult:
    """Join on (competition, season, home, away), unique in a double round-robin league season."""
    rows = list(rows)
    scope = {(r.competition, r.season) for r in rows}
    finals: dict[FixtureKey, SoccerResult] = {}
    for result in results:
        if (result.competition, result.season) not in scope:
            continue
        key = _key(result.competition, result.season, result.home_team, result.away_team)
        if key in finals:
            raise ValueError(f"stored final {key} appears twice")
        finals[key] = result
    joined = JoinResult()
    used: set[FixtureKey] = set()
    for row in rows:
        key = _key(row.competition, row.season, row.home_id, row.away_id)
        result = finals.get(key)
        if result is None:
            joined.unjoined.append(row)
            continue
        used.add(key)
        joined.matched.append((row, result))
        if (row.home_goals, row.away_goals) != (result.home_score, result.away_score):
            joined.score_mismatches.append((row, result))
    joined.finals_without_row = [r for k, r in finals.items() if k not in used]
    return joined


def _fixture(row: ClosingRow) -> str:
    return f"{row.match_date.isoformat()} {row.home_name} v {row.away_name}"


def _listed(label: str, items: Sequence[str]) -> list[str]:
    if not items:
        return []
    shown = list(items[:LIST_LIMIT])
    more = f" (+{len(items) - LIST_LIMIT} more)" if len(items) > LIST_LIMIT else ""
    return [f"    {label}{more}: " + "; ".join(shown)]


def count_report(
    files: Mapping[tuple[str, int], tuple[int, list[ClosingRow], SkipCounts]],
    results: Sequence[SoccerResult],
    holdout_seasons: set[int],
) -> str:
    """Coverage per league and season; scores are compared for non-holdout seasons only."""
    lines = ["football-data.co.uk Pinnacle closing coverage (counts only; no outcome, probability or loss)"]
    for (competition, season), (file_rows, rows, skips) in sorted(files.items(), key=lambda item: (item[0][1], item[0][0])):
        joined = join_closing_rows(rows, results)
        priced = sum(1 for r in rows if r.close is not None)
        priced_joined = sum(1 for row, _ in joined.matched if row.close is not None)
        line = (
            f"  {competition} {season}: file rows {file_rows}, mapped {len(rows)}, with close {priced}, "
            f"joined {len(joined.matched)}, joined with close {priced_joined}, unjoined {len(joined.unjoined)}, "
            f"stored finals without a row {len(joined.finals_without_row)}, missing close {skips['missing_close']}, "
            f"close at or below 1.0 {skips['close_at_or_below_one']}, unmapped rows {skips['unmapped_name']}"
        )
        if season not in holdout_seasons:
            line += f", score mismatches {len(joined.score_mismatches)}"
        lines.append(line)
        lines += _listed("unmapped names", sorted(skips.unmapped))
        lines += _listed("unjoined", [_fixture(r) for r in joined.unjoined])
        lines += _listed(
            "stored finals without a row",
            [f"{r.game_date.isoformat()} {r.home_team} v {r.away_team}" for r in joined.finals_without_row],
        )
        if season not in holdout_seasons:
            lines += _listed("score mismatches", [_fixture(row) for row, _ in joined.score_mismatches])
    return "\n".join(lines)


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.TransportError):
        return True
    return isinstance(exc, httpx.HTTPStatusError) and (
        exc.response.status_code in (403, 429) or exc.response.status_code >= 500
    )


async def _fetch(client: httpx.AsyncClient, url: str) -> bytes:
    async for attempt in AsyncRetrying(
        stop=stop_after_attempt(4), wait=wait_exponential(multiplier=2, max=30),
        retry=retry_if_exception(_retryable), reraise=True,
    ):
        with attempt:
            response = await client.get(url, timeout=30)
            response.raise_for_status()
            return response.content
    raise RuntimeError("unreachable")


async def download(data_dir: Path, seasons: Sequence[int]) -> None:
    async with httpx.AsyncClient(follow_redirects=True) as client:
        for season in seasons:
            for competition in COMPETITIONS:
                path = local_path(data_dir, competition, season)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(await _fetch(client, file_url(competition, season)))
                print(f"downloaded {path.relative_to(data_dir)}")
                await asyncio.sleep(DOWNLOAD_PAUSE_SECONDS)


def load_files(
    data_dir: Path, seasons: Sequence[int],
) -> dict[tuple[str, int], tuple[int, list[ClosingRow], SkipCounts]]:
    files: dict[tuple[str, int], tuple[int, list[ClosingRow], SkipCounts]] = {}
    for season in seasons:
        for competition in COMPETITIONS:
            text = decode_csv(local_path(data_dir, competition, season).read_bytes())
            file_rows = sum(1 for line in text.splitlines()[1:] if line.strip(", \t"))
            rows, skips = parse_closing_file(text, competition, season)
            files[(competition, season)] = (file_rows, rows, skips)
    return files


async def run_count(data_dir: Path) -> None:
    from sqlalchemy import text

    from app.db.pool import SessionLocal
    from app.repositories.soccer_slate import get_final_results

    if min(CLOSING_SEASONS) < SOCCER_RATING_FIRST_SEASON:
        raise ValueError("closing seasons start before the history floor")
    files = load_files(data_dir, CLOSING_SEASONS)
    async with SessionLocal() as db:
        await db.execute(text("SET TRANSACTION READ ONLY"))
        results = await get_final_results(db, CLOSING_SEASONS)
    print(f"Seasons read: {', '.join(str(s) for s in CLOSING_SEASONS)} (holdout {HOLDOUT_SEASON}: counts only)")
    print(count_report(files, results, holdout_seasons={HOLDOUT_SEASON}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="football-data.co.uk closing-price coverage for 23e")
    parser.add_argument("--download", action="store_true", help="fetch the 15 season files first")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    if args.download:
        asyncio.run(download(args.data_dir, CLOSING_SEASONS))
    asyncio.run(run_count(args.data_dir))
