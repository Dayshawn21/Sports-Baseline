"""Provider team names to ESPN soccer team ids (`sport_teams.team_code`).

Each id lists ESPN's `displayName` first, then the other spellings providers
use: football-data.co.uk (`Man United`, `Nott'm Forest`) and pinnodds. Names
are compared after folding accents, casefolding and collapsing whitespace, so
`Atletico Madrid` finds `Atlético Madrid`. A newly promoted club is added here
when an ingest first counts its name as unmapped.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from app.core.nhl_names import fold_name

TEAM_SPELLINGS: dict[str, tuple[str, ...]] = {
    "6418": ("1. FC Heidenheim 1846", "Heidenheim"),
    "598": ("1. FC Union Berlin", "Union Berlin"),
    "2503": ("AC Ajaccio", "Ajaccio"),
    "103": ("AC Milan", "Milan"),
    "349": ("AFC Bournemouth", "Bournemouth"),
    "172": ("AJ Auxerre", "Auxerre"),
    "96": ("Alavés", "Alaves"),
    "6832": ("Almería", "Almeria"),
    "7868": ("Angers",),
    "2506": ("Arminia Bielefeld", "Bielefeld"),
    "359": ("Arsenal",),
    "174": ("AS Monaco", "Monaco"),
    "104": ("AS Roma", "Roma"),
    "362": ("Aston Villa",),
    "105": ("Atalanta",),
    "93": ("Athletic Club", "Ath Bilbao", "Athletic Bilbao"),
    "1068": ("Atlético Madrid", "Ath Madrid"),
    "83": ("Barcelona",),
    "131": ("Bayer Leverkusen", "Leverkusen"),
    "132": ("Bayern Munich",),
    "107": ("Bologna",),
    "159": ("Bordeaux",),
    "124": ("Borussia Dortmund", "Dortmund"),
    "268": ("Borussia Mönchengladbach", "M'gladbach"),
    "337": ("Brentford",),
    "6997": ("Brest",),
    "331": ("Brighton & Hove Albion", "Brighton"),
    "379": ("Burnley",),
    "2925": ("Cagliari",),
    "85": ("Celta Vigo", "Celta"),
    "363": ("Chelsea",),
    "3171": ("Clermont Foot", "Clermont"),
    "2572": ("Como",),
    "388": ("Coventry City", "Coventry"),
    "4050": ("Cremonese",),
    "384": ("Crystal Palace",),
    "3842": ("Cádiz", "Cadiz"),
    "90": ("Deportivo", "La Coruna", "Deportivo La Coruna"),
    "125": ("Eintracht Frankfurt", "Ein Frankfurt"),
    "3751": ("Elche",),
    "2574": ("Empoli",),
    "88": ("Espanyol", "Espanol"),
    "368": ("Everton",),
    "3841": ("FC Augsburg", "Augsburg"),
    "122": ("FC Cologne", "FC Koln"),
    "109": ("Fiorentina",),
    "4057": ("Frosinone",),
    "370": ("Fulham",),
    "3263": ("Genoa",),
    "2922": ("Getafe",),
    "9812": ("Girona",),
    "3747": ("Granada",),
    "127": ("Hamburg SV", "Hamburg", "Hamburger SV"),
    "119": ("Hellas Verona", "Verona"),
    "129": ("Hertha Berlin", "Hertha"),
    "7884": ("Holstein Kiel",),
    "306": ("Hull City", "Hull"),
    "110": ("Internazionale", "Inter"),
    "373": ("Ipswich Town", "Ipswich"),
    "111": ("Juventus",),
    "98": ("Las Palmas",),
    "112": ("Lazio",),
    "3236": ("Le Havre AC", "Le Havre"),
    "2697": ("Le Mans",),
    "113": ("Lecce",),
    "357": ("Leeds United", "Leeds"),
    "17534": ("Leganés", "Leganes"),
    "375": ("Leicester City", "Leicester"),
    "175": ("Lens",),
    "1538": ("Levante",),
    "166": ("Lille",),
    "364": ("Liverpool",),
    "273": ("Lorient",),
    "301": ("Luton Town", "Luton"),
    "167": ("Lyon",),
    "2950": ("Mainz", "Mainz 05"),
    "84": ("Mallorca",),
    "382": ("Manchester City", "Man City"),
    "360": ("Manchester United", "Man United"),
    "176": ("Marseille",),
    "177": ("Metz",),
    "274": ("Montpellier",),
    "4007": ("Monza",),
    "99": ("Málaga", "Malaga"),
    "165": ("Nantes",),
    "114": ("Napoli",),
    "361": ("Newcastle United", "Newcastle"),
    "2502": ("Nice",),
    "381": ("Norwich City", "Norwich"),
    "393": ("Nottingham Forest", "Nott'm Forest"),
    "97": ("Osasuna",),
    "6851": ("Paris FC",),
    "160": ("Paris Saint-Germain", "Paris SG"),
    "115": ("Parma",),
    "3956": ("Pisa",),
    "87": ("Racing Santander", "Santander"),
    "101": ("Rayo Vallecano", "Vallecano"),
    "11420": ("RB Leipzig",),
    "244": ("Real Betis", "Betis"),
    "86": ("Real Madrid",),
    "92": ("Real Oviedo", "Oviedo"),
    "89": ("Real Sociedad", "Sociedad"),
    "95": ("Real Valladolid", "Valladolid"),
    "178": ("Saint-Étienne", "St Etienne"),
    "3240": ("Salernitana",),
    "2734": ("Sampdoria",),
    "3997": ("Sassuolo",),
    "126": ("SC Freiburg", "Freiburg"),
    "3307": ("SC Paderborn 07", "Paderborn"),
    "133": ("Schalke 04",),
    "243": ("Sevilla",),
    "398": ("Sheffield United",),
    "376": ("Southampton",),
    "4056": ("Spezia",),
    "3070": ("SpVgg Greuther Fürth", "Greuther Furth"),
    "270": ("St. Pauli", "St Pauli"),
    "3243": ("Stade de Reims", "Reims"),
    "169": ("Stade Rennais", "Rennes"),
    "180": ("Strasbourg",),
    "366": ("Sunderland",),
    "3812": ("SV Darmstadt 98", "Darmstadt"),
    "10388": ("SV Elversberg", "Elversberg"),
    "239": ("Torino",),
    "367": ("Tottenham Hotspur", "Tottenham"),
    "179": ("Toulouse",),
    "170": ("Troyes",),
    "7911": ("TSG Hoffenheim", "Hoffenheim"),
    "118": ("Udinese",),
    "94": ("Valencia",),
    "17530": ("Venezia",),
    "134": ("VfB Stuttgart", "Stuttgart"),
    "121": ("VfL Bochum", "Bochum"),
    "138": ("VfL Wolfsburg", "Wolfsburg"),
    "102": ("Villarreal",),
    "395": ("Watford",),
    "137": ("Werder Bremen",),
    "371": ("West Ham United", "West Ham"),
    "380": ("Wolverhampton Wanderers", "Wolves"),
}


def _key(name: str) -> str:
    return " ".join(fold_name(name).casefold().split())


def build_lookup(spellings: Mapping[str, Sequence[str]]) -> dict[str, str]:
    """Folded spelling to team id; a spelling claimed by two ids is refused."""
    lookup: dict[str, str] = {}
    for team_id, names in spellings.items():
        for name in names:
            key = _key(name)
            if lookup.setdefault(key, team_id) != team_id:
                raise ValueError(f"spelling {key!r} maps to {lookup[key]} and {team_id}")
    return lookup


_LOOKUP = build_lookup(TEAM_SPELLINGS)


def soccer_team_id(name: object) -> str | None:
    """The ESPN team id for a provider's team name, or None when it is not mapped."""
    if not isinstance(name, str) or not name.strip():
        return None
    return _LOOKUP.get(_key(name))
