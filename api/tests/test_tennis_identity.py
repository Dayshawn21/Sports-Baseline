"""Rules that decide whether a feed match names the wrong real player."""
from __future__ import annotations

import pytest

from app.core.tennis_identity import Identity, IdentityBook, is_spelling_variant


def _book(*people: Identity) -> IdentityBook:
    return IdentityBook({person.name_norm: person for person in people})


ZHIZHEN = Identity("zhizhen zhang", 445, atp=140, wta=0)
YING = Identity("ying zhang", 2945, atp=0, wta=2)
SINNER = Identity("jannik sinner", 7, atp=200, wta=0)


@pytest.mark.parametrize("one, other", [
    ("cosano javier barranco", "javier barranco cosano"),
    ("murkel dellien", "murkel alejandro dellien velasco"),
    ("makk", "peter makk"),
    ("jan-lennard struff", "jan lennard struff"),
])
def test_word_order_and_missing_names_are_spelling(one: str, other: str) -> None:
    assert is_spelling_variant(one, other)


@pytest.mark.parametrize("one, other", [
    ("evan king", "darian king"),
    ("jing-jing lu", "jia-jing lu"),
    ("yifan sun", "xinran sun"),
])
def test_two_people_who_share_a_surname_are_not_spelling(one: str, other: str) -> None:
    assert not is_spelling_variant(one, other)


def test_an_id_held_by_another_person_is_doubtful() -> None:
    doubt = _book(ZHIZHEN, YING, SINNER).doubt(("ying zhang", 445), ("jannik sinner", 7))
    assert doubt == "ying zhang arrived with the provider id of zhizhen zhang"


def test_an_id_held_under_another_spelling_is_not() -> None:
    book = _book(Identity("murkel dellien", 90, atp=3, wta=0), SINNER)
    assert book.doubt(("murkel alejandro dellien velasco", 90), ("jannik sinner", 7)) is None


def test_an_id_seen_earlier_in_the_run_counts() -> None:
    book = _book()
    book.remember("darian king", 1396)
    assert book.doubt(("evan king", 1396), ("someone new", None)) is not None


def test_players_from_different_circuits_are_doubtful_on_either_side() -> None:
    book = _book(YING, SINNER)
    expected = "ying zhang and jannik sinner play on different circuits"
    assert book.doubt(("ying zhang", 2945), ("jannik sinner", 7)) == expected
    assert book.doubt(("jannik sinner", 7), ("ying zhang", 2945)) is not None


def test_one_result_or_a_mixed_record_does_not_set_a_circuit() -> None:
    once = Identity("new player", None, atp=0, wta=1)
    mixed = Identity("mixed player", None, atp=2, wta=5)
    assert _book(once, SINNER).doubt(("new player", None), ("jannik sinner", 7)) is None
    assert _book(mixed, SINNER).doubt(("mixed player", None), ("jannik sinner", 7)) is None


@pytest.mark.parametrize("name", ["andres martin", "jiayu xu"])
def test_a_reviewed_name_is_always_doubtful(name: str) -> None:
    assert _book().doubt(("someone new", None), (name, 6151)) == f"{name} is on the reviewed list of mixed-up names"


def test_an_ordinary_match_and_unknown_players_pass() -> None:
    assert _book(ZHIZHEN, SINNER).doubt(("zhizhen zhang", 445), ("jannik sinner", 7)) is None
    assert _book().doubt(("someone new", 1), ("someone else", 2)) is None
