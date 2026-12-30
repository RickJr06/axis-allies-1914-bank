// Ties it together: works out which game this is, redraws when something changes,
// and turns taps into entries for the bank.

import { draw } from "./html.js";
import { Table, forget, recentGames, request } from "./sync.js";
import * as views from "./views.js";

const $ = (id) => document.getElementById(id);
const code = location.pathname.match(/^\/g\/([A-Za-z]{5})\/?$/)?.[1].toUpperCase();
const PLAN_KEY = `warbank-plan:${code}`;

const freshEnd = () => ({ refund: {}, subs: 0, hits: 0, roll: true });
const ui = {
  tab: "turn", filter: "all", find: "", sheet: null, confirm: null, end: freshEnd(), dice: null,
  name: localStorage.getItem("warbank-name") ?? "",
  carts: JSON.parse(localStorage.getItem(PLAN_KEY) ?? "{}"),
};

let board, table = null, busy = false, lastTurn = null;

// ---------------------------------------------------------------- drawing

/** Everything the views need, in one object. */
function model() {
  const { save = null, state = null, me = null } = table ?? {};
  const last = state?.lines.at(-1);                       // its event is the latest that still counts
  const event = last && save.events[last.ev];
  return {
    board, table, save, state, me, ui, recent: recentGames(),
    can: (power) => !!me && (me.banker || me.powers.includes(power)),
    last: last?.ev,
    canUndo: !!me && !!event && (me.banker || event.by === me.id),
  };
}

function render() {
  const v = model(), s = v.state;
  if (v.last !== undefined) v.lastEntry = views.describe(v, v.last);
  document.body.dataset.stage = !table || table.missing || !s ? "door" : s.started ? "game" : "lobby";
  document.body.dataset.tab = ui.tab;
  draw($("top"), views.top({ ...v, table: table ?? {} }));
  if (!table) return draw($("turn"), views.landing(v));
  if (table.missing) return draw($("turn"), views.missing(v));
  if (!s) return draw($("turn"), views.waiting(v));
  if (!s.started) { draw($("turn"), views.lobby(v)); return drawSheet(v); }

  draw($("turn"), views.turn(v));
  draw($("map-tools"), views.mapTools(v));
  draw($("filters"), views.mapFilters(v));
  draw($("map-list"), views.mapList(v));
  draw($("powers"), views.powers(v));
  draw($("ledger"), views.ledger(v));
  draw($("tabs"), views.tabs(v));
  drawSheet(v);
  if (toastEntry !== null && toastEntry !== v.last) hideToast();   // it's about an older entry now
  announceTurn(v);
}

const SHEETS = {
  territory: (v, id) => views.territorySheet(v, id),
  power: (v, id) => views.powerSheet(v, id),
  seat: (v, id) => views.seatSheet(v, id),
  end: (v) => views.endSheet(v),
  dice: (v) => views.diceSheet(v, ui.dice),
  usw: () => views.uswSheet(),
  table: (v) => views.tableSheet(v),
  rules: (v) => views.rulesSheet(v),
};

function drawSheet(v) {
  const sheet = $("sheet");
  if (ui.sheet?.id === "end" && !(v.can(v.state.active) && v.state.phase === "operations" && !v.state.winner)) ui.sheet = null;
  if (!ui.sheet) { if (sheet.open) sheet.close(); return; }
  if (sheet.shown !== ui.sheet) { sheet.innerHTML = ""; sheet.drawn = null; sheet.shown = ui.sheet; }
  draw(sheet, [views.closeButton(), SHEETS[ui.sheet.id](v, ui.sheet.arg)]);
  if (!sheet.open) { sheet.showModal(); sheet.scrollTop = 0; }
}

function openSheet(id, arg) { ui.confirm = null; ui.sheet = { id, arg }; }

let toastTimer, toastEntry = null;
/** Pass the entry's index to offer an Undo that applies to that entry and no other. */
function toast(text, entry = null) {
  hideToast();
  toastEntry = entry;
  draw($("toast"), views.toast(text, entry));
  $("toast").showPopover();                                // the top layer, so it shows above an open sheet
  toastTimer = setTimeout(hideToast, entry === null ? 4500 : 7000);
}
function hideToast() {
  toastEntry = null;
  clearTimeout(toastTimer);
  if ($("toast").matches(":popover-open")) $("toast").hidePopover();
}

function announceTurn({ me, state }) {
  const turn = `${state.round}-${state.active}`;
  if (lastTurn && turn !== lastTurn && me?.powers.includes(state.active) && !state.winner) {
    toast(`Your turn: ${board.powers.find((p) => p.id === state.active).name}`);
    navigator.vibrate?.(200);
  }
  lastTurn = turn;
}

// ---------------------------------------------------------------- talking to the bank

/** Run one request at a time, so an impatient double tap does nothing extra. */
async function once(work) {
  if (busy) return null;
  busy = true;
  document.body.classList.add("busy");
  try { return await work(); } finally { busy = false; document.body.classList.remove("busy"); }
}

async function enter(type, data) {
  const answer = await once(() => table.enter(type, data));
  if (!answer) return null;
  if (answer.status !== 200) { toast(answer.data.error ?? "The bank couldn't take that. Try again."); return null; }
  return answer.data.wrote;
}

async function seats(change) {
  const answer = await once(() => table.seats(change));
  if (answer && answer.status !== 200) toast(answer.data.error ?? "That didn't go through. Try again.");
  return answer?.status === 200;
}

/** Record something, close the sheet, and offer a way back. */
async function record(type, data) {
  const wrote = await enter(type, data);
  if (!wrote) return false;
  ui.sheet = null;
  ui.confirm = null;
  if (wrote[0]) toast(views.describe(model(), wrote[0].ev), wrote[0].ev);
  render();
  return true;
}

const turnOf = () => ({ power: table.state.active, round: table.state.round });
const keepPlans = () => localStorage.setItem(PLAN_KEY, JSON.stringify(ui.carts));

// ---------------------------------------------------------------- taps
// Buttons carry data-do="name", plus data-id, data-arg, data-by or data-on.

const DO = {
  tab: ({ id }) => { ui.tab = id; scrollTo(0, 0); },
  sheet: ({ id, arg }) => { if (id === "end") ui.end = freshEnd(); openSheet(id, arg); },
  close: () => { ui.sheet = null; },
  retry: () => { table.missing = false; table.link = "connecting"; table.lastChange = Date.now(); table.poll(); },
  forget: ({ id }) => forget(id),
  filter: ({ id }) => { ui.filter = id; },
  plan: ({ id }) => { ui.plan = id; },
  unconfirm: () => { ui.confirm = null; },

  cart: ({ id, by }) => {
    const [power, unit] = id.split(":"), cart = (ui.carts[power] ??= {});
    cart[unit] = Math.max(0, (cart[unit] ?? 0) + Number(by));
    if (!cart[unit]) delete cart[unit];
    keepPlans();
  },
  buy: async () => {
    const turn = turnOf();
    if (await record("purchase", { ...turn, units: ui.carts[turn.power] ?? {} })) {
      delete ui.carts[turn.power];
      keepPlans();
      scrollTo(0, 0);
    }
  },

  refund: ({ id, by }) => { ui.end.refund[id] = Math.max(0, (ui.end.refund[id] ?? 0) + Number(by)); },
  subs: ({ by }) => { ui.end.subs = Math.max(0, ui.end.subs + Number(by)); ui.end.hits = Math.min(ui.end.hits, ui.end.subs); },
  hits: ({ by }) => { ui.end.hits = Math.min(ui.end.subs, Math.max(0, ui.end.hits + Number(by))); },
  roll: ({ on }) => { ui.end.roll = !!on; },
  end: async () => {
    const { refund, subs, hits, roll } = ui.end, raid = table.state.raided;
    const wrote = await enter("end_turn", { ...turnOf(), refund, ...(raid && { subs, ...(roll ? { roll: true } : { hits }) }) });
    if (!wrote) return;
    const income = wrote.find((x) => x.kind === "income"), rolls = table.save.events[income.ev].rolls;
    ui.sheet = null;
    ui.tab = "turn";
    if (rolls?.length) { ui.dice = { rolls, text: income.text }; openSheet("dice"); } else toast(views.describe(model(), income.ev), income.ev);
    scrollTo(0, 0);
  },

  contest: ({ id }) => record("contest", { territory: id }),
  vacate: ({ id }) => record("vacate", { territory: id }),
  capture: ({ id, arg, sure }) => {
    const capital = board.powers.some((p) => p.capital === id);
    const inEnemyHands = capital && (table.state.capital_lost[capitalOwner(id)] || !sameSide(arg, capitalOwner(id)));
    if (inEnemyHands && !sure) { ui.confirm = arg; return undefined; }     // big money moves, so ask first
    return record("capture", { territory: id, power: arg });
  },

  usw: () => record("declare_usw"),
  "us-enters": () => record("us_enters"),
  armistice: ({ on }) => record("armistice", { accept: !!on }),
  undo: async ({ id }) => {
    hideToast();
    if (await enter("undo", { entry: Number(id) })) { ui.sheet = null; toast("Undone"); }
  },

  start: () => record("start"),
  seat: async ({ id }) => {
    const { me } = table;
    if (me.banker && table.save.players.length > 1) return openSheet("seat", id);
    return seats({ do: "seat", power: id, player: me.powers.includes(id) ? null : me.id });
  },
  "seat-set": async ({ id, arg }) => { if (await seats({ do: "seat", power: id, player: arg ?? null })) ui.sheet = null; },
  banker: ({ id, on }) => seats({ do: "banker", player: id, on: !!on }),
  remove: async ({ id }) => {
    const leaving = id === table.you;
    if (await seats({ do: "remove", player: id }) && leaving) ui.sheet = null;
  },

  "copy-link": async () => {
    const url = `${location.origin}/g/${table.code}`;
    try { await navigator.clipboard.writeText(url); toast("Link copied"); } catch { toast(url); }
  },
  csv: () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob(["\ufeff", views.csv(model())], { type: "text/csv" }));
    link.download = `war-bank-${table.code}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  },
};

const capitalOwner = (id) => board.powers.find((p) => p.capital === id).id;
const sameSide = (a, b) => board.powers.find((p) => p.id === a).side === board.powers.find((p) => p.id === b).side;

const SUBMIT = {
  "join-code": ({ code: typed }) => { location.assign(`/g/${typed.trim().toUpperCase()}`); },
  create: async ({ name, revolution }) => {
    rememberName(name);
    const answer = await once(() => request("/api/games", { body: { name, revolution: !!revolution }, wait: 70000 }));
    if (!answer) return;
    if (answer.status !== 200) { toast(answer.data.error); return; }
    new Table(answer.data.game.code, () => {}).take(answer.data);          // saves it to this phone
    location.assign(`/g/${answer.data.game.code}`);
  },
  join: async ({ name }) => {
    rememberName(name);
    const answer = await once(() => table.join(name));
    if (answer && answer.status !== 200) toast(answer.data.error);
  },
  adjust: async ({ amount, note }, { id }) => {
    const n = Number(amount.replace("−", "-"));
    if (!Number.isInteger(n)) { toast("Enter a whole number, like 5 or -3."); return; }
    await record("adjust", { power: id, amount: n, note });
  },
  "set-holder": ({ holder }, { id }) => record("set_holder", { territory: id, holder: holder || null }),
};

function rememberName(name) { ui.name = name.trim(); localStorage.setItem("warbank-name", ui.name); }

document.addEventListener("click", async (event) => {
  if (event.target === $("sheet")) { ui.sheet = null; render(); return; }  // tapped the backdrop
  const button = event.target.closest("[data-do]");
  if (!button || button.disabled) return;
  await DO[button.dataset.do](button.dataset);
  render();
});

document.addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  await SUBMIT[form.dataset.form](Object.fromEntries(new FormData(form)), form.dataset);
  if (board) render();
});

document.addEventListener("input", (event) => {
  if (event.target.id === "find") { ui.find = event.target.value; draw($("map-list"), views.mapList(model())); }
});
document.addEventListener("toggle", (event) => {
  const key = event.target.dataset?.toggle;
  if (key) ui[key] = event.target.open;
}, true);
$("sheet").addEventListener("close", () => { ui.sheet = null; ui.confirm = null; });
document.addEventListener("pointerdown", () => { if (table?.link === "resting") DO.retry(); });

// ---------------------------------------------------------------- start

if (code) { table = new Table(code, render); document.title = `${code} · War Bank 1914`; }
while (!board) {
  const answer = await request("/api/board", { wait: 70000 });
  if (answer.status === 200) board = answer.data;
  else await new Promise((done) => { setTimeout(done, 3000); });
}
render();
table?.open();
