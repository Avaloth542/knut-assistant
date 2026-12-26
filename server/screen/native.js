// Stands in for the phone when Knut runs on a display of the Raspberry Pi: microphone, voice, and the way to the server. The rules are those of the
// iPhone app (ios/Desk/Ears.swift, Sound.swift, Link.swift). Chromium takes everything it plays itself out of what the microphone hears.
const $ = id => document.getElementById(id), sleep = ms => new Promise(r => setTimeout(r, ms));
const js = (name, ...a) => window[name]?.(...a);

// ---- the server's other half (server/screen.py): files, the machine, and listening for the name

let half = null, lost = false; const early = [], open = new Map(); let n = 0;
function tellHalf(m) { half?.readyState === 1 ? half.send(m) : typeof m === 'string' && early.push(m); }
function joinHalf() {
  const ws = new WebSocket(`ws://${location.host}/screen/ws`);
  ws.onopen = () => {
    if (lost) return location.reload(); // the server was started again, perhaps with a newer page
    half = ws; now(); for (const m of early.splice(0)) ws.send(m);
  };
  ws.onclose = () => { lost ||= half != null; setTimeout(joinHalf, 2000); };
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if ('cross' in m) return cross(m.cross);
    if (m.heard) return ears.heard(m);
    const p = open.get(m.id); open.delete(m.id); if (p) m.ok ? p[0](m.value) : p[1](Error(m.value));
  };
}
const ask = (name, args = {}) => new Promise((ok, no) => { const id = 'p' + ++n; open.set(id, [ok, no]); tellHalf(JSON.stringify({ id, name, args })); });
const log = text => tellHalf(JSON.stringify({ log: text }));

// What the listening has to know: "stop" counts only while Knut is at it, and his own voice may sound like it.
const is = { busy: false, speaking: false, linked: false };
const now = (more = {}) => { Object.assign(is, more); if (half) tellHalf(JSON.stringify({ now: is })); };

// ---- sound out

const ac = new AudioContext({ latencyHint: 'interactive' });
function tones(notes, sec, fade, loud) {
  const b = ac.createBuffer(1, ac.sampleRate * sec, ac.sampleRate), out = b.getChannelData(0);
  for (let i = 0; i < out.length; i++) {
    const t = i / ac.sampleRate; let v = 0;
    for (const [at, f] of notes) if (t >= at) { const s = t - at, x = 2 * Math.PI * f * s; v += Math.exp(-s * fade) * Math.min(1, s * 300) * (Math.sin(x) + .3 * Math.sin(2 * x)); }
    out[i] = Math.max(-1, Math.min(1, v * loud * Math.min(1, (sec - t) * 100)));
  }
  return b;
}
const BELL = tones([[0, 659.3], [.16, 987.8], [.32, 1318.5]], 1.1, 6, .26), LISTENS = [.1, .2, .36].map(loud => tones([[0, 784], [.07, 1174.7]], .2, 22, loud));
/** How loud the tone is that says "I listen": 0 (off) to 3. */
const toneLevel = () => +(localStorage.tone ?? 2), listens = () => { const l = toneLevel(); if (l) ring(LISTENS[l - 1]); };
function ring(b) { ac.resume(); const s = ac.createBufferSource(); s.buffer = b; s.connect(ac.destination); s.start(); }
const rms = a => { let sum = 0; for (const v of a) sum += v * v; return a.length ? Math.sqrt(sum / a.length) : 0; };

/** Plays what Knut says, and keeps the captions in step with it. */
const voice = {
  rate: 22050, end: 0, parts: [], waiting: [], came: 0, heard: 0, sources: new Set(),
  play(bytes) {
    ac.resume();
    const pcm = new Int16Array(bytes), b = ac.createBuffer(1, pcm.length, this.rate), to = b.getChannelData(0), step = Math.round(this.rate / 10);
    for (let i = 0; i < pcm.length; i++) to[i] = pcm[i] / 32768;
    const s = ac.createBufferSource(), at = Math.max(ac.currentTime + .03, this.end); s.buffer = b; s.connect(ac.destination); s.start(at);
    this.sources.add(s); s.onended = () => this.sources.delete(s);
    for (let i = 0; i < pcm.length; i += step) { const a = pcm.subarray(i, i + step); this.parts.push({ at: at + i / this.rate, sec: a.length / this.rate, level: rms(a) / 7000 }); }
    this.end = at + b.duration; this.came += b.duration;
    if (!is.speaking) now({ speaking: true });
  },
  /** Runs when everything that came before it was heard. */
  then(run) { if (this.end <= this.time() && !this.parts.length) { this.quiet(''); run(); } else { this.waiting.push([this.end, run]); } },
  time: () => ac.currentTime - (ac.outputLatency || 0),
  tick() {
    const t = this.time();
    while (this.parts.length && this.parts[0].at <= t) { const p = this.parts.shift(); this.heard += p.sec; js('loud', Math.min(1, p.level)); }
    while (this.waiting.length && this.waiting[0][0] <= t) { if (!this.parts.length && this.end <= t) this.quiet(''); this.waiting.shift()[1](); }
  },
  stop(why = 'tap') {
    this.quiet(why); for (const s of this.sources) { try { s.stop(); } catch { /* it has not begun */ } }
    this.sources.clear(); this.parts = []; this.waiting = []; this.end = 0; this.came = this.heard = 0;
  },
  /** Tells the server how much of what it sent was really heard. */
  quiet(why) { if (!is.speaking) return; now({ speaking: false }); js('loud', 0); link.send({ t: 'played', sec: this.heard, of: this.came, why }); this.came = this.heard = 0; },
};
setInterval(() => voice.tick(), 40);

// ---- sound in

const PIECE = 800, BEFORE = 40; // samples: a twentieth of a second. Pieces kept: two seconds, in which the server looks for the name again
const join = l => { const out = new Int16Array(l.reduce((s, x) => s + x.length, 0)); let at = 0; for (const x of l) { out.set(x, at); at += x.length; } return out; };
const ears = {
  streaming: false, muted: false, skip: 0, before: [], half: null, loud: false, waits: 0, echo: true,
  took(pcm) {
    if (this.muted) return;
    if (this.streaming) {
      if (this.skip > 0) { this.skip--; return; }
      if (!this.half) { this.half = pcm; return; } // to the server in tenths of a second
      const both = join([this.half, pcm]); this.half = null; this.loud = true;
      js('loud', Math.max(0, Math.min(1, (20 * Math.log10(rms(both) + 1) - 42) / 30))); return link.bytes(both);
    }
    if (this.loud) { this.loud = false; js('loud', 0); }
    this.before.push(pcm); if (this.before.length > BEFORE) this.before.shift();
    if (half?.readyState === 1) half.send(pcm);
  },
  begin(skip = 0) { this.skip = skip; this.half = null; this.streaming = true; },
  end() { this.streaming = false; this.before = []; },
  /** After a tap, or for the answer to a question of Knut's. The moment of the tone is left out. */
  ask() { voice.stop(); if (this.muted) return; this.begin(6); listens(); },
  offer() { if (!this.muted) this.begin(); },
  heard({ heard, hey, busy, talking }) {
    if (this.muted || this.streaming) return;
    if (heard === 'stop') return this.halted();
    if (heard === 'maybe stop') { // his own voice can sound like it. If the server does not say in time, "stop" counts: rather quiet than deaf
      const mine = this.waits = Date.now(); link.send({ t: 'stopped' }); link.bytes(join(this.before));
      return void setTimeout(() => { if (this.waits === mine) this.halted(); }, 3500);
    }
    const sound = join(this.before); this.before = []; this.begin();
    // "Knut" alone shows at once that it was heard. While something plays or he is at it, the server looks first.
    if (hey && !busy) this.called(); else if (!busy) js('woke');
    link.send({ t: 'listen', wake: true, bare: !hey || busy, hey, talking }); link.bytes(sound);
  },
  stopping(yes) { if (!this.waits) return; this.waits = 0; if (yes) this.halted(); },
  halted() { this.waits = 0; voice.stop('stop'); js('halt'); },
  /** It was the name: whatever talks makes way. */
  called() { voice.stop('name'); js('woke'); listens(); if (!this.echo) this.skip = 6; },
};

const WORKLET = `registerProcessor('ears', class extends AudioWorkletProcessor {
  constructor() { super(); this.a = new Int16Array(${PIECE}); this.n = 0; }
  process([[c]]) { if (c) for (const v of c) { this.a[this.n++] = Math.max(-1, Math.min(1, v)) * 32767; if (this.n === ${PIECE}) { this.port.postMessage(this.a); this.a = new Int16Array(${PIECE}); this.n = 0; } } return true; }
});`;
const problem = make('div', 'no-mic'); document.body.append(problem);
function make(tag, id) { const e = document.createElement(tag); e.id = id; e.hidden = true; return e; }
const german = (navigator.language || '').startsWith('de');
async function listen() {
  for (;;) {
    let mic, inp;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
      mic = stream.getAudioTracks()[0]; ears.echo = mic.getSettings().echoCancellation !== false;
      inp = new AudioContext({ sampleRate: 16000 });
      await inp.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' })));
      const node = new AudioWorkletNode(inp, 'ears', { numberOfOutputs: 0 }); let last = Date.now();
      node.port.onmessage = e => { last = Date.now(); ears.took(e.data); };
      inp.createMediaStreamSource(stream).connect(node); await inp.resume();
      log(`listening, echo ${ears.echo ? 'taken out' : 'left in'}: ${mic.label}`); problem.hidden = true;
      while (mic.readyState === 'live' && Date.now() - last < 5000) await sleep(1000);
      log('the microphone stopped');
    } catch (e) { log(`no microphone: ${e.name}`); }
    problem.textContent = german ? 'Kein Mikrofon gefunden' : 'No microphone found'; problem.hidden = false; ears.streaming = false;
    mic?.stop(); await inp?.close().catch(() => {}); await sleep(3000);
  }
}

// ---- the conversation itself: the same messages as a phone's

const link = {
  ws: null,
  send(m) { if (this.ws?.readyState === 1) this.ws.send(JSON.stringify(m)); }, bytes(b) { if (this.ws?.readyState === 1) this.ws.send(b); },
  connect() {
    const ws = this.ws = new WebSocket(`ws://${location.host}/ws`); ws.binaryType = 'arraybuffer';
    ws.onopen = () => { now({ linked: true }); js('linkState', true); };
    ws.onclose = () => { now({ linked: false }); ears.end(); voice.stop('connection'); js('linkState', false); setTimeout(() => this.connect(), 3000); };
    ws.onmessage = e => { if (typeof e.data !== 'string') return voice.play(e.data); this.message(JSON.parse(e.data)); };
  },
  message(m) {
    const page = () => js('linkMessage', m);
    if (m.t === 'audio') voice.rate = m.rate;
    else if (m.t === 'said' || m.t === 'done') voice.then(page); // in step with the voice
    else if (m.t === 'hush') { voice.stop('new'); page(); }
    else if (m.t === 'stopping') ears.stopping(m.yes);
    else if (m.t === 'woke') { if (ears.streaming) ears.called(); }
    else if (m.t === 'listened') { ears.end(); page(); }
    else if (m.t === 'fetch') ask('fetch', { path: m.path, name: m.name }).then(t => ({ ok: true, text: t }), e => ({ ok: false, text: e.message })).then(r => this.send({ t: 'result', id: m.id, ...r }));
    else page();
  },
};

// ---- what the page asks of its phone

const shade = make('div', 'shade'); shade.hidden = false; document.body.append(shade);
const here = {
  mute: a => { ears.muted = !!a.on; if (a.on) ears.end(); }, listen: () => ears.ask(), offer: () => ears.offer(), chime: () => ring(BELL), tone: a => { if (a.level != null) { localStorage.tone = a.level; listens(); } return toneLevel(); }, busy: a => now({ busy: !!a.on }),
  isFront: () => true, front: () => false, back: () => null, bubble: () => null, webClose: () => null, pauseMedia: () => null, dismissNote: () => null,
  music: () => false, someone: () => 'unknown', eye: () => false, notifications: () => [],
  brightness: a => { shade.style.opacity = a.percent < 0 ? 0 : (1 - Math.min(100, a.percent) / 100) * .85; },
  status: async () => ({ ...await ask('status'), microphone: ears.muted ? 'off' : 'on' }),
  readImage: async a => {
    const r = await fetch('/files/' + encodeURIComponent(a.name)); if (!r.ok) throw Error('There is no such file.');
    const i = await createImageBitmap(await r.blob()).catch(() => { throw Error('This is not a picture I can read.'); }), k = Math.min(1, 1400 / Math.max(i.width, i.height));
    const c = Object.assign(document.createElement('canvas'), { width: i.width * k, height: i.height * k }); c.getContext('2d').drawImage(i, 0, 0, c.width, c.height);
    return c.toDataURL('image/jpeg', .82).split(',')[1];
  },
};
window.deskNative = {
  pi: true,
  async postMessage(text) {
    const { id, name, args } = JSON.parse(text);
    if (name === 'ready') return link.connect();
    if (name === 'send') return link.send(args);
    try { js('nativeDone', id, true, await (here[name] ? here[name](args) : ask(name, args)) ?? null); } catch (e) { js('nativeDone', id, false, e.message); }
  },
};

// ---- the small display

/** One cross after the other, to measure where a tap lands (server/touch.py). */
const board = make('div', 'crosses'); board.innerHTML = '<i></i><p></p>'; document.body.append(board);
board.querySelector('p').textContent = german ? 'Tippe genau auf das Kreuz, am besten mit einem Stift' : 'Tap exactly on the cross, best with a pen';
function cross(at) { board.hidden = !at; if (at) Object.assign(board.querySelector('i').style, { left: at[0] * 100 + '%', top: at[1] * 100 + '%' }); }
for (const e of ['pointerdown', 'pointerup', 'click']) board.addEventListener(e, x => x.stopPropagation());
// Where the desktop turns touches into mouse movements, dragging would not scroll.
let drag = null;
addEventListener('pointerdown', e => { if (e.pointerType === 'mouse') { let b = e.target; while (b && !(b.scrollHeight > b.clientHeight && /auto|scroll/.test(getComputedStyle(b).overflowY))) b = b.parentElement; drag = b && { b, y: e.clientY, top: b.scrollTop, far: false }; } }, true);
addEventListener('pointermove', e => { if (drag) { const d = e.clientY - drag.y; drag.far ||= Math.abs(d) > 10; if (drag.far) drag.b.scrollTop = drag.top - d; } }, true);
addEventListener('pointerup', () => { const far = drag?.far; drag = null; if (far) addEventListener('click', e => { e.stopPropagation(); e.preventDefault(); }, { capture: true, once: true, signal: AbortSignal.timeout(100) }); }, true);

joinHalf(); listen();
