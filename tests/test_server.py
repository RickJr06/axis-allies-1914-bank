"""Seats, permissions, and surviving a server that forgets everything."""

import copy
import gzip
import json
import tempfile
import threading
import unittest
import urllib.request
import uuid

import waitress

from bank import engine
from bank.server import WAITRESS, create_app


class Phone:
    """A pretend phone: keeps its own copy of the save, as the real page does."""

    def __init__(self, app):
        self.use(app)
        self.token = self.save = self.sig = self.state = None

    def use(self, app):
        self.http = app.test_client()

    def _take(self, r):
        data = r.get_json(silent=True) or {}
        if "game" in data:
            g = data["game"]
            self.state, self.sig = g["state"], g["sig"]
            old = self.save["events"][:g["from"]] if g["from"] else []
            self.save = {k: g[k] for k in ("code", "created", "options", "players", "rev")}
            self.save["events"] = old + g["events"]
        self.token = data.get("token", self.token)
        self.id = data.get("you", getattr(self, "id", None))
        return r

    def _have(self):
        ev = self.save["events"] if self.save else []
        return f"have={len(ev)}&tail={ev[-1]['id'] if ev else ''}"

    def post(self, path, **data):
        return self._take(self.http.post(path, json=data, headers={"Authorization": f"Bearer {self.token}"}))

    def create(self, name="Ann", **options):
        return self.post("/api/games", name=name, **options)

    def join(self, code, name):
        return self.post(f"/api/games/{code}/join", name=name)

    def undo(self):
        return self.do("undo", entry=self.state["lines"][-1]["ev"])

    def do(self, type, id=None, **data):
        return self.post(f"/api/games/{self.save['code']}/entries?{self._have()}",
                         id=id or str(uuid.uuid4()), type=type, **data)

    def seat(self, power, player):
        return self.post(f"/api/games/{self.save['code']}/seats?{self._have()}", do="seat", power=power, player=player)

    def poll(self):
        return self._take(self.http.get(f"/api/games/{self.save['code']}?rev={self.save['rev']}&{self._have()}"))

    def restore(self):
        return self.post("/api/restore", save=self.save, sig=self.sig)


class ServerTest(unittest.TestCase):
    def app(self, key="k"):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        return create_app(folder.name, key)

    def table(self):
        app = self.app()
        ann, bob = Phone(app), Phone(app)
        ann.create("Ann")
        bob.join(ann.save["code"], "Bob")
        ann.poll()
        return app, ann, bob

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.get_data(as_text=True))
        return r

    # ---- seats and permissions

    def test_seats(self):
        app, ann, bob = self.table()
        self.ok(bob.seat("fr", bob.id))
        self.ok(bob.seat("it", bob.id))
        self.assertEqual(bob.seat("de", bob.id).status_code, 422)       # both sides
        self.assertEqual(bob.seat("de", ann.id).status_code, 403)       # seating someone else
        cy = Phone(app)
        cy.join(ann.save["code"], "Cy")
        self.assertEqual(cy.seat("fr", cy.id).status_code, 422)         # taken
        self.assertEqual(cy.seat("fr", None).status_code, 403)          # can't evict
        self.ok(ann.seat("fr", cy.id))                                  # a banker can move it
        self.assertEqual([p["powers"] for p in ann.save["players"]], [[], ["it"], ["fr"]])

    def test_names(self):
        app, ann, bob = self.table()
        self.assertEqual(Phone(app).join(ann.save["code"], " ANN ").status_code, 422)
        self.assertEqual(Phone(app).join(ann.save["code"], " \n ").status_code, 422)

    def test_the_last_banker_stays(self):
        _, ann, bob = self.table()
        path = f"/api/games/{ann.save['code']}/seats"
        self.assertEqual(ann.post(path, do="remove", player=ann.id).status_code, 422)
        self.assertEqual(bob.post(path, do="banker", player=bob.id, on=True).status_code, 403)
        self.ok(ann.post(path, do="banker", player=bob.id, on=True))
        self.ok(ann.post(path, do="remove", player=ann.id))
        self.assertEqual(ann.do("start").status_code, 403)              # her token is dead
        self.ok(bob.do("start"))

    def test_players_only_run_their_own_powers(self):
        _, ann, bob = self.table()
        bob.seat("ru", bob.id)
        self.assertEqual(bob.do("start").status_code, 403)
        self.ok(ann.do("start"))
        self.assertEqual(bob.do("purchase", power="ah", round=1, units={}).status_code, 403)
        self.assertEqual(bob.do("contest", territory="serbia").status_code, 403)
        self.assertEqual(bob.do("adjust", power="ru", amount=50, note="hi").status_code, 403)
        self.assertEqual(bob.do("declare_usw").status_code, 403)
        self.assertEqual(bob.do("undo", entry=0).status_code, 403)
        for step in (dict(type="purchase", power="ah", round=1, units={"infantry": 2}),
                     dict(type="contest", territory="serbia"), dict(type="end_turn", power="ah", round=1)):
            self.ok(ann.do(**step))
        self.ok(bob.do("purchase", power="ru", round=1, units={"artillery": 1}))
        self.ok(bob.undo())
        self.assertEqual(bob.state["treasury"]["ru"], 25)

    def test_watchers_can_look_but_not_touch(self):
        app, ann, _ = self.table()
        tv = Phone(app)
        r = tv.http.get(f"/api/games/{ann.save['code']}")
        self.ok(r)
        self.assertNotIn(ann.token, r.get_data(as_text=True))
        r = tv.http.post(f"/api/games/{ann.save['code']}/entries", json={"id": "12345678", "type": "start"})
        self.assertEqual(r.status_code, 403)

    def test_a_retried_entry_only_counts_once(self):
        _, ann, _ = self.table()
        ann.do("start")
        for _ in range(3):
            self.ok(ann.do("adjust", id="same-id-123", power="ah", amount=1, note="retry"))
        self.assertEqual(ann.state["treasury"]["ah"], 27)

    def test_undo_never_hits_someone_elses_newer_entry(self):
        _, ann, bob = self.table()
        ann.do("start"); ann.do("adjust", power="ah", amount=1, note="first"); bob.poll()
        ann.post(f"/api/games/{ann.save['code']}/seats", do="banker", player=bob.id, on=True)
        ann.do("adjust", power="de", amount=5, note="second")
        self.assertEqual(bob.undo().status_code, 422)                   # bob still sees "first"
        self.assertEqual(ann.do("undo").status_code, 422)               # must say which one
        bob.poll()
        self.ok(bob.undo())
        self.assertEqual((bob.state["treasury"]["ah"], bob.state["treasury"]["de"]), (27, 35))

    def test_step_by_step_and_full_replay_agree(self):
        """New entries take a shortcut. It has to land exactly where a full replay does."""
        app, ann, _ = self.table()
        ann.do("start"); ann.do("contest", territory="serbia"); ann.do("declare_usw")
        while ann.state["round"] < 3:
            t = {"power": ann.state["active"], "round": ann.state["round"]}
            if ann.state["phase"] == "purchase":
                self.ok(ann.do("purchase", units={"infantry": 1, "submarine": 1}, **t))
            if t["power"] == "de" and ann.state["holders"]["paris"] == "fr":
                self.ok(ann.do("capture", territory="paris", power="de"))
            if t["power"] == "gb" and ann.state["holders"]["paris"] == "de":
                self.ok(ann.do("capture", territory="paris", power="gb"))
                self.ok(ann.undo())
            refund = {"submarine": 1} if ann.state["pending"] else {}
            self.ok(ann.do("end_turn", subs=3, roll=True, refund=refund, **t))
        game = app.store.get(ann.save["code"])
        self.assertEqual(game.state, engine.replay(game.events, game.options))

    def test_big_answers_are_compressed(self):
        _, ann, _ = self.table()
        r = ann.http.get(f"/api/games/{ann.save['code']}", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(r.headers["Content-Encoding"], "gzip")
        self.assertEqual(json.loads(gzip.decompress(r.data))["game"]["code"], ann.save["code"])

    def test_qr_code_is_https_behind_the_proxy(self):
        """Runs the real web server, because that's where the header used to get lost."""
        app, ann, _ = self.table()
        server = waitress.create_server(app, host="127.0.0.1", port=0, **WAITRESS)
        threading.Thread(target=server.run, daemon=True).start()
        self.addCleanup(server.close)
        path = f"/api/games/{ann.save['code']}/qr.svg"
        request = urllib.request.Request(f"http://127.0.0.1:{server.effective_port}{path}",
                                         headers={"Host": "bank.example", "X-Forwarded-Proto": "https"})
        with urllib.request.urlopen(request, timeout=5) as answer:
            got = answer.read()
        self.assertEqual(got, ann.http.get(path, base_url="https://bank.example").data)
        self.assertNotEqual(got, ann.http.get(path, base_url="http://bank.example").data)

    def test_server_rolls_the_submarine_dice(self):
        _, ann, _ = self.table()
        ann.do("start"); ann.do("declare_usw")
        while ann.state["active"] != "gb":
            p, r = ann.state["active"], ann.state["round"]
            ann.do("purchase", power=p, round=r, units={})
            if p == "ah":
                ann.do("contest", territory="serbia")
            self.ok(ann.do("end_turn", power=p, round=r))
        ann.do("purchase", power="gb", round=1, units={})
        self.ok(ann.do("end_turn", power="gb", round=1, subs=6, roll=True))
        rolls = ann.save["events"][-1]["rolls"]
        self.assertEqual(len(rolls), 6)
        self.assertEqual(ann.state["treasury"]["gb"], 60 - sum(r <= 2 for r in rolls))

    # ---- staying in step

    def test_polling(self):
        _, ann, bob = self.table()
        self.assertEqual(ann.poll().status_code, 204)
        ann.do("start")
        r = self.ok(bob.poll())
        self.assertTrue(bob.state["started"])
        self.assertEqual(bob.save, ann.save)
        ann.do("adjust", power="ah", amount=1, note="x")
        r = self.ok(bob.poll()).get_json()["game"]
        self.assertEqual((r["from"], len(r["events"])), (1, 1))         # only what's new
        self.assertEqual((bob.save, bob.sig), (ann.save, ann.sig))

    def test_a_phone_restores_a_forgotten_game(self):
        _, ann, bob = self.table()
        ann.do("start"); ann.do("adjust", power="de", amount=3, note="x"); bob.poll()
        fresh = self.app()                                              # disk wiped, same key
        ann.use(fresh); bob.use(fresh)
        self.assertEqual(bob.poll().status_code, 404)
        self.ok(bob.restore())
        self.assertEqual(ann.poll().status_code, 204)                   # everyone carries on
        self.ok(ann.undo())
        self.assertEqual(ann.state["treasury"]["de"], 35)

    def test_the_newest_copy_wins_even_if_a_stale_phone_returns_first(self):
        _, ann, bob = self.table()
        ann.do("start"); bob.poll()
        ann.do("adjust", power="de", amount=3, note="x")                # bob's phone is asleep
        fresh = self.app()
        ann.use(fresh); bob.use(fresh)
        self.ok(bob.restore())
        self.assertEqual(ann.poll().status_code, 409)
        self.ok(ann.restore())
        self.ok(bob.poll())
        self.assertEqual(bob.state["treasury"]["de"], 38)

    def test_copies_that_split_settle_on_the_servers(self):
        _, ann, bob = self.table()
        ann.do("start"); bob.poll()
        ann.do("adjust", power="de", amount=3, note="lost"); ann.do("adjust", power="de", amount=1, note="lost")
        fresh = self.app()
        ann.use(fresh); bob.use(fresh)
        bob.restore()
        path = f"/api/games/{bob.save['code']}/seats"
        self.ok(bob.seat("fr", bob.id))
        for i in range(4):
            bob.seat("it", bob.id if i % 2 == 0 else None)
        self.ok(ann.poll())                                             # server moved on, differently
        bob.poll()
        self.assertEqual(ann.save, bob.save)

    def test_edited_or_foreign_saves_are_refused(self):
        _, ann, _ = self.table()
        ann.do("start"); ann.do("adjust", power="de", amount=1, note="x")
        good = copy.deepcopy(ann.save)
        ann.use(self.app())
        ann.save["events"][-1]["amount"] = 99
        self.assertEqual(ann.restore().status_code, 422)
        ann.save = good
        self.ok(ann.restore())
        ann.use(self.app(key="someone-else"))
        self.assertEqual(ann.restore().status_code, 422)
        for junk in (None, [], "x", {"code": "../../x"}):
            self.assertEqual(ann.post("/api/restore", save=junk, sig="x").status_code, 422)

    def test_a_restart_on_the_same_disk_needs_no_phone(self):
        with tempfile.TemporaryDirectory() as d:
            ann = Phone(create_app(d, "k"))
            ann.create(); ann.do("start")
            ann.use(create_app(d, "k"))
            self.assertEqual(ann.poll().status_code, 204)

    def test_eight_phones_at_once(self):
        app, ann, _ = self.table()
        ann.do("start")
        code, token, bad = ann.save["code"], ann.token, []

        def tap():
            http = app.test_client()
            for _ in range(10):
                r = http.post(f"/api/games/{code}/entries", headers={"Authorization": f"Bearer {token}"},
                              json={"id": str(uuid.uuid4()), "type": "adjust", "power": "ah", "amount": 1, "note": "x"})
                if r.status_code != 200:
                    bad.append(r.status_code)
        threads = [threading.Thread(target=tap) for _ in range(8)]
        [t.start() for t in threads]; [t.join() for t in threads]
        ann.poll()
        self.assertEqual((bad, ann.state["treasury"]["ah"]), ([], 26 + 80))

    def test_pages_and_bad_requests(self):
        c = self.app().test_client()
        for path in ("/healthz", "/api/board"):
            self.assertEqual(c.get(path).status_code, 200)
        self.assertEqual(c.get("/api/games/NOPE").status_code, 404)
        self.assertEqual(c.get("/api/games/BCDFG").status_code, 404)
        self.assertEqual(c.post("/api/games", data="junk").status_code, 422)
        self.assertIn(b"<svg", c.get("/api/games/BCDFG/qr.svg").data)


if __name__ == "__main__":
    unittest.main()
