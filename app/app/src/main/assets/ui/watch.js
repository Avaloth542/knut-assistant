// The resting screen: black, a small dim time, and the mascot who looks after it. He is only an outline, because every pixel that stays dark is
// spared. Between two minutes he does something small and slow; when the minute changes he sets the new digit and carries the time to its next place.
import { Px, SOFT, BODY } from './px.js';
import { digits } from './land.js';
import { place } from './rest.js';
export const S = 3, CLOCK_H = 7 * S; // one pixel of a digit is three of his
const DAY = { digit: 0x60584E, line: 0x2F4159, eye: 0x60584E, beak: 0x5E3F18, note: 0x464039 }, NIGHT = { digit: 0x3D3731, line: 0x24324A, eye: 0x3D3731, beak: 0x45300F, note: 0x2D2924 };
const SHOES = 24; // room for him above the time
/** What he does beside the time. at: where he is next to it; every: ticks from one picture to the next; look: his picture k. */
const LITTLE = [
  { at: 'left', look: k => ({ r: -1, eyes: k % 7 === 6 ? 'shut' : '' }) },                     // leans on it
  { at: 'top', look: k => ({ sit: true, kick: k % 2, eyes: k % 9 === 8 ? 'shut' : '' }) },      // sits on top
  { at: 'right', look: k => ({ l: [-6, -3, 0, -3][k % 4], cloth: true }) },                     // dusts it
  { at: 'top', look: k => ({ sit: true, eyes: 'shut', z: k % 4 }) },                            // dozes on top
  { at: 'left', look: k => ({ look: [0, 1, 1, 0][k % 4], eyes: k % 6 === 5 ? 'shut' : '' }) },  // watches it
  { at: 'right', look: k => ({ sit: true, eyes: 'shut', z: k % 4, ground: true }) },            // sleeps against it
];

/** One picture of him, only his edge: 30 wide, his feet on y. */
function him(c, x, y, o, ink, step = -1) {
  const leg = o.sit ? 0 : 4, h = 15, Y = y - h - leg; c.as(BODY);
  c.r(x + 3, Y, 24, 1, ink.line).r(x + 3, Y + h - 1, 24, 1, ink.line).r(x + 3, Y, 1, h, ink.line).r(x + 26, Y, 1, h, ink.line);
  for (const [side, a] of [[0, o.l || 0], [27, o.r || 0]]) c.r(x + side, Y + 6 + a, 3, 1, ink.line).r(x + side, Y + 9 + a, 3, 1, ink.line).r(x + (side ? 29 : 0), Y + 6 + a, 1, 4, ink.line);
  if (leg) { c.r(x + 4, y - 4, 1, 2, ink.line).r(x + 25, y - 4, 1, 2, ink.line); [6, 17].forEach((l, i) => c.r(x + l, y - 2 - (step >= 0 && (step + i) % 2 ? 1 : 0), 7, 1, ink.beak)); }
  else if (o.at === 'top') for (const l of [8, 20]) c.r(x + l, y, 2, 2 + (l === 8) * (o.kick || 0), ink.beak);
  c.r(x + 13 + (o.look || 0), Y + 8, 4, 1, ink.beak).r(x + 14 + (o.look || 0), Y + 9, 2, 1, ink.beak);
  const dx = o.look || 0; for (const e of [9, 19]) if (o.eyes === 'shut') c.r(x + e + dx - 1, Y + 6, 3, 1, ink.eye); else c.r(x + e + dx, Y + 4, 2, 4, ink.eye);
  if (o.cloth) c.as(SOFT).r(x - 2, Y + 5 + (o.l || 0), 2, 4, ink.note);
  for (let i = 0; i < (o.z || 0); i++) c.as(SOFT).art(x + 30 + i * 5, Y - 3 - i * 6, { z: ink.note }, 'zzz', ' z ', 'zzz');
}

const act = m => LITTLE[(m % LITTLE.length + LITTLE.length) % LITTLE.length];
const PACE = 2, SET = 14, HOP = 14;
/** The resting screen for a picture of W by H of his pixels. */
export class Watch {
  constructor(W, H) { this.W = W; this.H = H; this.c = new Px(W, H); this.minute = null; this.t = 0; }
  /** Where the time lies in this minute; around it stays room for him. */
  spot(m, w) {
    const [a, b] = place(m), { at } = act(m), l = at === 'left' ? 31 : 0, r = at === 'right' ? 46 : 0, free = this.W - w - l - r;
    return [Math.round(l + a * Math.max(0, free)), Math.round(SHOES + b * Math.max(0, this.H - CLOCK_H - SHOES - 1))];
  }
  /** How many ticks the change takes that begins this minute. */
  static moving(from, to) { return Math.ceil(Math.max(Math.abs(to[0] - from[0]), Math.abs(to[1] - from[1])) / PACE); }
  /** Draws tick t of this minute. Gives the ticks until something changes again. */
  draw(m, text, before, t, night = false, moves = true) {
    const { c } = this, ink = night ? NIGHT : DAY, now = digits(text), w = now.w * S, to = this.spot(m, w), from = moves ? this.spot(m - 1, w) : to, way = moves ? Watch.moving(from, to) : 0;
    c.clear();
    const set = moves ? SET : 0, hop = moves ? HOP : 0, n = Math.min(way, Math.max(0, t - set)), mid = (w >> 1) - 15;
    const step = (a, b) => a + Math.sign(b - a) * Math.min(Math.abs(b - a), n * PACE), x = step(from[0], to[0]), y = step(from[1], to[1]);
    const side = at => at === 'top' ? [mid, -1] : [at === 'left' ? -31 : w + 1, CLOCK_H];
    this.now = [x, y];
    // The digits; the ones that changed drop into place.
    const fall = t < set ? (set - 1 - t) : 0; c.as(SOFT);
    for (const [px, py, k] of now.at) c.r(x + px * S, y + py * S - (before && before[k] !== text[k] ? fall : 0), S - 1, S - 1, ink.digit);
    // He hops up on it (first up, then over, so he is never in front of the time), rolls it along under his feet, and hops down again.
    const jump = (at, u) => { const [sx, sy] = side(at), up = Math.min(1, u * 2), over = Math.max(0, u * 2 - 1); return [Math.round(sx + (mid - sx) * over), Math.round(sy + (-1 - sy) * up - 4 * Math.sin(Math.PI * u))]; };
    const end = set + way + hop;
    if (t < end) {
      const [hx, hy] = t < set ? jump(act(m - 1).at, t / set) : t < set + way ? [mid, -1] : jump(act(m).at, 1 - (t - set - way) / hop), rolls = t >= set && t < set + way;
      him(c, x + hx, y + hy, { l: rolls ? 2 : -3, r: rolls ? 2 : -3, look: rolls ? Math.sign(to[0] - from[0]) : 0 }, ink, rolls ? n >> 1 : -1);
      return 1;
    }
    const every = 24, k = Math.floor((t - end) / every), [hx, hy] = side(act(m).at);
    him(c, x + hx, y + hy, { ...act(m).look(k), at: act(m).at }, ink);
    return every - (t - end) % every;
  }
}
