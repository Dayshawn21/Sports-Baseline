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

# Confirmed by shared box scores, one provider id, or TennisAbstract listing the
# matches of both spellings on one page.
CONFIRMED_BY_PROVIDER = [
    ("Yu Hsiou Hsu", ["Yu-Hsiou Hsu"]),
    ("Xin Yu Wang", ["Xinyu Wang"]),
    ("Daniel Elahi Galan", ["Elahi Galan Daniel"]),
    ("James Trotter", ["James Kent Trotter"]),
    ("Conner Huertas Del Pino", ["Connor Huertas Del Pino"]),
    ("Abedallah Shelbayh", ["Abdullah Shelbayh"]),
    ("Murkel Alejandro Dellien Velasco", ["Murkel Dellien"]),
    ("Mitsuki Wei Kang Leong", ["Kang Leong Mitsuki Wei"]),
    ("Matthew William Donald", ["Matthew Donald"]),
    ("Luis Carlos Alvarez", ["Luis Carlos Alvarez Valdes"]),
    ("Javier Barranco Cosano", ["Cosano Javier Barranco"]),
    ("Tai Sach", ["Tai Leonard Sach"]),
    ("Alexandr Binda", ["Alexander Binda"]),
    ("Sergio Callejon Hernando", ["Hernando Sergio Callejon"]),
    ("Irina Camelia Begu", ["Irina-Camelia Begu"]),
    ("Ye Xin Ma", ["Yexin MA"]),
    ("Yeon Woo Ku", ["Yeonwoo Ku"]),
    ("Gabriela Andrea Knutson", ["Gabriela Knutson"]),
    ("Georgia Pedone", ["Giorgia Pedone"]),
    ("Nikita Bilozertsev", ["Nikita Belozertsev"]),
    ("Luis Guto Miguel", ["Luis Augusto Miguel"]),
    ("Digvijaypratap Singh", ["Digvijay Pratap Singh"]),
    ("Maria Aran Teixido Garcia", ["Aran Teixido Garcia"]),
    ("Petr Nesterov", ["Pyotr Nesterov"]),
    ("Sasi Kumar Mukund", ["Sasikumar Mukund", "Mukund Sasikumar"]),
    ("Anna Lena Friedsam", ["Anna-Lena Friedsam"]),
    ("J J Wolf", ["John Jeffrey Wolf", "Jeffrey John Wolf"]),
    ("Rigele Te", ["Te Rigele"]),
    ("Johan Alexander Rodriguez Rodriguez", ["Johan Alexander Rodriguez"]),
    ("Arklon Huertas Del Pino", ["Arklon Huertas Del Pino Cordova", "Arklon Cordova Huertas Del Pino"]),
    ("Pietro Fellin", ["Pietro Orlando Fellin"]),
    ("Thai Son Kwiatkowski", ["Thai-Son Kwiatkowski"]),
    ("En Shuo Liang", ["En-Shuo Liang"]),
    ("Karolina Pliskova", ["Ka. Pliskova"]),
    ("Anca Alexia Todoni", ["Alexia Anca Todoni"]),
    ("Nuria Parrizas Diaz", ["Nuria Parrizas-Diaz"]),
    ("Ylena In Albon", ["Ylena In-Albon"]),
    ("Raluka Serban", ["Raluca Georgiana Serban"]),
    ("Tara Wurth", ["Tara Wuerth"]),
    ("Lucija Ciric Bagaric", ["Lucija Ćirić-Bagarić"]),
    ("Yuriko Miyazaki", ["Lily Yuriko Miyazaki"]),
    ("Juan Carlos Aguilar", ["Manuel Aguilar Juan Carlos"]),
    ("Ariana Geerlings", ["Ariana Geerlings Martinez"]),
    ("Adelina Lachinova", ["Adelina Lacinova"]),
    ("Christopher Oconnell", ["Christopher O'Connell"]),
    ("Inaki Montes De La Torre", ["Inaki Montes-de la Torre"]),
    ("Tung Lin Wu", ["Tung-Lin Wu"]),
    ("Tsung Hao Huang", ["Tsung-Hao Huang"]),
    ("Cedrik Marcel Stebe", ["Cedrik-Marcel Stebe"]),
    ("Soon Woo Kwon", ["Soonwoo Kwon"]),
    ("Pierre Hugues Herbert", ["Pierre-Hugues Herbert"]),
    ("Marc Andrea Huesler", ["Marc-Andrea Huesler"]),
    ("Jia Jing Lu", ["Jia-Jing Lu"]),
    ("Joelle Lilly Sophie Steur", ["Sophie Steur Joelle Lilly"]),
    ("Antonia Vergara Rivera", ["Rivera Antonia Vergara"]),
    ("Yujia Huang", ["Huang Yujia"]),
    ("Loes Ebeling Koning", ["Koning Loes Ebeling"]),
    ("Roberto Cid", ["Roberto Cid Subervi"]),
    ("Olukayode Alafia Damina Ayeni", ["Alafia Ayeni"]),
    ("Albert Ramos", ["Albert Ramos-Vinolas"]),
    ("Jay Dylan Hara Friend", ["Jay Friend"]),
    ("Santiago Fa Rodriguez Taverna", ["Santiago Rodriguez Taverna"]),
    ("Igor Ribeiro Marcondes", ["Igor Marcondes"]),
    ("Khumoun Sultanov", ["Khumoyun Sultanov"]),
    ("San Hui Sin", ["Sanhui Shin"]),
    ("Caroline Uebelhoer", ["Caroline Werner"]),
    ("Joao Vitor Goncalves Ceolin", ["Vitor Ceolin Joao Goncalves"]),
    ("Denys Klok", ["Denis Klok"]),
    ("Tugra Duran", ["Cemil Tugra Duran"]),
    ("Mustapha El Natour", ["El Natour"]),
    ("Peter Makk", ["Makk"]),
    ("Pedro Andre De Almeida Santos", ["Pedro de Almeida Santos"]),
]


@pytest.mark.parametrize(
    ("canonical", "spelling"),
    [(canonical, spelling) for canonical, spellings in CONFIRMED_SPELLINGS + CONFIRMED_BY_PROVIDER for spelling in spellings],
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
    ("Dong Ju Kim", "Eunchae Kim"),
    ("Mingge Xu", "Jiayu Xu"),
    ("Evan Zhu", "Zhaokai Zhu"),
    ("Cleeve Harper", "Patrick Harper"),
    ("Jia-Jing Lu", "Jing-Jing Lu"),
    ("Joaquin Aguilar Cardozo", "Federico Aguilar Cardozo"),
    ("Darian King", "Evan King"),
    ("Brandon Perez", "Benjamin Perez"),
    ("Moyuka Uchijima", "Maiko Uchijima"),
    ("Andrej Martin", "Andres Martin"),
])
def test_lookalike_names_stay_two_players(one: str, other: str) -> None:
    """livetennis sent one of these for the other's match; they are different people."""
    assert normalize_name(one) != normalize_name(other)


@pytest.mark.parametrize(("one", "other"), [
    ("Karolina Pliskova", "Kristyna Pliskova"),
    ("Yuki Naito", "Yuka Naito"),
    ("Nicolas Arseneault", "Mikael Arseneault"),
    ("Alexander Donald", "Matthew Donald"),
    ("Joao Goncalves", "Joao Vitor Goncalves Ceolin"),
    ("Joao Silva", "Joao Dinis Silva"),
])
def test_a_shared_name_part_does_not_merge_players(one: str, other: str) -> None:
    assert normalize_name(one) != normalize_name(other)


def test_aliases_are_normalized_and_resolve_in_one_step() -> None:
    for alias, canonical in KNOWN_NAME_NORM_ALIASES.items():
        assert alias == " ".join(alias.lower().split())
        # A target that is itself an alias would send its own row's upsert elsewhere.
        assert normalize_name(canonical) == canonical
