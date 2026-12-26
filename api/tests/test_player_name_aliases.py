"""Each feed's spelling of a player must normalize to the one stored name."""
from __future__ import annotations

import pytest

from app.repositories.players import KNOWN_NAME_NORM_ALIASES, normalize_name

# Each spelling was stored for the same completed match as its canonical name.
CONFIRMED_SPELLINGS = [
    ("Roberto Bautista Agut", ["Roberto Bautista-Agut"]),
    ("Pablo Carreno Busta", ["Pablo Carreño-Busta"]),
    ("Chun Hsin Tseng", ["Chun-Hsin Tseng"]),
    ("Carol Young Suh Lee", ["Carol Young-suh Lee", "Carol Youngsuh Lee"]),
    ("Diego Dedura Palomero", ["Diego Dedura-Palomero", "Diego Dedura"]),
    ("Bu Yunchaokete", ["Yunchaokete Bu"]),
    ("Tomas Barrios Vera", ["Tomas Vera Barrios"]),
    ("Elena-Gabriela Ruse", ["Gabriela Elena Ruse", "Elena Gabriela Ruse"]),
    ("Anouck Vrancken Peeters", ["Peeters Anouck Vrancken"]),
    ("Maria Garcia Cid", ["Cid Maria Garcia"]),
    ("Nicole Fossa Huergo", ["Nicole Huergo Fossa"]),
    ("Karman Kaur Thandi", ["Kaur Karman Thandi"]),
    ("Valentina Mediorreal Arias", ["Arias Valentina Mediorreal"]),
    ("Daniel Merida Aguilar", ["Daniel Merida"]),
    ("Guiomar Maristany Zuleta De Reales", ["Guiomar Maristany"]),
    ("Irene Burillo Escorihuela", ["Irene Burillo"]),
    ("Tiantsoa Sarah Rakotomanga Rajaonah", ["Tiantsoa Rakotomanga Rajaonah"]),
    ("Maria Lourdes Carle", ["Maria Carle"]),
    ("Miriam Bianca Bulgaru", ["Miriam Bulgaru"]),
    ("Nicolas Villalon", ["Nicolas Villalon Valdes"]),
    ("Daniel Salazar", ["Daniel Salazar Martinez"]),
    ("Carlota Lujan", ["Carlota Lujan Jecalo"]),
    ("Sara Saito", ["Sarah Saito"]),
    ("Yaroslava Bartashevich", ["Yara Bartashevich"]),
    ("Nadiia\xa0Kolb", ["Nadiya Kolb"]),
]


@pytest.mark.parametrize(
    ("canonical", "spelling"),
    [(canonical, spelling) for canonical, spellings in CONFIRMED_SPELLINGS for spelling in spellings],
)
def test_a_confirmed_spelling_maps_to_the_canonical_player(canonical: str, spelling: str) -> None:
    assert normalize_name(spelling) == normalize_name(canonical)
    assert normalize_name(canonical) not in KNOWN_NAME_NORM_ALIASES


@pytest.mark.parametrize(("one", "other"), [
    ("Juan Manuel Cerundolo", "Francisco Cerundolo"),
    ("Zhizhen Zhang", "Ying Zhang"),
    ("Xiyu Wang", "Xinyu Wang"),
    ("Liudmila Samsonova", "Laura Samson"),
    ("Xinran Sun", "Yifan Sun"),
    ("Yidi Yang", "Zijiang Yang"),
])
def test_lookalike_names_stay_two_players(one: str, other: str) -> None:
    """livetennis sent one of these for the other's match; they are different people."""
    assert normalize_name(one) != normalize_name(other)


def test_aliases_are_normalized_and_resolve_in_one_step() -> None:
    for alias, canonical in KNOWN_NAME_NORM_ALIASES.items():
        assert alias == " ".join(alias.lower().split())
        # A target that is itself an alias would send its own row's upsert elsewhere.
        assert normalize_name(canonical) == canonical
