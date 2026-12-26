// What Claude can do on the phone. Names and arguments match server/tools.py.
import * as stage from './stage.js';
import { call, onPhone } from './native.js';
import { local } from './store.js';
const nice = t => `${t.id}: ${t.kind} "${t.label}" at ${local(new Date(t.at))}${t.repeat ? ', ' + t.repeat : ''}${t.ask ? ', handed to Claude' : ''}`;
const when = s => new Date(s).getTime();
const IMAGE = /\.(jpe?g|png|webp|gif|bmp)$/i, VIDEO = /\.(mp4|webm|mkv|mov|3gp)$/i, SOUND = /\.(mp3|m4a|ogg|wav|flac|opus|aac)$/i;

export async function openFile(name) {
  if (IMAGE.test(name)) return stage.picture(name, name);
  if (VIDEO.test(name)) return stage.video(name, name);
  if (SOUND.test(name)) return stage.music(name, name);
  if (/\.html?$/i.test(name)) return stage.app(name.replace(/\.html?$/i, ''), await call('readText', { name }));
  if (/\.(md|txt|csv|json|log)$/i.test(name)) return stage.text(name.replace(/\.\w+$/, ''), await call('readText', { name }));
  return call('openFile', { name });
}
export const tools = (store, home, someone, panel) => ({
  ...(panel && { panel: a => panel(!!a.show) }), // only on the simple screen
  someone_there: () => someone(),
  show_text: a => stage.text(a.title, a.markdown),
  show_app: async a => { stage.app(a.title, a.html); if (a.keep) return 'On the screen, kept as ' + await call('writeText', { name: a.title + '.html', text: a.html }); },
  show_web: a => stage.web(a.url),
  play_video: async a => { await stage.video(a.source, a.title); store.saw(`${a.title || ""} ${a.source}`); },
  play_music: a => stage.music(a.source, a.title),
  show_picture: a => /^https?:/.test(a.source) || IMAGE.test(a.source) ? stage.picture(a.source, a.caption) : openFile(a.source),
  close_screen: () => home(),
  show_waiting: a => home(a.id || ''),
  player: a => stage.player(a.action),
  set_timer: a => nice(store.add('timer', Date.now() + a.seconds * 1000, a.label)),
  set_alarm: a => nice(store.add('alarm', when(a.at), a.label, { repeat: a.repeat || '' })),
  add_reminder: a => nice(store.add('reminder', when(a.at), a.text, { repeat: a.repeat || '', ask: !!a.ask_claude })),
  list_times: () => store.times.map(nice).join('\n') || 'None.',
  remove_time: a => { if (!store.remove(a.id)) throw Error('There is none with this id.'); },
  lists: () => Object.entries(store.lists).map(([k, v]) => `${k}: ${v.join(', ')}`).join('\n') || 'There are no lists.',
  list_add: a => store.listAdd(a.list, a.items),
  list_remove: a => store.listRemove(a.list, a.items),
  files: async a => {
    const f = (await call('files')).filter(x => !a.search || x.name.toLowerCase().includes(a.search.toLowerCase()));
    return `${(await call('status')).freeGB} GB free. ${f.length} files.\n` + f.slice(0, 200).map(x => `${x.name} (${Math.ceil(x.size / 1024)} KB)`).join('\n');
  },
  read_file: async a => IMAGE.test(a.name) ? { text: a.name, image: await call('readImage', { name: a.name }) } : call('readText', { name: a.name }),
  save_note: async a => 'Saved as ' + await call('writeText', { name: /\.\w{1,5}$/.test(a.name) ? a.name : a.name + '.md', text: a.text }),
  save_link: async a => 'Saved as ' + await call('download', { url: a.url, name: a.name }),
  delete_file: a => call('remove', { name: a.name }),
  look: async a => ({ text: `Picture from the ${a.camera} camera`, image: await call('photo', { camera: a.camera, name: a.keep_as || '' }) }),
  volume: a => call('volume', a),
  brightness: a => call('brightness', a),
  phone_calendar: async a => { const c = await call('calendar', { start: when(a.start), end: when(a.end) }); if (!c.allowed) throw Error('There is no calendar on this phone. Use Google Calendar.'); return c.events.map(e => `${local(new Date(e.start))} to ${local(new Date(e.end))}: ${e.title}${e.place ? ' at ' + e.place : ''}`).join('\n') || 'No events.'; },
  phone_calendar_add: a => call('calendarAdd', { title: a.title, start: when(a.start), end: when(a.end), place: a.place || '' }),
  status: async () => JSON.stringify({ ...await call('status'), showing: stage.current() || 'home screen' }),
  notifications: async () => (await call('notifications')).map(n => `${n.app}: ${n.title} - ${n.text}`).join('\n') || 'None.',
  apps: async () => (await call('apps')).join(', '),
  open_app: a => call('openApp', { name: a.name }),
  where_am_i: async () => { try { return await call('place'); } catch (e) { if (store.city) return store.city; throw e; } },
  show_map: a => call('map', { search: a.search, directions: !!a.directions }),
  open_link: a => call('openLink', { url: a.url }),
  screen_read: () => call('read'),
  screen_tap: async a => { const r = await call('tap', { element: a.element, long: !!a.long }); if (/youtube/.test(r.text.split('\n')[0]) && r.tapped.split(' ').length > 7) store.saw(r.tapped); return r; },
  screen_type: a => call('typeIn', { element: a.element, text: a.text, submit: !!a.submit }),
  screen_scroll: a => call('scroll', { direction: a.direction }),
  screen_key: a => call('key', { key: a.key }),
  watched: () => store.seen.slice(0, 100).join('\n') || 'None yet.',
  send_to_computer: a => call('toComputer', { name: a.name }),
});
const SHOWN = new Set(['show_text', 'show_app', 'show_web', 'show_picture', 'play_video']);
export async function run(all, name, args) {
  if (!Object.prototype.hasOwnProperty.call(all, name)) return { ok: false, text: 'This phone does not know that function.' };
  try {
    if (SHOWN.has(name) && onPhone) await call('front'); // another app may be covering it
    const r = await all[name](args || {});
    return r && typeof r === 'object' ? { ok: true, ...r } : { ok: true, text: r == null ? 'Done.' : String(r) };
  } catch (e) { return { ok: false, text: e.message || 'failed' }; }
}
