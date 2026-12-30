// What each screen looks like. Every function here takes the current data and returns
// markup. Nothing in this file changes anything; clicks are handled in app.js.
//
// `v` is the view model built in app.js:
//   board, table, save, state (s), me, ui, and can(power)

import { html, signed } from "./html.js";

export const CODES = { ah: "AH", ru: "RU", de: "DE", fr: "FR", gb: "GB", oe: "OE", it: "IT", us: "US" };
const SIDES = { central: "Central Powers", allies: "Allies" };

const plate = (p) => html`<span class="plate p-${p}">${CODES[p]}</span>`;
const list = (words) => words.length < 2 ? words.join("")
  : `${words.slice(0, -1).join(", ")} and ${words.at(-1)}`;

export function playerOf(v, power) {
  return v.save.players.find((p) => p.powers.includes(power)) ?? null;
}

/** One entry in a few words, naming the power it belongs to. */
export function describe(v, index) {
  const lines = v.state.lines.filter((x) => x.ev === index);
  const line = lines.find((x) => x.kind === "income") ?? lines[0];
  if (line.kind === "opening") return "The bank is open";
  return line.power ? `${v.board.powers.find((p) => p.id === line.power).name}: ${line.text}` : line.text;
}

const bankers = (v) => list(v.save.players.filter((p) => p.banker).map((p) => p.name));
const runs = (v, power) => playerOf(v, power)?.name ?? `${bankers(v)} (banker)`;

export const unitsText = (v, units) => v.board.units.filter((u) => units[u.id])
  .map((u) => `${units[u.id]} ${u.name.toLowerCase()}${units[u.id] > 1 && !["infantry", "artillery"].includes(u.id) ? "s" : ""}`)
  .join(", ");

export const cost = (v, units) => v.board.units.reduce((sum, u) => sum + u.cost * (units[u.id] ?? 0), 0);

function stepper(action, key, count, { min = 0, max = 99, label }) {
  return html`<div class="stepper">
    <button data-do="${action}" data-id="${key}" data-by="-1" data-key="${action}-${key}-minus"
      aria-label="Fewer: ${label}" ${count <= min && html`disabled`}>−</button>
    <output aria-label="${label}">${count}</output>
    <button data-do="${action}" data-id="${key}" data-by="1" data-key="${action}-${key}-plus"
      aria-label="More: ${label}" ${count >= max && html`disabled`}>+</button>
  </div>`;
}

// ---------------------------------------------------------------- landing and lobby

export function landing(v) {
  const { ui, recent } = v;
  return html`<div class="door">
    <h1>War Bank <span>1914</span></h1>
    <p class="lede">One shared treasury for your Axis &amp; Allies: WWI 1914 table. Everyone banks from their own phone.</p>
    ${recent.length > 0 && html`<h2>Your games</h2><ul class="recent">${recent.slice(0, 5).map((g) => html`
      <li><a href="/g/${g.save.code}"><b>${g.save.code}</b>
        <span>${g.state?.winner ? "Finished" : g.state?.started ? `Round ${g.state.round}` : "Not started"},
          ${new Date(g.save.created * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span></a>
        <button class="quiet" data-do="forget" data-id="${g.save.code}" aria-label="Forget game ${g.save.code}">Forget</button></li>`)}
    </ul>`}
    <form data-form="join-code" class="card">
      <h2>Join a game</h2>
      <label for="code">Game code</label>
      <div class="row"><input id="code" name="code" maxlength="5" autocomplete="off" autocapitalize="characters"
        spellcheck="false" placeholder="5 letters" required>
      <button class="main">Join</button></div>
    </form>
    <form data-form="create" class="card">
      <h2>Start a new game</h2>
      <label for="name">Your name</label>
      <input id="name" name="name" maxlength="20" autocomplete="given-name" required value="${ui.name}">
      <label class="check"><input type="checkbox" name="revolution">
        <span>Use the optional Russian Revolution rule</span></label>
      <button class="main wide">Start a game</button>
      <p class="hint">You'll be the banker. You can hand that over or share it later.</p>
    </form>
    <p class="fine">Unofficial and fan-made. You need the board game to play.</p>
  </div>`;
}

export function missing(v) {
  return html`<div class="door"><h1>No game here</h1>
    <p class="lede">The bank has no game with the code ${v.table.code}. Check the code with whoever started it.
      If they still have the game open on their phone, it comes back once they reconnect.</p>
    <p><button class="main" data-do="retry">Try again</button> <a class="button" href="/">Back to start</a></p></div>`;
}

export function joinForm(v) {
  return html`<form data-form="join" class="card">
    <h2>Join this table</h2>
    <label for="name">Your name</label>
    <div class="row"><input id="name" name="name" maxlength="20" autocomplete="given-name" required value="${v.ui.name}">
    <button class="main">Join</button></div>
    <p class="hint">Or just watch: this screen stays up to date without joining.</p>
  </form>`;
}

// The rulebook's split for 2 to 7 players.
const SPLITS = {
  2: ["Central Powers", "Allies"],
  3: ["Central Powers", "Russia, Italy, United States", "France, Britain"],
  4: ["Austria-Hungary, Ottomans", "Germany", "Russia, Italy, United States", "France, Britain"],
  5: ["Austria-Hungary, Ottomans", "Germany", "Russia, United States", "France, Italy", "Britain"],
  6: ["Austria-Hungary", "Germany", "Ottomans", "Russia, United States", "France, Italy", "Britain"],
  7: ["Austria-Hungary", "Germany", "Ottomans", "Russia, United States", "France", "Britain", "Italy"],
};

function shareBlock(v) {
  return html`<div class="share">
    <img src="/api/games/${v.save.code}/qr.svg" width="148" height="148" alt="QR code to join game ${v.save.code}">
    <div><p class="hint">Scan to join, or enter</p><p class="code">${v.save.code}</p>
    <button data-do="copy-link">Copy link</button></div></div>`;
}

function people(v) {
  const { me, save } = v;
  return html`<h2>At the table</h2><ul class="people">${save.players.map((p) => html`<li>
    <b>${p.name}</b>${p.id === me?.id && " (you)"} ${p.banker && html`<span class="tag">Banker</span>`}
    <span class="plates">${p.powers.map(plate)}</span>
    ${me?.banker && html`<span class="tools">
      <button class="quiet" data-do="banker" data-id="${p.id}" data-on="${p.banker ? "" : "1"}">${p.banker ? "Remove as banker" : "Make banker"}</button>
      ${p.id !== me.id && html`<button class="quiet" data-do="remove" data-id="${p.id}">Remove</button>`}</span>`}
  </li>`)}</ul>`;
}

export function lobby(v) {
  const { me, save, board } = v;
  const split = SPLITS[save.players.length];
  return html`<div class="lobby">
    ${shareBlock(v)}
    ${!me && joinForm(v)}
    <h2>Who plays what</h2>
    ${me && html`<p class="hint">Tap a power to take it.${me.banker && " As banker, you can seat anyone."}</p>`}
    ${Object.entries(SIDES).map(([side, title]) => html`<h3>${title}</h3><ul class="seats">
      ${board.powers.filter((p) => p.side === side).map((p) => {
        const who = playerOf(v, p.id);
        return html`<li><button class="seat p-${p.id}" data-do="seat" data-id="${p.id}" data-key="seat-${p.id}"
          ${!me && html`disabled`}><b>${p.name}</b><span>${who ? who.name : "Open"}</span></button></li>`;
      })}</ul>`)}
    ${split && html`<p class="hint">The rulebook's split for ${save.players.length}: ${split.join(" / ")}.</p>`}
    <p class="hint">Open powers are run by the banker.</p>
    ${people(v)}
    ${me?.banker
      ? html`<button class="main wide" data-do="start">Open the bank</button>`
      : html`<p class="hint">Waiting for ${bankers(v)} to open the bank.</p>`}
  </div>`;
}

// ---------------------------------------------------------------- top bar

export function top(v) {
  if (!v.state) return html`<div class="bar"><a href="/" class="brand">War Bank</a></div>`;
  const { state: s, board, me, table } = v;
  const status = { waking: "Reconnecting. This can take a minute", resting: "Paused. Tap to reconnect" }[table.link];
  return html`<div class="bar">
      <span class="brand">${s.started ? `Round ${s.round}` : "War Bank"}</span>
      <button class="chip" data-do="sheet" data-id="table" data-key="table">${v.save.code}</button>
      <button class="chip" data-do="sheet" data-id="rules" data-key="rules">Rules</button>
    </div>
    ${status && html`<button class="status" data-do="retry">${status}</button>`}
    ${s.started && html`<div class="strip">${board.powers.map((p) => html`
      <button class="p-${p.id} ${s.active === p.id ? "active" : ""} ${me?.powers.includes(p.id) ? "mine" : ""} ${p.id === "ru" && s.russia === "out" ? "out" : ""}"
        data-do="sheet" data-id="power" data-arg="${p.id}" data-key="strip-${p.id}"
        aria-label="${p.name}, ${s.treasury[p.id]} IPC${s.active === p.id ? ", playing now" : ""}">
        <i>${CODES[p.id]}</i><b>${s.treasury[p.id]}</b></button>`)}</div>`}`;
}

export function tabs(v) {
  return ["turn", "map", "powers", "ledger"].map((t) => html`<button data-do="tab" data-id="${t}" data-key="tab-${t}"
    ${v.ui.tab === t && html`aria-current="page"`}>${{ turn: "Turn", map: "Map", powers: "Powers", ledger: "Ledger" }[t]}</button>`);
}

// ---------------------------------------------------------------- turn

/** Round in which this power next gets to buy. Matters for tanks. */
function nextBuy(v, power) {
  const order = v.board.powers.map((p) => p.id), { active, round, phase } = v.state;
  const ahead = order.indexOf(power) - order.indexOf(active);
  return ahead > 0 || (ahead === 0 && phase === "purchase") ? round : round + 1;
}

function orderForm(v, power, live) {
  const cart = v.ui.carts[power] ?? {}, round = nextBuy(v, power);
  // Mid-turn, this turn's income is still to come and will be there to spend next time.
  const coming = !live && power === v.state.active ? v.state.income[power] : 0;
  const money = v.state.treasury[power] + coming, total = cost(v, cart), left = money - total;
  const noPort = live && v.state.launch_bases.length === 0;
  return html`<ul class="shop">${v.board.units.map((u) => {
      const locked = round < u.from_round;
      return html`<li class="${cart[u.id] ? "on" : ""}"><span class="unit">${u.name}<small>${locked ? `From round ${u.from_round}` : `${u.cost} IPC`}</small></span>
        ${stepper("cart", `${power}:${u.id}`, cart[u.id] ?? 0,
          { max: locked ? 0 : (cart[u.id] ?? 0) + Math.max(0, Math.floor(left / u.cost)), label: u.name })}</li>`;
    })}</ul>
    ${noPort && html`<p class="hint">No naval base held since the start of this turn, so any ships would be refunded.</p>`}
    <div class="total"><span>Order <b>${total}</b></span><span class="${left < 0 ? "bad" : ""}">Left <b>${left}</b></span>
    ${live && html`<button class="main" data-do="buy" ${left < 0 && html`disabled`}>${total ? "Place order" : "Buy nothing"}</button>`}</div>`;
}

/** The active power's money so far this turn, as a bank statement. */
function statement(v) {
  const { lines, active, round, treasury } = v.state;
  const mine = lines.filter((x) => x.power === active && x.turn === active && x.round === round && x.kind !== "opening");
  const opening = treasury[active] - mine.reduce((sum, x) => sum + x.delta, 0);
  return html`<table class="book"><caption>This turn</caption><tbody>
    <tr><td>Opening treasury</td><td></td><td>${opening}</td></tr>
    ${mine.map((x) => html`<tr><td>${x.text}</td><td class="${x.delta < 0 ? "bad" : ""}">${signed(x.delta)}</td><td>${x.balance}</td></tr>`)}
  </tbody></table>`;
}

function mapChanges(v) {
  const { lines, active, round } = v.state;
  const moves = lines.filter((x) => x.kind === "territory" && x.turn === active && x.round === round);
  return moves.length > 0 && html`<ul class="moves">${moves.map((x) => html`<li>${x.text}${shifts(x)}</li>`)}</ul>`;
}

const shifts = (line) => line.shift && html`<span class="shifts">${Object.entries(line.shift).map(([p, n]) =>
  html`<span>${plate(p)} ${signed(n)}</span>`)}</span>`;

function armistice(v) {
  const may = v.me && (v.me.banker || v.me.powers.some((p) => ["ah", "de", "oe"].includes(p)));
  return html`<div class="card alert"><h2>Revolution in Russia</h2>
    <p>The new republic offers an armistice. It only counts if every Central Powers player accepts.</p>
    <p>Accepting takes Russia out of the war. Its remaining land can't be attacked, shared land pays nobody,
      and the Central Powers keep what they've captured.</p>
    ${may ? html`<div class="row"><button class="main" data-do="armistice" data-on="1">All accept</button>
      <button data-do="armistice">Refuse</button></div>` : html`<p class="hint">Waiting for the Central Powers to answer.</p>`}</div>`;
}

export function turn(v) {
  const { state: s, board, me } = v;
  const p = board.powers.find((x) => x.id === s.active), live = v.can(p.id);
  const lost = s.capital_lost[p.id], buying = s.phase === "purchase";
  const last = v.lastEntry;
  const step = s.winner ? "The war is over" : lost ? "Capital lost: move and fight only"
    : buying ? "Step 1 of 2: order units" : "Step 2 of 2: move, fight, collect";
  return html`
    ${s.winner && html`<div class="card alert"><h2>${SIDES[s.winner]} win</h2>
      <p>${s.lines.at(-1).text}.</p><p class="hint">Recorded by mistake? Undo the last entry in the ledger.</p></div>`}
    <div class="now p-${p.id}">
      <h1>${p.name}</h1>
      <p>${me?.powers.includes(p.id) ? "Your turn" : runs(v, p.id)}. ${step}</p>
      <dl><div><dt>Treasury</dt><dd>${s.treasury[p.id]}</dd></div>
        <div><dt>Income</dt><dd>${s.income[p.id]}</dd></div></dl>
    </div>
    ${s.russia === "offered" && armistice(v)}
    ${!me && joinForm(v)}
    ${live && !s.winner && s.russia !== "offered" && (buying ? orderForm(v, p.id, true) : html`
      ${Object.keys(s.pending).length > 0 && html`<p class="pending"><b>To mobilize:</b> ${unitsText(v, s.pending)}</p>`}
      <p>Fight your battles on the board, and record each territory that becomes contested or changes hands.</p>
      ${s.round === 1 && p.id === "ah" && !s.mobilized.includes("serbia") && html`<p class="hint">Austria-Hungary must attack Serbia this turn.</p>`}
      ${mapChanges(v)}
      <div class="stack"><button class="wide only-narrow" data-do="tab" data-id="map">Record map changes</button>
      <button class="main wide" data-do="sheet" data-id="end">${lost ? "End turn" : `Collect ${s.income[p.id]} and end turn`}</button></div>`)}
    ${!live && !buying && mapChanges(v)}
    ${statement(v)}
    ${last && v.canUndo && html`<p class="undo"><button data-do="undo" data-id="${v.last}">Undo: ${last}</button></p>`}
    ${planner(v)}`;
}

function planner(v) {
  const { me, state: s, ui, board } = v;
  const mine = (me?.powers ?? []).filter((p) => !s.capital_lost[p] && !(p === "ru" && s.russia === "out")
    && !(p === s.active && s.phase === "purchase"));
  if (!mine.length || s.winner) return "";
  const power = mine.includes(ui.plan) ? ui.plan : mine[0];
  return html`<details class="plan" ${ui.planOpen && html`open`} data-toggle="planOpen"><summary>Plan your next order</summary>
    ${mine.length > 1 && html`<div class="chips">${mine.map((p) => html`<button data-do="plan" data-id="${p}" data-key="plan-${p}"
      aria-pressed="${String(p === power)}">${board.powers.find((x) => x.id === p).name}</button>`)}</div>`}
    <p class="hint">Only you see this. It'll be filled in when ${board.powers.find((x) => x.id === power).name}'s turn comes.</p>
    ${orderForm(v, power, false)}</details>`;
}

// ---------------------------------------------------------------- map

const FILTERS = { all: "All", contested: "Contested", changed: "Changed", neutral: "Neutral" };

export function mapTools(v) {
  return html`<input type="search" id="find" placeholder="Find a territory" aria-label="Find a territory"
      autocomplete="off" spellcheck="false">
    <div class="chips" id="filters"></div>`;
}

export function mapFilters(v) {
  return Object.entries(FILTERS).map(([id, name]) => html`<button data-do="filter" data-id="${id}" data-key="filter-${id}"
    aria-pressed="${String(v.ui.filter === id)}">${name}</button>`);
}

export function mapList(v) {
  const { state: s, board, ui } = v, find = ui.find.trim().toLowerCase();
  const keep = (t) => {
    const holder = s.holders[t.id];
    if (find && !t.name.toLowerCase().includes(find)) return false;
    if (ui.filter === "contested") return holder === "contested";
    if (ui.filter === "changed") return holder !== t.owner;
    if (ui.filter === "neutral") return holder === null;
    return true;
  };
  const fronts = [...new Set(board.territories.map((t) => t.front))]
    .map((front) => [front, board.territories.filter((t) => t.front === front && keep(t))])
    .filter(([, rows]) => rows.length);
  if (!fronts.length) {
    return html`<p class="empty">${find ? `No territory matches "${ui.find.trim()}".`
      : { contested: "Nothing is contested right now.", changed: "No territory has changed hands yet.", neutral: "No neutrals left." }[ui.filter]}</p>`;
  }
  return fronts.map(([front, rows]) => html`<h2>${front}</h2><ul class="tiles">${rows.map((t) => {
    const holder = s.holders[t.id], look = holder === "contested" ? "contested" : holder ? `p-${holder}` : "nobody";
    const who = holder === "contested" ? "contested" : holder ? board.powers.find((p) => p.id === holder).name : "neutral";
    const capital = board.powers.some((p) => p.capital === t.id);
    return html`<li><button class="tile ${look} ${capital ? "capital" : ""}" data-do="sheet" data-id="territory" data-arg="${t.id}"
      data-key="tile-${t.id}" aria-label="${t.name}, ${t.value} IPC, ${who}">
      <span>${t.name}</span><b>${t.value}</b><i>${holder === "contested" ? "Contested" : holder ? CODES[holder]
        : t.aligned && !(t.aligned === "ru" && s.russia === "out") ? `Joins ${CODES[t.aligned]}` : "Neutral"}</i></button></li>`;
  })}</ul>`);
}

export function territorySheet(v, id) {
  const { state: s, board, ui } = v, t = board.territories.find((x) => x.id === id);
  const name = (p) => board.powers.find((x) => x.id === p).name, sideOf = (p) => board.powers.find((x) => x.id === p).side;
  const holder = s.holders[id], contested = holder === "contested";
  const fresh = t.mobilizes && holder === null && !s.mobilized.includes(id);
  const friend = t.aligned && !(t.aligned === "ru" && s.russia === "out") ? t.aligned : null;
  const army = `${t.value * 2 - 1} infantry and 1 artillery`;
  const frozen = s.russia === "out" && t.owner === "ru" && (holder === "ru" || contested);
  const status = contested ? "Contested. Nobody earns from it." : holder ? `Controlled by ${name(holder)}.`
    : fresh && friend ? `Aligned with ${name(friend)}. If a friendly power enters, it joins ${name(friend)}. If an enemy enters, it raises ${army} and fights.`
    : fresh ? `Neutral. Whoever enters first has to fight ${army}.`
    : "Nobody controls it. Whoever moves in takes it.";
  const canTake = (p) => p !== holder && !(holder && !contested && sideOf(holder) === sideOf(p))
    && !(p === "us" && !s.us_at_war) && !(p === "ru" && s.russia === "out");
  const active = canTake(s.active) ? s.active : null;
  const others = board.powers.map((p) => p.id).filter((p) => p !== active && canTake(p));
  const joins = fresh && friend && active && sideOf(friend) === sideOf(active);
  const canContest = !contested && (holder || fresh) && !joins;
  const edit = v.can(s.active) && !s.winner && !frozen;
  const taker = ui.confirm;
  if (taker) {
    const loser = board.powers.find((p) => p.capital === id).id;
    const freed = sideOf(taker) === sideOf(loser);
    return html`<h2>${freed ? `${name(loser)} gets ${t.name} back?` : `${name(taker)} takes ${t.name}?`}</h2>
      ${freed ? html`<p>${name(loser)} can buy and collect again, and allies return any of its land they were holding.</p>`
        : html`<p>${name(taker)} plunders <b>${s.treasury[loser] + (s.active === loser ? cost(v, s.pending) : 0)} IPC</b>,
          ${name(loser)}'s whole treasury. ${name(loser)} can't buy units or collect income until ${t.name} is freed.</p>`}
      <div class="stack"><button class="main wide" data-do="capture" data-id="${id}" data-arg="${taker}" data-sure="1">${freed ? `Free ${t.name}` : `Capture ${t.name}`}</button>
      <button class="wide" data-do="unconfirm">Back</button></div>`;
  }
  return html`<h2>${t.name} <span class="worth">${t.value} IPC</span></h2>
    <p>${status}${t.owner && holder !== t.owner && ` Originally ${name(t.owner)}.`}${t.base && " Naval base."}</p>
    ${frozen && html`<p class="hint">Under the armistice, so it can't be attacked.</p>`}
    ${edit && html`<div class="stack">
      ${canContest && html`<button class="wide ${fresh ? "main" : ""}" data-do="contest" data-id="${id}">${fresh ? "An enemy moves in: contested" : "Contested: both sides have units"}</button>`}
      ${active && html`<button class="wide ${fresh && !joins ? "" : "main"}" data-do="capture" data-id="${id}" data-arg="${active}">${joins
        ? `It joins ${name(friend)}` : `${name(active)} ${t.owner === active ? "takes it back" : "takes it"}`}</button>`}
      ${contested && html`<button class="wide" data-do="vacate" data-id="${id}">No units left on either side</button>`}</div>
      ${others.length > 0 && html`<h3>Someone else took it</h3><div class="takers">${others.map((p) =>
        html`<button class="p-${p}" data-do="capture" data-id="${id}" data-arg="${p}">${name(p)}</button>`)}</div>`}`}
    ${!edit && !s.winner && !frozen && html`<p class="hint">${runs(v, s.active)} records map changes this turn. A banker can too.</p>`}
    ${v.me?.banker && !s.winner && html`<details ${ui.fixOpen && html`open`} data-toggle="fixOpen"><summary>Fix a mistake</summary>
      <p class="hint">Sets who controls it and nothing else. No plunder, no liberation.</p>
      <form data-form="set-holder" data-id="${id}" class="row"><select id="holder" name="holder" aria-label="Controlled by">
        ${board.powers.map((p) => html`<option value="${p.id}" ${holder === p.id && html`selected`}>${p.name}</option>`)}
        <option value="contested" ${contested && html`selected`}>Contested</option>
        <option value="" ${holder === null && html`selected`}>Nobody</option></select><button>Set</button></form></details>`}`;
}

// ---------------------------------------------------------------- end of turn

export function endSheet(v) {
  const { state: s, board, ui } = v, p = board.powers.find((x) => x.id === s.active), e = ui.end;
  const lost = s.capital_lost[p.id], ships = board.units.filter((u) => u.sea && s.pending[u.id]);
  const noPort = s.launch_bases.length === 0;
  const refund = ships.reduce((sum, u) => sum + u.cost * (noPort ? s.pending[u.id] : e.refund[u.id] ?? 0), 0);
  const income = s.income[p.id], hits = s.raided && !e.roll ? Math.min(e.hits, income) : 0;
  return html`<h2>End ${p.name}'s turn</h2>
    ${Object.keys(s.pending).length > 0 && html`<p><b>Mobilize now:</b> ${unitsText(v, s.pending)}.
      Land units and fighters go to the capital${p.id === "gb" && " or India"}, ships to a sea zone with your own naval base.</p>`}
    ${ships.length > 0 && (noPort
      ? html`<p class="hint">You haven't held a naval base since the start of the turn, so the ships are refunded.</p>`
      : html`<h3>Ships you couldn't place</h3><ul class="shop">${ships.map((u) => html`<li><span class="unit">${u.name}<small>${u.cost} IPC back</small></span>
          ${stepper("refund", u.id, e.refund[u.id] ?? 0, { max: s.pending[u.id], label: `${u.name} refund` })}</li>`)}</ul>`)}
    ${s.raided && html`<h3>U-boat attack</h3>
      <ul class="shop"><li><span class="unit">German subs<small>In sea zones 2, 7 and 8</small></span>
        ${stepper("subs", "n", e.subs, { max: 60, label: "German submarines" })}</li>
      ${!e.roll && html`<li><span class="unit">Hits<small>Dice showing 1 or 2</small></span>
        ${stepper("hits", "n", e.hits, { max: e.subs, label: "Hits" })}</li>`}</ul>
      <div class="chips"><button data-do="roll" data-on="1" aria-pressed="${String(e.roll)}">Bank rolls the dice</button>
        <button data-do="roll" aria-pressed="${String(!e.roll)}">We rolled our own</button></div>`}
    <table class="book"><tbody>
      <tr><td>Treasury</td><td></td><td>${s.treasury[p.id]}</td></tr>
      ${refund > 0 && html`<tr><td>Ships refunded</td><td>${signed(refund)}</td><td>${s.treasury[p.id] + refund}</td></tr>`}
      <tr><td>${lost ? "No income while the capital is lost" : "Income"}</td><td>${signed(income)}</td><td>${s.treasury[p.id] + refund + income}</td></tr>
      ${s.raided && e.subs > 0 && html`<tr><td>Sunk by U-boats</td><td class="bad">${e.roll ? `0 to −${Math.min(e.subs, income)}` : signed(-hits)}</td>
        <td>${e.roll ? "" : s.treasury[p.id] + refund + income - hits}</td></tr>`}
    </tbody></table>
    <button class="main wide" data-do="end">${lost ? "End turn" : s.raided && e.roll && e.subs ? "Roll, collect and end turn" : `Collect ${income - hits} and end turn`}</button>`;
}

export function diceSheet(v, { rolls, text }) {
  return html`<h2>U-boat attack</h2><div class="dice">${rolls.map((n) => html`<span class="${n <= 2 ? "hit" : ""}">${n}</span>`)}</div>
    <p>${text}.</p><button class="main wide" data-do="close">Done</button>`;
}

// ---------------------------------------------------------------- powers

export function powers(v) {
  const { state: s, board } = v, all = s.sides.central + s.sides.allies;
  const cities = (side) => s.capitals[side].map((c) => board.territories.find((t) => t.id === c).name);
  const w = s.revolution;
  return html`<h2>Income by side</h2>
    <div class="tug" role="img" aria-label="Central Powers ${s.sides.central}, Allies ${s.sides.allies}">
      <span class="central" style="flex-grow:${(s.sides.central / all) * 100}"></span><span class="allies" style="flex-grow:${(s.sides.allies / all) * 100}"></span></div>
    <div class="tug-key"><span>Central Powers <b>${s.sides.central}</b></span><span><b>${s.sides.allies}</b> Allies</span></div>
    ${Object.entries(SIDES).map(([side, title]) => html`<table class="roster"><thead><tr><th>${title}</th><th>Treasury</th><th>Income</th></tr></thead><tbody>
      ${board.powers.filter((p) => p.side === side).map((p) => {
        const change = s.income[p.id] - p.start;
        const bad = p.id === "ru" && s.russia === "out" ? "Out of the war" : s.capital_lost[p.id] ? "Capital lost" : null;
        const note = bad ?? (p.id === "us" && !s.us_at_war ? "Neutral" : null);
        return html`<tr><th scope="row"><button data-do="sheet" data-id="power" data-arg="${p.id}" data-key="row-${p.id}">${plate(p.id)}
          <span>${p.name}<small>${playerOf(v, p.id)?.name ?? "Banker"} ${note && html`<b class="${bad ? "bad" : ""}">${note}</b>`}</small></span></button></th>
          <td>${s.treasury[p.id]}</td><td>${s.income[p.id]}<small class="${change < 0 ? "bad" : ""}">${change ? signed(change) : ""}</small></td></tr>`;
      })}</tbody></table>`)}
    <h2>Victory watch</h2>
    <p><b>Central Powers</b> need two Allied capitals, including Paris or London, when the American turn ends. They hold ${list(cities("central")) || "none"}.</p>
    <p><b>Allies</b> need Berlin and one more Central capital when the Ottoman turn ends. They hold ${list(cities("allies")) || "none"}.</p>
    ${w && s.russia === "in" && html`<h2>Russian Revolution</h2><ul class="watch">
      <li class="${w.round ? "yes" : ""}">Round 4 or later</li>
      <li class="${w.neighbours >= 3 ? "yes" : ""}">Three neighbours of Moscow held by the Central Powers (${w.neighbours} so far)</li>
      <li class="${w.moscow ? "yes" : ""}">Moscow Russian or contested</li>
      <li class="${w.other ? "yes" : ""}">One more Russian territory captured or contested</li></ul>
      <p class="hint">Checked when each Russian turn ends.</p>`}
    ${warStatus(v)}`;
}

function warStatus(v) {
  const { state: s, me } = v;
  return html`<h2>War status</h2>
    <p>Submarine warfare: ${s.usw ? "unrestricted. German subs raid British and American income." : "not declared."}
</p>
    ${!s.usw && !s.winner && v.can("de") && html`<p><button data-do="sheet" data-id="usw">Declare for Germany</button></p>`}
    <p>United States: ${s.us_at_war ? "at war." : "neutral until its turn in round 4, or until it's attacked."}
</p>
    ${!s.us_at_war && !s.winner && me && (me.banker || me.powers.length > 0) && html`<p><button data-do="us-enters">US units were attacked</button></p>`}`;
}

export function uswSheet() {
  return html`<h2>Declare unrestricted submarine warfare?</h2>
    <p>From now on, one die is rolled for each German sub in sea zones 2, 7 and 8 whenever Britain or the United States collects income.
      Each 1 or 2 costs them 1 IPC. It can't be called off, and a hit on American income brings the United States into the war.</p>
    <div class="stack"><button class="main wide" data-do="usw">Declare it</button><button class="wide" data-do="close">Not yet</button></div>`;
}

export function powerSheet(v, id) {
  const { state: s, board, me } = v, p = board.powers.find((x) => x.id === id);
  const held = board.territories.filter((t) => s.holders[t.id] === id).sort((a, b) => b.value - a.value);
  const recent = s.lines.filter((x) => x.power === id).slice(-6).reverse();
  return html`<h2>${plate(id)} ${p.name}</h2>
    <p>Played by ${runs(v, id)}. Treasury <b>${s.treasury[id]}</b>, income <b>${s.income[id]}</b>.
      ${s.capital_lost[id] && "Its capital is lost, so it can't buy or collect."}</p>
    ${me && html`<button data-do="seat" data-id="${id}">${me.banker ? "Change player" : me.powers.includes(id) ? "Give up this power" : "Play this power"}</button>`}
    <h3>Controls</h3><p>${held.length ? held.map((t) => `${t.name} ${t.value}`).join(", ") : "Nothing."}</p>
    <h3>Latest entries</h3><table class="book"><tbody>${recent.map((x) => html`<tr><td>${x.text}</td>
      <td class="${x.delta < 0 ? "bad" : ""}">${signed(x.delta)}</td><td>${x.balance}</td></tr>`)}</tbody></table>
    ${me?.banker && !s.winner && html`<details ${v.ui.adjustOpen && html`open`} data-toggle="adjustOpen"><summary>Correct the treasury</summary>
      <p class="hint">For mistakes only. Powers can't lend or give each other IPCs, even allies.</p>
      <form data-form="adjust" data-id="${id}"><label for="amount">Add or remove (use a minus sign to remove)</label>
        <input id="amount" name="amount" inputmode="text" pattern="[+\\-−]?[0-9]{1,3}" placeholder="-3" required autocomplete="off">
        <label for="note">Reason</label><input id="note" name="note" maxlength="80" required autocomplete="off">
        <button class="main wide">Record correction</button></form></details>`}`;
}

export function seatSheet(v, power) {
  const who = playerOf(v, power), p = v.board.powers.find((x) => x.id === power);
  return html`<h2>Who plays ${p.name}?</h2><div class="stack">
    ${v.save.players.map((x) => html`<button class="wide ${who?.id === x.id ? "main" : ""}" data-do="seat-set" data-id="${power}" data-arg="${x.id}">${x.name}</button>`)}
    ${who && html`<button class="wide" data-do="seat-set" data-id="${power}">Leave it to the banker</button>`}</div>`;
}

// ---------------------------------------------------------------- ledger

const UNDONE = { purchase: "an order", end_turn: "an end of turn", contest: "a map change", capture: "a map change",
  vacate: "a map change", adjust: "a correction", set_holder: "a correction", start: "the start" };

export function ledger(v) {
  const { state: s, board, save } = v;
  const rows = s.lines.map((x) => ({ ...x, at: x.ev }));
  save.events.forEach((e, i) => {
    if (e.type === "undo") rows.push({ at: i, kind: "undo", text: `${e.name} undid ${UNDONE[save.events[e.undoes]?.type] ?? "an entry"}` });
  });
  rows.sort((a, b) => a.at - b.at);
  let round = 1, turnOf = null;
  const groups = [];
  for (const x of rows) {
    if (x.kind !== "undo") { round = x.round; turnOf = x.turn; }
    const key = `${round}-${turnOf}`;
    if (groups.at(-1)?.key !== key) groups.push({ key, round, turn: turnOf, rows: [] });
    groups.at(-1).rows.push(x);
  }
  return html`<div class="ledger-tools">${v.canUndo && html`<button data-do="undo" data-id="${v.last}">Undo: ${v.lastEntry}</button>`}
      <button data-do="csv">Download as CSV</button></div>
    ${groups.reverse().map((g) => html`<h3>${g.turn ? `Round ${g.round}, ${board.powers.find((p) => p.id === g.turn).name}` : "Opening"}</h3>
      <table class="book wide-book"><tbody>${g.rows.reverse().map((x) => {
        const e = save.events[x.at];
        return html`<tr class="${x.kind}"><td>${x.power && plate(x.power)} ${x.text}${shifts(x)}
          ${x.kind === "income" && e?.rolls?.length > 0 && html`<span class="shifts">Dice: ${e.rolls.join(" ")}</span>`}
          <small>${e?.name ?? ""} ${e ? new Date(e.at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : ""}</small></td>
          <td class="${x.delta < 0 ? "bad" : ""}">${x.power ? signed(x.delta) : ""}</td><td>${x.power ? x.balance : ""}</td></tr>`;
      })}</tbody></table>`)}`;
}

export function csv(v) {
  const cell = (x) => {
    let text = String(x ?? "");
    if (typeof x === "string" && /^[=+\-@\t]/.test(text)) text = `'${text}`;     // don't let a name become a formula
    return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
  };
  const name = (p) => v.board.powers.find((x) => x.id === p)?.name;
  const rows = v.state.lines.map((x) => {
    const e = v.save.events[x.ev];
    return [new Date(e.at * 1000).toISOString(), x.round, name(x.turn), name(x.power), x.text, x.power ? x.delta : "", x.balance, e.name];
  });
  return [["time", "round", "turn", "power", "entry", "change", "balance", "recorded by"], ...rows]
    .map((r) => r.map(cell).join(",")).join("\r\n");
}

// ---------------------------------------------------------------- table and rules

export function tableSheet(v) {
  return html`${shareBlock(v)}
    ${people(v)}
    <p class="hint">Bankers can enter anything for anyone. New phone? Join again under another name, and have a banker give you your powers and remove the old one.</p>
    ${v.me && html`<p><button class="quiet" data-do="remove" data-id="${v.me.id}">Leave this game</button></p>`}
    <p><a class="button" href="/">All games</a></p>`;
}

export function rulesSheet(v) {
  return html`<h2>How the money works</h2><ul class="rules">
    <li>Everyone starts with one turn's income in the treasury.</li>
    <li>Buy at the start of your turn, all at once. Units arrive at the end of it. Tanks go on sale in round 4.</li>
    <li>You collect at the end of your turn, for the territories you control at that moment. Unspent IPCs carry over.</li>
    <li>Contested territories pay nobody.</li>
    <li>Take back an ally's original territory and it returns to that ally, unless its capital is in enemy hands. Then you keep it.</li>
    <li>Capture a capital and you take that power's whole treasury. It can't buy or collect until the capital is freed.</li>
    <li>Enter a friendly minor power and it joins the power it's aligned with. Enter a neutral or enemy one and it fights.</li>
    <li>Ships need one of your own naval bases, held since your turn began. If you can't place them, you get the money back.</li>
    <li>Battleship repairs are free. Powers can't give each other IPCs.</li></ul>
    <h3>Prices</h3><table class="book"><tbody>${v.board.units.map((u) => html`<tr><td>${u.name}</td><td></td><td>${u.cost}</td></tr>`)}</tbody></table>`;
}

export const waiting = () => html`<div class="door"><h1>Opening the bank</h1><p class="lede">If nobody has played for a while this can take a minute.</p></div>`;
export const closeButton = () => html`<button class="close" data-do="close" aria-label="Close">×</button>`;
export const toast = (text, entry) => html`<span>${text}</span>${entry !== null && html`<button data-do="undo" data-id="${entry}">Undo</button>`}`;
