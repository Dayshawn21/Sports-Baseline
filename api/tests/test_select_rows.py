"""The SELECT reader the row-mapping tests rely on."""
import asyncio

import pytest
from sqlalchemy import text

from tests.helpers.select_rows import SelectSession, selected_columns


@pytest.mark.parametrize(("sql", "columns"), [
    ("SELECT id, name FROM t", ["id", "name"]),
    ("SELECT DISTINCT ON (a.id, b.x) a.id, b.y FROM a", ["a.id", "b.y"]),
    ("SELECT COALESCE(a.n, 0), MAX(b) FILTER (WHERE c = 1) FROM a", ["COALESCE(a.n, 0)", "MAX(b) FILTER (WHERE c = 1)"]),
    ("SELECT MIN(a.d) AS first_date, a.x::double precision FROM a", ["first_date", "a.x"]),
    ("WITH c AS (SELECT z FROM t) SELECT c.z,\n  -- a, comment\n  c.y FROM c", ["c.z", "c.y"]),
    ("SELECT a.id, (SELECT b.x FROM b) AS x FROM a WHERE a.id IN (SELECT id FROM d)", ["a.id", "x"]),
])
def test_the_outer_select_list_is_read_in_order(sql: str, columns: list[str]) -> None:
    assert selected_columns(sql) == columns


def test_rows_follow_the_query_order_not_the_order_they_were_written_in() -> None:
    session = SelectSession([{"name": "PHI", "id": 7}])

    assert asyncio.run(session.execute(text("SELECT id, name FROM t"))).fetchall() == [(7, "PHI")]


@pytest.mark.parametrize("row", [{"id": 7}, {"id": 7, "name": "PHI", "city": "x"}])
def test_a_row_that_does_not_match_the_query_is_refused(row: dict[str, object]) -> None:
    with pytest.raises(AssertionError, match="query selects"):
        asyncio.run(SelectSession([row]).execute(text("SELECT id, name FROM t")))
