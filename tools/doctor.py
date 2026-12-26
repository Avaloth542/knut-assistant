"""Looks whether everything that Knut needs is there, and says what to do about the rest. Changes nothing.

python tools/doctor.py    ends with 0 if nothing is missing"""
import socket
import subprocess
import sys
import urllib.request

import setup
from phone import adb, shell, tell

import config

missing = 0


def look(name, ok, help=""):
    global missing
    missing += not ok
    print(("ok       " if ok else "MISSING  ") + name + ("" if ok or not help else "\n         " + help), flush=True)
    return ok


def listens(port, host="127.0.0.1"):
    try:
        socket.create_connection((host, port), 2).close()
        return True
    except OSError:
        return False


def network():
    """Windows keeps other devices out of networks it takes for public ones."""
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-NetConnectionProfile).NetworkCategory -join ','"], capture_output=True, text=True, timeout=30)
    return r.stdout.strip()


def main():
    cfg = config.load()
    look("settings (.env)", bool(cfg.key and cfg.host), "Run: python tools/setup.py")
    look("Claude is signed in", setup.signed_in(), f'In a terminal of your own: "{setup.claude()}" auth login')
    now = setup.address()
    look(f"this computer's address is still {cfg.host}", now == cfg.host or listens(cfg.port, cfg.host),
         f"It is {now} now. Run: python tools/setup.py --set HOST={now}, then tools/restart.py and tools/install_phone.py. A fixed address in the router avoids that.")
    start = "Run: python tools/start.py. The first start downloads 1 to 2 GB, that takes some minutes."
    look("speech recognition and voice run", listens(10300) and listens(10200), start)
    try:
        urllib.request.urlopen(f"http://localhost:{config.LOCAL_PORT}/", timeout=3)
        runs = True
    except OSError:
        runs = False
    look("Knut's server runs", runs and listens(cfg.port), start)
    try:
        phones = [x.split("\t") for x in adb("devices").splitlines()[1:] if "\t" in x]
    except (RuntimeError, SystemExit) as e:
        phones = []
        print("         " + str(e))
    if not phones:
        print("info     no phone is connected by USB, so the phone was not looked at")
    elif look("the phone allows USB debugging", phones[0][1] == "device", "Unlock the phone and tap Allow."):
        try:
            state = tell("STATUS")
        except RuntimeError:
            state = ""
        if look("the app is on the phone", "link=" in state, "Run: python tools/install_phone.py"):
            help = "Phone and computer must be in the same Wi-Fi or home network, without a guest network or VPN."
            if sys.platform == "win32":
                kind = network()
                help += (f" Windows treats this network as public ({kind}): set it to private in Settings > Network & internet." if "Public" in kind else "") + \
                    f" If it still fails, the Windows firewall blocks port {cfg.port}: see 'The phone does not connect' in docs/TROUBLESHOOTING.md."
            look("the phone reaches this computer", "link=computer" in state, help)
            look("Knut may use other apps", "hands=true" in state, "Settings > Accessibility > Installed apps > Knut")
            if "RECORD_AUDIO: granted=true" not in shell("dumpsys", "package", "app.knut"):
                look("Knut may use the microphone", False, "Settings > Apps > Knut > Permissions > Microphone")
    print(f"\n{missing} missing" if missing else "\neverything is there. Say: Hey Knut, what's the weather?" if phones else "\neverything on this computer is there. Next: the phone")
    return missing


if __name__ == "__main__":
    sys.exit(bool(main()))
