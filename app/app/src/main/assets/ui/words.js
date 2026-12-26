// The screen in English and German, by the phone's own language.
export const de = (navigator.language || 'en').startsWith('de');
const W = {
  needs: ['Needs you', 'Wartet auf dich'], next: ['Coming up', 'Demnächst'], running: ['Running', 'Läuft'], reminders: ['Reminders', 'Erinnerungen'],
  free: ['Nothing planned in the next days', 'In den nächsten Tagen ist nichts geplant'], today: ['Today', 'Heute'], tomorrow: ['Tomorrow', 'Morgen'], allday: ['all day', 'ganztags'],
  offline: ['Knut is not connected', 'Knut ist nicht verbunden'], nonet: ['No internet: check the Wi-Fi', 'Kein Internet: WLAN prüfen'], listening: ['Listening…', 'Ich höre zu…'], thinking: ['Thinking…', 'Ich denke nach…'],
  allow: ['Allow', 'Erlauben'], deny: ["Don't allow", 'Nicht erlauben'], stop: ['Stop', 'Stopp'], snooze: ['5 more minutes', 'Noch 5 Minuten'],
  timer: ['Timer', 'Timer'], alarm: ['Alarm', 'Wecker'], reminder: ['Reminder', 'Erinnerung'], files: ['Files', 'Dateien'], nofiles: ['No files yet. Open localhost:10480/send on your computer to send some.', 'Noch keine Dateien. Öffne localhost:10480/send am Computer, um welche zu schicken.'],
  type: ['Write to Knut', 'Schreib Knut'], report: ['The report is ready', 'Der Bericht ist fertig'], close: ['Close', 'Schließen'], feels: ['feels like', 'gefühlt'],
  eye: ['See whether somebody is there', 'Sehen, ob jemand da ist'], eyeon: ['On: when it matters, the front camera looks for two seconds. No picture is kept or sent. Tap to switch it off', 'An: Wenn es wichtig ist, schaut die Frontkamera zwei Sekunden. Kein Bild wird gespeichert oder gesendet. Tippen zum Ausschalten'],
  eyeoff: ['Off: the camera never looks. Tap to switch it on', 'Aus: Die Kamera schaut nie. Tippen zum Einschalten'],
  pair: ['Connect to a server', 'Mit einem Server verbinden'],
  tone: ['Soft tone when I listen', 'Leiser Ton, wenn ich zuhöre'], tone0: ['Off. Tap for soft', 'Aus. Tippen für leise'], tone1: ['Soft. Tap for medium', 'Leise. Tippen für mittel'], tone2: ['Medium. Tap for loud', 'Mittel. Tippen für laut'], tone3: ['Loud. Tap to switch it off', 'Laut. Tippen zum Ausschalten'],
  done: ['Done', 'Fertig'], waiting: ['% waiting for you', '% warten auf dich'],
  approvals: ['What Knut may do without asking', 'Was Knut ohne zu fragen darf'], noask: ['Does not ask, since %. Tap to be asked again', 'Fragt nicht, seit %. Tippen, um wieder gefragt zu werden'],
  asks: ['Asks first. Tap to allow it from now on', 'Fragt vorher. Tippen, um es ab jetzt zu erlauben'], mails: ['Sent emails', 'Gesendete E-Mails'], unknown: ['unknown', 'unbekannt'],
  always: ['Deleting for good, installing, shutting down, security settings and events with guests always ask.', 'Endgültiges Löschen, Installieren, Herunterfahren, Sicherheitseinstellungen und Termine mit Gästen fragen immer.'],
  readit: ['“Read it aloud”', '„Lies es vor“'], read: ['Read it aloud', 'Vorlesen'], onpc: ['Show on the computer', 'Am Computer zeigen'], openapp: ['Open the app', 'App öffnen'],
  fix: ['I can\'t do this yet', 'Das kann ich noch nicht'], build: ['Debug with Claude', 'Mit Claude beheben'], built: ['A chat on the computer is building it', 'Ein Chat am Computer baut es ein'], working: ['Working on the computer', 'Arbeitet am Computer'],
  needsyou: ['needs you', 'braucht dich'],
  talk: ['Talk to Knut', 'Mit Knut sprechen'], micoff: ['Microphone on or off', 'Mikrofon an oder aus'],
};
export const w = k => W[k][de ? 1 : 0];
const COND = { sunny: ['Clear', 'Klar'], partlycloudy: ['Partly cloudy', 'Leicht bewölkt'], cloudy: ['Cloudy', 'Bewölkt'], fog: ['Fog', 'Nebel'], rainy: ['Rain', 'Regen'], pouring: ['Heavy rain', 'Starker Regen'], snowy: ['Snow', 'Schnee'], 'snowy-rainy': ['Sleet', 'Schneeregen'], 'lightning-rainy': ['Thunderstorm', 'Gewitter'] };
export const cond = c => (COND[c] || COND.cloudy)[de ? 1 : 0];
