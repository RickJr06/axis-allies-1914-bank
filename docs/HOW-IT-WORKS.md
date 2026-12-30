# How it works

Read this before the code. Four ideas explain nearly all of it.

## 1. The log is the truth

The obvious design is a table of balances: `germany = 35`, then subtract when Germany buys. The trouble is that once a balance is overwritten, you can't tell how it got there or take it back.

So the bank never stores balances as the truth. It stores **what happened**, in order:

```json
{"type": "purchase", "power": "de", "units": {"infantry": 4}}
{"type": "capture", "territory": "poland", "power": "de"}
{"type": "end_turn", "power": "de"}
```

To find Germany's treasury, start from the opening position and apply each event. It works like a job traveller on the shop floor: the part's state is whatever the completed operations add up to.

This pattern is called *event sourcing*. Undo becomes "replay without the last event", even for something as tangled as a plundered capital. The ledger is a by-product.

**In the code:** `replay()` in `bank/engine.py`, and the handlers below it, one per kind of event.

## 2. Work it out, don't store it

Income isn't saved anywhere. `production()` adds up the territories a power holds, every time. If income were its own number, some path through the code would eventually change a territory and forget the income, and the two would quietly disagree.

Whenever one fact follows from another, store the first and calculate the second.

## 3. The rules don't know about the web

The code is in layers, and each only knows about the one below it:

| File | Job |
| --- | --- |
| `bank/board.py` | Facts: powers, prices, territories |
| `bank/engine.py` | Rules: is this legal, and what does it do? |
| `bank/store.py` | People: who's seated, who may do what, saving |
| `bank/server.py` | Web: turns requests into calls on the store |
| `bank/static/js/` | Screens: `sync.js` talks, `views.js` draws, `app.js` handles taps |

`engine.py` doesn't use a clock, a file, a network or dice. (The server rolls the dice and writes the result into the event.) So the same events always give the same answer, and the tests can play whole games in milliseconds without starting a server.

## 4. Every phone is a backup

Render's free tier puts the app to sleep after 15 quiet minutes and wipes its disk, which is a normal stretch of silence in this game. A free database there is deleted after about a month.

Since the whole game is just a list of events, every phone keeps a copy. When the server wakes up with amnesia:

1. A phone asks for news about game `BCDFG`. The server says it's never heard of it.
2. The phone sends its copy. The server replays it, and play carries on.
3. If another phone turns up with a longer version of the same game, that one wins.

**Why can't someone edit their copy and give Germany 500 IPCs?** The server signs every save using a secret key only it has (an *HMAC*). Change one character and the signature no longer matches, so the save is refused. It's the same idea as a tamper seal.

That's why `SIGNING_KEY` has to stay the same between deploys. Change it, and the server won't recognise its own signature.

**In the code:** `sign()` and `restore()` in `bank/store.py`, and `restore()` in `sync.js`.

## Choices you could argue with

- **Polling, not WebSockets.** Phones ask "anything new?" every two seconds. A permanent connection would be faster, but it breaks whenever a phone locks and needs code to recover. Polling recovers by just asking again.
- **No React.** `views.js` turns data into HTML and `draw()` swaps it in. That's fine at this size. With many more screens, a framework would start to earn its keep.
- **Replaying only when needed.** A new entry is applied to a copy of the current state. Undo and restore replay the whole log. Both routes have to give the same answer, and a test checks that they do.

## Something to try

Add a house rule: infantry cost 2 in round 1. You'll touch `cost_of()` and the places that call it. Write the test first, watch it fail, then make it pass.
