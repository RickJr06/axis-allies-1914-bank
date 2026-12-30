"""The rules of the bank.

One idea runs this file: **the game is a list of events, and the current state is
what you get by replaying them in order.** Nothing edits a balance directly. An
event such as {"type": "purchase", ...} goes to a handler, the handler checks the
rules, and either raises RuleError (nothing happened) or updates the state.

That buys three things: undo is "replay without the last event", the ledger is a
by-product rather than something to keep in sync, and any phone holding the event
list can rebuild the whole game.

No web code, clock, files or dice in here. The same events always give the same
state. Page numbers refer to the 2023 Renegade rulebook.
"""

from .board import (ALLIES, CAPITAL_OF, CENTRAL, MOSCOW_NEIGHBOURS, ORDER, POWER,
                    POWERS, TERRITORIES, TERRITORY, UNIT)

CONTESTED = "contested"     # a territory's holder is a power id, CONTESTED, or None


class RuleError(Exception):
    """The move isn't legal. The message is shown to the player as is."""


# ---------------------------------------------------------------- state

def new_state(options=None):
    return {
        "options": {"revolution": bool((options or {}).get("revolution"))},
        "started": False,
        "round": 1,
        "active": None,                 # whose turn it is
        "phase": None,                  # "purchase", then "operations"
        "holders": {t.id: t.owner for t in TERRITORIES},
        "mobilized": [],                # minor powers that have already raised an army
        "treasury": {p.id: 0 for p in POWERS},
        "capital_lost": {p.id: False for p in POWERS},
        "pending": {},                  # units bought this turn, not yet on the board
        "bases_at_start": [],           # own naval bases when this turn began
        "us_at_war": False,
        "usw": False,                   # unrestricted submarine warfare declared
        "russia": "in",                 # in -> offered -> declined, or out
        "winner": None,
        "history": [],                  # one row per finished turn
        "lines": [],                    # the ledger
    }


def replay(events, options=None):
    state = new_state(options)
    for index, event in effective(events):
        apply(state, event, index)
    return state


def effective(events):
    """Events that still count, as (index, event). Each undo cancels the latest one."""
    kept = []
    for index, event in enumerate(events):
        if event["type"] == "undo":
            if kept:
                kept.pop()
        else:
            kept.append((index, event))
    return kept


def apply(state, event, index=0):
    """Run one event against the state, in place."""
    handler = HANDLERS.get(event.get("type"))
    if handler is None:
        raise RuleError("The bank doesn't know that kind of entry.")
    if event["type"] != "start" and not state["started"]:
        raise RuleError("The game hasn't started yet.")
    if state["winner"]:
        raise RuleError("The war is over. Undo the last entry to keep playing.")

    before = production_all(state)
    first_new = len(state["lines"])
    handler(state, event)
    after = production_all(state)

    new_lines = state["lines"][first_new:]
    for line in new_lines:
        line["ev"] = index
    shift = {p: after[p] - before[p] for p in ORDER if after[p] != before[p]}
    if shift and new_lines:
        new_lines[0]["shift"] = shift


# ---------------------------------------------------------------- questions

def side(power):
    return POWER[power].side


def production(state, power):
    """Income is never stored. It's always the sum of what you control (p. 9)."""
    return sum(t.value for t in TERRITORIES if state["holders"][t.id] == power)


def production_all(state):
    return {p: production(state, p) for p in ORDER}


def income(state, power):
    """What a power would actually be paid: nothing if its capital is lost or it's out."""
    if state["capital_lost"][power] or (power == "ru" and state["russia"] == "out"):
        return 0
    return production(state, power)


def original_owner(state, t):
    """Who gets this back when it's liberated. After an armistice, nobody owns Russia's
    lost land, so captors keep it (p. 13)."""
    if t.owner == "ru" and state["russia"] == "out":
        return None
    return t.owner


def aligned_with(state, t):
    """Serbia and Romania turn neutral if Russia leaves the war (p. 13)."""
    if t.aligned == "ru" and state["russia"] == "out":
        return None
    return t.aligned


def untouched_minor(state, t):
    """A minor power whose army hasn't been raised yet."""
    return t.mobilizes and state["holders"][t.id] is None and t.id not in state["mobilized"]


def army_of(t):
    """A minor raises twice its value: one artillery, the rest infantry (p. 12)."""
    return {"infantry": t.value * 2 - 1, "artillery": 1}


def own_bases(state, power):
    """Naval bases a power can launch from. A contested one still counts (p. 11)."""
    return [t.id for t in TERRITORIES
            if t.base and t.owner == power and state["holders"][t.id] in (power, CONTESTED)]


def launch_bases(state):
    """New ships need a base held since the start of the turn (p. 23)."""
    now = own_bases(state, state["active"]) if state["active"] else []
    return [b for b in state["bases_at_start"] if b in now]


def cost_of(units):
    return sum(UNIT[u].cost * n for u, n in units.items())


def describe(units):
    names = {"infantry": "infantry", "artillery": "artillery"}  # no plural s
    return ", ".join(
        f"{n} {names.get(u) or UNIT[u].name.lower() + ('s' if n > 1 else '')}"
        for u, n in units.items())


def capitals_taken(state, by_side):
    """Enemy capitals this side controls. Contested ones don't count."""
    return [p.capital for p in POWERS if p.side != by_side
            and state["holders"][p.capital] in ORDER
            and side(state["holders"][p.capital]) == by_side]


def revolution_watch(state):
    """The three conditions for the Russian Revolution (p. 13)."""
    held = state["holders"]
    central = [p for p in ORDER if side(p) == CENTRAL]
    fallen = [t for t in MOSCOW_NEIGHBOURS if held[t] in central]
    # "At least one other" means one beyond the three that satisfy the first rule.
    pressed = [t.id for t in TERRITORIES if t.owner == "ru" and t.id != "moscow"
               and held[t.id] in central + [CONTESTED]]
    return {
        "neighbours": len(fallen),
        "moscow": held["moscow"] in ("ru", CONTESTED),
        "other": len(pressed) >= 4,
        "round": state["round"] >= 4,
    }


# ---------------------------------------------------------------- helpers

def _log(state, kind, text, power=None, delta=0):
    """Write a ledger line, moving money if there is any. The only place balances change."""
    if power:
        state["treasury"][power] += delta
    state["lines"].append({
        "kind": kind, "text": text, "power": power, "delta": delta,
        "balance": state["treasury"][power] if power else None,
        "round": state["round"], "turn": state["active"],
    })


def _territory(event):
    t = TERRITORY.get(event.get("territory"))
    if t is None:
        raise RuleError("That territory isn't on the board.")
    return t


def _whole(value, low, high, what):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise RuleError(f"{what} has to be a whole number from {low} to {high}.")
    return value


def _my_turn(state, event):
    """Money events name their power and round, so a double tap can't hit the next turn."""
    if state["russia"] == "offered":
        raise RuleError("Settle Russia's armistice offer first.")
    if event.get("power") != state["active"] or event.get("round") != state["round"]:
        raise RuleError("That turn has already moved on.")
    return state["active"]


def _check_frozen(state, t):
    """After an armistice, Russia's remaining and shared land is off limits (p. 13)."""
    if (state["russia"] == "out" and t.owner == "ru"
            and state["holders"][t.id] in ("ru", CONTESTED)):
        raise RuleError(f"{t.name} is under the armistice, so it can't be attacked.")


def _begin_turn(state, power):
    state["active"] = power
    state["pending"] = {}
    state["bases_at_start"] = own_bases(state, power)
    # With your capital in enemy hands you only move and fight (p. 19).
    state["phase"] = "operations" if state["capital_lost"][power] else "purchase"
    if power == "us" and state["round"] >= 4 and not state["us_at_war"]:
        state["us_at_war"] = True
        _log(state, "war", "United States enters the war at the start of its fourth turn")


def _next_turn(state):
    seat = ORDER.index(state["active"])
    while True:
        seat += 1
        if seat == len(ORDER):
            seat = 0
            state["round"] += 1
        if not (ORDER[seat] == "ru" and state["russia"] == "out"):
            break
    _begin_turn(state, ORDER[seat])


# ---------------------------------------------------------------- the turn

def _start(state, event):
    if state["started"]:
        raise RuleError("The game has already started.")
    state["started"] = True
    for p in POWERS:
        _log(state, "opening", "Starting treasury", p.id, p.start)
    _begin_turn(state, ORDER[0])


def _purchase(state, event):
    power = _my_turn(state, event)
    if state["capital_lost"][power]:
        raise RuleError(f"{POWER[power].name} can't buy units while its capital is lost.")
    if state["phase"] != "purchase":
        raise RuleError("This turn's order is already placed. Undo it to change it.")
    units = event.get("units")
    if not isinstance(units, dict) or any(u not in UNIT for u in units):
        raise RuleError("The bank doesn't sell that unit.")
    order = {}
    for u in UNIT:                              # keeps the price-list order
        n = _whole(units.get(u, 0), 0, 99, UNIT[u].name)
        if n and state["round"] < UNIT[u].from_round:
            raise RuleError(f"{UNIT[u].name}s can't be bought before round {UNIT[u].from_round}.")
        if n:
            order[u] = n
    cost = cost_of(order)
    if cost > state["treasury"][power]:
        raise RuleError(f"That order costs {cost}, and the treasury holds "
                        f"{state['treasury'][power]}.")
    if order:
        _log(state, "order", f"Ordered {describe(order)}", power, -cost)
    else:
        _log(state, "order", "Bought nothing", power, 0)
    state["pending"] = order
    state["phase"] = "operations"


def _end_turn(state, event):
    """Mobilize new units, collect income, check for victory, pass the turn."""
    power = _my_turn(state, event)
    if state["phase"] != "operations":
        raise RuleError("Place an order first, or choose to buy nothing.")
    if power == "ah" and state["round"] == 1 and "serbia" not in state["mobilized"]:
        raise RuleError("Austria-Hungary has to attack Serbia on its first turn. "
                        "Mark Serbia as contested or captured first.")
    _refund_ships(state, event, power)
    collected = _collect(state, event, power)
    state["pending"] = {}
    state["history"].append({
        "round": state["round"], "power": power, "collected": collected,
        "production": production_all(state), "treasury": state["treasury"][power],
    })
    if _victory(state, power):
        return
    if power == "ru":
        _check_revolution(state)
    _next_turn(state)


def _refund_ships(state, event, power):
    """Ships with nowhere to launch go back for a full refund (p. 23)."""
    ships = {u: n for u, n in state["pending"].items() if UNIT[u].sea}
    asked = event.get("refund") or {}
    if not isinstance(asked, dict) or any(u not in ships for u in asked):
        raise RuleError("Only ships bought this turn can be refunded.")
    refund = {u: _whole(n, 0, ships[u], f"{UNIT[u].name} refund") for u, n in asked.items()}
    if ships and not launch_bases(state):
        refund = ships
    refund = {u: n for u, n in refund.items() if n}
    if refund:
        _log(state, "refund", f"No port for {describe(refund)}, refunded", power, cost_of(refund))


def _collect(state, event, power):
    if state["capital_lost"][power]:
        _log(state, "income", "No income while the capital is lost", power, 0)
        return 0
    gross = income(state, power)
    loss = _submarine_loss(event, gross) if raided(state, power) else 0
    text = f"Collected income of {gross}"
    if loss:
        text += f", less {loss} sunk by U-boats"
    _log(state, "income", text, power, gross - loss)
    if power == "us" and loss and not state["us_at_war"]:
        state["us_at_war"] = True
        _log(state, "war", "United States enters the war after losing income to U-boats")
    return gross - loss


def raided(state, power):
    """Is this power's income exposed to German submarines? (p. 23)"""
    return state["usw"] and power in ("gb", "us") and not state["capital_lost"][power]


def _submarine_loss(event, gross):
    """One die per German sub in sea zones 2, 7 and 8. Each 1 or 2 costs 1 IPC."""
    subs = _whole(event.get("subs"), 0, 60, "The number of German submarines")
    rolls = event.get("rolls")
    if rolls is not None:
        if (not isinstance(rolls, list) or len(rolls) != subs
                or any(r not in (1, 2, 3, 4, 5, 6) for r in rolls)):
            raise RuleError("Those dice don't match the number of submarines.")
        hits = sum(1 for r in rolls if r <= 2)
    else:
        hits = _whole(event.get("hits", 0), 0, subs, "The number of hits")
    return min(hits, gross)


def _victory(state, power):
    """Allies are checked after the Ottoman turn, Central Powers after the American (p. 23)."""
    if power == "oe":
        taken = capitals_taken(state, ALLIES)
        if "berlin" in taken and len(taken) >= 2:
            state["winner"] = ALLIES
    if power == "us":
        taken = capitals_taken(state, CENTRAL)
        if len(taken) >= 2 and ("paris" in taken or "london" in taken):
            state["winner"] = CENTRAL
    if state["winner"]:
        who = "The Allies" if state["winner"] == ALLIES else "The Central Powers"
        cities = " and ".join(TERRITORY[c].name for c in taken)
        _log(state, "victory", f"{who} win the war, holding {cities}")
    return state["winner"]


# ---------------------------------------------------------------- territory

def _contest(state, event):
    """Both sides have units there: nobody controls it, nobody earns from it (p. 15)."""
    t = _territory(event)
    _check_frozen(state, t)
    if state["holders"][t.id] == CONTESTED:
        raise RuleError(f"{t.name} is already contested.")
    text = f"{t.name} is contested"
    if state["holders"][t.id] is None:
        if not untouched_minor(state, t):
            raise RuleError(f"Nobody defends {t.name}. Record who took it instead.")
        state["mobilized"].append(t.id)
        text += f". It raises {describe(army_of(t))}"
    state["holders"][t.id] = CONTESTED
    _log(state, "territory", text)


def _capture(state, event):
    t = _territory(event)
    by = event.get("power")
    if by not in POWER:
        raise RuleError("Choose which power took it.")
    _check_frozen(state, t)
    if by == "ru" and state["russia"] == "out":
        raise RuleError("Russia has left the war.")
    if by == "us" and not state["us_at_war"]:
        raise RuleError("United States is still neutral, so it can't take territory.")
    holder = state["holders"][t.id]
    if holder == by:
        raise RuleError(f"{POWER[by].name} already controls {t.name}.")
    if holder in POWER and side(holder) == side(by):
        raise RuleError(f"{t.name} is held by an ally, {POWER[holder].name}.")

    owner = original_owner(state, t)
    friend = aligned_with(state, t)
    gets, verb = by, "regains" if owner == by else "takes"
    if owner and owner != by and side(owner) == side(by):
        # Liberation: it goes home, unless home's capital has fallen (p. 19).
        if t.id == POWER[owner].capital or not state["capital_lost"][owner]:
            gets, verb = owner, "regains"
    elif untouched_minor(state, t) and friend and side(friend) == side(by):
        # A friendly minor joins the power it's aligned with, whoever walked in (p. 12).
        gets, verb = friend, "gains"

    text = f"{POWER[gets].name} {verb} {t.name}"
    if gets != by:
        text += f" ({POWER[by].name} moved in)" if verb == "gains" else f", freed by {POWER[by].name}"
    if untouched_minor(state, t):
        state["mobilized"].append(t.id)
        if verb == "gains":
            text += f" and {describe(army_of(t))}"
    _give(state, t, gets, text)


def _vacate(state, event):
    """Both sides wiped out: it goes back to its original controller, if any (p. 19)."""
    t = _territory(event)
    _check_frozen(state, t)
    if state["holders"][t.id] != CONTESTED:
        raise RuleError(f"{t.name} isn't contested.")
    gets = original_owner(state, t) or aligned_with(state, t)
    if gets:
        _give(state, t, gets, f"No units left in {t.name}, so {POWER[gets].name} controls it")
    else:
        state["holders"][t.id] = None
        _log(state, "territory", f"No units left in {t.name}, so nobody controls it")


def _give(state, t, power, text):
    """Hand over a territory, along with anything that follows from it being a capital."""
    state["holders"][t.id] = power
    _log(state, "territory", text)
    loser = CAPITAL_OF.get(t.id)
    if not loser:
        return
    if side(power) != side(loser):
        state["capital_lost"][loser] = True
        _plunder(state, loser, power)
    elif state["capital_lost"][loser]:
        state["capital_lost"][loser] = False
        # Allies hand back what they were minding (p. 19).
        for other in TERRITORIES:
            keeper = state["holders"][other.id]
            if (other.owner == loser and keeper in POWER and keeper != loser
                    and side(keeper) == side(loser)):
                state["holders"][other.id] = loser
                _log(state, "territory", f"{POWER[loser].name} regains {other.name} "
                                         f"from {POWER[keeper].name}")


def _plunder(state, loser, captor):
    """The captor takes the whole treasury, including units still on order (p. 19)."""
    if loser == state["active"]:
        if state["pending"]:
            _log(state, "refund", f"Units on order cancelled: {describe(state['pending'])}",
                 loser, cost_of(state["pending"]))
            state["pending"] = {}
        state["phase"] = "operations"
    loot = state["treasury"][loser]
    if loot:
        city = TERRITORY[POWER[loser].capital].name
        _log(state, "plunder", f"Treasury lost with {city}", loser, -loot)
        _log(state, "plunder", f"Plundered the {city} treasury", captor, loot)


# ---------------------------------------------------------------- politics

def _declare_usw(state, event):
    if state["usw"]:
        raise RuleError("Unrestricted submarine warfare is already declared.")
    state["usw"] = True
    _log(state, "war", "Germany declares unrestricted submarine warfare")


def _us_enters(state, event):
    if state["us_at_war"]:
        raise RuleError("United States is already at war.")
    state["us_at_war"] = True
    _log(state, "war", "United States enters the war after an attack on its units")


def _check_revolution(state):
    watch = revolution_watch(state)
    if (state["options"]["revolution"] and state["russia"] == "in" and watch["round"]
            and watch["neighbours"] >= 3 and watch["moscow"] and watch["other"]):
        state["russia"] = "offered"
        _log(state, "war", "Revolution in Russia. The new republic offers an armistice")


def _armistice(state, event):
    if state["russia"] != "offered":
        raise RuleError("There's no armistice on the table.")
    if event.get("accept") is not True:
        state["russia"] = "declined"
        _log(state, "war", "The Central Powers refuse the armistice. Russia fights on")
        return
    state["russia"] = "out"
    _log(state, "war", "The Central Powers accept the armistice. Russia leaves the war")
    for t in TERRITORIES:
        if state["holders"][t.id] == "ru" and t.owner != "ru":
            state["holders"][t.id] = None
            _log(state, "territory", f"Russia gives up {t.name}. If Allied units are there, "
                                     "record who takes it")


# ---------------------------------------------------------------- banker's corrections

def _adjust(state, event):
    power = event.get("power")
    if power not in POWER:
        raise RuleError("Choose a power to adjust.")
    amount = _whole(event.get("amount"), -999, 999, "The adjustment")
    note = str(event.get("note") or "").strip()[:80]
    if not amount:
        raise RuleError("Enter an amount to add or remove.")
    if not note:
        raise RuleError("Add a short reason, so the table can see why.")
    if state["treasury"][power] + amount < 0:
        raise RuleError(f"{POWER[power].name} only has {state['treasury'][power]}.")
    _log(state, "adjust", f"Correction: {note}", power, amount)


def _set_holder(state, event):
    """Fix a mistake on the map. Moves no money and triggers nothing else."""
    t = _territory(event)
    holder = event.get("holder")
    if holder is not None and holder != CONTESTED and holder not in POWER:
        raise RuleError("Choose who controls it.")
    if holder == state["holders"][t.id]:
        raise RuleError(f"{t.name} is already set that way.")
    state["holders"][t.id] = holder
    if t.mobilizes and holder is not None and t.id not in state["mobilized"]:
        state["mobilized"].append(t.id)
    loser = CAPITAL_OF.get(t.id)
    if loser and holder in POWER:
        state["capital_lost"][loser] = side(holder) != side(loser)
    who = {None: "nobody", CONTESTED: "contested"}.get(holder) or POWER[holder].name
    _log(state, "adjust", f"Correction: {t.name} set to {who}")


HANDLERS = {
    "start": _start,
    "purchase": _purchase,
    "end_turn": _end_turn,
    "contest": _contest,
    "capture": _capture,
    "vacate": _vacate,
    "declare_usw": _declare_usw,
    "us_enters": _us_enters,
    "armistice": _armistice,
    "adjust": _adjust,
    "set_holder": _set_holder,
}


# ---------------------------------------------------------------- what the browser sees

def view(state):
    """The state plus the answers the screens need, so no rule is repeated in JavaScript."""
    pay = {p: income(state, p) for p in ORDER}
    return {
        **state,
        "income": pay,
        "sides": {s: sum(pay[p] for p in ORDER if side(p) == s) for s in (CENTRAL, ALLIES)},
        "launch_bases": launch_bases(state),
        "raided": bool(state["active"]) and raided(state, state["active"]),
        "capitals": {s: capitals_taken(state, s) for s in (CENTRAL, ALLIES)},
        "revolution": revolution_watch(state) if state["options"]["revolution"] else None,
    }
