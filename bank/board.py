"""The board, as data. No logic lives here.

Territory values were checked two ways: each power's territories add up to its
official starting income (tests/test_board.py), and the minor and neutral values
were compared with the board pictured in the publisher's rulebook.
"""

from typing import NamedTuple, Optional

CENTRAL, ALLIES = "central", "allies"


class Power(NamedTuple):
    id: str
    name: str
    side: str
    start: int      # starting income, which is also the starting treasury
    capital: str    # territory id


# Listed in turn order. The engine relies on that.
POWERS = [
    Power("ah", "Austria-Hungary", CENTRAL, 26, "vienna"),
    Power("ru", "Russian Empire", ALLIES, 25, "moscow"),
    Power("de", "Germany", CENTRAL, 35, "berlin"),
    Power("fr", "France", ALLIES, 24, "paris"),
    Power("gb", "British Empire", ALLIES, 30, "london"),
    Power("oe", "Ottoman Empire", CENTRAL, 16, "constantinople"),
    Power("it", "Italy", ALLIES, 14, "rome"),
    Power("us", "United States", ALLIES, 20, "united-states"),
]
POWER = {p.id: p for p in POWERS}
ORDER = [p.id for p in POWERS]


class Unit(NamedTuple):
    id: str
    name: str
    cost: int
    sea: bool
    from_round: int = 1


UNITS = [
    Unit("infantry", "Infantry", 3, False),
    Unit("artillery", "Artillery", 4, False),
    Unit("fighter", "Fighter", 6, False),
    Unit("tank", "Tank", 6, False, from_round=4),
    Unit("transport", "Transport", 6, True),
    Unit("submarine", "Submarine", 6, True),
    Unit("cruiser", "Cruiser", 9, True),
    Unit("battleship", "Battleship", 12, True),
]
UNIT = {u.id: u for u in UNITS}


class Territory(NamedTuple):
    id: str
    name: str
    value: int
    front: str
    owner: Optional[str] = None     # major power that starts with it
    aligned: Optional[str] = None   # minor power's big-brother power
    mobilizes: bool = False         # minor capital: raises an army when first entered
    base: bool = False              # naval base


# front -> rows of (name, value, tag, flags)
#   tag: a power id        = that power's original territory
#        "+" and power id  = aligned minor's capital
#        "neutral"         = neutral minor's capital
#        "colony"          = a minor power's colony or island (no army to raise)
_FRONTS = {
    "Western Front": [
        ("Belgium", 2, "+fr"), ("Holland", 2, "neutral"), ("Picardy", 2, "fr"),
        ("Lorraine", 2, "fr"), ("Burgundy", 2, "fr"), ("Paris", 6, "fr"),
        ("Brest", 2, "fr", "base"), ("Bordeaux", 2, "fr"), ("Marseilles", 2, "fr", "base"),
        ("Switzerland", 1, "neutral"),
    ],
    "Germany": [
        ("Ruhr", 6, "de"), ("Alsace", 3, "de"), ("Munich", 4, "de"),
        ("Kiel", 2, "de", "base"), ("Hanover", 2, "de"), ("Berlin", 8, "de", "base"),
        ("Silesia", 3, "de"), ("Prussia", 3, "de"),
    ],
    "Austria-Hungary": [
        ("Tyrolia", 4, "ah"), ("Trieste", 4, "ah", "base"), ("Vienna", 6, "ah"),
        ("Bohemia", 3, "ah"), ("Budapest", 6, "ah"), ("Galicia", 3, "ah"),
    ],
    "Eastern Front": [
        ("Poland", 3, "ru"), ("Livonia", 2, "ru"), ("Belarus", 2, "ru"),
        ("Ukraine", 3, "ru"), ("Sevastopol", 3, "ru", "base"), ("Moscow", 6, "ru"),
        ("Karelia", 2, "ru", "base"), ("Finland", 2, "ru"), ("Tatarstan", 1, "ru"),
        ("Kazakhstan", 1, "ru"),
    ],
    "Balkans": [
        ("Serbia", 2, "+ru"), ("Romania", 3, "+ru"), ("Bulgaria", 3, "+oe"),
        ("Albania", 2, "+it"), ("Greece", 2, "neutral"),
    ],
    "Italy & islands": [
        ("Piedmont", 3, "it"), ("Venice", 2, "it"), ("Tuscany", 2, "it"),
        ("Rome", 3, "it", "base"), ("Naples", 2, "it"), ("Sicily", 0, "it"),
        ("Sardinia", 0, "it"), ("Corsica", 0, "fr"),
    ],
    "Ottoman Empire & the East": [
        ("Constantinople", 6, "oe", "base"), ("Smyrna", 2, "oe"), ("Ankara", 3, "oe"),
        ("Mesopotamia", 3, "oe"), ("Syrian Desert", 1, "oe"), ("Trans-Jordan", 1, "oe"),
        ("Arabia", 1, "+gb"), ("Persia", 2, "neutral"), ("Afghanistan", 1, "neutral"),
        ("India", 4, "gb"),
    ],
    "Britain & the Atlantic": [
        ("London", 6, "gb", "base"), ("Wales", 3, "gb", "base"), ("Yorkshire", 2, "gb"),
        ("Scotland", 2, "gb"), ("Ireland", 1, "gb"), ("Canada", 4, "gb"),
        ("United States", 20, "us", "base"),
    ],
    "Scandinavia & Iberia": [
        ("Denmark", 2, "neutral"), ("Norway", 4, "neutral"), ("Sweden", 4, "neutral"),
        ("Portugal", 2, "+fr"), ("Spain", 4, "neutral"), ("Balearic Islands", 0, "colony"),
    ],
    "Africa": [
        ("Morocco", 1, "fr"), ("Spanish Morocco", 1, "colony"), ("Algeria", 1, "fr"),
        ("Tunisia", 1, "fr"), ("Libya", 1, "it"), ("Egypt", 2, "gb"),
        ("Anglo-Egyptian Sudan", 1, "gb"), ("Ethiopia", 1, "neutral"), ("Somaliland", 1, "it"),
        ("French West Africa", 1, "fr"), ("Gold Coast", 1, "gb"), ("Togoland", 1, "de"),
        ("Nigeria", 1, "gb"), ("Kamerun", 1, "de"), ("French Equatorial Africa", 1, "fr"),
        ("Belgian Congo", 1, "colony"), ("British East Africa", 1, "gb"),
        ("German East Africa", 1, "de"), ("Angola", 1, "colony"), ("Rhodesia", 1, "gb"),
        ("Portuguese East Africa", 1, "colony"), ("South West Africa", 1, "de"),
        ("Union of South Africa", 1, "gb"), ("Madagascar", 1, "fr"),
    ],
}


def _build():
    out = []
    for front, rows in _FRONTS.items():
        for name, value, tag, *flags in rows:
            out.append(Territory(
                id=name.lower().replace(" ", "-"),
                name=name,
                value=value,
                front=front,
                owner=tag if tag in POWER else None,
                aligned=tag[1:] if tag.startswith("+") else None,
                mobilizes=tag.startswith("+") or tag == "neutral",
                base="base" in flags,
            ))
    return out


TERRITORIES = _build()
TERRITORY = {t.id: t for t in TERRITORIES}
CAPITAL_OF = {p.capital: p.id for p in POWERS}

# Used only by the optional Russian Revolution rule.
MOSCOW_NEIGHBOURS = ("belarus", "karelia", "livonia", "tatarstan", "ukraine")


def as_json():
    """Everything the browser needs to draw the board."""
    return {
        "powers": [p._asdict() for p in POWERS],
        "units": [u._asdict() for u in UNITS],
        "territories": [t._asdict() for t in TERRITORIES],
    }
