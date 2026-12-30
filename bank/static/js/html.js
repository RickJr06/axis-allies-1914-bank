// html`...` builds markup and escapes everything put into it, so a player named
// "<script>" is just an odd name. Only other html`` results pass through untouched.
// true, false and null print nothing, which lets `${test && html`...`}` work. To print
// the word itself, as aria-pressed needs, pass String(test).

class Markup { constructor(text) { this.text = text; } }

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

function part(value) {
  if (value === null || value === undefined || value === true || value === false) return "";
  if (value instanceof Markup) return value.text;
  if (Array.isArray(value)) return value.map(part).join("");
  return String(value).replace(/[&<>"']/g, (c) => ESCAPES[c]);
}

export function html(strings, ...values) {
  return new Markup(strings.reduce((out, s, i) => out + part(values[i - 1]) + s));
}

/** Put markup in an element, but only if it changed. An update can arrive from another
 *  phone at any moment, so half-typed text and keyboard focus are carried across. */
export function draw(element, markup) {
  const text = part(markup);
  if (element.drawn === text) return;
  const active = element.contains(document.activeElement) ? document.activeElement : null;
  const focus = active && (active.id ? `#${CSS.escape(active.id)}`
    : active.dataset.key ? `[data-key="${CSS.escape(active.dataset.key)}"]` : null);
  const typed = [...element.querySelectorAll("input[id], select[id]")].map((i) => [i.id, i.value]);
  element.innerHTML = text;
  element.drawn = text;
  for (const [id, value] of typed) {
    const field = element.querySelector(`#${CSS.escape(id)}`);
    if (field) field.value = value;
  }
  if (focus) element.querySelector(focus)?.focus({ preventScroll: true });
}

/** +3, −3 with a real minus sign. */
export const signed = (n) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : "0");
