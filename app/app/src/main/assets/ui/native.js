// The phone's own functions. In a browser on the computer, simple stand-ins take their place.
// Browser parts from before 2021 do not have this one.
Element.prototype.replaceChildren = Element.prototype.replaceChildren || function (...c) { this.textContent = ''; this.append(...c); };
const N = window.deskNative, waiting = new Map(); let n = 0;
window.nativeDone = (id, ok, value) => { const p = waiting.get(id); waiting.delete(id); if (p) ok ? p[0](value) : p[1](Error(value)); };
export const onPhone = !!N, ios = !!(N && N.ios), pi = !!(N && N.pi); // the iPhone app: ios/Desk/Screen.swift; the display on a Raspberry Pi: server/screen/native.js
/** The simple screen shows only Knut: nothing at the right unless something waits, a timer runs or you ask for it, and it never rests. */
export const echo = new URLSearchParams(location.search).get('screen') === 'echo';
const fake = {
  status: async () => ({ battery: 80, charging: true, temperature: 29.5, freeGB: 84.2, wifi: 'Home', model: 'Browser' }),
  load: async () => JSON.parse(localStorage.desk || 'null'), save: async a => { localStorage.desk = JSON.stringify(a.state); },
  files: async () => Object.entries(JSON.parse(localStorage.files || '{}')).map(([name, t]) => ({ name, size: t.length, at: 0 })),
  readText: async a => JSON.parse(localStorage.files || '{}')[a.name] ?? Promise.reject(Error('There is no such file.')),
  writeText: async a => { localStorage.files = JSON.stringify({ ...JSON.parse(localStorage.files || '{}'), [a.name]: a.text }); return a.name; },
  remove: async a => { const f = JSON.parse(localStorage.files || '{}'); delete f[a.name]; localStorage.files = JSON.stringify(f); },
  apps: async () => ['YouTube', 'Claude', 'Camera'], notifications: async () => [], calendar: async () => ({ allowed: false, events: [] }),
};
export const call = (name, args = {}) => N ? new Promise((ok, no) => { const id = String(++n); waiting.set(id, [ok, no]); N.postMessage(JSON.stringify({ id, name, args })); })
  : fake[name] ? fake[name](args) : Promise.resolve(null);
export const fileUrl = name => '/files/' + encodeURIComponent(name);

// The connection to the computer. On the phone the app holds it, encrypted.
export function connect(onMessage, onLink) {
  if (N) { window.linkMessage = onMessage; window.linkState = onLink; const tell = (name, args = {}) => N.postMessage(JSON.stringify({ name, args })); tell('ready'); return m => tell('send', m); }
  let ws;
  const open = () => {
    ws = new WebSocket(`ws://${location.host}/ws${echo ? '?screen=echo' : ''}`); ws.binaryType = 'arraybuffer';
    ws.onopen = () => onLink(true); ws.onclose = e => { onLink(false); if (e.code !== 4000) setTimeout(open, 2000); }; // 4000: the phone took over
    ws.onmessage = e => { if (typeof e.data === 'string') onMessage(JSON.parse(e.data)); };
  };
  open();
  return m => ws.readyState === 1 && ws.send(JSON.stringify(m));
}
