"""One test per banking rule in the rulebook. Page numbers are the 2023 edition's."""

import unittest

from bank import engine
from bank.board import ORDER, POWER, TERRITORIES
from bank.engine import CONTESTED, RuleError


class Game:
    """A tiny driver so the tests read like a game being played."""

    def __init__(self, **options):
        self.options, self.events = options, []
        self.do("start")

    def do(self, type, **data):
        self.events.append({"type": type, **data})
        try:
            self.s = engine.replay(self.events, self.options)
        except RuleError:
            self.events.pop()
            raise
        return self

    def buy(self, **units):
        return self.do("purchase", power=self.s["active"], round=self.s["round"], units=units)

    def end(self, **extra):
        return self.do("end_turn", power=self.s["active"], round=self.s["round"], **extra)

    def contest(self, t):
        return self.do("contest", territory=t)

    def take(self, t, by):
        return self.do("capture", territory=t, power=by)

    def skip(self):
        """Play the current turn buying nothing."""
        if self.s["phase"] == "purchase":
            self.buy()
        if self.s["round"] == 1 and self.s["active"] == "ah" and self.s["holders"]["serbia"] is None:
            self.contest("serbia")
        return self.end(**({"subs": 0} if engine.raided(self.s, self.s["active"]) else {}))

    def until(self, power, round=None):
        while self.s["active"] != power or (round and self.s["round"] < round):
            self.skip()
        return self

    def cash(self, p):
        return self.s["treasury"][p]

    def income(self, p):
        return engine.production(self.s, p)


class RulesTest(unittest.TestCase):
    def refuses(self, words, fn, *a, **k):
        with self.assertRaises(RuleError) as caught:
            fn(*a, **k)
        self.assertIn(words.lower(), str(caught.exception).lower())


class TurnTest(RulesTest):
    def test_starting_treasury_equals_starting_income_p9(self):
        g = Game()
        self.assertEqual(g.s["treasury"], {p: POWER[p].start for p in ORDER})
        self.assertEqual((g.s["active"], g.s["round"], g.s["phase"]), ("ah", 1, "purchase"))

    def test_buying_costs_money_and_income_arrives_at_the_end_p14_p23(self):
        g = Game().buy(infantry=6, artillery=2)
        self.assertEqual(g.cash("ah"), 0)
        g.contest("serbia").end()
        self.assertEqual(g.cash("ah"), 26)
        self.assertEqual(g.s["active"], "ru")

    def test_unspent_money_carries_over_p14(self):
        g = Game().buy(infantry=1).contest("serbia").end()
        self.assertEqual(g.cash("ah"), 23 + 26)

    def test_cannot_overspend(self):
        g = Game()
        self.refuses("costs 27", g.buy, infantry=9)
        self.assertEqual(g.cash("ah"), 26)

    def test_rejects_nonsense_orders(self):
        g = Game()
        for bad in ({"infantry": -1}, {"infantry": 1.5}, {"infantry": True}, {"infantry": "2"}):
            self.refuses("whole number", g.buy, **bad)
        self.refuses("doesn't sell", g.buy, zeppelin=1)

    def test_one_order_per_turn_p14(self):
        g = Game().buy(infantry=1)
        self.refuses("already placed", g.buy, infantry=1)

    def test_tanks_from_round_four_p14(self):
        g = Game().until("de", 3)
        self.refuses("before round 4", g.buy, tank=1)
        g.until("de", 4).buy(tank=1)
        self.assertEqual(g.s["pending"], {"tank": 1})

    def test_austria_must_attack_serbia_first_turn_p12(self):
        g = Game().buy()
        self.refuses("serbia", g.end)

    def test_order_of_play_and_rounds_p14(self):
        g, seen = Game(), []
        for _ in range(9):
            seen.append((g.s["round"], g.s["active"]))
            g.skip()
        self.assertEqual(seen, [(1, p) for p in ORDER] + [(2, "ah")])

    def test_a_double_tap_cannot_end_the_next_players_turn(self):
        g = Game().buy().contest("serbia").end()
        self.refuses("moved on", g.do, "end_turn", power="ah", round=1)


class ShipTest(RulesTest):
    def test_ships_can_be_refunded_p23(self):
        g = Game().until("de").buy(cruiser=2, infantry=1).end(refund={"cruiser": 1})
        self.assertEqual(g.cash("de"), 35 - 21 + 9 + 35)

    def test_only_ships_bought_this_turn_can_be_refunded(self):
        g = Game().until("de").buy(cruiser=1, infantry=1)
        self.refuses("only ships", g.end, refund={"infantry": 1})
        self.refuses("whole number", g.end, refund={"cruiser": 2})

    def test_ships_refund_themselves_without_a_base_held_all_turn_p23(self):
        g = Game().until("ru").take("trieste", "it").until("ah", 2).buy(submarine=2)
        self.assertEqual(engine.launch_bases(g.s), [])
        before = g.cash("ah")
        g.end()
        self.assertEqual(g.cash("ah"), before + 12 + 22)

    def test_a_contested_base_still_launches_p11(self):
        g = Game().until("ru").contest("trieste").until("ah", 2)
        self.assertEqual(engine.launch_bases(g.s), ["trieste"])

    def test_a_base_retaken_this_turn_is_too_late_p23(self):
        g = Game().until("ru").take("trieste", "it").until("ah", 2).take("trieste", "ah")
        self.assertEqual(engine.launch_bases(g.s), [])


class TerritoryTest(RulesTest):
    def test_contested_land_pays_nobody_p15(self):
        g = Game().until("de").contest("poland")
        self.assertEqual((g.income("ru"), g.income("de")), (22, 35))
        g.take("poland", "de")
        self.assertEqual((g.income("ru"), g.income("de")), (22, 38))

    def test_income_uses_the_map_at_collection_time_p23(self):
        g = Game().until("de").buy().take("poland", "de").end()
        self.assertEqual(g.cash("de"), 35 + 38)

    def test_enemy_entering_a_minor_makes_it_mobilize_p12(self):
        g = Game().contest("serbia")
        self.assertIn("3 infantry, 1 artillery", g.s["lines"][-1]["text"])
        self.assertEqual(g.income("ru"), 25)

    def test_friendly_minor_joins_its_aligned_power_whoever_enters_p12(self):
        g = Game().until("gb").take("belgium", "gb")
        self.assertEqual(g.s["holders"]["belgium"], "fr")
        self.assertEqual((g.income("fr"), g.income("gb")), (26, 30))

    def test_aligned_minor_lost_then_retaken_goes_to_the_captor(self):
        """Official clarification: only original territories can be liberated."""
        g = Game().take("serbia", "ah").until("it").take("serbia", "it")
        self.assertEqual(g.s["holders"]["serbia"], "it")

    def test_colonies_of_minors_go_to_whoever_enters_p12(self):
        g = Game().until("gb")
        self.refuses("nobody defends", g.contest, "belgian-congo")
        g.take("belgian-congo", "gb")
        self.assertEqual(g.income("gb"), 31)

    def test_liberated_land_returns_to_its_owner_p19(self):
        g = Game().until("de").take("lorraine", "de").until("gb").take("lorraine", "gb")
        self.assertEqual(g.s["holders"]["lorraine"], "fr")
        self.assertEqual((g.income("fr"), g.income("gb")), (24, 30))

    def test_allies_cannot_capture_from_each_other(self):
        g = Game()
        self.refuses("ally", g.take, "berlin", "ah")
        self.refuses("already controls", g.take, "vienna", "ah")

    def test_no_survivors_p19(self):
        g = Game().contest("poland").contest("belgium").contest("holland")
        for t, holder in (("poland", "ru"), ("belgium", "fr"), ("holland", None)):
            g.do("vacate", territory=t)
            self.assertEqual(g.s["holders"][t], holder)
        self.refuses("nobody defends", g.contest, "holland")   # it only raises an army once
        g.take("holland", "gb")
        self.assertEqual(g.income("gb"), 32)

    def test_shift_records_who_gained_and_lost(self):
        g = Game().until("de").take("poland", "de")
        self.assertEqual(g.s["lines"][-1]["shift"], {"ru": -3, "de": 3})


class CapitalTest(RulesTest):
    def test_captor_takes_the_whole_treasury_p19(self):
        g = Game().until("de").buy().contest("paris")
        self.assertEqual((g.cash("fr"), g.income("fr")), (24, 18))      # contested: no loot yet
        g.take("paris", "de")
        self.assertEqual((g.cash("fr"), g.cash("de")), (0, 35 + 24))
        self.assertEqual(g.income("de"), 41)

    def test_no_buying_or_income_while_capital_is_lost_p19(self):
        g = Game().until("de").take("paris", "de").until("fr")
        self.assertEqual(g.s["phase"], "operations")
        self.refuses("capital is lost", g.buy, infantry=1)
        g.end()
        self.assertEqual(g.cash("fr"), 0)
        self.assertGreater(g.income("fr"), 0)

    def test_contested_capital_still_buys_and_collects_p23(self):
        g = Game().until("de").contest("paris").until("fr").buy(infantry=8).end()
        self.assertEqual(g.cash("fr"), 18)

    def test_units_on_order_are_refunded_into_the_loot_p19(self):
        g = Game().until("fr").buy(infantry=5).take("paris", "de")
        self.assertEqual(g.cash("de"), 35 + 35 + 24)        # unspent 9 plus refunded 15
        self.assertEqual(g.s["pending"], {})
        g.end()
        self.assertEqual(g.cash("fr"), 0)

    def test_liberating_a_capital_p19(self):
        g = Game().until("de").take("paris", "de").take("lorraine", "de").until("gb")
        g.take("lorraine", "gb")
        self.assertEqual(g.s["holders"]["lorraine"], "gb")  # France has no capital, so Britain keeps it
        german_cash = g.cash("de")
        g.contest("paris").take("paris", "gb")
        self.assertEqual(g.s["holders"]["paris"], "fr")
        self.assertEqual(g.s["holders"]["lorraine"], "fr")  # and now hands it back
        self.assertEqual(g.cash("de"), german_cash)         # Germany surrenders nothing
        g.until("fr").buy().end()
        self.assertEqual(g.cash("fr"), 24)

    def test_capital_stays_lost_while_contested_p19(self):
        g = Game().until("de").take("paris", "de").until("gb").contest("paris")
        self.assertTrue(g.s["capital_lost"]["fr"])
        g.until("fr").end()
        self.assertEqual(g.cash("fr"), 0)

    def test_loot_is_collected_even_if_your_own_capital_is_lost_p19(self):
        g = Game().until("de").take("paris", "de").until("gb").take("berlin", "fr")
        self.assertGreater(g.cash("fr"), 0)
        self.assertEqual(g.cash("de"), 0)


class IncomeShownTest(RulesTest):
    def test_the_screen_shows_what_would_really_be_paid(self):
        g = Game().until("de").take("paris", "de")
        v = engine.view(g.s)
        self.assertEqual((v["income"]["fr"], v["income"]["de"]), (0, 41))
        self.assertEqual(v["sides"], {"central": 26 + 41 + 16, "allies": 25 + 30 + 14 + 20})


class SubmarineTest(RulesTest):
    def test_only_after_declaration_and_only_britain_and_america_p23(self):
        g = Game().until("gb")
        self.assertFalse(engine.raided(g.s, "gb"))
        g.do("declare_usw")
        self.assertTrue(engine.raided(g.s, "gb"))
        self.assertFalse(engine.raided(g.s, "fr"))
        self.refuses("already declared", g.do, "declare_usw")

    def test_ones_and_twos_cost_one_each_p23(self):
        g = Game().do("declare_usw").until("gb").buy()
        self.refuses("german submarines", g.end)
        g.end(subs=5, rolls=[1, 2, 3, 6, 2])
        self.assertEqual(g.cash("gb"), 30 + 27)

    def test_table_dice_can_be_typed_in(self):
        g = Game().do("declare_usw").until("gb").buy()
        self.refuses("hits", g.end, subs=2, hits=3)
        g.end(subs=2, hits=1)
        self.assertEqual(g.cash("gb"), 30 + 29)

    def test_dice_must_match_the_submarines(self):
        g = Game().do("declare_usw").until("gb").buy()
        self.refuses("dice", g.end, subs=2, rolls=[1])
        self.refuses("dice", g.end, subs=1, rolls=[7])

    def test_income_never_goes_below_zero_p23(self):
        g = Game().do("declare_usw").until("gb").buy()
        for t in TERRITORIES:
            if t.owner == "gb" and t.id != "ireland":
                g.do("set_holder", territory=t.id, holder=CONTESTED)
        g.end(subs=4, rolls=[1, 1, 1, 1])
        self.assertEqual(g.cash("gb"), 30)


class AmericaTest(RulesTest):
    def test_enters_at_the_start_of_its_fourth_turn_p12(self):
        g = Game().until("us", 3)
        self.assertFalse(g.s["us_at_war"])
        g.until("us", 4)
        self.assertTrue(g.s["us_at_war"])

    def test_enters_early_if_submarines_cost_it_income_p12(self):
        g = Game().do("declare_usw").until("us").buy()
        self.assertFalse(Game().do("declare_usw").until("us").buy().end(subs=1, rolls=[5]).s["us_at_war"])
        self.assertTrue(g.end(subs=1, rolls=[2]).s["us_at_war"])

    def test_neutral_america_earns_but_cannot_capture_p12(self):
        g = Game().until("us").buy()
        self.refuses("neutral", g.take, "holland", "us")
        g.do("us_enters").take("holland", "us").end()
        self.assertEqual(g.cash("us"), 20 + 22)


class VictoryTest(RulesTest):
    def test_central_powers_win_after_the_american_turn_p23(self):
        g = Game().until("de").take("paris", "de").take("rome", "ah").until("us")
        self.assertIsNone(g.s["winner"])
        g.skip()
        self.assertEqual(g.s["winner"], "central")
        self.refuses("war is over", g.do, "declare_usw")

    def test_central_powers_need_paris_or_london(self):
        g = Game().until("de").take("moscow", "de").take("rome", "ah").until("us").skip()
        self.assertIsNone(g.s["winner"])

    def test_allies_win_after_the_ottoman_turn_with_berlin_p23(self):
        g = Game().until("fr").take("berlin", "fr").take("vienna", "it").until("oe")
        self.assertIsNone(g.s["winner"])
        self.assertEqual(g.skip().s["winner"], "allies")
        g = Game().until("fr").take("constantinople", "fr").take("vienna", "it").until("it")
        self.assertIsNone(g.s["winner"])

    def test_a_contested_capital_does_not_count(self):
        g = Game().until("de").take("paris", "de").take("rome", "ah").until("gb").contest("paris")
        self.assertIsNone(g.until("us").skip().s["winner"])


class RevolutionTest(RulesTest):
    def collapse(self, round=4, **options):
        g = Game(**(options or {"revolution": True})).until("de", round - 1)
        for t in ("livonia", "belarus", "ukraine", "poland"):
            g.take(t, "de")
        return g

    def test_offered_at_the_end_of_a_russian_turn_from_round_four_p13(self):
        g = self.collapse().until("ru", 4)
        self.assertEqual(g.s["russia"], "in")
        self.assertEqual(g.skip().s["russia"], "offered")
        self.refuses("armistice", g.buy)

    def test_not_before_round_four_and_only_if_the_option_is_on(self):
        self.assertEqual(self.collapse(round=2).until("ru", 3).skip().s["russia"], "in")
        self.assertEqual(self.collapse(revolution=False).until("ru", 4).skip().s["russia"], "in")

    def test_needs_a_fourth_russian_territory_p13(self):
        g = Game(revolution=True).until("de", 3)
        for t in ("livonia", "belarus", "ukraine"):
            g.take(t, "de")
        self.assertFalse(engine.revolution_watch(g.s)["other"])
        g.contest("karelia")
        self.assertTrue(engine.revolution_watch(g.s)["other"])

    def test_declined_means_it_never_comes_back_p13(self):
        g = self.collapse().until("ru", 4).skip().do("armistice", accept=False)
        self.assertEqual(g.until("ru", 5).skip().s["russia"], "declined")

    def test_accepted_p13(self):
        g = self.collapse().take("romania", "ru").contest("finland").until("ru", 4).skip()
        g.do("armistice", accept=True)
        self.assertIsNone(g.s["holders"]["romania"])            # gives up non-original land
        self.refuses("armistice", g.contest, "moscow")          # remaining land is off limits
        self.refuses("armistice", g.take, "finland", "de")      # shared land too
        g.until("fr").take("poland", "fr")                      # lost land has no owner to return to
        self.assertEqual(g.s["holders"]["poland"], "fr")
        g.until("ah", 5).skip()
        self.assertEqual(g.s["active"], "de")                   # Russia no longer gets a turn

    def test_serbia_turns_neutral_p13(self):
        g = self.collapse().until("ru", 4).skip().do("armistice", accept=True)
        g.until("it").take("romania", "it")
        self.assertEqual(g.s["holders"]["romania"], "it")       # would have gone to Russia before


class LedgerTest(RulesTest):
    def test_undo_cancels_the_latest_entry_and_can_repeat(self):
        g = Game().buy(infantry=2).contest("serbia")
        g.do("undo")
        self.assertIsNone(g.s["holders"]["serbia"])
        self.assertEqual(g.cash("ah"), 20)
        g.do("undo")
        self.assertEqual((g.cash("ah"), g.s["phase"]), (26, "purchase"))

    def test_undo_restores_a_plundered_treasury(self):
        g = Game().until("de").take("paris", "de").do("undo")
        self.assertEqual((g.cash("fr"), g.cash("de")), (24, 35))
        self.assertFalse(g.s["capital_lost"]["fr"])

    def test_corrections_need_a_reason_and_cannot_overdraw(self):
        g = Game()
        self.refuses("reason", g.do, "adjust", power="ah", amount=2, note=" ")
        self.refuses("only has", g.do, "adjust", power="ah", amount=-27, note="x")
        self.assertEqual(g.do("adjust", power="ah", amount=-6, note="miscounted").cash("ah"), 20)

    def test_map_correction_moves_no_money(self):
        g = Game().do("set_holder", territory="paris", holder="de")
        self.assertEqual((g.cash("fr"), g.cash("de")), (24, 35))
        self.assertTrue(g.s["capital_lost"]["fr"])

    def test_every_balance_is_the_sum_of_its_lines(self):
        """Double-entry in spirit: play a messy game, then audit the ledger from scratch."""
        g = (Game().buy(infantry=5).take("serbia", "ah").end().skip().buy(cruiser=1, infantry=3)
             .take("paris", "de").end(refund={"cruiser": 1}).do("declare_usw").end()
             .buy(infantry=2).take("paris", "gb").end(subs=3, rolls=[1, 2, 5]))
        for p in ORDER:
            lines = [x for x in g.s["lines"] if x["power"] == p]
            self.assertEqual(sum(x["delta"] for x in lines), g.cash(p))
            running = 0
            for x in lines:
                running += x["delta"]
                self.assertEqual(x["balance"], running)


if __name__ == "__main__":
    unittest.main()
