# Knut on a Raspberry Pi

A small computer that is always on can take the place of your PC. It can also carry Knut itself, on a little display of its own. For Claude: the rules at the top of [INSTALL.md](INSTALL.md) apply here too.

## What you need

- a **Raspberry Pi 5** (or 4) with **at least 4 GB** of memory, a proper power supply and a fan or heat sink
- a card or SSD with at least 16 GB and **Raspberry Pi OS (64-bit)**. Without a display the *Lite* version is enough
- your own Claude Code sign-in (Claude plan) or an API key
- only for Knut on the Raspberry Pi itself: a **3.5 inch display on the pins** (480x320, chips ILI9486 and XPT2046, "piscreen" compatible), a microphone and a speaker on USB

Compared with a PC: he answers a little slower and speaks with the simpler Piper voice. Working with files and programs on your PC is not possible from there.

## Set it up

1. Write the card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/). In its settings choose a computer name such as `knut`, a user name and password of your own, your Wi-Fi, and switch on SSH.
2. Start the Raspberry Pi. In a terminal on your computer: `ssh YOUR-NAME@knut.local`
3. On the Raspberry Pi:

```bash
sudo apt-get install -y git
git clone https://github.com/Avaloth542/knut-assistant ~/knut-assistant
cd ~/knut-assistant
bash pi/install.sh              # only the server
bash pi/install.sh --screen     # or: with the display, microphone and speaker
knut login                      # sign in to your own Claude Code
```

The installation takes 10 to 30 minutes and can be repeated at any time. It measures how fast a sentence is understood and takes a quicker speech model if needed. Your town and languages are in `.env` (`CITY`, `LANGUAGES`); after a change: `knut restart`.

Instead of signing in, you can type an API key into `.env` (`ANTHROPIC_API_KEY`) yourself.

## Connect a phone

- **Android**: prepare the phone as in [INSTALL.md, step 4](INSTALL.md#4-the-phone), but plug it into the Raspberry Pi and run `.venv/bin/python tools/install_phone.py` there. The phone then talks to the Raspberry Pi. Give that a fixed address in the router.
- **iPhone**: [IPHONE.md](IPHONE.md), then `knut pair` shows the code to scan.

## With a display

After the installation: `sudo reboot`. Knut comes up by himself and shows five crosses. Tap them exactly, best with a pen, so that he knows where a touch lands. Then `knut sound` lets you choose and try the microphone and the speaker.

- The Raspberry Pi starts into the desktop without asking for a password. Whoever can touch it can use it.
- Do not install the display maker's own driver ("LCD-show"). The installation uses the one in the system.
- Upside down: `knut turn`. The normal desktop: `knut desktop`.
- The display and a phone work side by side, each with its own conversation and timers. What Knut remembers and may do is shared.
- Videos play in YouTube's own player, with its adverts. Some videos do not allow that, then he looks for another one.

## The command `knut`

`knut status` says whether everything runs. `knut log` shows what the server does, `knut update` gets the newest version, and `knut` alone lists the rest.

## Remove

```bash
sudo systemctl disable --now knut
systemctl --user disable --now knut-screen       # with a display
sudo rm /etc/systemd/system/knut.service /usr/local/bin/knut
```

With a display also delete the three lines after `# Knut:` in `/boot/firmware/config.txt`, `/etc/chromium/policies/managed/knut.json` and `~/.config/systemd/user/knut-screen.service`. Then delete the folder and `~/.knut`.
