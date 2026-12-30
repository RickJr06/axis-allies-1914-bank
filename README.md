# War Bank 1914

A shared treasury for **Axis & Allies: WWI 1914**. Everyone at the table opens it on their own phone, and it keeps track of every power's IPCs, income and territory so nobody has to be the banker with a sheet of paper.

**Play at https://war-bank-1914.onrender.com** (the first visit after a quiet spell takes about a minute to wake up).

It handles the money only. You still need the board game for the map, the units and the fighting.

## At the table

1. One person starts a game and becomes the **banker**. Everyone else scans the QR code or types the five-letter code.
2. Tap a power to play it. One person can run several on the same side. The banker covers any left open.
3. The banker opens the bank. Turns follow the rulebook: **order units**, then **move and fight**, then **collect income**.
4. When a territory becomes contested or changes hands, record it on the map. Income follows from the map, so nobody adds it up.
5. Tapped the wrong thing? Undo it. The ledger shows every entry, who made it, and what was undone.

Open the same link on a laptop or TV for a view of the whole table. Watching doesn't need a name.

The bank knows the rules that move money: liberation, plundered capitals, minor powers joining their allies, ship refunds, tanks from round 4, submarine raids, American neutrality, both victory conditions, and the optional Russian Revolution. [docs/RULES.md](docs/RULES.md) lists each one with its rulebook page.

## Run it on your computer

Needs Python 3.12 or newer.

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m bank.server
```

Then open http://localhost:1914. Phones on the same Wi-Fi can use your computer's IP address in place of `localhost`, if Windows Firewall allows it.

Run the tests with `.venv\Scripts\python -m unittest`.

## Host it on Render

Create a free **Web Service** from this repository:

| Setting | Value |
| --- | --- |
| Build command | `pip install -r requirements.txt` |
| Start command | `python -m bank.server` |
| Health check path | `/healthz` |
| Environment variable | `SIGNING_KEY`: any long random string. Keep it the same between deploys |

The free tier sleeps after 15 quiet minutes and forgets its files. That's fine here: every phone keeps a signed copy of the game and hands it back when the server wakes. [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md) explains how.

## Credits

Unofficial and fan-made. Not affiliated with or endorsed by Hasbro, Wizards of the Coast or Renegade Game Studios. Axis & Allies is their trademark, and no artwork or rulebook text is included. Fonts are League Gothic and Libre Franklin, under the SIL Open Font License.
