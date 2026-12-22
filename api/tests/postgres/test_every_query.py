"""Every public repository function runs against the migrated schema.

The database is empty, so this proves the SQL itself: tables and columns exist,
parameters have one type, casts and conflict targets resolve. What the rows mean
is the other files' job. A new repository function is picked up by itself.
"""
from __future__ import annotations

import collections.abc
import dataclasses
import importlib
import inspect
import pkgutil
import types
import typing
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import repositories
from app.core.game_odds import GameMarket
from app.core.odds_providers import THE_ODDS_API_US
from app.repositories.data_freshness import FEED_QUERIES
from app.repositories.props import Prop

pytestmark = pytest.mark.anyio

RepositoryFunction = Callable[..., Awaitable[object]]

WHEN = datetime(2026, 5, 20, 12, tzinfo=timezone.utc)
VECTOR = [0.1] * 1024
PROPS = [Prop(1, 1, "Ana One", 1, "prizepicks", "Aces", Decimal(5), None, WHEN, WHEN)]

# Arguments a type alone cannot supply.
ARGUMENTS: dict[str, dict[str, object]] = {
    "data_freshness.newest_writes": {"names": list(FEED_QUERIES)},
    "doc_chunks.nearest_chunks": {"embedding": VECTOR},
    "doc_chunks.upsert_chunks": {"vectors": [VECTOR]},
    "matches.get_market_totals": {"props": PROPS},
    "matches.get_market_win_probs": {"props": PROPS},
    "matches.get_opponent_ids": {"props": PROPS},
    "matches.get_prediction_win_probs": {"props": PROPS},
    "nhl.get_upcoming_games": {"days_ahead": 7},
    "report_snapshots.upsert_snapshot_text": {"payload_json": "{}"},
    "soccer.get_upcoming_games": {"days_ahead": 7},
    "sport_game_odds.insert_snapshot": {
        "provider": THE_ODDS_API_US, "books": None,
        "market": GameMarket("total", 220.5, "Over", "Under", -110, -110, 0.5, 0.5, {}),
    },
}

# Each checks its input against stored rows or a pinned value before writing.
NEEDS_REAL_INPUT = {
    "nhl_context.store_goalie_snapshot",
    "nhl_context.store_injury_snapshot",
    "tennis_elo.get_daily_snapshots",
    "tennis_elo.insert_daily_snapshots",
    "tennis_elo_comparison.freeze_cycle",
    # Must be the first statement of its transaction, which the fixture already opened.
    "tennis_elo_report.begin_read_only_report",
}

SCALARS: dict[object, object] = {
    # A season to a history floor, and just as good an id: the tables are empty.
    int: 2026, float: 0.5, str: "nba", bool: True, object: 1, dict: {},
    Decimal: Decimal(1), datetime: WHEN, date: WHEN.date(), timedelta: timedelta(days=1),
}


def _value(hint: object) -> object:
    if hint in SCALARS:
        return SCALARS[hint]
    origin, args = typing.get_origin(hint), typing.get_args(hint)
    if origin in (typing.Union, types.UnionType):
        return _value(next(arg for arg in args if arg is not type(None)))
    if origin is typing.Literal:
        return args[0]
    if origin in (list, collections.abc.Sequence, collections.abc.Collection):
        return [_value(args[0])]
    if origin is frozenset:
        return frozenset([_value(args[0])])
    if origin is tuple:
        return tuple(_value(arg) for arg in args if arg is not Ellipsis)
    if origin in (dict, collections.abc.Mapping):
        return {_value(args[0]): _value(args[1])}
    if dataclasses.is_dataclass(hint):
        hints = typing.get_type_hints(hint)
        return hint(**{field.name: _value(hints[field.name]) for field in dataclasses.fields(hint) if field.init})
    raise TypeError(f"no sample value for {hint}; add the argument to ARGUMENTS")


def _public_functions() -> dict[str, RepositoryFunction]:
    found: dict[str, RepositoryFunction] = {}
    for info in pkgutil.iter_modules(repositories.__path__):
        module = importlib.import_module(f"{repositories.__name__}.{info.name}")
        for name, function in inspect.getmembers(module, inspect.iscoroutinefunction):
            if function.__module__ == module.__name__ and not name.startswith("_"):
                found[f"{info.name}.{name}"] = function
    return found


FUNCTIONS = _public_functions()


def _arguments(name: str) -> dict[str, object]:
    hints = typing.get_type_hints(FUNCTIONS[name])
    given = ARGUMENTS.get(name, {})
    return {
        parameter: given[parameter] if parameter in given else _value(hints.get(parameter, datetime))
        for parameter in inspect.signature(FUNCTIONS[name]).parameters if parameter != "db"
    }


def test_the_special_cases_still_name_real_functions() -> None:
    assert len(FUNCTIONS) > 200
    assert (ARGUMENTS.keys() | NEEDS_REAL_INPUT) <= FUNCTIONS.keys()


@pytest.mark.parametrize("name", sorted(FUNCTIONS.keys() - NEEDS_REAL_INPUT))
async def test_the_sql_runs(db: AsyncSession, monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    statements = 0
    execute = db.execute

    async def counted(*args: object, **kwargs: object) -> object:
        nonlocal statements
        statements += 1
        return await execute(*args, **kwargs)

    monkeypatch.setattr(db, "execute", counted)
    try:
        await FUNCTIONS[name](db, **_arguments(name))
    except IntegrityError:
        # Sample ids point at no parent row; Postgres resolved the whole statement to find that out.
        pass
    assert statements, "returned before reaching the database"
