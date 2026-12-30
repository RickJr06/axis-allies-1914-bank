"""Games, seats, permissions, and keeping a game alive on a server that forgets.

Render's free tier puts the app to sleep after 15 quiet minutes and wipes its disk.
So the server isn't the only one holding the game: every phone keeps a copy of the
save (the event list plus the seats), signed by the server. When a phone reconnects
and the server has forgotten the game, or remembers an older version of it, the
phone hands its copy back. The signature proves nobody edited it on the way.
"""

import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

from . import engine
from .board import ORDER, POWER
from .engine import RuleError

CODE_LETTERS = "BCDFGHJKLMNPQRSTVWXZ"       # no vowels, so no accidental words
CODE = re.compile(rf"^[{CODE_LETTERS}]{{5}}$")
MAX_GAMES = 300
MAX_PLAYERS = 24
MAX_EVENTS = 5000

# What a player may send, and which extra fields each entry carries into the log.
FIELDS = {
    "start": (), "purchase": ("power", "round", "units"),
    "end_turn": ("power", "round", "refund", "subs", "rolls", "hits"),
    "contest": ("territory",), "capture": ("territory", "power"), "vacate": ("territory",),
    "declare_usw": (), "us_enters": (), "armistice": ("accept",),
    "adjust": ("power", "amount", "note"), "set_holder": ("territory", "holder"),
    "undo": (),
}


class NotAllowed(Exception):
    """You're in the game, but that isn't yours to do."""


class NoSuchGame(Exception):
    pass


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def clean_name(raw):
    name = str(raw or "").encode("utf-8", "ignore").decode()
    name = " ".join("".join(c for c in name if c.isprintable()).split())[:20].strip()
    if not name:
        raise RuleError("Enter your name.")
    return name


class Game:
    def __init__(self, code, created, options, players=(), events=(), rev=0):
        self.code, self.created, self.options = code, created, options
        self.players, self.events, self.rev = list(players), list(events), rev
        self.state = engine.replay(self.events, options)
        self.touched = time.time()

    def save(self):
        """Everything needed to rebuild the game. Tokens are stored only as hashes."""
        return {"code": self.code, "created": self.created, "options": self.options,
                "players": self.players, "events": self.events, "rev": self.rev}

    # ---- people

    def player_for(self, token):
        digest = _hash(token) if token else ""
        for p in self.players:
            if hmac.compare_digest(p["hash"], digest):
                return p
        return None

    def join(self, name):
        name = clean_name(name)
        if len(self.players) >= MAX_PLAYERS:
            raise RuleError("This game is full.")
        if any(p["name"].casefold() == name.casefold() for p in self.players):
            raise RuleError(f"Someone called {name} is already in. Add an initial.")
        token = secrets.token_urlsafe(24)
        self.players.append({"id": secrets.token_hex(4), "name": name, "hash": _hash(token),
                             "banker": not self.players, "powers": []})
        self.rev += 1
        return self.players[-1], token

    def _find(self, player_id):
        for p in self.players:
            if p["id"] == player_id:
                return p
        raise RuleError("That player has left the game.")

    def seat(self, me, power, player_id):
        """Give a power to a player, or free it when player_id is None."""
        if power not in POWER:
            raise RuleError("Choose a power.")
        holder = next((p for p in self.players if power in p["powers"]), None)
        target = self._find(player_id) if player_id else None
        if not me["banker"]:
            if (target or holder) is not me:
                raise NotAllowed("Only a banker can seat other players.")
            if target and holder and holder is not me:
                raise RuleError(f"{holder['name']} already plays {POWER[power].name}.")
        if target and any(POWER[p].side != POWER[power].side for p in target["powers"]):
            raise RuleError("One player can't run powers on both sides.")
        if holder:
            holder["powers"].remove(power)
        if target:
            target["powers"] = [p for p in ORDER if p in target["powers"] or p == power]
        self.rev += 1

    def set_banker(self, me, player_id, on):
        if not me["banker"]:
            raise NotAllowed("Only a banker can choose bankers.")
        target = self._find(player_id)
        if not on and target["banker"] and sum(p["banker"] for p in self.players) == 1:
            raise RuleError("The game needs at least one banker.")
        target["banker"] = bool(on)
        self.rev += 1

    def remove(self, me, player_id):
        target = self._find(player_id)
        if target is not me and not me["banker"]:
            raise NotAllowed("Only a banker can remove other players.")
        if target["banker"] and sum(p["banker"] for p in self.players) == 1:
            raise RuleError("Make someone else a banker first.")
        self.players.remove(target)
        self.rev += 1

    # ---- entries in the ledger

    def _check_may(self, me, type, data):
        """Players run their own powers. Bankers can do anything."""
        if me["banker"]:
            return
        mine, active = me["powers"], self.state["active"]
        if type in ("purchase", "end_turn"):
            ok, why = data.get("power") in mine, "Only that power's player or a banker can do that."
        elif type in ("contest", "capture", "vacate"):
            ok, why = active in mine, "Only the player whose turn it is, or a banker, can change the map."
        elif type == "declare_usw":
            ok, why = "de" in mine, "Only Germany's player or a banker can declare that."
        elif type == "us_enters":
            ok, why = bool(mine), "Only a player with a power or a banker can do that."
        elif type == "armistice":
            ok = any(POWER[p].side == "central" for p in mine)
            why = "The Central Powers answer the armistice."
        elif type == "undo":
            last = engine.effective(self.events)
            ok = bool(last) and last[-1][1]["by"] == me["id"]
            why = "You can undo your own last entry. A banker can undo anyone's."
        else:                                   # start, adjust, set_holder
            ok, why = False, "Only a banker can do that."
        if not ok:
            raise NotAllowed(why)

    def act(self, me, event_id, type, data):
        """Add one entry. Returns the ledger lines it wrote."""
        if type not in FIELDS:
            raise RuleError("The bank doesn't know that kind of entry.")
        if any(e["id"] == event_id for e in self.events):
            return []                           # a retry of something that already went through
        if len(self.events) >= MAX_EVENTS:
            raise RuleError("This game's ledger is full.")
        self._check_may(me, type, data)
        event = {"id": event_id, "type": type, "by": me["id"], "name": me["name"],
                 "at": int(time.time())}
        event.update({k: data[k] for k in FIELDS[type] if k in data})
        if type == "end_turn" and data.get("roll") is True:
            subs = data.get("subs")
            if isinstance(subs, int) and 0 <= subs <= 60:
                event["rolls"] = [secrets.randbelow(6) + 1 for _ in range(subs)]
        if type == "undo":
            latest = engine.effective(self.events)
            if not latest:
                raise RuleError("There's nothing to undo.")
            # The phone says which entry it means, in case a newer one just landed.
            if data.get("entry") != latest[-1][0]:
                raise RuleError("Something newer was just recorded. Check the ledger, then undo.")
            event["undoes"] = latest[-1][0]

        # Work on a copy: if the rules refuse, the real game is untouched. Only an undo
        # needs the full replay. Anything else is one more step from where we are.
        before = len(self.state["lines"])
        if type == "undo":
            state = engine.replay(self.events + [event], self.options)
        else:
            state = copy.deepcopy(self.state)
            engine.apply(state, event, len(self.events))
        self.events.append(event)
        self.state = state
        self.rev += 1
        return [] if type == "undo" else state["lines"][before:]


class Store:
    def __init__(self, folder, key):
        self.folder, self.key = Path(folder), key.encode()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.games = {}
        self.lock = threading.RLock()

    # ---- signing

    def sign(self, save):
        text = json.dumps(save, sort_keys=True, separators=(",", ":"))
        return hmac.new(self.key, text.encode(), hashlib.sha256).hexdigest()

    # ---- disk (helps with a crash or restart on a normal computer)

    def _path(self, code):
        return self.folder / f"{code}.json"

    def keep(self, game):
        game.touched = time.time()
        self.games[game.code] = game
        temp = self._path(game.code).with_suffix(".tmp")
        temp.write_text(json.dumps(game.save()), encoding="utf-8")
        os.replace(temp, self._path(game.code))     # all or nothing, never half a file
        if len(self.games) > MAX_GAMES:
            oldest = min(self.games.values(), key=lambda g: g.touched)
            del self.games[oldest.code]
            self._path(oldest.code).unlink(missing_ok=True)

    def get(self, code):
        code = str(code).upper()
        if not CODE.match(code):
            raise NoSuchGame
        if code not in self.games:
            path = self._path(code)
            if not path.exists():
                raise NoSuchGame
            self.games[code] = Game(**json.loads(path.read_text(encoding="utf-8")))
        return self.games[code]

    # ---- games

    def create(self, options):
        while True:
            code = "".join(secrets.choice(CODE_LETTERS) for _ in range(5))
            if code not in self.games and not self._path(code).exists():
                break
        return Game(code, int(time.time()), {"revolution": bool(options.get("revolution"))})

    def restore(self, save, signature):
        """Take a phone's copy if it's genuine and newer than ours."""
        if not isinstance(save, dict) or not hmac.compare_digest(
                self.sign(save), str(signature)):
            raise RuleError("That saved game wasn't issued by this bank.")
        try:
            ours = self.get(save["code"])
        except NoSuchGame:
            ours = None
        if ours:
            continues = save["events"][:len(ours.events)] == ours.events
            if save["rev"] <= ours.rev or not continues:
                return ours
        game = Game(**save)
        self.keep(game)
        return game
