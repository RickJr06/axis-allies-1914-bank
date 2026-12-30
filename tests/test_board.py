"""If one territory value is mistyped, a whole game's money is wrong. These catch that."""

import unittest

from bank import engine
from bank.board import ORDER, POWERS, TERRITORIES, TERRITORY, UNIT


class BoardTest(unittest.TestCase):
    def test_territories_add_up_to_official_starting_income(self):
        official = {"ah": 26, "ru": 25, "de": 35, "fr": 24, "gb": 30, "oe": 16, "it": 14, "us": 20}
        state = engine.new_state()
        for p in POWERS:
            self.assertEqual(p.start, official[p.id])
            self.assertEqual(engine.production(state, p.id), official[p.id], p.name)

    def test_turn_order(self):
        self.assertEqual(ORDER, ["ah", "ru", "de", "fr", "gb", "oe", "it", "us"])

    def test_unit_prices(self):
        self.assertEqual({u: UNIT[u].cost for u in UNIT}, {
            "infantry": 3, "artillery": 4, "fighter": 6, "tank": 6,
            "transport": 6, "submarine": 6, "cruiser": 9, "battleship": 12})

    def test_ids_are_unique_and_capitals_exist(self):
        self.assertEqual(len(TERRITORY), len(TERRITORIES))
        self.assertEqual(len(TERRITORIES), 94)
        for p in POWERS:
            self.assertEqual(TERRITORY[p.capital].owner, p.id)

    def test_minor_alignments_match_the_printed_emblems(self):
        self.assertEqual({t.name: t.aligned for t in TERRITORIES if t.aligned}, {
            "Belgium": "fr", "Portugal": "fr", "Serbia": "ru", "Romania": "ru",
            "Bulgaria": "oe", "Albania": "it", "Arabia": "gb"})

    def test_minor_and_neutral_values(self):
        self.assertEqual({t.name: t.value for t in TERRITORIES if not t.owner}, {
            "Belgium": 2, "Holland": 2, "Switzerland": 1, "Serbia": 2, "Romania": 3,
            "Bulgaria": 3, "Albania": 2, "Greece": 2, "Arabia": 1, "Persia": 2,
            "Afghanistan": 1, "Denmark": 2, "Norway": 4, "Sweden": 4, "Portugal": 2,
            "Spain": 4, "Balearic Islands": 0, "Spanish Morocco": 1, "Ethiopia": 1,
            "Belgian Congo": 1, "Angola": 1, "Portuguese East Africa": 1})


if __name__ == "__main__":
    unittest.main()
