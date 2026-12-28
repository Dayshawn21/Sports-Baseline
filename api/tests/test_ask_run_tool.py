import asyncio
import datetime as dt

import pytest

from app.schemas.ask import TOOL_DESCRIPTIONS, TOOL_INPUTS, tool_definitions
from app.services.ask import tools
from app.services.ask.prompt import SYSTEM_PROMPT

NOW = dt.datetime(2026, 10, 27, 22, 0, tzinfo=dt.UTC)
CTX = tools.ToolContext(db=None, registry=None, now=NOW, production=True)


def _run(name, raw):
    return asyncio.run(tools.run_tool(name, raw, CTX))


def test_every_defined_tool_has_an_executor_and_an_input_model():
    names = [definition["name"] for definition in tools.TOOLS_WITH_SEARCH]
    assert names == list(tools.EXECUTORS) == list(TOOL_INPUTS)
    assert tools.TOOLS == tool_definitions()
    assert [definition["name"] for definition in tools.TOOLS] == [name for name in names if name != "search_docs"]


def test_run_tool_validates_then_dispatches(monkeypatch):
    seen = {}

    async def fake(inp, ctx):
        seen["inp"], seen["ctx"] = inp, ctx
        return "result"

    monkeypatch.setitem(tools.EXECUTORS, "get_slate", fake)
    assert _run("get_slate", {"sport": "nfl", "week": "8"}) == "result"
    assert seen["inp"].week == 8 and seen["ctx"] is CTX


def test_unknown_tool_lists_the_real_ones():
    with pytest.raises(tools.UnknownToolError, match="available: get_slate, get_top_props"):
        _run("get_weather", {})


@pytest.mark.parametrize(
    ("name", "raw", "message"),
    [
        ("get_slate", {"sport": "nba", "week": 3}, "get_slate: week applies to nfl only; use date for nba, nhl and tennis"),
        ("get_slate", {"sport": "hockey"}, "get_slate: sport: Input should be 'nba', 'nfl', 'nhl' or 'tennis'"),
        ("get_player", {"sport": "nfl"}, "get_player: player_id: Field required"),
    ],
)
def test_bad_input_becomes_one_readable_line(name, raw, message):
    with pytest.raises(tools.ToolInputError) as error:
        _run(name, raw)
    text = str(error.value)
    assert text == message
    assert "pydantic.dev" not in text and "input_value" not in text


def test_the_system_prompt_is_static_and_states_the_signal_rules():
    for rule in ('signal "pick"', '"reference_only" is never a pick', "insufficient", "Never invent a url", "find first"):
        assert rule in SYSTEM_PROMPT
    # The date arrives in the user turn; a timestamp here would break prompt caching.
    assert "2026" not in SYSTEM_PROMPT and "{" not in SYSTEM_PROMPT


def test_the_system_prompt_names_the_one_sport_ask_cannot_look_up():
    assert "Your tools cover NBA, NFL, NHL and tennis" in SYSTEM_PROMPT
    assert "Lineform also covers soccer, but you have no tools for it" in SYSTEM_PROMPT
    assert "Never say Lineform does not cover it" in SYSTEM_PROMPT and "Soccer page" in SYSTEM_PROMPT


def test_the_system_prompt_states_what_an_nhl_pick_is_and_is_not():
    for rule in (
        "NHL validated pick", "passed a pre-registered check", "model probability and break-even",
        "no tier, odds or EV", "not the player or the single pick", "easier line at a lower payout",
        "Never rank NHL gaps", "never suggest stakes or parlays",
        "in every market", "Give its market", "as percents", "link each player", "never as strong, best or top options",
    ):
        assert rule in SYSTEM_PROMPT


@pytest.mark.parametrize("name", ["get_slate", "get_top_props", "get_player"])
def test_the_tool_descriptions_offer_nhl(name):
    assert "NHL" in TOOL_DESCRIPTIONS[name]


@pytest.mark.parametrize("name", ["get_slate", "get_top_props", "get_game_detail", "get_player", "get_model_track_record", "find"])
def test_a_sport_with_no_branch_raises_instead_of_answering_with_tennis(monkeypatch, name):
    async def tennis(*_args, **_kwargs):
        pytest.fail(f"{name} read tennis data for another sport")

    for reader in ("_tennis_predictions", "best_picks_for", "build_match_detail", "build_tennis_player", "_tennis_record"):
        monkeypatch.setattr(tools, reader, tennis)
    # Skips validation, as widening the sport list before adding a branch would.
    inp = TOOL_INPUTS[name].model_construct(
        sport="cricket", date=None, week=None, tour=None, market=None, limit=5, season=None, query="Smith",
        game_id=1, player_id=1,
    )
    ctx = tools.ToolContext(db=None, registry=object(), now=NOW, production=True)
    with pytest.raises(AssertionError, match="cricket"):
        asyncio.run(tools.EXECUTORS[name](inp, ctx))
