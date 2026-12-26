// node --test app/mascot.test.mjs   Draws every picture of every state and of every change between them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Px } from './app/src/main/assets/ui/px.js';
import { Pet, acts, moods, top } from './app/src/main/assets/ui/pet.js';
const GROUND = 91, TALK = 96;

/** Runs him and collects what looks wrong. */
function watch(pet, ticks, name, bad, live = t => (Math.sin(t) + 1) / 2) {
  const c = new Px(216, 99);
  for (let t = 0; t < ticks; t++) {
    const before = { ...pet.p, top: top(pet.p) }, now = pet.mood; pet.live.loud = live(t); pet.tick();
    const p = pet.p, d = Math.max(Math.abs(p.x - before.x), Math.abs(top(p) - before.top));
    if (d > 3) bad.add(`${name}: jumps by ${d}`);
    if (Math.abs(p.l - before.l) > 3 || Math.abs(p.r - before.r) > 3) bad.add(`${name}: an arm jumps`);
    for (const k of ['x', 'up', 'drop', 'l', 'r', 'dx', 'dy']) if (!Number.isInteger(p[k])) bad.add(`${name}: ${k} is ${p[k]}`);
    if (p.up < 0 || p.drop > 4) bad.add(`${name}: below the floor`);
    c.wrong = (what, x, y) => bad.add(`${name}${now ? '' : ' (alone)'}: ${what} near ${x - 66 & ~3},${y - 43 & ~3}`); pet.draw(c, GROUND);
  }
}
const settled = act => { const p = new Pet(); p.act = act; const c = new Px(216, 99); for (let i = 0; i < 60; i++) p.tick(); return p; };

test('by himself: never inside things, never cut off, no jumps', () => {
  const bad = new Set();
  for (const a in acts) { const p = new Pet(); p.act = a; watch(p, 200, a, bad); assert.equal(p.on, a); assert.equal(p.level, 6); }
  assert.deepEqual([...bad], []);
});
test('every change from every scene into every mood and back', () => {
  const bad = new Set();
  for (const a in acts) for (const m in moods) for (const spot of [null, TALK]) {
    const p = settled(a); p.feel(m, spot); watch(p, 60, `${a} > ${m}${spot ? ' aside' : ''}`, bad);
    p.feel(''); watch(p, 60, `${m} > ${a}`, bad);
  }
  assert.deepEqual([...bad].slice(0, 60), []);
});
test('from one mood to the next, beside the text', () => {
  const bad = new Set();
  for (const a in moods) for (const b in moods) { const p = settled('reading'); p.feel(a, TALK); watch(p, 30, a, bad); p.feel(b, TALK); watch(p, 12, `${a} > ${b}`, bad); }
  assert.deepEqual([...bad].slice(0, 40), []);
});
test('he answers to loudness, and reacts at once', () => {
  const p = settled('coffee'), mouth = l => { p.live.loud = l; p.tick(); return p.p.mouth; };
  p.feel('speak', TALK); for (let i = 0; i < 40; i++) p.tick();
  assert.deepEqual([mouth(0), mouth(.1), mouth(.5), mouth(.9), mouth(0)], [0, 1, 2, 3, 0]);
  const q = settled('sleep'); q.feel('listen', TALK); let n = 0; while (q.p.eyes === 'shut' && n < 50) { q.tick(); n++; } assert.ok(n <= 8, `awake after ${n} ticks`);
});
import { Watch, CLOCK_H } from './app/src/main/assets/ui/watch.js';
const minute = m => `${String((m / 60 | 0) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
/** Light per pixel over a day of rest, in minutes of full brightness. */
export function light(W = 195, H = 90) {
  const w = new Watch(W, H), sum = new Float64Array(W * H), lin = v => (v / 255) ** 2.2; let drawn = 0;
  for (let m = 0; m < 1440; m++) for (let t = 0; t < 480;) {
    const n = Math.min(480 - t, w.draw(m, minute(m), minute(m - 1 + 1440), t, m < 360 || m >= 1320)); drawn++;
    for (let i = 0; i < sum.length; i++) if (w.c.own[i]) sum[i] += (.21 * lin(w.c.d[i * 4]) + .72 * lin(w.c.d[i * 4 + 1]) + .07 * lin(w.c.d[i * 4 + 2])) * n / 480;
    t += n;
  }
  return { sum, drawn, w };
}
// 9.3 and 2.64 is what the plain clock gave that was here before.
test('the resting screen spares the display', () => {
  const { sum, drawn } = light(), all = [...sum].sort((a, b) => a - b), mean = sum.reduce((a, b) => a + b) / sum.length, most = all.at(-1);
  console.log(`# light per pixel in a day: mean ${mean.toFixed(2)}, most ${most.toFixed(2)} minutes of full brightness; ${(drawn / 1440).toFixed(0)} pictures a minute`);
  assert.ok(most < 9.3 && mean < 2.64, `a pixel gets ${most}`); assert.ok(drawn / 1440 < 120);
});
test('resting: always whole, never in front of the time, no jumps', () => {
  const w = new Watch(195, 90), bad = new Set(); let last = null;
  for (let m = 1000; m < 1024; m++) for (let t = 0; t < 480; t++) {
    const digits = new Set(), hit = []; const set = w.c.set.bind(w.c);
    w.c.set = (x, y, v) => { const k = y * 195 + x; if (x < 0 || y < 0 || x >= 195 || y >= 90) bad.add(`outside in ${m % 6}`); if (w.c.kind === 1) { if (digits.has(k)) hit.push(k); } else if (v === 0x60584E) digits.add(k); set(x, y, v); };
    w.draw(m, minute(m), minute(m - 1), t); delete w.c.set;
    if (hit.length > 12) bad.add(`before the time in ${m % 6} at ${t}: ${hit.length}`);
    let left = 195, high = 90; for (let i = 0; i < w.c.own.length; i++) if (w.c.own[i] === 1) { left = Math.min(left, i % 195); high = Math.min(high, i / 195 | 0); }
    if (last && Math.max(Math.abs(left - last[0]), Math.abs(high - last[1])) > 9) bad.add(`jumps in ${m % 6} at ${t}: ${left - last[0]},${high - last[1]}`); last = [left, high];
  }
  assert.deepEqual([...bad], []);
});
