// node --test app/ui.test.mjs
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { Store, nextTime, local } from './app/src/main/assets/ui/store.js';
const at = s => new Date(s).getTime();
test('repeating times', () => {
  assert.equal(local(new Date(nextTime(at('2026-12-25T07:00'), 'weekdays', at('2026-12-25T07:00')))), '2026-12-28T07:00');
  assert.equal(local(new Date(nextTime(at('2027-01-31T07:00'), 'monthly', at('2027-01-31T07:00')))), '2027-02-28T07:00');
  assert.equal(local(new Date(nextTime(at('2026-10-24T07:00'), 'daily', at('2026-10-24T08:00')))), '2026-10-25T07:00');
  assert.equal(local(new Date(nextTime(at('2026-12-01T07:00'), 'weekly', at('2026-12-20T07:00')))), '2026-12-22T07:00');
  assert.equal(nextTime(1, '', 2), null);
});
test('timers and lists', () => {
  let saved; const s = new Store(null, x => { saved = JSON.parse(JSON.stringify(x)); });
  assert.throws(() => s.add('alarm', NaN)); assert.throws(() => s.add('alarm', 1000));
  const t = s.add('timer', Date.now() + 1000, 'tea'); s.add('reminder', Date.now() + 500, 'x', { repeat: 'daily' });
  assert.equal(s.due(Date.now() + 2000).length, 2); assert.equal(s.times.length, 1); assert.equal(s.remove(t.id), false);
  s.listAdd('Shopping', ['Milk', 'milk']); s.listAdd('shopping ', ['Eggs']); assert.deepEqual(saved.lists, { Shopping: ['Milk', 'Eggs'] });
  s.listRemove('SHOPPING', ['milk']); assert.deepEqual(saved.lists.Shopping, ['Eggs']); assert.throws(() => s.listRemove('nope'));
  assert.deepEqual(new Store(saved, () => {}).lists, saved.lists);
});
import { level, drift, place, EDGE } from './app/src/main/assets/ui/rest.js';
test('the screen rests, and never when it is needed', () => {
  const m = 60000, at = (still, more) => level({ still: still * m, ...more });
  assert.deepEqual([at(1), at(3), at(11), at(600)], ['', 'idle', 'rest', 'rest']);
  assert.deepEqual([at(4, { night: true }), at(61, { night: true }), at(61, { night: true, waits: true })], ['rest', 'off', 'rest']);
  assert.deepEqual([at(2, { away: true }), at(16, { away: true })], ['rest', 'off']);
  assert.equal(at(600, { hold: true, night: true, away: true }), '');
});
test('nothing stays in one place, and moving shows no edge', () => {
  const all = [...Array(400).keys()].map(drift), at = [...Array(400).keys()].map(place);
  for (const [x, y] of all) assert.ok(Math.abs(x) < EDGE && Math.abs(y) < EDGE);
  assert.ok(new Set(all.map(String)).size > 200);
  const parts = new Set(at.map(([x, y]) => `${Math.floor(x * 8)},${Math.floor(y * 4)}`)); assert.equal(parts.size, 32); // every part of the screen
});

test('how long his words stay', async () => {
  const { stays, asks, SOON } = await import('./app/src/main/assets/ui/say.js');
  assert.equal(stays('The timer is running.'), SOON); assert.equal(SOON, 3000);
  const long = 'word '.repeat(60); assert.ok(stays(long) > 8000 && stays(long) < 15000 && stays(long) < stays(long, { heard: false }));
  assert.ok(stays('word '.repeat(2000)) <= 40000);
  for (const q of ['Which one?', 'Meinst du „morgen?“', 'Now? ']) assert.ok(asks(q) && stays(q) === Infinity, q);
  assert.equal(stays('That failed.', { vital: true }), Infinity); assert.ok(!asks('Why? Because.'));
});
test('the right side of the simple screen comes only when something is there', async () => {
  const { panelShows } = await import('./app/src/main/assets/ui/say.js'), none = { needs: [], timers: 0, asked: false };
  assert.equal(panelShows(none), false); assert.equal(panelShows({ ...none, needs: [{ kind: 'working' }] }), false);
  for (const more of [{ needs: [{ kind: 'reminder' }] }, { timers: 1 }, { asked: true }]) assert.equal(panelShows({ ...none, ...more }), true);
  const s = new Store(null, () => {}); assert.equal(s.until(), 0); s.add('alarm', Date.now() + 9e6); assert.equal(s.until(), 0);
  const t = s.add('timer', Date.now() + 5000); assert.equal(s.until(), t.at);
});
test('the corner says what is missing', async () => {
  const { missing } = await import('./app/src/main/assets/ui/say.js');
  assert.equal(missing({ linked: true, net: true }), ''); assert.equal(missing({ linked: false, net: true }), 'offline'); assert.equal(missing({ linked: false, net: false }), 'nonet');
});
