import { call, connect, echo, ios, onPhone, pi } from './native.js';
import { Store, local } from './store.js';
import { tools, run, openFile } from './tools.js';
import * as stage from './stage.js';
import { weather } from './weather.js';
import { markdown } from './md.js';
import { w, de, cond } from './words.js';
import { level, drift, EDGE } from './rest.js';
import { missing, panelShows, stays } from './say.js';
import { Px } from './px.js';
import { Pet, moods, acts, RARE, TICK } from './pet.js';
import { backdrop, bigTime, pick, phase, W, H } from './land.js';
import { Watch, CLOCK_H } from './watch.js';

(async () => { // not awaited at the top: browser parts from before 2021 cannot do that
const $ = id => document.getElementById(id), lang = de ? 'de-DE' : navigator.language || 'en-US';
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const icon = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
const ICON = { x: 'M6 6l12 12M18 6L6 18', mic: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5 11a7 7 0 0 0 14 0M12 18v3', off: 'M4 4l16 16M9 9v2a3 3 0 0 0 4.500 2.600M15 11V6a3 3 0 0 0-5.700-1.300M5 11a7 7 0 0 0 11 5.700M19 11a7 7 0 0 1-.5 2.500M12 18v3', type: 'M3 6h18v12H3zM7 10h.01M11 10h.01M15 10h.01M8 14h8', files: 'M3 6h6l2 2h10v11H3z', send: 'M4 12h15M13 6l6 6-6 6', file: 'M6 3h8l4 4v14H6zM14 3v4h4' };
const timeOf = t => new Date(t).toLocaleTimeString(lang, { hour: '2-digit', minute: '2-digit' });

const store = new Store(await call('load').catch(() => null), s => call('save', { state: s }));
const all = tools(store, home, someone, echo && (on => { asked = on; if (on) send({ t: 'agenda' }); draw(); }));
let used = Date.now(), asked = false, inbox = [], notes = [], events = [], city = '', sky = null, linked = false, muted = false, ringing = [], captionOff;

// ---- the connection

let send = () => {};
let hasCalendar = false, asking = null, behind = false;
const hello = () => send({ t: 'hello', calendar: hasCalendar, phone: onPhone, platform: ios ? 'ios' : pi ? 'pi' : undefined, memory: onPhone ? store.memory : null, memory_at: onPhone ? store.memoryAt : undefined });
let toldUntil = 0; // the computer stays awake while a timer runs
function tellTimers() { const until = store.until(); if (linked && until !== toldUntil) { toldUntil = until; send({ t: 'timers', until }); } }
async function message(m) {
  if (m.t === 'listened' || m.t === 'heard') stage.duck(false);
  if (m.t === 'tool') { const r = await run(all, m.name, m.args); if (r.ok === false) went = 'bad'; else if (DOES.test(m.name) && went !== 'bad') went = 'good'; send({ t: 'result', id: m.id, ...r }); draw(); }
  else if (m.t === 'ready') { woken = true; caption('', w('listening')); state('listening'); }
  else if (m.t === 'state') state(m.state);
  else if (m.t === 'heard') { went = ''; spoke = true; caption(m.text, ''); }
  else if (m.t === 'said') { spoke = true; state('speaking'); caption(null, (fresh || stage.current() ? '' : $('claude').textContent + ' ') + m.text); fresh = false; }
  else if (m.t === 'listened') { if (!m.offer) state('thinking'); }
  else if (m.t === 'done' && m.quiet) { offering = 0; state(''); if ($('claude').textContent === w('listening')) { hide(); bubble(''); if (!m.offer && woken) once('puzzled'); } else if (!$('caption').hidden && !m.offer) settle(); woken = false; }
  else if (m.t === 'done') { offering = 0; if (m.listen && !muted && onPhone) listen(true); else state(''); if (m.keep) went = 'bad'; if (!m.listen) { if (went) once(went); else if (!spoke) once('puzzled'); } went = ''; spoke = woken = false; if ($('claude').textContent === w('listening') || $('claude').textContent === w('thinking')) { if (!m.listen) hide(); } else settle(!!m.keep || !!m.listen); }
  else if (m.t === 'hush') { state(''); }
  else if (m.t === 'inbox') { inbox = m.items; for (const i of inbox) if (!['working', 'fix'].includes(i.kind) && Date.now() / 1000 - i.at < 180) needed(i.id + i.at, i, i.kind === 'session' || i.kind === 'question' ? 5000 : 0); if (quiz && !inbox.some(i => i.id === quiz)) { quiz = null; stage.close(); } draw(); }
  else if (m.t === 'agenda') { if (!hasCalendar) { events = m.events.map(e => ({ title: e.title, place: e.place, day: e.all_day, start: +new Date(e.all_day ? e.start.slice(0, 10) + 'T00:00' : e.start), end: +new Date(e.all_day ? e.end.slice(0, 10) + 'T00:00' : e.end) })); draw(); } }
  else if (m.t === 'welcome') { canWork = !!m.computer; corner(); if (m.city && m.city !== city) { city = store.city = m.city; look(); } else tellSky(); }
  else if (m.t === 'memory') { store.memory = m.facts; store.memoryAt = m.at; store.save(); }
  else if (m.t === 'halt') halt(true);
  else if (m.t === 'confirm') ask(m);
  else if (m.t === 'confirm_gone') answer(null);
  else if (m.t === 'approvals') approvals(m);
}

// ---- talking

let fresh = true, shut = false, kept = false, woken = false, spoke = false, went = '';
const DOES = /^(set_|add_|list_|remove_|save_|delete_|send_|phone_calendar_add|play_|volume|brightness)/; // done for you, not only looked up
function state(s) {
  $('bar').hidden = !s; $('bar').className = s; document.body.classList.toggle('busy', !!s);
  stage.duck(!!s && s !== 'thinking' && s !== 'working'); tellBusy(); rest();
}
let wasBusy = false;
function tellBusy() { const b = document.body.classList.contains('busy') || ringing.length > 0 || asking != null; if (onPhone && b !== wasBusy) call('busy', { on: b }); wasBusy = b; }
// "Stop": ends whatever Claude is doing. After "Hey Knut" it also pauses what is playing.
function halt(all) {
  if (ringing.length) { ringing = []; showRing(); draw(); }
  if (asking != null && !tapOnly) answer(false); // a permission for a chat is given or denied only by a tap
  if (!all && document.body.classList.contains('busy')) send({ t: 'stop' });
  if (all) { try { stage.player('pause'); } catch { /* nothing is playing */ } if (onPhone) call('pauseMedia'); }
  waiting = []; state(''); hide(); bubble('');
}
window.halt = () => halt(false);

// ---- something new: a sound and a banner, also over videos and other apps. Then a moment to say "read it aloud".

function corner() { const m = missing({ linked, net: !onPhone || navigator.onLine }); $('link').textContent = m ? w(m) : ''; }
addEventListener('online', () => corner()); addEventListener('offline', () => corner());
const told = new Set(); let waiting = [], notesKnown = false, offering = 0, canWork = false;
function needed(key, i, wait = 0) { if (!told.has(key)) { told.add(key); waiting.push({ i, at: Date.now() + wait }); } }
async function attend() {
  // Not in the middle of a talk, and not if you have answered at the computer meanwhile.
  waiting = waiting.filter(x => [...inbox, ...notes].some(n => n.id === x.i.id));
  const next = waiting.find(x => x.at <= Date.now());
  if (!next || wasBusy || offering > Date.now()) return;
  waiting = waiting.filter(x => x !== next); offering = Date.now() + 14000;
  const { i } = next, front = !onPhone || await call('isFront');
  used = Date.now(); rest(); chime(); once('mail');
  send({ t: 'news', id: i.id, title: i.title, text: i.full || i.text });
  if (front && i.kind === 'question' && !stage.current()) choose(i); // the card says it all, a text would cover the answers
  else { fresh = true; shut = false; $('you').textContent = w('readit'); caption(null, `${i.title}: ${i.text}`); settle(false, 12000); }
  if (muted || !linked || !onPhone) { offering = 0; return; }
  setTimeout(() => { if (wasBusy) return; stage.duck(true); send({ t: 'listen', offer: true }); call('offer'); }, 900); // after the sound itself
}
// The home screen, or something that waits, over whatever was there.
async function home(id) {
  stage.close(); if (onPhone) { await call('pauseMedia'); await call('front'); }
  if (!id) return;
  const i = [...inbox, ...notes].find(n => n.id === id); if (!i) throw Error('That is gone already.');
  view(i);
}
function view(i) {
  hide(); bubble('');
  if (i.kind === 'question') return choose(i);
  if (i.kind === 'research') { openFile(i.name + '.md').catch(() => {}); return gone(i); }
  if (i.kind === 'working') return;
  const box = make('div'), acts = make('div', 'acts'), act = (k, f) => { const b = make('button', '', w(k)); b.onclick = f; acts.append(b); };
  act('read', () => send({ t: 'read', id: i.id, title: i.title, text: i.full || i.text }));
  if (i.kind === 'session' && canWork) act('onpc', () => send({ t: 'on_pc', id: i.id }));
  if (i.kind === 'fix' && canWork) act('build', () => { stage.close(); caption('', w('built')); settle(); send({ t: 'build', id: i.id }); });
  if (i.key) act('openapp', () => call('openNote', { key: i.key }));
  box.append(markdown(i.full || i.text), acts); stage.put(i.kind === 'fix' ? w('fix') : i.title, box);
  if (i.kind === 'work') gone(i);
}
// A chat on the computer asks something with choices. Tap one, or tell Claude the answer.
let quiz = null;
function choose(i, answers = []) {
  const q = i.questions[answers.length], box = make('div', 'list'), picked = new Set();
  const next = a => { const all = [...answers, a]; if (all.length < i.questions.length) return choose(i, all); quiz = null; stage.close(); send({ t: 'answer', id: i.id, answers: all }); };
  box.append(make('p', '', q.question));
  for (const o of q.options) { const b = make('button', 'choice', o.label); if (o.about) b.append(make('small', '', o.about)); b.onclick = () => { if (!q.many) return next(o.label); if (!picked.delete(o.label)) picked.add(o.label); b.classList.toggle('on', picked.has(o.label)); }; box.append(b); }
  if (q.many) { const b = make('button', 'choice', w('done')); b.style.background = 'var(--ice)'; b.onclick = () => { if (picked.size) next([...picked].join(', ')); }; box.append(b); }
  stage.put(i.title, box); quiz = i.id;
}
function caption(you, claude) {
  clearTimeout(captionOff); lasting = kept = false; $('caption').classList.remove('going', 'kept');
  if (you != null) { $('you').textContent = you; fresh = true; shut = false; }
  if (claude != null) $('claude').textContent = claude || w('thinking');
  if (shut) return;
  $('caption').hidden = false; rest(); bubble($('claude').textContent);
  $('caption').classList.toggle('long', $('claude').textContent.length > 130); if ($('caption').matches('.long') && $('bar').className === 'speaking') $('words').scrollTop = 1e6;
}
let lasting = false; // it waits for you, but the screen may rest
/** He has finished: the text goes by itself (say.js), unless you touched it. */
function settle(vital = false, least = 0) {
  clearTimeout(captionOff); lasting = true; const time = Math.max(least, stays($('claude').textContent, { vital, heard: !least }));
  if (!kept && time < Infinity) captionOff = setTimeout(hide, time, true);
}
function hide(gently) {
  clearTimeout(captionOff); lasting = kept = false; const c = $('caption'); if (c.hidden) return;
  if (gently !== true) { c.hidden = true; c.classList.remove('going', 'kept'); return; }
  c.classList.add('going'); captionOff = setTimeout(hide, 450);
}
let bubbleOff;
function bubble(text) { if (!onPhone) return; call('bubble', { text }); clearTimeout(bubbleOff); bubbleOff = setTimeout(() => call('bubble', { text: '' }), 5000 + text.length * 50); }
// After his own question the question stays there while he listens.
function listen(answer) { if (!linked) return once('offline'); woken = answer !== true; if (!woken && !$('caption').hidden) settle(true); else caption('', w('listening')); state('listening'); send({ t: 'listen' }); call('listen'); }
window.woke = () => { if (!ringing.length) { woken = true; once('woke'); caption('', w('listening')); state('listening'); } };
$('talk').onclick = () => { if (stroked) { stroked = false; return; } if (document.body.classList.contains('busy')) { send({ t: 'stop' }); hide(); } else if (onPhone) listen(); else type(); };
$('caption-x').innerHTML = icon(ICON.x); $('caption-x').setAttribute('aria-label', w('close'));
// Only closes the text: Claude talks on, and the next answer shows again.
$('caption-x').onclick = e => { e.stopPropagation(); shut = true; hide(); bubble(''); };
// A touch keeps the text; while he talks it also makes him stop.
$('caption').onclick = () => { if (document.body.classList.contains('busy')) send({ t: 'stop' }); clearTimeout(captionOff); kept = true; $('caption').classList.remove('going'); $('caption').classList.add('kept'); };
function type() { $('typing').hidden = false; $('typed').placeholder = w('type'); $('typed').focus(); }
$('typing').onsubmit = e => { e.preventDefault(); const text = $('typed').value.trim(); $('typing').hidden = true; $('typed').value = ''; if (text) send({ t: 'ask', text, quiet: !onPhone }); };
$('typed').onblur = () => setTimeout(() => { if (!$('typed').value) $('typing').hidden = true; }, 150);

// ---- a question that needs a tap

let tapOnly = false;
function ask(m) {
  asking = m.id; rest(); tapOnly = !!m.tap; $('ask').querySelector('i').hidden = tapOnly; tellBusy(); $('ask').querySelector('h2').textContent = m.title; $('ask').querySelector('pre').textContent = m.detail;
  $('ask').hidden = true; void $('ask').offsetWidth; $('ask').hidden = false; chime(); behind = false; Promise.resolve(call('front')).then(b => { behind = b; }).catch(() => {});
}
async function answer(ok, tap = false) { const id = asking; asking = null; tellBusy(); $('ask').hidden = true; if (id && behind) await call('back').catch(() => {}); if (id && ok != null) send({ t: 'confirmed', id, ok, tap }); }
for (const b of $('ask').querySelectorAll('button')) b.onclick = () => answer(b.dataset.ok === '1', true);

// ---- sounds

let ac;
function tone(freqs, gain = .25) {
  ac = ac || new AudioContext(); if (ac.state === 'suspended') ac.resume();
  freqs.forEach((f, i) => { const o = ac.createOscillator(), g = ac.createGain(), t = ac.currentTime + i * .16; o.type = 'triangle'; o.frequency.value = f; g.gain.setValueAtTime(gain, t); g.gain.exponentialRampToValueAtTime(.001, t + .3); o.connect(g).connect(ac.destination); o.start(t); o.stop(t + .32); });
}
const chime = () => onPhone ? call('chime') : tone([660, 880]);

// ---- timers, alarms, reminders

function ring(t) {
  ringing.push(t); call('front'); showRing();
}
function showRing() {
  const t = ringing[0]; $('ring').hidden = !t; tellBusy(); rest(); if (!t) return;
  $('ring').querySelector('h2').textContent = t.kind === 'timer' ? '0:00' : timeOf(Date.now()); $('ring').querySelector('p').textContent = t.label || w(t.kind);
}
for (const b of $('ring').querySelectorAll('button')) b.onclick = () => { const t = ringing.shift(); if (b.dataset.ring === 'snooze') store.add(t.kind, Date.now() + 300000, t.label); showRing(); draw(); };
function fire(t) {
  if (t.kind !== 'reminder') return ring(t);
  if (t.ask && linked && Date.now() - t.at < 600000) return send({ t: 'ask', text: t.label, why: '. This is a request the user scheduled earlier' });
  chime(); inbox = inbox.filter(i => i.id !== 'r' + t.id);
  notes.unshift({ id: 'r' + t.id, kind: 'reminder', title: t.label, text: `${w('reminder')}, ${timeOf(t.at)}`, urgent: true });
  if (Date.now() - t.at < 600000) send({ t: 'say', text: t.label });
}

// ---- the home screen

let scene = null, sceneKey = '';
const pet = new Pet(echo ? 84 : 66), sprite = new Px(W, H), last = new Uint32Array(W * H), clockText = d => d.toLocaleTimeString(lang, { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M/i, '');
let px = 4; // how large one of his pixels is
function paint() {
  const d = new Date(), c = sky?.cond || 'partlycloudy', key = local().slice(0, 13) + (d.getMinutes() >= 30) + c, cv = $('scene');
  if (key !== sceneKey) {
    sceneKey = key; const act = pick(d, c); scene ? pet.act = act : pet.begin(act); scene = backdrop(d, c, pet.act); cv.width = $('pet').width = W; cv.height = $('pet').height = H; last.fill(1);
    cv.getContext('2d').putImageData(new ImageData(scene.pic.d, W, H), 0, 0); pet.live.ink = parseInt(scene.ink.slice(1), 16);
    $('home').style.setProperty('--sky-ink', scene.ink); document.body.classList.toggle('night', pet.act === 'sleep');
  }
  px = Math.max((innerWidth + 2 * EDGE) / W, (innerHeight + 2 * EDGE) / H); for (const e of [cv, $('pet')]) { e.style.width = W * px + 'px'; e.style.height = H * px + 'px'; }
  document.documentElement.style.setProperty('--px', px + 'px'); document.documentElement.style.setProperty('--talk', aside() * px - 2 * EDGE + 'px');
}
/** Where he stands beside his words: at the right end of the free part, as far as what waits for you begins. */
const aside = () => Math.floor((($('side').hidden ? innerWidth : $('side').getBoundingClientRect().left) + EDGE) / px) - 36;

// ---- what he feels. The first that is true counts; short ones come in between.

let short = '', music = false, lost = 0, stroked = false, rare = Date.now() + 2e5;
function once(mood) { if (moods[mood]) short = mood; }
function feeling() {
  if (ringing.length) return ['ring', true];
  if (asking != null) return ['ask', true];
  const s = $('bar').className, near = $('caption').hidden || stage.current() ? null : aside(), still = Date.now() - used;
  if (short) return [short, moods[short].keep && near == null ? null : near ?? pet.home + 18];
  if (!$('bar').hidden) { const m = { listening: 'listen', thinking: 'think', working: 'work', speaking: 'speak' }[s]; if (m) return [m, near ?? aside()]; }
  if (near != null) return [stays($('claude').textContent) === Infinity ? 'wait' : 'stand', near];
  if (!$('typing').hidden) return ['notes', aside()];
  if (pet.act === 'sleep') return ['', null];
  if (!linked && onPhone && Date.now() - lost > 8000) return ['offline', null];
  if (music) return ['music', null];
  if (inbox.some(i => i.kind === 'working') && new Date().getMinutes() % 4 === 1) return ['work', null];
  if (Date.now() > rare) { // now and then something else
    rare = Date.now() + 150000 + Math.random() * 2e5; const late = new Date().getHours() >= 21;
    short = still > 240000 ? (late || Math.random() < .5 ? 'sleepy' : 'bored') : RARE[Math.floor(Math.random() * RARE.length)];
  }
  return ['', null];
}
let over = false, beats = 0, half = false;
function alive() {
  if (document.hidden || !$('rest').hidden) return;
  let [mood, spot] = feeling(); const lies = spot === true;
  if (stage.current() && !lies) { short = ''; return; } // he is behind what is on the screen
  if (document.body.classList.contains('idle') && ++beats % 2) return;
  if (lies !== over) { over = lies; (over ? document.body : $('home')).insertBefore($('pet'), over ? null : $('talk')); $('pet').classList.toggle('over', over); pet.enter(over ? Math.floor((innerWidth + EDGE) / px) : aside() + 36); }
  if (lies) spot = Math.floor((innerWidth + EDGE - parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--sr') || 0)) / px) - 36;
  const calm = !pet.lively && !mood;
  pet.feel(mood, spot); pet.tick(); if (short && !pet.mood) short = ''; if (!short && pet.mood !== mood) pet.feel('');
  if (calm && (half = !half)) return; // by himself he moves slowly: every second picture is enough
  pet.draw(sprite, H - 8); const now = new Uint32Array(sprite.d.buffer); let same = true; for (let i = 0; i < now.length; i++) if (now[i] !== last[i]) { same = false; break; }
  if (!same) { last.set(now); $('pet').getContext('2d').putImageData(new ImageData(sprite.d, W, H), 0, 0); }
}
setInterval(alive, TICK);
/** How loud it is just now, 0 to 1: your voice while he listens, his own while he speaks. Only a number, and only for this moment. */
new MutationObserver(() => document.body.classList.toggle('talks', !$('caption').hidden)).observe($('caption'), { attributes: true, attributeFilter: ['hidden'] });
window.loud = v => { pet.live.loud = v; };
// Stroke him, or hold your finger on him.
{
  let from = null, way = 0, hold; const end = () => { clearTimeout(hold); from = null; };
  $('talk').onpointerdown = e => { from = [e.clientX, e.clientY]; way = 0; stroked = false; hold = setTimeout(() => { if (from) { stroked = true; once('petted'); } }, 600); };
  $('talk').onpointermove = e => { if (!from) return; way += Math.hypot(e.clientX - from[0], e.clientY - from[1]); from = [e.clientX, e.clientY]; if (way > 60 && !stroked) { stroked = true; once('petted'); } };
  $('talk').onpointerup = $('talk').onpointercancel = end;
}
let mused = 0;
async function musing() { if (onPhone && Date.now() - mused > 9000 && $('rest').hidden) { mused = Date.now(); music = !!await call('music').catch(() => false); } }

// ---- the resting screen: he looks after the time (watch.js). Drawn only when something changes.

let watch = null, nightOff, since = null;
function night() {
  clearTimeout(nightOff); const box = $('rest'); if (box.hidden || box.className === 'off') { since = null; return; }
  const s = getComputedStyle(document.documentElement), side = v => parseFloat(s.getPropertyValue(v)) || 0, cv = box.querySelector('canvas'), note = box.querySelector('p');
  const waits = notes.length + inbox.filter(i => i.kind !== 'working').length, w4 = Math.floor((innerWidth - side('--sl') - side('--sr')) / 4), h4 = Math.floor((innerHeight - side('--st') - side('--sb')) / 4) - (waits ? 7 : 0);
  if (!watch || watch.W !== w4 || watch.H !== h4) { watch = new Watch(w4, h4); cv.width = w4; cv.height = h4; cv.style.cssText = `left:${side('--sl')}px;top:${side('--st')}px;width:${w4 * 4}px;height:${h4 * 4}px`; }
  const now = Date.now(), m = Math.floor(now / 60000), t = Math.floor(now % 60000 / TICK), at = ms => clockText(new Date(ms));
  since = since ?? m; // he begins to carry it with the next minute
  const next = watch.draw(m, at(now), at(now - 60000), t, document.body.classList.contains('night'), m !== since);
  cv.getContext('2d').putImageData(new ImageData(watch.c.d, w4, h4), 0, 0);
  const [x, y] = watch.now; note.textContent = waits ? w('waiting').replace('%', waits) : ''; note.style.left = side('--sl') + x * 4 + 'px'; note.style.top = side('--st') + (y + CLOCK_H + 1) * 4 + 'px';
  nightOff = setTimeout(night, Math.min(next * TICK, 60000 - now % 60000 + 5));
}
function row(cls, a, b, small) { const r = make('div', 'row ' + cls); if (a) r.append(a); r.append(make('b', '', b)); if (small) r.append(make('small', '', small)); return r; }
const left = t => { const s = Math.max(0, Math.ceil((t - Date.now()) / 1000)), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, x = String(s % 60).padStart(2, '0'); return h ? `${h}:${String(m).padStart(2, '0')}:${x}` : `${m}:${x}`; };
function draw() {
  const side = [], now = Date.now(), needs = [...notes, ...inbox];
  if (needs.length) side.push(make('h2', '', w('needs')));
  for (const i of needs) {
    const r = row('need' + (i.urgent ? ' urgent' : ''), null, i.kind === 'fix' ? w('fix') : i.title, i.kind === 'research' ? w('report') : i.kind === 'working' && i.id.startsWith('work:') ? w('working') : i.text), x = make('button', 'x'); x.innerHTML = icon(ICON.x); x.setAttribute('aria-label', w('close'));
    x.onclick = e => { e.stopPropagation(); gone(i); }; r.append(x);
    r.onclick = () => view(i);
    side.push(r);
  }
  const timers = store.times.filter(t => t.kind === 'timer');
  if (timers.length) side.push(make('h2', '', w('running')));
  for (const t of timers) { const c = make('span', 'count', left(t.at)); c.dataset.at = t.at; c.style.gridColumn = 'auto'; side.push(row('t', c, t.label || w('timer'))); }
  if (echo) { const on = panelShows({ needs, timers: timers.length, asked }); $('side').hidden = !on; document.body.classList.toggle('panel', on); }
  if (echo && !asked) return $('side').replaceChildren(...side);
  const rest = store.times.filter(t => t.kind !== 'timer' && t.at < now + 7 * 864e5).map(t => ({ title: t.label || w(t.kind), start: t.at, end: t.at + 6e4, place: w(t.kind) }));
  const list = [...events.filter(e => e.end > now), ...rest].sort((a, b) => a.start - b.start).slice(0, 14);
  if (!list.length) side.push(make('h2', '', w('next')), make('p', 'quiet', w('free')));
  let day = '';
  for (const e of list) {
    const d = new Date(Math.max(e.start, new Date().setHours(0, 0, 0, 0))), key = d.toDateString();
    if (key !== day) { day = key; const n = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5); side.push(make('h2', '', n === 0 ? w('today') : n === 1 ? w('tomorrow') : d.toLocaleDateString(lang, { weekday: 'long', day: 'numeric', month: 'long' }))); }
    side.push(row(!e.day && e.start - now < 36e5 && e.end > now ? 'soon' : '', make('time', '', e.day ? w('allday') : timeOf(e.start)), e.title, e.place));
  }
  const y = $('side').scrollTop; $('side').replaceChildren(...side); $('side').scrollTop = y;
}
function gone(i) { notes = notes.filter(n => n !== i); if (i.key) call('dismissNote', { key: i.key }); send({ t: 'dismiss', id: i.id }); inbox = inbox.filter(x => x !== i); draw(); }
// Notifications of the Claude app: sessions in the cloud and on other computers that wait for you.
window.phoneNotes = list => { notes = [...notes.filter(n => !n.key), ...list.map(n => ({ id: 'n' + n.key, key: n.key, kind: 'note', title: n.title || n.app, text: n.text, app: n.app, urgent: n.app === 'Claude' }))]; for (const n of notes) if (n.key) { if (notesKnown) needed(n.id + n.text, n, n.app === 'Claude' ? 5000 : 0); else told.add(n.id + n.text); } notesKnown = true; draw(); };
let clockKey = '';
function clock() {
  const d = new Date(), now = clockText(d), ink = scene?.ink || '#ffffff';
  if (now + ink !== clockKey) {
    clockKey = now + ink; const t = bigTime(now, parseInt(ink.slice(1), 16)), c = $('clock'); c.width = t.W; c.height = t.H; c.style.aspectRatio = `${t.W}/${t.H}`;
    c.getContext('2d').putImageData(new ImageData(t.d, t.W, t.H), 0, 0); c.setAttribute('aria-label', now);
  }
  $('date').textContent = d.toLocaleDateString(lang, { weekday: 'long', day: 'numeric', month: 'long' });
  $('weather').textContent = sky ? `${sky.now}°, ${cond(sky.cond)}. ${sky.min}° – ${sky.max}°` + (sky.rain >= 30 && !/snow/.test(sky.cond) ? `, ${sky.rain}% ${cond('rainy')}` : '') : '';
}
async function look() { try { sky = await weather(city) || sky; skyAt = Date.now(); tellSky(); } catch { /* the next try is in 15 minutes */ } clock(); paint(); }
let skyAt = 0;
function tellSky() { if (sky?.days && Date.now() - skyAt < 1800000) send({ t: 'sky', sky: { now: sky.now, cond: sky.cond, days: sky.days, city } }); }
async function calendar() {
  const c = await call('calendar', { start: Date.now() - 36e5, end: Date.now() + 7 * 864e5 }).catch(() => ({ allowed: false }));
  if (c.allowed !== hasCalendar) { hasCalendar = c.allowed; if (linked) hello(); }
  if (c.allowed) { events = c.events; draw(); }
}
async function files() {
  const box = make('div', 'list'), l = await call('files');
  for (const f of l) { const i = make('span'); i.innerHTML = icon(ICON.file); const r = row('', i, f.name, f.size > 1e6 ? (f.size / 1e6).toFixed(1) + ' MB' : Math.ceil(f.size / 1e3) + ' KB'); r.onclick = () => openFile(f.name).catch(() => {}); box.append(r); }
  if (!l.length) box.append(make('p', 'quiet', w('nofiles')));
  const b = make('button', 'choice', w('approvals')); b.onclick = () => send({ t: 'approvals' }); if (linked) box.append(b);
  if (onPhone && !pi) { const e = make('button', 'choice'), show = on => { e.textContent = w('eye'); e.append(make('small', '', w(on ? 'eyeon' : 'eyeoff'))); e.classList.toggle('on', on); e.onclick = async () => show(await call('eye', { on: !on })); }; show(await call('eye')); box.append(e); }
  if (onPhone) { const e = make('button', 'choice'), show = v => { e.textContent = w('tone'); e.append(make('small', '', w('tone' + v))); e.classList.toggle('on', v > 0); e.onclick = async () => show(await call('tone', { level: (v + 1) % 4 })); }; show(await call('tone')); box.append(e); }
  if (ios) { const p = make('button', 'choice', w('pair')); p.onclick = () => call('pair'); box.append(p); }
  stage.put(w('files'), box);
}
// What Knut may do without asking. Only a tap here gives or takes it; by voice it can only be taken back.
function approvals(m) {
  const box = make('div', 'list');
  for (const i of m.items) {
    const b = make('button', 'choice', i.title[de ? 1 : 0]), on = !!i.since; b.classList.toggle('on', on);
    b.append(make('small', '', on ? w('noask').replace('%', new Date(i.since * 1000).toLocaleDateString(de ? 'de' : 'en')) : w('asks')));
    b.onclick = () => send({ t: 'approve', kind: i.kind, on: !on }); box.append(b);
  }
  box.append(make('p', 'quiet', w('always')));
  if (m.sent.length) box.append(make('p', '', w('mails')));
  for (const s of m.sent) box.append(make('p', 'quiet', `${new Date(s.at * 1000).toLocaleString(de ? 'de' : 'en', { dateStyle: 'short', timeStyle: 'short' })} · ${s.to || w('unknown')} · ${s.subject}`));
  stage.put(w('approvals'), box);
}

for (const [b, i, t] of [['mic', 'mic', 'micoff'], ['type', 'type', 'type'], ['files', 'files', 'files']]) { const e = document.querySelector(`[data-do=${b}]`); e.innerHTML = icon(ICON[i]); e.setAttribute('aria-label', w(t)); }
$('mic').onclick = () => { muted = !muted; $('mic').classList.toggle('off', muted); $('mic').innerHTML = icon(muted ? ICON.off : ICON.mic); call('mute', { on: muted }); if (muted) once('muted'); };
document.querySelector('[data-do=type]').onclick = type; document.querySelector('[data-do=files]').onclick = files;
$('talk').setAttribute('aria-label', w('talk')); $('stage-close').innerHTML = icon(ICON.x); $('stage-close').setAttribute('aria-label', w('close')); $('stage-close').onclick = stage.close;
$('typing').querySelector('button').innerHTML = icon(ICON.send); $('typed').placeholder = w('type');
$('ask').querySelector('[data-ok="0"]').textContent = w('deny'); $('ask').querySelector('[data-ok="1"]').textContent = w('allow');
$('ring').querySelector('[data-ring=snooze]').textContent = w('snooze'); $('ring').querySelector('[data-ring=stop]').textContent = w('stop');
document.addEventListener('click', e => { const a = e.target.closest('.md a'); if (a) { e.preventDefault(); stage.web(a.href).catch(() => {}); } });
addEventListener('resize', () => { paint(); watch = null; });

// Nobody uses it: darker, then only a small clock on black (rest.js). The name, something new or a touch bring everything back at once.
addEventListener('keydown', () => { used = Date.now(); rest(); }, true);
addEventListener('pointerdown', e => { used = Date.now(); if (!e.target.closest?.('#rest')) rest(); }, true);
$('rest').onclick = () => { used = Date.now(); rest(); }; // this touch only wakes it, it presses nothing
let resting = '';
function rest() {
  if (echo) return; // always on, always bright
  if (document.body.classList.contains('busy') || ringing.length) used = Date.now();
  const waits = notes.length + inbox.filter(i => i.kind !== 'working').length;
  const hold = document.body.classList.contains('busy') || ringing.length > 0 || asking != null || !$('caption').hidden && !lasting || !$('typing').hidden || stage.plays();
  if (Date.now() - used < 1000) away = false;
  const now = level({ still: Date.now() - used, night: pet.act === 'sleep', hold, away, waits: waits > 0 }), dark = now === 'rest' || now === 'off', m = Math.floor(Date.now() / 60000), key = now + m + waits;
  if (key === resting) return;
  if (!dark && !$('rest').hidden) { paint(); clock(); if (pet.act !== 'sleep') once('stretch'); }
  if (dark && lasting) hide();
  resting = key; document.body.classList.toggle('idle', now === 'idle'); $('rest').hidden = !dark; $('rest').className = now;
  if (dark) night(); else since = null;
}
// Is somebody there? Talking or touching says so by itself. Otherwise the front camera looks for two seconds, if that is switched on
// (Eye.kt; no picture is kept or sent). In the dark it stays "unknown". Asked only when something needs to know, never by the clock.
let away = false;
async function someone() {
  const still = Math.round((Date.now() - used) / 60000);
  const seen = still < 5 ? 'present' : await call('someone').catch(() => 'unknown') || 'unknown';
  away = seen === 'away'; rest();
  return JSON.stringify({ seen, still_minutes: still });
}
// Where the camera is, in pixels from each side.
window.safe = (...s) => ['--sl', '--st', '--sr', '--sb'].forEach((n, i) => document.documentElement.style.setProperty(n, s[i] + 'px'));

let beat = 0;
setInterval(() => {
  for (const t of store.due()) { fire(t); draw(); }
  for (const c of document.querySelectorAll('.count')) c.textContent = left(+c.dataset.at);
  attend(); tellTimers(); rest(); if ($('rest').hidden) { paint(); clock(); } musing();
  if (ringing.length) { showRing(); if (beat % 2 === 0) tone([880, 1175, 880], .4); }
  if (++beat % 60 === 0) { draw(); if (!echo) $('home').style.transform = `translate(${drift(beat / 60).join('px,')}px)`; }
  if (beat % 300 === 0) calendar();
  if (beat % 900 === 0) look();
}, 1000);
if (echo) {
  document.body.classList.add('echo'); let off;
  addEventListener('pointerdown', () => { document.body.classList.add('touched'); clearTimeout(off); off = setTimeout(() => document.body.classList.remove('touched'), 8000); }, true);
  $('side').addEventListener('click', e => { if (asked && !e.target.closest('.need')) { asked = false; draw(); } }); // a touch puts away what you asked for
}
paint(); clock(); draw(); await calendar();
// Last, so that nothing arrives before the screen is ready.
send = connect(message, on => {
  linked = on; if (!on) lost = Date.now(); corner();
  toldUntil = 0; if (on) hello(); else { state(''); answer(null); }
});
})();
