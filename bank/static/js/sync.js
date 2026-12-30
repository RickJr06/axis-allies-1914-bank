// Keeps this phone in step with the bank.
//
// The phone stores the full save (every entry, plus the server's signature) in
// localStorage. If the server has restarted and forgotten the game, the phone hands
// its copy back and play carries on. See bank/store.py for the other half.

const PREFIX = "warbank:";
const POLL = 2000;
const SLOW_POLL = 5000;
const REST_AFTER = 3 * 60 * 60 * 1000;    // an abandoned tab shouldn't keep the server awake

export function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Returns { status, data }. Status 0 means the bank couldn't be reached. */
export async function request(path, { body, token, wait = 15000 } = {}) {
  try {
    const response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: {
        ...(body && { "Content-Type": "application/json" }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body && JSON.stringify(body),
      signal: AbortSignal.timeout(wait),
    });
    if (response.status === 204) return { status: 204, data: {} };
    return { status: response.status, data: await response.json() };
  } catch {
    return { status: 0, data: { error: "Can't reach the bank. Check your connection and try again." } };
  }
}

export function recentGames() {
  return Object.keys(localStorage)
    .filter((k) => k.startsWith(PREFIX))
    .map((k) => { try { return JSON.parse(localStorage[k]); } catch { return null; } })
    .filter((g) => g?.save)
    .sort((a, b) => b.seen - a.seen);
}

export function forget(code) { localStorage.removeItem(PREFIX + code); }

export class Table {
  constructor(code, onChange) {
    Object.assign(this, { code, onChange, link: "connecting", missing: false, lastChange: Date.now() });
    const kept = recentGames().find((g) => g.save.code === code);
    this.save = kept?.save ?? null;
    this.sig = kept?.sig ?? null;
    this.state = kept?.state ?? null;
    this.token = kept?.token ?? null;
    this.you = kept?.you ?? null;
  }

  get me() { return this.save?.players.find((p) => p.id === this.you) ?? null; }

  open() {
    this.onWake = () => { if (!document.hidden) { this.lastChange = Date.now(); this.poll(); } };
    document.addEventListener("visibilitychange", this.onWake);
    window.addEventListener("online", this.onWake);
    this.poll();
  }

  close() {
    this.closed = true;
    clearTimeout(this.timer);
    document.removeEventListener("visibilitychange", this.onWake);
    window.removeEventListener("online", this.onWake);
  }

  have() {
    const events = this.save?.events ?? [];
    return `have=${events.length}&tail=${events.at(-1)?.id ?? ""}`;
  }

  /** Fold a server answer into our copy. */
  take(data) {
    const g = data.game;
    if (!g) return;
    if (this.save && g.rev < this.save.rev && g.from) return;     // an older answer that arrived late
    const { state, sig, from, events, ...rest } = g;
    this.save = { ...rest, events: [...(from ? this.save.events.slice(0, from) : []), ...events] };
    this.state = state;
    this.sig = sig;
    if (data.token) { this.token = data.token; this.you = data.you; }
    if (this.you && !this.me) { this.you = null; this.token = null; }   // a banker removed us
    this.missing = false;
    this.lastChange = Date.now();
    this.keep();
  }

  keep() {
    const { save, sig, state, token, you } = this;
    const text = JSON.stringify({ save, sig, state, token, you, seen: Date.now() });
    try {
      localStorage.setItem(PREFIX + this.code, text);
    } catch {                                                   // full: drop the oldest other game
      const oldest = recentGames().filter((g) => g.save.code !== this.code).pop();
      if (oldest) { forget(oldest.save.code); this.keep(); }
    }
  }

  async restore() {
    if (!this.save || !this.sig) return false;
    const { status, data } = await request("/api/restore", { body: { save: this.save, sig: this.sig } });
    if (status !== 200) return false;
    this.take(data);
    return true;
  }

  async poll() {
    if (this.polling || this.closed) return;
    clearTimeout(this.timer);
    this.polling = true;
    const rev = this.save?.rev ?? -1;
    const { status, data } = await request(
      `/api/games/${this.code}?rev=${rev}&${this.have()}`, { wait: this.link === "online" ? 15000 : 70000 });
    if (status === 200) this.take(data);
    const recovered = (status === 404 || status === 409) && await this.restore();
    if (status === 404 && !recovered) this.missing = true;
    this.polling = false;
    if (this.closed) return;
    this.link = status === 0 || status >= 500 ? "waking" : "online";
    this.onChange();
    this.schedule();
  }

  schedule() {
    clearTimeout(this.timer);
    if (document.hidden || this.missing) return;                // visibilitychange starts it again
    if (Date.now() - this.lastChange > REST_AFTER) { this.link = "resting"; this.onChange(); return; }
    this.timer = setTimeout(() => this.poll(), this.link === "online" ? POLL : SLOW_POLL);
  }

  /** Send something to the bank. Safe to repeat: the id makes the server count it once. */
  async send(path, body) {
    const url = () => `/api/games/${this.code}/${path}?${this.have()}`;
    const go = () => request(url(), { body, token: this.token, wait: 70000 });
    let answer = await go();
    if (answer.status === 0) answer = await go();
    if (answer.data.missing && await this.restore()) answer = await go();
    if (answer.status === 200) this.take(answer.data);
    this.onChange();
    return answer;
  }

  enter(type, data = {}) { return this.send("entries", { id: newId(), type, ...data }); }
  join(name) { return this.send("join", { name }); }
  seats(change) { return this.send("seats", change); }
}
