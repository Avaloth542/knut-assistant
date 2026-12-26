// The mascot: how he looks, what he does on ordinary days, how he reacts, and how he gets from one to the other.
// All positions are whole pixels of a 64 wide scene; his feet stand on FLOOR. One tick is an eighth of a second.
import { Px, BODY, SOLID, SOFT, COVER } from './px.js';
export const FLOOR = 48, TICK = 125;
const coat = 0x35507F, dark = 0x22365A, belly = 0xF3F0E8, beak = 0xF29A2E, web = 0xD97F1A, black = 0x1F1B18, white = 0xFFFFFF, red = 0xD6382F, green = 0x3E8E4A, brown = 0x7A4E2D, gold = 0xF4C542, blue = 0x3F7FD0, pink = 0xF28CB0, grey = 0x9AA3AD, steam = 0xDDE3EA, sky = 0x9CCBF2;
const wave = (t, every, ...v) => v[Math.floor(t / every) % v.length];

/** x: left edge; up: above the floor; drop: how far the legs are bent, 4 = none to be seen; l, r: the arms, below 0 raised; dx, dy: where he looks. */
export const STAND = { x: 0, up: 0, drop: 0, l: 0, r: 0, dx: 0, dy: 0, eyes: '', mouth: 0, legs: '' };
export const top = p => FLOOR - 19 - p.up + p.drop;

export function body(c, p, step = -1) {
  const { x } = p, y = top(p), leg = 4 - p.drop; c.as(BODY);
  const round = (w, h, v, dx, dy) => c.r(x + dx + 2, y + dy, w - 4, 1, v).r(x + dx + 1, y + dy + 1, w - 2, 1, v).r(x + dx, y + dy + 2, w, h - 2, v);
  round(24, 15, coat, 0, 0); c.r(x, y + 13, 24, 2, dark);
  c.r(x + 4, y + 2, 7, 1, belly).r(x + 13, y + 2, 7, 1, belly).r(x + 3, y + 3, 18, 6, belly).r(x + 4, y + 9, 16, 6, belly); // the face with a point of dark in the middle, and the belly
  c.r(x - 1, y + 6 + p.l, 1, 4, dark).r(x - 3, y + 6 + p.l, 2, 4, coat).r(x + 24, y + 6 + p.r, 1, 4, dark).r(x + 25, y + 6 + p.r, 2, 4, coat); // flippers
  if (leg > 2) c.r(x + 1, y + 15, 22, leg - 2, dark).r(x + 5, y + 15, 14, leg - 2, belly);
  [3, 14].forEach((l, i) => { const up = step >= 0 && (step + i) % 2 || p.legs === 'tap' && i || p.legs === 'kick' && i ? 1 : 0, h = Math.min(2, leg); if (h > 0) c.r(x + l + (p.legs === 'kick' && i ? 2 : 0), y + 15 + leg - h - (leg > 2 ? up : 0), 7, h, beak); });
  const e = (ox, ...rows) => c.art(x + ox + p.dx, y + 4 + p.dy, { '#': black, o: white, g: grey }, ...rows), both = (...rows) => { e(5, ...rows); e(15, ...rows); };
  if (p.eyes === 'shut') both('', '', ' ###'); else if (p.eyes === 'happy') both('  # ', ' # #'); else if (p.eyes === 'wide') both(' ###', ' #o#', ' ###', ' ###', ' ###');
  else if (p.eyes === 'sad') { e(5, '   #', ' ## ', ' ## ', ' ## '); e(15, '#   ', ' ## ', ' ## ', ' ## '); } else if (p.eyes === 'half') both('', ' ###', ' ## ', ' ## ');
  else if (p.eyes === 'odd') { e(5, ' ## ', ' ## ', ' ## ', ' ## '); e(15, '', '', ' ## ', ' ## '); } else if (p.eyes === 'tight') { e(5, '#   ', ' ## ', '#   '); e(15, '   #', ' ## ', '   #'); }
  else if (p.eyes === 'shades') { e(2, '####################', ' #######    ####### ', ' #gg####    #gg#### ', ' #######    ####### ', ' #######    ####### '); } else { e(5, ' ## ', ' ## ', ' ## ', ' ## '); e(15, ' ## ', ' ## ', ' ## ', ' ## '); }
  const bx = x + 10 + p.dx, by = y + 8 + p.dy; c.r(bx, by, 4, 1, beak); // the beak opens downwards
  if (!p.mouth) c.r(bx + 1, by + 1, 2, 1, web); else c.r(bx, by + 1, 4, p.mouth, black).r(bx + 1, by + p.mouth, 2, 1, p.mouth > 1 ? pink : black).r(bx + 1, by + 1 + p.mouth, 2, 1, web);
}

// ---- things he wears

const santa = (c, p) => { const x = p.x, y = top(p); c.as(COVER).r(x + 5, y - 2, 14, 2, white).r(x + 6, y - 5, 12, 3, red).r(x + 9, y - 7, 10, 2, red).r(x + 14, y - 9, 6, 2, red).r(x + 19, y - 8, 3, 3, white); };
const scarf = (c, p, v) => { const y = top(p); c.as(COVER).r(p.x - 1, y + 10, 26, 3, v).r(p.x + 17, y + 13, 4, 4, v); };
const nightcap = (c, p) => { const x = p.x, y = top(p); c.as(COVER).r(x + 4, y - 2, 16, 2, white).r(x + 5, y - 5, 14, 3, blue).r(x + 11, y - 7, 10, 2, blue).r(x + 19, y - 5, 4, 3, blue).r(x + 21, y - 2, 3, 3, white); };
const heart = (c, x, y, v) => c.as(SOFT).art(x, y, { '#': v }, ' # # ', '#####', '#####', ' ### ', '  #  ');
const hand = p => [p.x + 27, top(p) + 7 + p.r]; // just beyond the right hand
const above = (c, p, v, ...rows) => c.as(SOFT).art(p.x + 10, top(p) - rows.length - 3, { '#': v }, ...rows);
const mark = (c, p, v) => above(c, p, v, ' ## ', ' ## ', ' ## ', '    ', ' ## ');
const ask = (c, p, v) => above(c, p, v, ' ### ', '#   #', '   # ', '  #  ', '     ', '  #  ');
const blink = t => t % 34 === 30 ? 'shut' : '';

/** What he does by himself. pose: how he stands at tick t; back and front: what is drawn behind and before him; wear: stays on in every mood. */
export const acts = {
  sleep: { // He lies on the mattress; the blanket covers his legs, stretched out to the right.
    pose: () => ({ x: 13, up: 8, drop: 4, eyes: 'shut' }),
    back(c) {
      c.as(SOFT).r(3, 25, 4, 23, 0x5A3A6E).r(3, 23, 4, 2, 0x7A5590).r(57, 34, 3, 14, 0x5A3A6E); // headboard and foot
      c.as(SOLID).r(7, 40, 50, 5, 0xE9E2F2).r(7, 45, 50, 2, 0x6B4A8C); c.as(SOFT).r(7, 29, 7, 11, white).r(8, 28, 5, 1, white).r(7, 38, 7, 2, 0xD5CCE2);
    },
    front(c, p, t) {
      const b = wave(t, 12, 0, 1); nightcap(c, p); c.as(COVER);
      c.r(9, 33 - b, 31, 10 + b, 0x8E6BB8).r(40, 34, 2, 9, 0x8E6BB8).r(42, 35, 12, 8, 0x8E6BB8).r(54, 33, 3, 10, 0x8E6BB8); // over him, his legs, his feet
      c.r(9, 33 - b, 31, 2, 0xB79AD8).r(42, 35, 12, 1, 0xA584CB).r(54, 33, 3, 1, 0xA584CB).r(14, 39, 40, 1, 0x7E5CA8);
      const n = Math.floor(t / 10) % 5; for (let i = 0; i < Math.min(n, 3); i++) c.as(SOFT).art(43 + i * 6, 22 - i * 7, { z: white }, 'zzzz', '  z ', ' z  ', 'zzzz');
    },
  },
  coffee: {
    pose: t => ({ x: 10, eyes: wave(t, 10, '', '', 'shut', 'happy'), r: wave(t, 10, 0, 0, -2, 0) }),
    front(c, p, t) {
      c.as(SOLID).r(40, 36, 20, 2, brown).r(42, 38, 2, 10, brown).r(56, 38, 2, 10, brown).r(45, 28, 9, 8, white).r(54, 30, 2, 1, white).r(55, 31, 1, 3, white).r(54, 34, 2, 1, white).r(46, 28, 7, 1, brown);
      for (let i = 0; i < 3; i++) { const f = Math.floor(t / 5) + i; c.as(SOFT).r(46 + i * 3 + f % 2, 21, 1, 3, steam).r(46 + i * 3 + (f + 1) % 2, 24, 1, 3, steam); }
    },
  },
  tree: {
    pose: t => ({ x: 5, up: wave(t, 2, 0, 1, 2, 1, 0, 0, 0, 0, 0, 0), eyes: 'happy', r: wave(t, 10, 0, -3) }),
    back(c, p, t) {
      c.as(SOLID).r(46, 43, 4, 5, brown);
      for (let i = 0; i < 4; i++) { const w = 8 + i * 5, x = 48 - (w >> 1); c.r(x, 12 + i * 8, w, 8, green).r(x - 1, 18 + i * 8, w + 2, 2, 0x2F7039); }
      c.art(45, 6, { '*': gold }, '   *', ' *****', '  ***', ' ** **');
      [[47, 15], [44, 23], [51, 25], [42, 31], [48, 33], [54, 32], [40, 39], [46, 41], [55, 40]].forEach(([x, y], i) => c.r(x, y, 2, 2, [red, gold, blue, pink][(i + Math.floor(t / 8)) % 4]));
    },
    wear: santa,
  },
  presents: {
    wear: santa,
    pose: t => ({ x: 4, up: wave(t, 2, 0, 1, 3, 3, 1, 0, 0, 0, 0, 0, 0, 0), eyes: 'happy', l: wave(t, 2, 0, -2, -4, -4, -2, 0, 0, 0, 0, 0, 0, 0), r: wave(t, 2, 0, -2, -4, -4, -2, 0, 0, 0, 0, 0, 0, 0) }),
    front(c, p, t) {
      const lid = wave(t, 2, 0, 0, 2, 5, 7, 8, 7, 5, 2, 1, 0, 0);
      c.as(SOLID).r(40, 34, 18, 14, red).r(48, 34, 3, 14, gold).r(38, 30 - lid, 22, 4, 0xB32B24).r(48, 30 - lid, 3, 4, gold).art(45, 27 - lid, { o: gold }, ' oo  oo', 'o  oo  o', ' oooooo');
      if (lid > 1) [[43, 30], [48, 28], [54, 31], [51, 32]].forEach(([x, y], i) => c.as(SOFT).set(x, y - (lid >> 1) + i % 2, [gold, white, pink, blue][i]));
      c.as(SOLID).r(34, 42, 6, 6, blue).r(37, 42, 1, 6, white);
    },
  },
  fireworks: {
    pose: t => ({ x: 20, up: wave(t, 2, 0, 1, 3, 4, 3, 1, 0, 0), eyes: 'happy', l: wave(t, 2, 0, -2, -5, -6, -5, -2, 0, 0), r: wave(t, 2, 0, -2, -5, -6, -5, -2, 0, 0) }),
    back(c, p, t) {
      [[9, 14], [53, 10], [56, 30]].forEach(([x, y], k) => {
        const s = (t + k * 7) % 20, r = Math.min(9, 1 + (s >> 1)); if (s > 16) return;
        for (const [a, b] of [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]]) c.as(SOFT).set(x + a * r, y + b * r, [gold, pink, 0x7FD0FF][k]), s < 12 && r > 1 && c.set(x + a * (r - 1), y + b * (r - 1), white);
      });
    },
    front(c, p) { for (let i = 0; i < 5; i++) c.as(COVER).r(p.x + 7 + i, top(p) - 1 - i * 2, 10 - i * 2, 2, [blue, gold, blue, gold, red][i]); },
  },
  snowman: {
    pose: t => ({ x: 3, eyes: wave(t, 12, '', 'happy'), r: wave(t, 2, 0, -1, -3, -5, -5, -3, -1, 0, 0, 0, 0, 0) }),
    front(c, p, t) {
      scarf(c, p, red); c.as(SOLID).disc(49, 40, 8, white).disc(49, 28, 6, 0xF3F7FB).disc(49, 18, 4, white);
      c.r(47, 17, 1, 1, black).r(51, 17, 1, 1, black).r(49, 18, 4, 1, 0xF08A24).r(44, 13, 11, 1, black).r(46, 8, 7, 5, black); for (const y of [26, 30, 38]) c.r(49, y, 1, 1, black);
      c.line(55, 27, 61, wave(t, 12, 22, 24), brown).line(43, 27, 39, 24, brown);
      const [x, y] = hand(p); c.as(SOFT).disc(x + 2, y - wave(t, 2, 0, 1, 3, 6, 8, 6, 3, 1, 0, 0, 0, 0), 2, white); // the next snowball
    },
  },
  sled: {
    pose: t => ({ x: 18 + wave(t, 4, 0, 1, 2, 1), up: 5, eyes: 'happy', l: wave(t, 4, 0, -2, -3, -2) }),
    front(c, p, t) {
      const d = p.x - 18; scarf(c, p, blue); c.as(SOLID).r(12 + d, 43, 38, 2, 0xC4682B).r(16 + d, 45, 2, 2, brown).r(42 + d, 45, 2, 2, brown).r(10 + d, 47, 42, 1, grey).r(51 + d, 44, 1, 3, grey);
      for (let i = 0; i < 5; i++) { const x = 11 - (i * 5 + t) % 14; if (x >= 0) c.as(SOFT).r(x, 36 + i * 2, 2, 1, white); }
    },
  },
  hearts: {
    pose: t => ({ x: 20, up: wave(t, 4, 0, 1), eyes: 'happy' }),
    front(c, p, t) { heart(c, 5, 30 - t % 24, red); heart(c, 53, 26 - (t + 12) % 24, pink); heart(c, 30, 12 + wave(t, 8, 0, 1), red); const [x, y] = hand(p); c.as(SOFT).r(x + 2, y - 2, 1, 9, green).r(x, y, 2, 1, green).disc(x + 2, y - 4, 2, red); },
  },
  kite: {
    pose: () => ({ x: 4, eyes: 'happy', r: -4, dx: 1, dy: -1 }),
    front(c, p, t) {
      const x = 50 + wave(t, 6, 0, 1, 2, 1), y = 11 + wave(t, 6, 0, -1, 0, 1), [hx, hy] = hand(p); c.as(SOFT).line(hx, hy, x, y + 6, white);
      for (let i = 0; i < 7; i++) c.r(x - i, y - 6 + i, 2 * i + 1, 1, red).r(x - 6 + i, y + 1 + i, 13 - 2 * i, 1, gold);
      for (let i = 0; i < 3; i++) c.r(x - 2 - i * 3 + (Math.floor(t / 6) + i) % 2, y + 9 + i * 3, 3, 1, blue);
    },
  },
  eggs: {
    pose: t => ({ x: 3, eyes: wave(t, 16, '', 'happy'), r: wave(t, 4, 0, -1, -2, -1) }),
    front(c, p, t) {
      const y = top(p); for (const x of [p.x + 4, p.x + 16]) c.as(COVER).r(x, y - 10, 4, 10, white).r(x + 1, y - 8, 2, 7, pink); // ears
      const egg = (x, y, a, b) => { c.as(SOLID).r(x + 2, y, 5, 1, a).r(x + 1, y + 1, 7, 2, a).r(x, y + 3, 9, 5, a).r(x + 1, y + 8, 7, 2, a).r(x + 2, y + 10, 5, 1, a); for (let i = 0; i < 9; i += 2) c.r(x + i, y + 4 + i / 2 % 2, 1, 2, b); };
      egg(40, 37, blue, white); egg(51, 37, pink, gold); egg(45, 27, gold, red);
      const [hx, hy] = hand(p); c.as(SOFT).line(hx, hy, hx + 5, hy - 3, brown).r(hx + 5, hy - 5, 2, 2, red); // paintbrush
    },
  },
  umbrella: {
    pose: t => ({ x: 20, r: -2, eyes: blink(t), dx: wave(t, 24, 0, 1, 0, -1) }),
    back(c, p, t) {
      for (let i = 0; i < 9; i++) { const x = (i * 7 + 3) % 64, y = (i * 11 + t * 2) % 48; if (!(x > 12 && x < 56)) c.as(SOFT).r(x, y, 1, 3, sky); else if (y < 5) c.r(x, y, 1, 3, sky); }
      c.r(8, 48, 10, 1, 0x7FB4E3).r(48, 49, 12, 1, 0x7FB4E3);
    },
    front(c, p) { const [x, y] = hand(p); c.as(SOFT).r(x, 16, 1, y - 12, brown); [14, 24, 32, 38, 42].forEach((w, i) => c.r(34 - w / 2, 8 + i * 2, w, 2, i < 3 ? red : 0xB32B24)); c.r(34, 6, 1, 2, black); },
  },
  garden: {
    pose: t => ({ x: 2, eyes: 'happy', r: wave(t, 8, -2, -1) }),
    front(c, p, t) {
      const [x, y] = hand(p); c.as(SOFT).r(x, y - 2, 9, 7, blue).line(x + 9, y + 1, x + 13, y - 3, blue).r(x + 13, y - 4, 2, 3, blue);
      for (let i = 0; i < 3; i++) c.r(x + 14 + i, y + (t + i * 3) % 8, 1, 2, sky);
      [red, gold, pink].forEach((v, i) => { const fx = 44 + i * 8, h = 5 + (Math.floor(t / 10) + i) % 2; c.r(fx, 48 - h, 1, h, green).r(fx + 1, 46, 2, 1, green).disc(fx, 46 - h, 2, v).set(fx, 46 - h, white); });
    },
  },
  football: {
    pose: t => ({ x: 6, up: wave(t, 2, 0, 0, 1, 0, 0, 0, 0, 0), eyes: wave(t, 8, '', 'happy'), dy: wave(t, 2, 1, 0, -1, -1, -1, -1, 0, 0), dx: 1, legs: wave(t, 2, 'kick', 'kick', '', '', '', '', '', '') }),
    front(c, p, t) { const x = 43, y = wave(t, 2, 42, 35, 28, 22, 18, 22, 28, 35); c.as(SOFT).disc(x, y, 5, white).r(x - 1, y - 1, 3, 3, black); for (const [a, b] of [[-5, 0], [4, 0], [0, -5], [0, 4]]) c.r(x + a, y + b, 2, 2, black); },
  },
  beach: {
    pose: t => ({ x: 8, eyes: 'shades', r: wave(t, 20, 0, -2) }),
    front(c, p, t) {
      c.as(SOLID).r(50, 14, 1, 34, white); [8, 16, 22, 26].forEach((w, i) => { for (let j = 0; j < w; j++) c.r(50 - w / 2 + j, 10 + i * 2, 1, 2, [red, white][((j + w / 2) >> 2) % 2]); });
      c.as(SOLID).r(38, 39, 5, 9, gold).r(38, 38, 5, 1, white).r(41, 33, 1, 5, red); const x = 54 + wave(t, 6, 0, 1, 2, 1); c.as(SOFT).r(x, 45, 5, 3, red).r(x - 1, 43, 1, 2, red).r(x + 5, 43, 1, 2, red); // juice and a crab
    },
  },
  icecream: {
    pose: t => ({ x: 6, up: wave(t, 8, 0, 1), eyes: wave(t, 10, '', 'happy', 'shut', 'happy'), r: -1 }),
    front(c, p, t) {
      const [hx, hy] = hand(p), x = hx + 4, y = hy - 11; c.as(SOFT).disc(x, y, 4, pink).disc(x + 6, y, 4, 0xFFF3D6).disc(x + 3, y - 6, 4, 0x8B5A3C).r(x + 3, y - 12, 2, 2, red);
      for (let i = 0; i < 7; i++) c.r(x - 3 + i, y + 4 + i * 2, 13 - i * 2, 2, 0xD9A05B); c.r(x - 1, y + 4 + Math.min(8, Math.floor(t / 6) % 14), 1, 2, pink);
    },
  },
  reading: {
    pose: t => ({ x: 20, eyes: blink(t), dy: 1, dx: wave(t, 5, -1, -1, 0, 0, 1, 1), l: 1, r: 1 }),
    back: c => c.as(SOLID).r(2, 44, 12, 4, red).r(3, 40, 10, 4, green).r(2, 36, 11, 4, gold),
    front(c, p, t) {
      const x = p.x - 3, y = top(p) + 8; c.as(COVER).r(x, y + 1, 15, 9, blue).r(x + 16, y + 1, 15, 9, blue).r(x + 1, y, 14, 9, white).r(x + 16, y, 14, 9, white);
      for (let i = 0; i < 3; i++) c.r(x + 3, y + 2 + i * 2, 10, 1, grey).r(x + 18, y + 2 + i * 2, 10 - i * 2, 1, grey);
      const turn = t % 48; if (turn > 42) c.r(x + 27 - (turn - 42) * 5, y - 1, 3, 10, 0xF1EEE6); // a page
    },
  },
  leaves: {
    pose: t => ({ x: 4, eyes: wave(t, 16, '', 'happy'), r: wave(t, 4, 0, -1, -2, -1) }),
    front(c, p, t) {
      const cols = [0xD9702B, 0xC23B22, gold, 0xA8562A], [hx, hy] = hand(p), x = 37 + wave(t, 4, 0, 1, 2, 1); c.as(SOFT).line(hx, hy, x, 46, brown).r(x - 3, 46, 7, 2, grey);
      for (let i = 0; i < 34; i++) { const lx = 45 + (i * 7) % 18, h = Math.max(1, 9 - Math.trunc(Math.abs(lx - 53) * 8 / 10)); c.r(lx, 47 - (i * 5) % h, 2, 1, cols[i % 4]); }
      for (let i = 0; i < 5; i++) c.r((i * 13 + (t >> 1)) % 62, (i * 9 + (t >> 1)) % 24, 2, 2, cols[i % 4]);
    },
  },
  halloween: {
    pose: t => ({ x: 6, eyes: wave(t, 16, '', 'happy'), dx: wave(t, 16, 1, 0) }),
    wear(c, p) { const y = top(p); c.as(COVER).r(p.x - 2, y - 1, 28, 2, 0x3B2A55); for (let i = 0; i < 5; i++) c.r(p.x + 5 + i, y - 3 - i * 2, 14 - i * 3 + (i >> 1), 2, 0x3B2A55); c.r(p.x + 5, y - 3, 14, 1, 0xF08A24); },
    front(c, p, t) {
      c.as(SOLID).r(41, 35, 18, 13, 0xF08A24).r(39, 37, 22, 9, 0xF08A24).r(45, 35, 1, 13, 0xC96A12).r(54, 35, 1, 13, 0xC96A12).r(49, 32, 3, 3, green);
      c.art(43, 38, { '#': wave(t, 3, gold, 0xFFE58A, gold, 0xE8A92E) }, '  #       #  ', ' ###     ### ', '             ', '#  #  #  #  #', '#############', ' ### ### ### ');
      const g = 6 + wave(t, 5, 0, 1, 2, 3, 2, 1); c.as(SOFT).r(44, g, 10, 14, white).r(45, g - 1, 8, 1, white); for (let i = 0; i < 3; i++) c.r(44 + i * 4, g + 14, 2, 2, white); c.r(46, g + 4, 2, 3, black).r(50, g + 4, 2, 3, black);
    },
  },
  lantern: {
    pose: () => ({ x: 4, eyes: 'happy', r: -3 }),
    front(c, p, t) {
      scarf(c, p, green); const [hx, hy] = hand(p), x = 46 + wave(t, 8, -1, 0, 1, 0), y = 18; c.as(SOFT).line(hx, hy, 46, 14, brown).r(46, 14, 1, 3, black);
      c.disc(x, y + 6, 7, wave(t, 6, gold, 0xFFD870, gold, 0xF2B632)).r(x - 7, y + 6, 15, 1, 0xE0862A).r(x - 5, y + 2, 11, 1, 0xE0862A).r(x - 5, y + 10, 11, 1, 0xE0862A).r(x - 3, y - 2, 7, 1, red).r(x - 3, y + 13, 7, 1, red);
    },
  },
};

/** How he reacts. len: ends by itself after so many ticks. keep: what he was doing stays around him. live.loud: 0 to 1, how loud it is just now. */
export const moods = {
  woke: { len: 9, keep: true, pose: t => ({ up: [0, 2, 4, 5, 4, 2, 0, 0, 0][t] ?? 0, eyes: 'wide', l: t < 7 ? -5 : 0, r: t < 7 ? -5 : 0 }), front: (c, p, t, live) => mark(c, p, live.ink) },
  listen: {
    pose: (t, live) => ({ r: -4, eyes: blink(t), dx: wave(t, 28, 0, 1, 0, 0), up: live.loud > .55 ? 1 : 0, drop: live.loud > .2 && live.loud <= .55 ? 1 : 0 }),
    front(c, p, t, live) { [.5, 1, .7].forEach((k, i) => { const h = 1 + Math.round(8 * k * live.loud); c.as(SOFT).r(p.x + 29 + i * 2, top(p) + 5 - (h >> 1), 1, h, 0x8FC77E); }); },
  },
  think: {
    pose: t => ({ dx: wave(t, 20, 1, 1, -1), dy: -1, r: -1, eyes: blink(t) }),
    front(c, p, t, live) { const y = top(p); c.as(COVER).r(p.x + 15, y + 10, 4, 3, dark).r(p.x + 19, y + 11, 5, 2, dark); for (let i = 0; i < Math.floor(t / 4) % 4; i++) c.as(SOFT).r(p.x + 8 + i * 4, y - 5, 2, 2, live.ink); },
  },
  speak: { pose: (t, live) => ({ mouth: live.loud > .6 ? 3 : live.loud > .28 ? 2 : live.loud > .06 ? 1 : 0, eyes: blink(t), l: wave(t, 7, 0, -1, -2, -1, 0, 0), r: wave(t, 9, 0, 0, -2, -3, -1), up: live.loud > .8 ? 1 : 0 }) },
  wait: { pose: t => ({ legs: t % 24 < 12 && t % 4 < 2 ? 'tap' : '', dx: wave(t, 16, 0, -1, 0, 0), eyes: blink(t), l: -1 }), front: (c, p, t, live) => { if (t % 40 < 28) ask(c, p, live.ink); } },
  ask: { // holds up a sign until it is allowed or denied
    pose: t => ({ r: -8, eyes: wave(t, 20, '', '', 'wide'), up: t % 24 === 3 ? 1 : 0 }),
    front(c, p) { if (p.r > -7) return; const [x, y] = hand(p); c.as(SOFT).r(x, y - 8, 1, 11, brown).r(x - 6, y - 22, 14, 14, white).r(x - 5, y - 21, 12, 12, red).r(x, y - 19, 2, 5, white).r(x, y - 12, 2, 2, white); },
  },
  puzzled: { len: 22, pose: t => ({ eyes: 'odd', dx: wave(t, 3, -1, 0, 1, 0), l: -2, r: -2 }), front: (c, p, t, live) => ask(c, p, live.ink) },
  good: {
    len: 20, keep: true, pose: t => ({ up: wave(t, 1, 0, 2, 4, 5, 5, 4, 2, 0, 0, 0), eyes: 'happy', l: -5, r: -5 }),
    front(c, p, t) { [[-6, 2], [30, 0], [-4, 14], [31, 12], [12, -6]].forEach(([x, y], i) => { if ((t + i * 2) % 8 < 5) c.as(SOFT).art(p.x + x, top(p) + y, { '#': i % 2 ? gold : white }, ' # ', '###', ' # '); }); },
  },
  bad: { len: 30, pose: t => ({ drop: 2, eyes: 'sad', dy: 1, l: 2, r: 2, dx: t > 8 && t < 20 ? wave(t, 3, -1, 0, 1, 0) : 0 }), front(c, p, t) { c.as(COVER).r(p.x + 21, top(p) + 1 + Math.min(8, t % 15), 2, 3, sky); } },
  ring: {
    pose: t => ({ up: wave(t, 1, 0, 1, 2, 1), eyes: 'wide', l: wave(t, 2, -5, -2), r: -8 }),
    front(c, p, t) { if (p.r > -7) return; const [x, y] = hand(p), s = wave(t, 1, -1, 0, 1, 0); c.as(SOFT).r(x, y - 3, 1, 4, brown).r(x - 2 + s, y - 12, 5, 2, gold).r(x - 3 + s, y - 10, 7, 4, gold).r(x - 5 + s, y - 6, 11, 2, gold).r(x + 2 * s, y - 4, 2, 1, 0xB98A1E); if (t % 4 < 2) c.line(x + 8, y - 12, x + 10, y - 14, white).line(x + 8, y - 7, x + 11, y - 7, white).line(x - 8, y - 12, x - 10, y - 14, white); },
  },
  music: {
    bare: true,
    pose: t => ({ drop: wave(t, 2, 0, 1), eyes: wave(t, 24, 'happy', 'shut'), l: wave(t, 4, 0, -3), r: wave(t, 4, -3, 0) }),
    front(c, p, t, live) {
      const { x } = p, y = top(p); c.as(COVER).r(x + 1, y - 3, 22, 2, black).r(x - 2, y - 2, 3, 3, black).r(x + 23, y - 2, 3, 3, black).r(x - 3, y + 1, 3, 5, blue).r(x + 24, y + 1, 3, 5, blue); // headphones
      [[-9, 0], [29, 14]].forEach(([nx, s], i) => { const h = (t + s) % 28; if (h < 24) c.as(SOFT).art(x + nx + (h >> 2) % 2, y + 4 - (h >> 1), { '#': i ? gold : live.ink }, '  ##', '  # ', '  # ', '### ', '##  '); });
    },
  },
  work: {
    pose: t => ({ dy: 1, eyes: blink(t), l: wave(t, 2, 1, 2), r: wave(t, 2, 2, 1), dx: wave(t, 12, 0, 1, 0, -1) }),
    front(c, p, t) { const x = p.x + 1, y = FLOOR - 10; c.as(COVER).r(x, y, 22, 9, 0x5B6570).r(x + 1, y + 1, 20, 7, 0x77828E).r(x + 9, y + 3, 4, 3, beak).r(x - 2, y + 9, 26, 1, grey); if (t % 16 < 8) c.as(SOFT).art(p.x + 27, top(p) - 4, { '#': gold }, ' # ', '# #', ' # '); },
  },
  offline: {
    pose: t => ({ eyes: 'sad', r: -1, dx: 1, dy: wave(t, 20, 0, 1) }),
    front(c, p, t) { const [x, y] = hand(p), s = wave(t, 6, 0, 1); c.as(SOFT).r(x, y - 1, 4, 4, grey).r(x + 4, y - 1, 2, 1, white).r(x + 4, y + 2, 2, 1, white).line(x + 1, y + 3, x + 3 + s, y + 10, black).line(x + 3 + s, y + 10, x + 9, 47, black); },
  },
  petted: { len: 26, keep: true, pose: t => ({ eyes: 'happy', drop: wave(t, 2, 0, 1), l: -1, r: -1, dx: wave(t, 4, -1, 0, 1, 0) }), front: (c, p, t) => { heart(c, p.x - 8, top(p) + 4 - (t >> 1), red); if (t > 6) heart(c, p.x + 28, top(p) + 6 - (t - 6 >> 1), pink); } },
  mail: {
    len: 40, keep: true, pose: t => ({ eyes: t < 14 ? 'wide' : 'happy', dy: t < 14 ? -1 : 0, l: t < 10 ? 0 : -3 }),
    front(c, p, t) { const x = p.x - 15, y = Math.min(top(p) + 2 + p.l, top(p) - 22 + t * 2); c.as(SOFT).r(x, y, 12, 8, white).line(x, y, x + 5, y + 4, grey).line(x + 11, y, x + 6, y + 4, grey).r(x + 5, y + 4, 2, 2, red); },
  },
  notes: { // while you type
    pose: t => ({ dy: 1, dx: -1, l: -1, r: wave(t, 2, 1, 2), eyes: blink(t) }),
    front(c, p, t) { const x = p.x + 5, y = top(p) + 10; c.as(COVER).r(x, y, 13, 8, white).r(x, y, 13, 1, red); for (let i = 0; i < 3; i++) c.r(x + 2, y + 2 + i * 2, Math.min(9, Math.max(0, (t >> 1) % 30 - i * 9)), 1, grey); c.r(x + 12, y + 3 + wave(t, 2, 0, 1), 5, 2, gold); },
  },
  muted: { len: 20, keep: true, bare: true, pose: () => ({ eyes: 'shut', l: -4, r: -4 }), front: (c, p) => c.as(COVER).r(p.x - 3, top(p) + 1, 3, 5, red).r(p.x + 24, top(p) + 1, 3, 5, red).r(p.x - 1, top(p) - 3, 26, 2, red).r(p.x - 2, top(p) - 2, 2, 3, red).r(p.x + 24, top(p) - 2, 2, 3, red) },
  folder: { len: 20, pose: () => ({ eyes: 'happy', dy: 1, l: 1, r: 1 }), front: (c, p) => c.as(COVER).r(p.x + 4, top(p) + 8, 6, 2, 0xE0AE33).r(p.x + 4, top(p) + 9, 16, 8, gold).r(p.x + 4, top(p) + 11, 16, 1, 0xE0AE33) },
  bored: { len: 120, keep: false, pose: t => ({ drop: 3, eyes: 'half', dx: wave(t, 24, 1, 1, -1), r: wave(t, 4, 0, 1, 2, 1) }), front(c, p, t) { const [x, y] = hand(p), n = wave(t, 2, 1, 2, 3, 4, 3, 2); c.as(SOFT).r(x + 1, y, 1, n, white).disc(x + 1, Math.min(FLOOR - 2, y + n + 1), 1, red); } }, // a yo-yo
  sleepy: { len: 30, pose: t => ({ mouth: t > 5 && t < 22 ? 3 : t > 3 && t < 25 ? 1 : 0, eyes: t > 3 && t < 25 ? 'shut' : 'half', l: t > 5 && t < 20 ? -5 : 0, r: t > 5 && t < 20 ? -5 : 0, up: t > 8 && t < 18 ? 1 : 0 }) },
  stretch: { len: 26, pose: t => ({ eyes: t < 18 ? 'shut' : 'happy', l: t > 3 && t < 18 ? -8 : 0, r: t > 3 && t < 18 ? -8 : 0, up: t > 7 && t < 16 ? 2 : 0, drop: t < 4 ? 2 : 0 }) },
  wave: { len: 28, keep: false, pose: t => ({ eyes: 'happy', r: t < 24 ? wave(t, 2, -6, -8) : 0 }) },
  butterfly: {
    len: 72, keep: false, pose: t => { const x = Math.trunc(-14 + t * .8); return { dx: x < 4 ? -1 : x > 18 ? 1 : 0, dy: -1, eyes: x > 6 && x < 16 ? 'happy' : '' }; },
    front(c, p, t) { const x = p.x + Math.trunc(-14 + t * .8), y = top(p) - 11 + wave(t, 3, 0, 1, 2, 1); c.as(SOFT).art(x, y, { '#': 0xF08A24, b: black }, ...(t % 4 < 2 ? ['## ##', '##b##', ' #b# '] : [' # # ', ' #b# ', '  b  '])); },
  },
  sneeze: { len: 24, pose: t => ({ eyes: t < 9 ? 'half' : t < 14 ? 'tight' : '', dy: t < 9 ? -1 : 1, drop: t >= 9 && t < 14 ? 2 : 0, mouth: t < 9 && t > 3 ? 2 : t >= 9 && t < 12 ? 1 : 0 }), front(c, p, t) { if (t >= 9 && t < 14) for (let i = 0; i < 4; i++) c.as(SOFT).set(p.x + 28 + (t - 9) * 2 + i, top(p) + 6 + i * 2 % 5, white); } },
  juggle: {
    len: 64, keep: false, pose: t => ({ l: wave(t, 2, 0, -2), r: wave(t, 2, -2, 0), dy: -1, dx: wave(t, 3, -1, 0, 1, 0), eyes: t > 48 ? 'happy' : '' }),
    front(c, p, t) { for (let i = 0; i < 3; i++) { const a = ((t + i * 4) % 12) / 12, x = p.x - 2 + Math.round(27 * a), y = top(p) + 1 - Math.round(17 * Math.sin(Math.PI * a)); if (y < top(p) - 2) c.as(SOFT).r(x, y - 2, 3, 3, [red, gold, blue][i]); } },
  },
};
moods.stand = { pose: t => ({ eyes: blink(t), dx: wave(t, 30, 0, 0, -1) }) };
export const RARE = ['wave', 'butterfly', 'sneeze', 'juggle', 'stretch'];

const near = (a, b, most) => a < b ? Math.min(b, a + most) : Math.max(b, a - most);
const FAST = { up: 3, drop: 2, l: 3, r: 3, dx: 1, dy: 1 };

/** Him over time. Things go first, then he moves, then the new things come: so he never passes through anything, and nothing jumps. */
export class Pet {
  constructor(home = 66) { this.home = home; this.p = { ...STAND, ...acts.reading.pose(0) }; this.p.x += home; this.act = 'reading'; this.mood = ''; this.spot = null; this.t = 0; this.level = 6; this.on = 'reading'; this.step = 0; this.live = { loud: 0, ink: white }; }
  /** mood: one of moods, or '' for what he does by himself. spot: where to stand for it, or null for here. */
  feel(mood, spot = null) { if (mood === this.mood && spot === this.spot) return; if (mood !== this.mood) this.t = 0; this.mood = mood; this.spot = spot; }
  get what() { return moods[this.mood] || acts[this.act]; }
  /** Whether something moves so much that it has to be drawn often. */
  get lively() { return !!this.mood || this.level < 6 || this.on !== this.act || this.step > 0; }
  /** What he is doing when the screen comes on: no change to be seen. */
  begin(act) { this.act = this.on = act; this.level = 6; Object.assign(this.p, STAND, acts[act].pose(0)); this.p.x += this.home; }
  /** From beyond the edge of the screen: he comes walking in. */
  enter(x) { Object.assign(this.p, STAND, { x }); this.on = ''; this.level = 0; }
  tick() {
    const m = moods[this.mood], a = acts[this.act], p = this.p, goal = { ...STAND, ...a.pose(this.t) };
    if (m?.len && this.t >= m.len) { this.mood = ''; this.t = 0; return this.tick(); }
    const stays = !m || m.keep && this.spot == null && this.on === this.act, things = stays ? this.act : '';
    if (this.on !== things || this.on === things && things && this.level < 6) {
      if (this.on !== things) { // the old things go, he stands still
        this.level = Math.max(0, this.level - 2); if (this.level > 0 && this.on) return;
        this.on = things; this.level = 0;
      }
    }
    if (m) { // his own place in his scene, or the spot beside the text
      const at = stays ? { ...a.pose(0) } : {}, g = m.pose(this.t, this.live);
      Object.assign(goal, STAND, stays ? { up: at.up || 0, drop: at.drop || 0 } : {}, g, { x: this.spot != null ? this.spot - this.home : at.x ?? this.p.x - this.home });
      if (stays) { goal.up = (at.up || 0) + (g.up || 0); if (at.drop) goal.drop = at.drop; }
    }
    goal.x += this.home;
    const far = Math.abs(goal.x - p.x), walks = far > 2;
    if (walks && (p.up || p.drop)) { if (p.up) p.up = near(p.up, 0, 3); else p.drop = near(p.drop, 0, 2); this.t = 0; return; } // first down on his feet
    p.x = near(p.x, goal.x, ['woke', 'listen', 'ring', 'ask'].includes(this.mood) ? 3 : 2); // he hurries when you call
    this.step = walks ? this.step + 1 : 0;
    if (walks) { Object.assign(p, { eyes: '', mouth: 0, legs: '', l: near(p.l, this.step % 4 < 2 ? 0 : -1, 3), r: near(p.r, this.step % 4 < 2 ? -1 : 0, 3), dx: near(p.dx, goal.x > p.x ? 1 : -1, 1), dy: 0 }); this.t = this.mood === 'woke' ? this.t + 1 : 0; return; }
    let there = true;
    const high = p.up;
    for (const k in FAST) { p[k] = near(p[k], goal[k], k === 'drop' ? Math.min(2, 3 - Math.abs(p.up - high)) : FAST[k]); if ((k === 'up' || k === 'drop') && p[k] !== goal[k]) there = false; }
    Object.assign(p, { eyes: goal.eyes, mouth: goal.mouth, legs: goal.legs });
    if (this.on && this.level < 6 && (there || this.level > 0)) this.level = Math.min(6, this.level + 2);
    if (there || this.level === 6 || m) this.t++;
  }
  /** y: where the floor of his scene lies in the picture */
  draw(c, y) {
    c.clear(); const scene = acts[this.on], m = moods[this.mood], walking = this.step > 0; c.oy = y - FLOOR;
    const local = { ...this.p, x: this.p.x - this.home }, own = m && !walking && this.on === (m.keep && this.spot == null ? this.act : '');
    if (scene) { c.ox = this.home; c.level = this.level; scene.back?.(c, local, this.t); c.level = 6; }
    c.ox = 0; if (m && own) m.back?.(c, this.p, this.t, this.live);
    body(c, this.p, walking ? this.step >> 1 : -1);
    if (!m?.bare) acts[this.act].wear?.(c, this.p); // a hat stays on, whatever he does
    if (scene) { c.ox = this.home; c.level = this.level; scene.front?.(c, local, this.t); c.level = 6; }
    c.ox = 0; if (own || this.mood === 'woke') m.front?.(c, this.p, this.t, this.live);
  }
}
