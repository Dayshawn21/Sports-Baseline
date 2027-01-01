"""One normalized name per tennis player, whichever feed spelled it."""
from __future__ import annotations

import unicodedata

# Spelling variants that must collapse onto one canonical player.
#
# `players.name_norm` is UNIQUE and upsert_player conflicts on it, so an
# unmapped variant forks the player and splits their ELO and rolling stats.
# Every entry below was confirmed against the players table, not guessed —
# `python -m app.ingest.livetennis --dry-run` reports candidates for new ones.
KNOWN_NAME_NORM_ALIASES = {
    "catherine mcnally": "caty mcnally",
    # TennisAbstract ELO page drops hyphens
    "jan lennard struff": "jan-lennard struff",
    "elena gabriela ruse": "elena-gabriela ruse",
    "felix auger aliassime": "felix auger-aliassime",
    "martin damm": "martin damm jr",
    # livetennisapi — reordered name parts
    "constantin kouzmine bittoun": "constantin bittoun kouzmine",
    "daniel adolfo vallejo": "adolfo daniel vallejo",
    "guiomar zuleta de reales maristany": "guiomar maristany zuleta de reales",
    "josef schwaerzler joel": "joel schwaerzler",
    "marina ribera bassols": "marina bassols ribera",
    "mendez rodrigo pacheco": "rodrigo pacheco mendez",
    # livetennisapi — extra or dropped middle names
    "coleman chak lam wong": "coleman wong",
    # livetennisapi — abbreviated first name (each surname is unique in players)
    "d. lajovic": "dusan lajovic",
    "v. kopriva": "vit kopriva",
    # livetennisapi — transliteration and umlaut spellings
    "anastasiia sobolieva": "anastasiya soboleva",
    "jasmin ortenzi": "jazmin ortenzi",
    "marvin moeller": "marvin moller",  # Möller
    # Stored for the same completed matches by Sofascore and livetennis. Each maps
    # to the spelling TennisAbstract's Elo feed writes to, where it has one.
    # Hyphens
    "carol young-suh lee": "carol young suh lee",
    "carol youngsuh lee": "carol young suh lee",
    "chun-hsin tseng": "chun hsin tseng",
    "diego dedura-palomero": "diego dedura palomero",
    "pablo carreno-busta": "pablo carreno busta",
    "roberto bautista-agut": "roberto bautista agut",
    # Reordered name parts
    "arias valentina mediorreal": "valentina mediorreal arias",
    "cid maria garcia": "maria garcia cid",
    "gabriela elena ruse": "elena-gabriela ruse",
    "kaur karman thandi": "karman kaur thandi",
    "nicole huergo fossa": "nicole fossa huergo",
    "peeters anouck vrancken": "anouck vrancken peeters",
    "tomas vera barrios": "tomas barrios vera",
    "yunchaokete bu": "bu yunchaokete",
    # Extra or dropped names
    "carlota lujan jecalo": "carlota lujan",
    "daniel merida": "daniel merida aguilar",
    "daniel salazar martinez": "daniel salazar",
    "diego dedura": "diego dedura palomero",
    "guiomar maristany": "guiomar maristany zuleta de reales",
    "irene burillo": "irene burillo escorihuela",
    "maria carle": "maria lourdes carle",
    "miriam bulgaru": "miriam bianca bulgaru",
    "nicolas villalon valdes": "nicolas villalon",
    "tiantsoa rakotomanga rajaonah": "tiantsoa sarah rakotomanga rajaonah",
    # First-name spellings
    "nadiya kolb": "nadiia kolb",
    "sarah saito": "sara saito",
    "yara bartashevich": "yaroslava bartashevich",
    # Found by the second review, each confirmed by box scores, provider ids or
    # TennisAbstract's own match list. Hyphens
    "anna-lena friedsam": "anna lena friedsam",
    "cedrik-marcel stebe": "cedrik marcel stebe",
    "en-shuo liang": "en shuo liang",
    "inaki montes-de la torre": "inaki montes de la torre",
    "irina-camelia begu": "irina camelia begu",
    "jia-jing lu": "jia jing lu",
    "lucija ciric-bagaric": "lucija ciric bagaric",
    "marc-andrea huesler": "marc andrea huesler",
    "nuria parrizas-diaz": "nuria parrizas diaz",
    "pierre-hugues herbert": "pierre hugues herbert",
    "thai-son kwiatkowski": "thai son kwiatkowski",
    "tsung-hao huang": "tsung hao huang",
    "tung-lin wu": "tung lin wu",
    "ylena in-albon": "ylena in albon",
    "yu-hsiou hsu": "yu hsiou hsu",
    # Reordered name parts
    "alexia anca todoni": "anca alexia todoni",
    "cosano javier barranco": "javier barranco cosano",
    "elahi galan daniel": "daniel elahi galan",
    "hernando sergio callejon": "sergio callejon hernando",
    "huang yujia": "yujia huang",
    "kang leong mitsuki wei": "mitsuki wei kang leong",
    "koning loes ebeling": "loes ebeling koning",
    "rivera antonia vergara": "antonia vergara rivera",
    "sophie steur joelle lilly": "joelle lilly sophie steur",
    "te rigele": "rigele te",
    "vitor ceolin joao goncalves": "joao vitor goncalves ceolin",
    # Extra or dropped names
    "alafia ayeni": "olukayode alafia damina ayeni",
    "albert ramos-vinolas": "albert ramos",
    "aran teixido garcia": "maria aran teixido garcia",
    "ariana geerlings martinez": "ariana geerlings",
    "arklon cordova huertas del pino": "arklon huertas del pino",
    "arklon huertas del pino cordova": "arklon huertas del pino",
    "cemil tugra duran": "tugra duran",
    "el natour": "mustapha el natour",
    "gabriela knutson": "gabriela andrea knutson",
    "igor marcondes": "igor ribeiro marcondes",
    "james kent trotter": "james trotter",
    "jay friend": "jay dylan hara friend",
    "lily yuriko miyazaki": "yuriko miyazaki",
    "luis carlos alvarez valdes": "luis carlos alvarez",
    "makk": "peter makk",
    "manuel aguilar juan carlos": "juan carlos aguilar",
    "matthew donald": "matthew william donald",
    "murkel dellien": "murkel alejandro dellien velasco",
    "pedro de almeida santos": "pedro andre de almeida santos",
    "pietro orlando fellin": "pietro fellin",
    "roberto cid subervi": "roberto cid",
    "santiago rodriguez taverna": "santiago fa rodriguez taverna",
    "tai leonard sach": "tai sach",
    # Other first names and transliterations
    "abdullah shelbayh": "abedallah shelbayh",
    "adelina lacinova": "adelina lachinova",
    "alexander binda": "alexandr binda",
    "caroline werner": "caroline uebelhoer",
    "christopher o'connell": "christopher oconnell",
    "connor huertas del pino": "conner huertas del pino",
    "denis klok": "denys klok",
    "digvijay pratap singh": "digvijaypratap singh",
    "giorgia pedone": "georgia pedone",
    "jeffrey john wolf": "j j wolf",
    "johan alexander rodriguez": "johan alexander rodriguez rodriguez",
    "john jeffrey wolf": "j j wolf",
    "ka. pliskova": "karolina pliskova",
    "khumoyun sultanov": "khumoun sultanov",
    "luis augusto miguel": "luis guto miguel",
    "mukund sasikumar": "sasi kumar mukund",
    "nikita belozertsev": "nikita bilozertsev",
    "pyotr nesterov": "petr nesterov",
    "raluca georgiana serban": "raluka serban",
    "sanhui shin": "san hui sin",
    "sasikumar mukund": "sasi kumar mukund",
    "soonwoo kwon": "soon woo kwon",
    "tara wuerth": "tara wurth",
    "xinyu wang": "xin yu wang",
    "yeonwoo ku": "yeon woo ku",
    "yexin ma": "ye xin ma",
}


def normalize_name(name: str) -> str:
    """Lowercase, strip accents, collapse whitespace (including non-breaking spaces)."""
    name = name.replace("\xa0", " ")  # non-breaking space → regular space
    nfkd = unicodedata.normalize("NFKD", name)
    ascii_ = nfkd.encode("ascii", "ignore").decode("ascii")
    norm = " ".join(ascii_.lower().split())
    return KNOWN_NAME_NORM_ALIASES.get(norm, norm)
