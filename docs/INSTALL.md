# Installing Knut

Written so that Claude Code can carry it out for someone, and so that a person can follow it by hand. Commands are for Windows (PowerShell). On Linux and macOS use `python3` for the first Python and `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

For a **Raspberry Pi** instead of a PC see [RASPBERRY_PI.md](RASPBERRY_PI.md); for an **iPhone** do steps 1 to 3 here, then [IPHONE.md](IPHONE.md).

## For Claude: how to go about it

- The person may know nothing about computers. Say in plain words what to tap, one thing at a time, and wait for it.
- Run the commands yourself. The person does what only they can do: tap on the phone, sign in, answer Windows' questions.
- Every tool here says what is missing and how to fix it. Read its output, act on it, run it again. All of them can be repeated.
- Do not go around a refusal of the phone or of Windows. Never ask for passwords or keys in the chat, and never print the contents of `.env`.
- Do not change the code to get something to work; look into [TROUBLESHOOTING.md](TROUBLESHOOTING.md) first.

**Ask these first, all together, and offer the default:**

1. Is this phone only for Knut, or also your everyday phone? *Only for Knut:* he becomes the home screen. *Everyday phone (default):* he is an ordinary app.
2. Which town, for the weather?
3. Which languages do you speak with him? Default: English and German. Fewer languages mean fewer mix-ups.
4. May he work with files and programs on this computer when you ask him to? Default: no. Explain it with the section "Access to the computer" in [SAFETY.md](SAFETY.md). It can be switched on later.
5. Shall he start by himself when you sign in to the computer? Default: yes.

Then tell them the first start downloads 1 to 2 GB.

## 1. The programs

```powershell
git --version
py -3 --version        # 3.11 or newer
claude --version
```

What is missing: `winget install Git.Git`, `winget install Python.Python.3.12`, and Claude Code [as described here](https://code.claude.com/docs/en/setup). Open a new terminal afterwards.

## 2. This repository

Choose a folder that stays, because Knut runs from it. Not Downloads, not a synchronised folder such as OneDrive.

```powershell
git clone https://github.com/Avaloth542/knut-assistant "$HOME\knut-assistant"
cd "$HOME\knut-assistant"
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe tools\setup.py --set "CITY=Oslo" "LANGUAGES=en"
```

With access to the computer, add `COMPUTER_ACCESS=true` to the last line.

`setup.py` makes `.env` with a random key, a certificate for the encrypted connection, and gets Google's `adb`. At the end it says whether Claude is signed in. If not, the person signs in **in a terminal of their own** with the command it prints (`claude auth login`). Someone without a Claude plan can put an API key into `.env` instead: they open the file and type it in themselves.

## 3. Start it

```powershell
.venv\Scripts\python.exe tools\autostart.py
```

This starts Knut now and at every sign-in, without a window. To only try him: `.venv\Scripts\python.exe tools\start.py`, which runs until the window is closed.

**Windows may ask whether Python may use the network. Tick private networks and choose Allow**, otherwise the phone cannot reach the computer. The question can hide behind other windows. If it does not appear, that is fine: step 5 finds out.

## 4. The phone

1. *Settings > About phone > Software information* (or just *About phone*): tap *Build number* seven times. Xiaomi, Redmi, Poco: tap *OS version* or *MIUI version*.
2. *Settings > Developer options* (often under *System* or *Additional settings*): switch on *USB debugging*.
   - Xiaomi, Redmi, Poco: also *Install via USB* and *USB debugging (Security settings)*. The phone wants a Mi account and a SIM for that.
   - Oppo, Realme, OnePlus: also *Disable permission monitoring*, if it is there.
   - Samsung: if USB debugging is greyed out, switch off *Settings > Security > Auto Blocker*.
   - Huawei: also *Allow ADB debugging in charge only mode*.
3. Connect the cable, unlock the phone, and tap *Allow* on "Allow USB debugging?". If nothing appears, choose *File transfer* in the phone's USB notification, or try another cable: many only charge.

```powershell
.venv\Scripts\python.exe tools\install_phone.py            # an everyday phone
.venv\Scripts\python.exe tools\install_phone.py --home     # a phone that is only for Knut
```

It downloads the app from this repository's releases, installs it, gives it its permissions and pairs it with this computer. If the phone refuses one of them, it prints where to allow it by hand.

## 5. Look whether everything works

```powershell
.venv\Scripts\python.exe tools\doctor.py
```

Repeat it until nothing is `MISSING`; during the first start the downloads take some minutes. Then the person says **"Hey Knut, what's the weather?"**

## 6. Before the cable comes off

- Give the computer a **fixed address** in the router ("always assign the same address", "DHCP reservation"). Otherwise Knut loses it some day; `doctor.py` then says what to run.
- Switch *USB debugging* off again on an everyday phone. It is only needed to install.
- On Xiaomi, Huawei, Oppo, Vivo, OnePlus and Samsung: exclude Knut from battery saving and allow autostart in the app's settings, or the phone will end him in the background ([how, for each brand](https://dontkillmyapp.com)).
- A phone that stands on the charger all day: limit charging to 80 or 85 percent, if it can do that.
- Knut is there while the computer is on and awake. Without it, the phone still has its clock, timers, alarms and lists.

Tell the person three things to try, how to take a permission back (the folder on the phone's screen, then *What Knut may do without asking*), and that [SAFETY.md](SAFETY.md) says what goes where.

## Extras

- **Claude Code chats on the phone** (needs access to the computer): `tools\connect_claude_code.py --apply` adds hooks to your Claude Code settings, so that Knut tells you when a chat has finished or asks something. `--remove` takes them out.
- **Locked to Knut**: `tools\install_phone.py --kiosk` works only on a freshly reset phone without accounts. `--release` undoes it.
- **Build the app yourself**: Java 21, the Android SDK and Gradle 9.9; the steps are in [build.yml](../.github/workflows/build.yml). Then `tools\install_phone.py --apk FILE`.
