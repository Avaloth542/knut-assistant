// What Claude puts on the whole screen.
import { markdown } from './md.js';
import { call, fileUrl, ios, onPhone } from './native.js';
const $ = id => document.getElementById(id);
const make = (tag, props = {}) => Object.assign(document.createElement(tag), props);
let media = null, showing = '';
export const ytId = s => (/(?:youtu\.be\/|[?&]v=|\/embed\/|\/shorts\/|\/live\/)([\w-]{11})(?![\w-])/.exec(s) || /^([\w-]{11})$/.exec(s) || [])[1];
const source = s => /^https?:/.test(s) ? s : fileUrl(s);

export function put(title, body, full = false) {
  close();
  showing = title || 'something';
  $('stage-title').textContent = title || ''; $('stage').className = full ? 'full' : '';
  $('stage-body').replaceChildren(body); $('stage').hidden = false;
}
export function close() {
  if (media?.pause) media.pause();
  media = null; showing = '';
  $('stage').hidden = true; $('stage-body').replaceChildren();
  if (onPhone) call('webClose');
}
export const current = () => showing;
export const plays = () => !!media || /^https?:/.test(showing);
export const text = (title, md) => put(title, markdown(md));
// Pages Claude writes run shut in: no internet, no way to the rest of the app.
export function app(title, html) {
  const rule = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:">`;
  const f = make('iframe', { srcdoc: rule + html }); f.setAttribute('sandbox', 'allow-scripts'); put(title, f);
}
export async function web(url) {
  if (!/^https?:\/\//.test(url)) throw Error('Only web addresses can be opened.');
  if (onPhone) { close(); await call('web', { url }); showing = url; } else put(url, make('iframe', { src: url }));
}
export async function picture(src, caption) {
  const i = make('img', { src: source(src), alt: caption || '' });
  try { await i.decode(); } catch { throw Error('This picture cannot be shown.'); }
  put(caption, i, true);
}
const settle = el => new Promise((ok, no) => { el.onplaying = () => ok(); el.onerror = () => no(Error('This cannot be played.')); setTimeout(() => el.error ? no(Error('This cannot be played.')) : ok(), 6000); el.play().catch(e => e.name === 'NotSupportedError' && no(Error('This cannot be played.'))); });
export async function video(src, title) {
  const id = ytId(src);
  if (id && ios) { // YouTube refuses to play inside a page without a web address, so the app shows YouTube's player itself
    close();
    const tell = (what, n = 0) => call('tube', { what, n });
    showing = title || 'YouTube'; const mine = media = { play: () => tell('play'), pause: () => tell('pause'), skip: s => tell('skip', s), quiet: q => tell('quiet', q ? 1 : 0) };
    try { return await call('youtube', { id }); } catch (e) { if (media === mine) close(); throw e; }
  }
  if (id) {
    const f = make('iframe', { allow: 'autoplay; encrypted-media; fullscreen', referrerPolicy: 'strict-origin-when-cross-origin',
      src: `https://www.youtube.com/embed/${id}?autoplay=1&enablejsapi=1&playsinline=1&rel=0&origin=${encodeURIComponent(location.origin)}` });
    put(title || 'YouTube', f, true);
    const tell = (func, ...args) => f.contentWindow?.postMessage(JSON.stringify({ event: 'command', func, args }), 'https://www.youtube.com');
    let at = 0;
    const result = new Promise((ok, no) => {
      const hear = e => {
        if (e.source !== f.contentWindow) return;
        let d; try { d = JSON.parse(e.data); } catch { return; }
        if (d.info?.currentTime != null) at = d.info.currentTime;
        if (d.event === 'onError' || d.info?.playerState === undefined && typeof d.info === 'number' && d.event === 'onError') { removeEventListener('message', hear); no(Error(`YouTube does not let this video play here (error ${d.info}). Try another one.`)); }
        if (d.info?.playerState === 1) ok();
        if (d.info?.playerState === 0 && media) close();
      };
      addEventListener('message', hear);
      f.onload = () => f.contentWindow.postMessage(JSON.stringify({ event: 'listening', id: 1 }), 'https://www.youtube.com');
      setTimeout(ok, 9000);
    });
    media = { play: () => tell('playVideo'), pause: () => tell('pauseVideo'), skip: s => tell('seekTo', at + s, true), quiet: q => tell('setVolume', q ? 15 : 100) };
    return result;
  }
  const v = make('video', { src: source(src), controls: true, autoplay: true, playsInline: true });
  put(title || src, v, true); v.onended = close; keep(v);
  await settle(v);
}
export async function music(src, title) {
  const a = make('audio', { src: source(src), controls: true, autoplay: true }), box = make('div', { className: 'sound' });
  box.append(make('div', { textContent: title || src }), a); put(title || src, box); keep(a);
  await settle(a);
}
function keep(e) { media = { play: () => e.play(), pause: () => e.pause(), skip: s => { e.currentTime += s; }, quiet: q => { e.volume = q ? .15 : 1; if (ios) e.muted = !!q; } }; }
export function player(action) {
  if (!media) throw Error('Nothing is playing.');
  if (action === 'stop') return close();
  ({ pause: media.pause, play: media.play, forward: () => media.skip(30), back: () => media.skip(-30) })[action]();
}
export const duck = quiet => media?.quiet(quiet);
