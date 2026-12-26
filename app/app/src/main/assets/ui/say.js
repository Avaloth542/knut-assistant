// How long Knut's words stay on the screen once he has finished speaking them, or once they appeared if they are not spoken.
export const SHORT = 90, SOON = 3000;
export const asks = text => /[?？]["“”»«')\]]*\s*$/.test(text);
/** Milliseconds, or Infinity: until it is answered, closed or replaced. vital: a question, an error, something that waits for you.
 *  heard: he read it out, so you have followed it already. */
/** What the right side of the simple screen is for: something waits, a timer runs, or you asked for it. */
export const panelShows = ({ needs, timers, asked }) => asked || timers > 0 || needs.some(i => i.kind !== 'working');
/** What the corner says about the connection: the most basic thing that is missing. */
export const missing = ({ linked, net }) => !net ? 'nonet' : !linked ? 'offline' : '';

export function stays(text, { vital = false, heard = true } = {}) {
  if (vital || asks(text)) return Infinity;
  if (text.length <= SHORT) return SOON;
  return Math.min(40000, SOON + (heard ? (text.length - SHORT) * 35 : text.length * 65)); // a slow reader needs 65 ms a letter
}
