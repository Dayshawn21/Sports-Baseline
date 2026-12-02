import pytest

from app.core import soccer_names
from app.core.soccer_names import build_lookup, soccer_team_id


@pytest.mark.parametrize(("name", "team_id"), [
    ("Man United", "360"),
    ("Manchester United", "360"),
    ("Nott'm Forest", "393"),
    ("Nottingham Forest", "393"),
    ("FC Koln", "122"),
    ("FC Cologne", "122"),
    ("Atlético Madrid", "1068"),
    ("Atletico Madrid", "1068"),
    ("  man   CITY ", "382"),
    ("Hoffenheim", "7911"),
    ("Leverkusen", "131"),
    ("Hamburger SV", "127"),
    ("Mainz 05", "2950"),
    ("Athletic Bilbao", "93"),
    ("Deportivo La Coruna", "90"),
])
def test_known_spellings_resolve_to_espn_ids(name: str, team_id: str) -> None:
    assert soccer_team_id(name) == team_id


@pytest.mark.parametrize("name", ["Real Mallorca B", "", "   ", None, 360])
def test_unmapped_or_invalid_names_return_none(name: object) -> None:
    assert soccer_team_id(name) is None


def test_a_spelling_shared_by_two_clubs_is_refused() -> None:
    with pytest.raises(ValueError, match="brest"):
        build_lookup({"6997": ("Brest",), "999": ("BREST",)})


def test_every_stored_espn_id_has_a_spelling() -> None:
    assert len(soccer_names.TEAM_SPELLINGS) == 138
    assert all(spellings for spellings in soccer_names.TEAM_SPELLINGS.values())
