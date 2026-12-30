# The rules, as the bank applies them

Page numbers are from the 2023 Renegade rulebook. Each rule has a matching test in `tests/test_engine.py`.

## Money

- Every power starts with one turn's income in its treasury: Austria-Hungary 26, Russia 25, Germany 35, France 24, Britain 30, Ottomans 16, Italy 14, United States 20 (p. 8, 9).
- A turn is buy, move, fight, mobilize, collect. You buy once, at the start, and don't have to spend everything (p. 14).
- Tanks can't be bought before round 4 (p. 14).
- Income is the total value of the territories you control when you collect, at the end of your turn (p. 23).
- Powers can't lend or give each other IPCs (p. 9). The bank has no transfer button. A banker can record a correction, which needs a reason and shows in the ledger.
- Ships need a naval base in your own original territory that you've held since your turn began. If you can't place one, its cost comes back (p. 23). A contested base still counts as yours (p. 11).
- Battleship repairs are free, so the bank ignores them (p. 14).

## Territory

- A contested territory is controlled by nobody and pays nobody (p. 15).
- Retake a territory that originally belonged to an ally and it goes back to that ally, unless its capital is in enemy hands. Then you keep it (p. 19).
- A minor power raises twice its value in units when first entered: one artillery, the rest infantry (p. 12).
- If a friendly power enters an aligned minor, it joins the power it's aligned with, whoever moved in (p. 12).
- Once an aligned minor has been lost, whichever ally captures it keeps it. Only original territories can be liberated (official clarification).
- Colonies of minor powers have no army. Whoever enters takes control (p. 12).
- If both sides are wiped out, the territory returns to its original controller. An aligned minor goes to its major power, and anything else to nobody (p. 19).

## Capitals

- The captor takes the loser's whole treasury. If it falls during the loser's own turn, units on order are refunded and taken too (p. 19).
- Until its capital is freed, that power only moves and fights. It can't buy or collect (p. 19).
- When it's freed, allies return any of its original territories they were holding. The enemy doesn't pay anything back (p. 19).

## War at sea and politics

- Germany can declare unrestricted submarine warfare at any time. From then on, each German submarine in sea zones 2, 7 and 8 rolls a die when Britain or the United States collects. Each 1 or 2 costs 1 IPC, down to zero (p. 23).
- The United States is neutral until its fourth turn, until its units are attacked, or until submarines cost it income (p. 12). It earns and buys while neutral, but can't take territory.
- Austria-Hungary must attack Serbia on its first turn (p. 12).

## Winning

- Allies: control Berlin and one other Central capital when the Ottoman turn ends (p. 23).
- Central Powers: control two Allied capitals, including Paris or London, when the American turn ends (p. 23).

## Russian Revolution (optional, p. 13)

The bank checks at the end of each Russian turn from round 4, and offers the armistice once. If the Central Powers accept, Russia stops taking turns, gives up land that wasn't originally Russian, and its remaining and shared territories are frozen. Removing units from the board is up to you.

## Where the rulebook leaves room

- **A lost capital that's contested again.** Page 19 says the power stays shut down "until that capital is liberated", while page 23 only mentions enemy control. The bank follows page 19.
- **Who takes a territory when several allies have units there.** The rulebook lets them agree, so the bank asks.

## Not included

Larry Harris's tournament rules (economic and political collapse, stronger submarines, extra movement) are a separate set and aren't built in.

## Where the territory values come from

The rulebook has no table of values. They came from TripleA's open-source 1914 map data and were checked two ways: every power's territories add up to its official starting income, and the minor and neutral values match the board pictured on page 10. If your board disagrees with the app, trust the board and fix `bank/board.py`.
