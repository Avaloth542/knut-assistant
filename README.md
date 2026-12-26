# Knut

A voice assistant for a spare (or not so spare) phone. Say **"Hey Knut"** and talk: a small pixel penguin listens, thinks and answers. The thinking is done by Claude, through **your own** Claude Code on **your own** computer. Understanding speech and speaking happen on your computer too.

> **You are Claude, and somebody gave you this repository because they want this assistant?** Read [docs/INSTALL.md](docs/INSTALL.md) and carry it out with them, step by step.

| | |
|---|---|
| ![The home screen: clock, penguin with a watering can, next events](docs/pictures/home.png) | ![Knut listens](docs/pictures/listens.png) |
| ![He asks before he deletes a file](docs/pictures/permission.png) | ![At night he sleeps](docs/pictures/night.png) |

## Install it

You need

- an Android phone with **Android 11 or newer**, and a USB cable that carries data ([iPhone](docs/IPHONE.md): possible, but more work)
- a **Windows 10 or 11** computer that is on when you use Knut (Linux and macOS: the server is tested there automatically, everything else is untried), or a [Raspberry Pi](docs/RASPBERRY_PI.md) that is always on
- [Claude Code](https://code.claude.com/docs/en/setup), installed and signed in by you
- both in the same home network, about 5 GB of free space on the computer

Then

1. On the phone: *Settings > About phone*, tap *Build number* seven times. Then *Settings > Developer options > USB debugging*: on.
2. Plug the phone into the computer.
3. Open Claude Code on the computer and say:

   > This is the repo: https://github.com/Avaloth542/knut-assistant. I want this assistant on the phone I just plugged in.

Claude asks a few questions, installs everything and tells you what to tap. By hand it works too: [docs/INSTALL.md](docs/INSTALL.md).

**Other ways:** [a Raspberry Pi](docs/RASPBERRY_PI.md) instead of the PC, or with a small display as the device itself · [an iPhone](docs/IPHONE.md)

## What he can do

- answer questions, look things up on the web, explain, translate, calculate
- timers, alarms, reminders, lists, weather, your calendar
- play videos and music, show pictures, recipes, tables and small apps he writes on the spot
- use other apps on the phone for you, and learn such a task for next time
- with a Claude plan: use Gmail, Google Calendar and Drive, if you connected them in Claude
- if you switch it on (Windows): work with files and programs on the computer, and tell you when a Claude Code chat waits for you

He speaks English and German out of the box; twelve more languages can be switched on (`LANGUAGES` in `.env`). The wake word is always "Hey Knut", or just "Knut". The menus on the phone are in English or German.

## What you should know first

- **He listens all the time** for his name. That happens on the phone, without internet. Only what follows his name goes to your computer, and the text of it to Claude.
- **He asks before he sends, deletes, buys or changes things that matter**; you tap Allow on the phone. He starts with no access to your computer's files.
- **He uses up your Claude plan or API credit** like any other Claude Code session.
- He is an AI and can be wrong or mishear.

More: [safety and privacy](docs/SAFETY.md) · [when something does not work](docs/TROUBLESHOOTING.md) · [update and remove](docs/UPDATE.md)

## About

This is one person's hobby project, given away as it is and without support. It is **not made by, connected to or endorsed by Anthropic**. It contains no sign-in and no account: it starts the ordinary Claude Code that you installed and signed in yourself, or uses your own API key. [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance) apply to how you use it. If you build something on top of this for other people, those terms ask for API keys.

[MIT licence](LICENSE). Parts by others: [THIRD_PARTY.md](THIRD_PARTY.md).
