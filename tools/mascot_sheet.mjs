// node tools/mascot_sheet.mjs FOLDER   Every scene and mood of the mascot as one picture, and each as frames for a film (tools/mascot_film.py).
import { deflateSync, crc32 } from 'node:zlib';
import { mkdirSync, writeFileSync } from 'node:fs';
const ui = '../app/app/src/main/assets/ui/', { Px } = await import(ui + 'px.js'), { Pet, acts, moods, RARE } = await import(ui + 'pet.js'), { backdrop } = await import(ui + 'land.js'), { Watch } = await import(ui + 'watch.js').catch(() => ({}));
const out = process.argv[2] || 'data/screens/mascot'; mkdirSync(out, { recursive: true });
export function png(c, k = 1) {
  const W = c.W * k, H = c.H * k, raw = Buffer.alloc((W * 4 + 1) * H);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const i = ((y / k | 0) * c.W + (x / k | 0)) * 4, o = y * (W * 4 + 1) + 1 + x * 4; for (let n = 0; n < 4; n++) raw[o + n] = c.d[i + n]; }
  const part = (t, d) => { const b = Buffer.concat([Buffer.from(t), d]), n = Buffer.alloc(4), s = Buffer.alloc(4); n.writeUInt32BE(d.length); s.writeUInt32BE(crc32(b)); return Buffer.concat([n, b, s]); };
  const head = Buffer.alloc(13); head.writeUInt32BE(W); head.writeUInt32BE(H, 4); head[8] = 8; head[9] = 6;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), part('IHDR', head), part('IDAT', deflateSync(raw)), part('IEND', Buffer.alloc(0))]);
}
export const paste = (to, from, x, y, sx = 0, sy = 0, w = from.W, h = from.H) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const a = ((sy + j) * from.W + sx + i) * 4, b = ((y + j) * to.W + x + i) * 4; if (from.d[a + 3] && x + i < to.W && y + j < to.H) for (let n = 0; n < 4; n++) to.d[b + n] = from.d[a + n]; } };
const WHEN = { sleep: '2027-01-12T23:30', beach: '2026-07-10T14:20', fireworks: '2026-12-31T23:00', halloween: '2026-10-30T18:40', lantern: '2026-11-11T17:00', hearts: '2027-02-14T14:00', eggs: '2027-03-28T11:00', leaves: '2026-10-08T14:00', garden: '2026-05-10T14:00', kite: '2026-04-10T14:00', football: '2026-06-10T14:00', icecream: '2026-08-10T14:00' };
const all = [...Object.keys(acts).map(a => [a, '']), ...Object.keys(moods).map(m => ['reading', m])], N = 4, w = 66, h = 58, cols = 3;
const sheet = new Px((w * N + 4) * cols, Math.ceil(all.length / cols) * (h + 2));
all.forEach(([a, m], k) => {
  const p = new Pet(), c = new Px(216, 99), { pic: land, ink } = backdrop(new Date(WHEN[a] || '2026-12-20T14:00'), 'partlycloudy', a); p.live.ink = parseInt(ink.slice(1), 16); p.act = a; for (let i = 0; i < 60; i++) p.tick();
  if (m) { p.feel(m, moods[m].keep ? null : 84); for (let i = 0; i < 16 && (p.step || Math.abs(p.p.x - 84) > 0) && !moods[m].keep; i++) p.tick(); }
  const every = m ? Math.max(3, Math.floor((moods[m].len || 32) / N)) : 11, X = (k % cols) * (w * N + 4), Y = Math.floor(k / cols) * (h + 2);
  for (let f = 0; f < N; f++) { for (let i = 0; i < (f ? every : 3); i++) { p.live.loud = [0, .15, .5, .9, .4][(p.t >> 1) % 5]; p.tick(); } p.draw(c, 91); paste(sheet, land, X + f * w, Y, 66, 41, w - 1, h); paste(sheet, c, X + f * w, Y, 66, 41, w - 1, h); }
});
writeFileSync(`${out}/figur-alle-bilder.png`, png(sheet, 2)); console.log(all.map(([a, m]) => m || a).join(' '));
