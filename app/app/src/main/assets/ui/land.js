// The landscape behind the mascot, the big digits of the time, and what he does on which day.
import { Px } from './px.js';
export const W = 216, H = 99, HORIZON = 81;

/** The part of the day, with sunrise and sunset moving through the year. */
export function phase(t) {
  const h = t.getHours() + t.getMinutes() / 60, m = t.getMonth();
  const rise = [8, 7.3, 6.5, 6.3, 5.4, 5, 5.2, 6, 6.8, 7.5, 7.3, 8][m], set = [16.7, 17.6, 18.5, 20.3, 21, 21.5, 21.3, 20.5, 19.4, 18.3, 16.5, 16.2][m];
  return h < rise - .7 || h > set + .7 ? 'night' : h < rise + .7 ? 'dawn' : h > set - .7 ? 'dusk' : 'day';
}
const mix = (a, b, n, of) => [16, 8, 0].reduce((o, s) => o | ((a >> s & 255) + Math.trunc(((b >> s & 255) - (a >> s & 255)) * n / of)) << s, 0);
const WET = ['rainy', 'pouring', 'lightning-rainy', 'snowy-rainy', 'hail'];

/** The picture, and the text color that reads well on its sky. */
export function backdrop(t, cond, act) {
  const c = new Px(W, H), ph = phase(t), m = t.getMonth() + 1, grim = WET.includes(cond) || ['cloudy', 'fog', 'snowy'].includes(cond);
  const [top, bottom] = ph === 'day' && grim ? [0xB4C2CF, 0xD5DEE6] : { night: [0x0E1430, 0x243056], dawn: [0x3A3358, 0x8A4B5E], dusk: [0x332B57, 0x8F4A4A], day: [0x9FD0F5, 0xD6ECFB] }[ph];
  for (let y = 0; y < HORIZON; y++) c.r(0, y, W, 1, mix(top, bottom, Math.trunc(y * 10 / HORIZON), 9));
  if (ph === 'night') {
    for (let i = 0; i < 36; i++) { const x = (i * 47 + 11) % W, y = (i * 29 + 5) % 62; if (!(y > 6 && y < 60 && x < 68)) c.set(x, y, [0xFFFFFF, 0xC9D4FF, 0x8C97C8][i % 3]); } // calm behind the words
    c.disc(126, 13, 6, 0xF6EBC4).disc(123, 11, 5, top);
  } else if (ph === 'day' && !grim) c.disc(126, 13, 7, 0xFFE07A).disc(126, 13, 5, 0xFFD042);
  if (ph === 'day' || grim) for (const [x, y] of [[92, 10], [112, 24]]) { const v = grim ? mix(top, 0x7D8A96, 1, 3) : 0xFFFFFF; c.r(x, y, 16, 3, v).r(x + 3, y - 2, 9, 2, v); }
  // The ground says the season.
  const beach = act === 'beach';
  if (beach) c.r(0, HORIZON - 5, W, 5, 0x3FA2D8).r(0, HORIZON - 1, W, 1, 0xFFFFFF);
  let [ground, tuft] = beach ? [0xEBCF8E, 0xD9B870] : m === 12 || m <= 2 || cond === 'snowy' ? [0xEAF1F8, 0xCBD8E6] : m === 10 || m === 11 ? [0xA98A4B, 0xC96A2B] : m === 9 ? [0x9DAA4E, 0xC9A23B] : [0x6DB35A, 0x4F9443];
  if (ph !== 'day') [ground, tuft] = [ground, tuft].map(v => ph === 'night' ? mix(v, 0x10183A, 6, 10) : mix(v, 0x3A3358, 4, 10));
  if (!beach) for (let x = 0; x < W; x++) { const h = 3 + Math.trunc(Math.abs((x + 20) % 70 - 35) / 7); c.r(x, HORIZON - h, 1, h, mix(ground, bottom, 5, 10)); }
  c.r(0, HORIZON, W, H - HORIZON, ground);
  for (let i = 0; i < 40; i++) c.r((i * 37 + 9) % W, HORIZON + 2 + (i * 13) % (H - HORIZON - 3), 2, 1, tuft);
  if (cond === 'snowy' || cond === 'snowy-rainy') for (let i = 0; i < 30; i++) { const x = (i * 53 + 7) % W, y = (i * 17 + 3) % HORIZON; if (x > 66) c.set(x, y, 0xFFFFFF); }
  return { pic: c, ink: ph === 'day' ? '#1b2a3a' : '#ffffff' };
}

const GLYPH = {
  0: [' ### ', '#   #', '#   #', '#   #', '#   #', '#   #', ' ### '], 1: ['  #  ', ' ##  ', '  #  ', '  #  ', '  #  ', '  #  ', ' ### '], 2: [' ### ', '#   #', '    #', '  ## ', ' #   ', '#    ', '#####'],
  3: [' ### ', '#   #', '    #', '  ## ', '    #', '#   #', ' ### '], 4: ['#   #', '#   #', '#   #', '#####', '    #', '    #', '    #'], 5: ['#####', '#    ', '#### ', '    #', '    #', '#   #', ' ### '],
  6: [' ### ', '#    ', '#    ', '#### ', '#   #', '#   #', ' ### '], 7: ['#####', '    #', '   # ', '  #  ', '  #  ', '  #  ', '  #  '], 8: [' ### ', '#   #', '#   #', ' ### ', '#   #', '#   #', ' ### '],
  9: [' ### ', '#   #', '#   #', ' ####', '    #', '    #', ' ### '], ':': [' ', ' ', '#', ' ', '#', ' ', ' '],
};
/** Where the pixels of a time are: [x, y, which character] */
export function digits(s) {
  const out = []; let x = 0;
  [...s].forEach((ch, n) => { const g = GLYPH[ch]; if (!g) return; g.forEach((row, y) => [...row].forEach((v, i) => { if (v === '#') out.push([x + i, y, n]); })); x += g[0].length + 1; });
  return { at: out, w: x - 1 };
}
export function bigTime(s, ink) { const c = new Px(27, 7); for (const [x, y] of digits(s).at) c.set(x, y, ink); return c; }

/** Easter Sunday (Gauss) */
function easter(y) {
  const q = Math.trunc, a = y % 19, b = q(y / 100), c = y % 100, h = (19 * a + b - q(b / 4) - q((8 * b + 13) / 25) + 15) % 30, l = (32 + 2 * (b % 4) + 2 * q(c / 4) - h - c % 4) % 7, n = h + l - 7 * q((a + 11 * h + 22 * l) / 451) + 114;
  return new Date(y, q(n / 31) - 1, n % 31 + 1);
}
// On ordinary days a different one each hour.
const MONTHS = [['snowman', 'sled'], ['sled', 'snowman', 'reading'], ['kite', 'garden'], ['garden', 'kite'], ['garden', 'football'], ['football', 'icecream'], ['beach', 'icecream'],
  ['icecream', 'beach', 'football'], ['reading', 'kite', 'leaves'], ['leaves', 'reading'], ['lantern', 'leaves', 'reading'], ['tree', 'snowman', 'sled']];
/** What he does now. Nights are for sleeping, holidays go first, and when it really rains he takes an umbrella. */
export function pick(t, cond) {
  const h = t.getHours(), m = t.getMonth() + 1, d = t.getDate(), newYear = m === 12 && d === 31 && h >= 18 || m === 1 && d === 1 && h < 2;
  if ((h >= 22 || h < 6) && !newYear) return 'sleep';
  const days = Math.round((easter(t.getFullYear()) - new Date(t.getFullYear(), m - 1, d)) / 864e5);
  if (newYear) return 'fireworks';
  if (m === 12 && d >= 24 && d <= 26) return 'presents';
  if (m === 2 && d === 14) return 'hearts';
  if (days >= -1 && days <= 7) return 'eggs';
  if (m === 10 && d >= 25) return 'halloween';
  if (h < 9) return 'coffee';
  if (WET.includes(cond)) return 'umbrella';
  const list = MONTHS[m - 1], day = Math.round((new Date(t.getFullYear(), m - 1, d) - new Date(t.getFullYear(), 0, 0)) / 864e5);
  return list[(day + h) % list.length];
}
