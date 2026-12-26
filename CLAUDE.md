# Knut

A voice assistant: an Android app (`app/`), an iPhone app (`ios/`), a server on the user's computer (`server/`) or on a Raspberry Pi (`pi/`), speech recognition and voice (`speech/`).

- **Somebody wants it installed, updated or removed:** follow `docs/INSTALL.md` or `docs/UPDATE.md`, for a Raspberry Pi `docs/RASPBERRY_PI.md`, for an iPhone `docs/IPHONE.md`. For problems run `tools/doctor.py`, then `docs/TROUBLESHOOTING.md`. This is what most people who open this folder want.
- Never print, commit or send `.env`, `data/` or `~/.knut`: they hold a key and personal things.
- Never forward port 10443 to the internet, and do not switch on `COMPUTER_ACCESS` unless the person asked for it.

## Working on the code

- `server/desk.py` talks to the phone (WebSocket, port 10443) and to this computer (10480). `brain.py` runs Claude through the Agent SDK, `tools.py` lists what he can do on the phone, `approvals.py` and `permits.py` decide what needs a tap.
- `app/app/src/main/assets/ui/` is the whole screen, plain JavaScript in a WebView. The Kotlin files are microphone, camera, connection and using other apps. The iPhone app shows the same screen, and `server/screen.py` does on a Raspberry Pi's display. What each kind of device can do is in `phone_tools` in `server/tools.py`.
- Tests: `pytest server`, `pytest speech` (separately: both have a `config` module), `node --test app/ui.test.mjs app/mascot.test.mjs`. `tools/try_phones.py` tries the app on emulated phones.
- A new release appears when `app/VERSION` is raised on `main`. Run `tools/try_phones.py` with GitHub's build before that.
