// Timers, alarms, reminders and lists. They live on the phone, so they work while the computer is off.
const pad = n => String(n).padStart(2, '0');
export const local = (d = new Date()) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
export function nextTime(at, repeat, now) {
  const d = new Date(at), day = d.getDate();
  if (!repeat) return null;
  for (let n = 1; n < 5000; n++) {
    const x = new Date(d);
    if (repeat === 'monthly') { x.setDate(1); x.setMonth(d.getMonth() + n); x.setDate(Math.min(day, new Date(x.getFullYear(), x.getMonth() + 1, 0).getDate())); }
    else x.setDate(d.getDate() + n * (repeat === 'weekly' ? 7 : 1));
    if (repeat === 'weekdays' && (x.getDay() === 0 || x.getDay() === 6)) continue;
    if (x > now) return x.getTime();
  }
  return null;
}
export class Store {
  constructor(saved, save) { this.times = saved?.times || []; this.lists = saved?.lists || {}; this.n = saved?.n || 0; this.memory = saved?.memory ?? null; this.memoryAt = saved?.memoryAt; this.seen = saved?.seen || []; this._save = save; }
  save() { this._save({ times: this.times, lists: this.lists, n: this.n, memory: this.memory, memoryAt: this.memoryAt, seen: this.seen }); }
  saw(title) { title = title.trim().slice(0, 200); if (title) { this.seen = [title, ...this.seen.filter(x => x !== title)].slice(0, 400); this.save(); } }
  add(kind, at, label = '', more = {}) {
    if (!Number.isFinite(at)) throw Error('That is not a time I can read. Use YYYY-MM-DDTHH:MM.');
    if (at < Date.now() - 60000) throw Error('That time is already over.');
    const t = { id: String(++this.n), kind, at, label, ...more };
    this.times.push(t); this.times.sort((a, b) => a.at - b.at); this.save(); return t;
  }
  /** When the last running timer rings, or 0. */
  until() { return Math.max(0, ...this.times.filter(t => t.kind === 'timer').map(t => t.at)); }
  remove(id) { const n = this.times.length; this.times = this.times.filter(t => t.id !== String(id)); this.save(); return n > this.times.length; }
  // What is due now. Repeating ones move on, the others go.
  due(now = Date.now()) {
    const out = this.times.filter(t => t.at <= now);
    if (!out.length) return out;
    this.times = this.times.filter(t => t.at > now);
    for (const t of out) { const at = nextTime(t.at, t.repeat, now); if (at) this.times.push({ ...t, at }); }
    this.times.sort((a, b) => a.at - b.at); this.save();
    return out.map(t => ({ ...t }));
  }
  // "Shopping" and "shopping" are one list.
  key(name) { return Object.keys(this.lists).find(k => k.toLowerCase() === name.trim().toLowerCase()) || name.trim(); }
  listAdd(name, items) { const k = this.key(name), l = this.lists[k] = this.lists[k] || []; for (const i of items) if (!l.some(x => x.toLowerCase() === i.toLowerCase())) l.push(i); this.save(); return `${k}: ${l.join(', ')}`; }
  listRemove(name, items) {
    const k = this.key(name); if (!this.lists[k]) throw Error(`There is no list ${name}.`);
    if (!items?.length) delete this.lists[k]; else this.lists[k] = this.lists[k].filter(x => !items.some(i => i.toLowerCase() === x.toLowerCase()));
    this.save(); return `${k}: ${(this.lists[k] || []).join(', ') || 'empty'}`;
  }
}
