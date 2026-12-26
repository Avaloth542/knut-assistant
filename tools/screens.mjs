// Pictures and short films of the screen as the phone draws it (2340 x 1080), with made-up contents: node tools/screens.mjs <folder> [name ...]
// Needs Google Chrome. Nothing here reaches the server or the phone.
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdirSync, readFileSync, writeFileSync, mkdtempSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, extname } from 'node:path';
const ui = join(import.meta.dirname, '../app/app/src/main/assets/ui'), [, , out, ...only] = process.argv, wait = ms => new Promise(r => setTimeout(r, ms));
if (!out) throw new Error('Where to? node tools/screens.mjs <folder>');
mkdirSync(out, { recursive: true });
const TYPE = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2' };
const web = createServer((q, r) => { const f = join(ui, q.url.split('?')[0]); if (!existsSync(f)) { r.writeHead(404); return r.end(); } r.setHeader('content-type', TYPE[extname(f)] || 'application/octet-stream'); r.end(readFileSync(f)); }).listen(0, '127.0.0.1');
await new Promise(r => web.once('listening', r));
const chrome = spawn(process.env.CHROME || 'C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=0', '--mute-audio', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows', '--no-first-run', `--user-data-dir=${mkdtempSync(join(tmpdir(), 'desk-'))}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const address = await new Promise(r => { let s = ''; chrome.stderr.on('data', d => { const m = (s += d).match(/ws:\/\/\S+/); if (m) r(m[0]); }); });
const ws = new WebSocket(address); await new Promise(r => { ws.onopen = r; });
let id = 0; const open = new Map(); ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { open.get(m.id)(m.error ? Promise.reject(new Error(m.error.message)) : m.result); open.delete(m.id); } else if (m.method === 'Runtime.exceptionThrown') console.log('! ' + m.params.exceptionDetails.exception?.description); };
const cdp = (method, params = {}, sessionId) => new Promise((ok, no) => { open.set(++id, v => Promise.resolve(v).then(ok, no)); ws.send(JSON.stringify({ id, method, params, sessionId })); });

/** A page at a time of day, with a server and a phone that only pretend. */
async function page(at, size = [780, 360, 3], query = '') {
  const { targetId } = await cdp('Target.createTarget', { url: 'about:blank' }), { sessionId: s } = await cdp('Target.attachToTarget', { targetId, flatten: true });
  await cdp('Runtime.enable', {}, s); await cdp('Page.enable', {}, s);
  await cdp('Emulation.setDeviceMetricsOverride', { width: size[0], height: size[1], deviceScaleFactor: size[2], mobile: true }, s);
  await cdp('Emulation.setLocaleOverride', { locale: 'en-GB' }, s); await cdp('Page.addScriptToEvaluateOnNewDocument', { source: `
    Object.defineProperty(navigator, 'language', { get: () => 'en-GB' });
    Object.defineProperty(document, 'hidden', { get: () => false }); // many tabs, one is in front
    { const D = Date, off = new D('${at}') - D.now(); window.Date = class extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + off + (window.ahead || 0)); } static now() { return D.now() + off + (window.ahead || 0); } }; }
    window.WebSocket = class { constructor() { window.sock = this; this.readyState = 1; setTimeout(() => this.onopen?.({}), 50); } send() {} close() {} };
    window.push = m => window.sock.onmessage({ data: JSON.stringify(m) });
    window.fetch = () => Promise.reject(new Error('offline'));` }, s);
  await cdp('Page.navigate', { url: `http://127.0.0.1:${web.address().port}/index.html${query}` }, s); await wait(1500);
  const run = async js => { const r = await cdp('Runtime.evaluate', { expression: js, awaitPromise: true, returnByValue: true }, s); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description); return r.result.value; };
  return { run, push: m => run(`push(${JSON.stringify(m)})`), shot: async name => writeFileSync(join(out, name + '.png'), Buffer.from((await cdp('Page.captureScreenshot', { format: 'png' }, s)).data, 'base64')), close: () => cdp('Target.closeTarget', { targetId }) };
}
const LONG = 'Here is the recipe for four people. You need 400 grams of pasta, two cloves of garlic, a tin of tomatoes, olive oil, salt and basil. Boil the water first and salt it well. Cut the garlic into thin slices and let it turn golden in the oil, then add the tomatoes and leave them for ten minutes.';
const MEDIUM = 'Tomorrow will be cold and clear, three degrees at most. It may snow a little towards the evening, so take the warm coat.';
const say = async (p, text, end = {}) => { await p.push({ t: 'state', state: 'thinking' }); await p.push({ t: 'said', text }); await p.run('loud(.8)'); await wait(end.speak ?? 1500); if (!end.speaking) await p.push({ t: 'done', listen: false, ...end }); };
const all = {
  short: async p => { await say(p, 'The timer is running, ten minutes.', { speaking: true }); await p.shot('short'); },
  medium: async p => { await say(p, MEDIUM, { speaking: true }); await p.shot('medium'); },
  long: async p => { await say(p, LONG, { speaking: true, speak: 2500 }); await p.shot('long'); },
  permission: async p => { await p.push({ t: 'confirm', id: 1, title: 'Delete this file?', detail: 'old-notes.txt', tap: true }); await wait(2500); await p.shot('permission'); },
  listens: async p => { await p.run('woke()'); await p.run('setInterval(() => loud(.3 + Math.random() * .7), 100)'); await wait(2500); await p.shot('listens'); },
  thinks: async p => { await p.push({ t: 'heard', text: 'What will the weather be like tomorrow?' }); await p.push({ t: 'state', state: 'thinking' }); await wait(2200); await p.shot('thinks'); },
  home: async p => { await wait(600); await p.shot('home'); },
  night: async p => { await wait(600); await p.shot('night'); },
  rest: async p => { await p.run('window.ahead = 40 * 60000'); await wait(3500); await p.shot('rest'); },
  // The simple screen, only Knut
  'simple': async p => { await wait(600); await p.shot('simple'); },
  'simple-timer': async p => { await p.push({ t: 'tool', id: 1, name: 'set_timer', args: { seconds: 600, label: 'Pasta' } }); await wait(1200); await p.shot('simple-timer'); },
};
const TIME = { night: '2026-12-26T23:10:20', rest: '2026-12-26T16:50:25', long: '2026-06-10T12:00:00', home: '2026-04-18T10:00:00' };
await Promise.all(Object.keys(all).filter(k => !only.length || only.includes(k)).map(async k => { const p = await (k.startsWith('simple') ? page(TIME[k] || '2026-01-26T14:20:00', [960, 480, 1], '?screen=echo') : page(TIME[k] || '2026-01-26T14:20:00')); try { await all[k](p); } catch (e) { console.log(k, e.message); } await p.close(); }));
await cdp('Browser.close').catch(() => {}); web.close(); process.exit(0);
