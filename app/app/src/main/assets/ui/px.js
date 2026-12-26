// A small pixel-art picture. It remembers what each pixel belongs to, so that a test can tell when the mascot passes through things.
export const BODY = 1, SOLID = 2, SOFT = 3, COVER = 4;
export class Px {
  constructor(W, H) { this.W = W; this.H = H; this.d = new Uint8ClampedArray(W * H * 4); this.own = new Uint8Array(W * H); this.kind = SOFT; this.level = 6; this.ox = this.oy = 0; this.wrong = null; }
  clear() { this.d.fill(0); this.own.fill(0); this.ox = this.oy = 0; this.level = 6; }
  /** BODY: the mascot. SOLID: furniture he may not be seen through. SOFT: small things and air. COVER: lies over him on purpose. */
  as(kind) { this.kind = kind; return this; }
  set(x, y, v) {
    x = Math.round(x) + this.ox; y = Math.round(y) + this.oy;
    const inside = x >= 0 && y >= 0 && x < this.W && y < this.H, i = y * this.W + x;
    if (this.level < 6 && (x * 5 + y * 3 + (x ^ y)) % 6 >= this.level) return; // things appear and go in a pattern of pixels
    if (this.wrong) {
      if (!inside) { if (this.kind === BODY) this.wrong('cut off', x, y); }
      else if (this.kind === BODY && this.own[i] === SOLID) this.wrong('through', x, y);
      else if ((this.kind === SOLID || this.kind === SOFT) && this.own[i] === BODY) this.wrong('over him', x, y);
    }
    if (!inside) return;
    this.d[i * 4] = v >> 16; this.d[i * 4 + 1] = v >> 8 & 255; this.d[i * 4 + 2] = v & 255; this.d[i * 4 + 3] = 255; this.own[i] = this.kind;
  }
  r(x, y, w, h, v) { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) this.set(x + i, y + j, v); return this; }
  disc(cx, cy, r, v) { for (let y = -r; y <= r; y++) for (let x = -r; x <= r; x++) if (x * x + y * y <= r * r + r / 2) this.set(cx + x, cy + y, v); return this; }
  line(x0, y0, x1, y1, v) { const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1); for (let i = 0; i <= n; i++) this.set(Math.trunc(x0 + (x1 - x0) * i / n), Math.trunc(y0 + (y1 - y0) * i / n), v); return this; }
  /** rows of letters, each letter a color; anything not in pal is see-through */
  art(x, y, pal, ...rows) { rows.forEach((row, j) => [...row].forEach((c, i) => { if (pal[c] != null) this.set(x + i, y + j, pal[c]); })); return this; }
}
