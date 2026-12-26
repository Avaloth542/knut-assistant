// Sparing the AMOLED screen: what stays in one place for months burns in. So everything moves a little every minute, gets darker when
// nobody uses it, and then makes way for a small dim clock on black that never stays where it is. Black pixels are off.
const MIN = 60000;
export const IDLE = 2 * MIN, REST = 10 * MIN, NIGHT = 3 * MIN, AWAY = MIN;

/** '' | 'idle' darker | 'rest' only the clock | 'off' black. still: how long nobody touched or talked; hold: something needs the screen. */
export function level({ still, night = false, away = false, hold = false, waits = false }) {
  if (hold) return '';
  if (!waits && (away && still > 15 * MIN || night && still > 60 * MIN)) return 'off';
  if (still > (away ? AWAY : night ? NIGHT : REST)) return 'rest';
  return still > IDLE ? 'idle' : '';
}
/** Where everything lies this minute, in pixels: slowly around, never more than EDGE, which the background reaches over the screen. */
export const EDGE = 12;
export const drift = m => [Math.round(10 * Math.sin(m * 2 * Math.PI / 17)), Math.round(9 * Math.sin(m * 2 * Math.PI / 23))];
/** Where the small clock is this minute, in parts of the free space: spreads evenly over the screen. */
export const place = m => [m * .6180339887 % 1, m * .7548776662 % 1];
