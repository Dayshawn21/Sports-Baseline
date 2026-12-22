"""A fake session that builds each row from the query's own SELECT list.

A row typed out by hand only proves the code reads slot 4, not that slot 4 is the home
team. Here a test names values by column, so moving a column in the SQL without moving
its index (or the reverse) changes the result.
"""
import re
from collections.abc import Mapping, Sequence

from sqlalchemy.sql.elements import TextClause


def _depths(sql: str) -> list[int]:
    depth, depths = 0, []
    for char in sql:
        if char == ")":
            depth -= 1
        depths.append(depth)
        if char == "(":
            depth += 1
    return depths


def selected_columns(sql: str) -> list[str]:
    """The outer SELECT's columns in order: the alias when there is one, else the expression without its cast."""
    sql = " ".join(re.sub(r"--[^\n]*", "", sql).split())
    depths = _depths(sql)

    def outer(pattern: str) -> list[re.Match[str]]:
        return [match for match in re.finditer(pattern, sql) if depths[match.start()] == 0]

    start = outer(r"\bSELECT\b")[-1].end()
    end = next(match.start() for match in outer(r"\bFROM\b") if match.start() > start)
    distinct = re.match(r" DISTINCT ON (?=\()", sql[start:end])
    if distinct:
        opening = start + distinct.end()
        start = next(i for i in range(opening + 1, end) if sql[i] == ")" and depths[i] == 0) + 1
    commas = [match.start() for match in outer(",") if start < match.start() < end]
    items = [sql[a:b].strip() for a, b in zip([start, *(comma + 1 for comma in commas)], [*commas, end])]
    return [re.sub(r"::[a-z ]+$", "", re.sub(r"^.* AS (?=\w+$)", "", item)) for item in items]


class _Rows:
    def __init__(self, rows: list[tuple[object, ...]]) -> None:
        self._rows = rows

    def fetchall(self) -> list[tuple[object, ...]]:
        return self._rows

    def fetchone(self) -> tuple[object, ...] | None:
        return self._rows[0] if self._rows else None

    first = fetchone


class SelectSession:
    """Answers each query in turn with rows given as `{column: value}`."""

    def __init__(self, *responses: Sequence[Mapping[str, object]]) -> None:
        self._responses = list(responses)

    async def execute(self, statement: TextClause, params: Mapping[str, object] | None = None) -> _Rows:
        columns = selected_columns(str(statement))
        rows = self._responses.pop(0)
        for row in rows:
            assert set(row) == set(columns), f"row names {sorted(row)}, query selects {columns}"
        return _Rows([tuple(row[column] for column in columns) for row in rows])
