"""Puts Knut on the Android phone that is connected by USB and pairs it with this computer.

python tools/install_phone.py            install or update, and pair
python tools/install_phone.py --home     also make Knut the home screen (for a phone that is only for him)
python tools/install_phone.py --kiosk    also lock the phone to Knut (only on a freshly reset phone without accounts)
python tools/install_phone.py --release  undo both: normal home screen, no lock
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from phone import APP, ROOT, adb, allow, allow_hands, install, open_app, pair, shell, tell

import config

OLDEST = 30  # Android 11


def repository() -> str:
    """owner/name on GitHub: of the copy this folder was cloned from."""
    try:
        url = subprocess.run(["git", "-C", str(ROOT), "remote", "get-url", "origin"], capture_output=True, text=True).stdout
    except OSError:
        url = ""
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?\s*$", url)
    return m[1] if m else "Avaloth542/knut-assistant"


def newest_apk(folder) -> Path:
    url, to = f"https://github.com/{repository()}/releases/latest/download/knut.apk", Path(folder) / "knut.apk"
    print("getting the app:", url, flush=True)
    try:
        with urllib.request.urlopen(url, timeout=60) as r, to.open("wb") as f:
            while part := r.read(1 << 20):
                f.write(part)
    except urllib.error.HTTPError as e:
        sys.exit(f"The app could not be downloaded ({e.code}). Is there a release on https://github.com/{repository()}/releases ?")
    return to


def phone() -> str:
    """Makes sure that exactly one phone is ready, and says in plain words what is missing."""
    found = [x.split("\t") for x in adb("devices").splitlines()[1:] if "\t" in x]
    if not found:
        sys.exit("No phone was found. Connect it with a USB cable that also carries data, and switch on USB debugging: Settings > About phone > "
                 "tap Build number seven times, then Settings > Developer options > USB debugging.")
    if len(found) > 1 and not os.environ.get("ANDROID_SERIAL"):
        sys.exit("More than one phone is connected. Leave only one, or set ANDROID_SERIAL to one of: " + ", ".join(f[0] for f in found))
    state = dict(found).get(os.environ.get("ANDROID_SERIAL", found[0][0]))
    if state != "device":
        sys.exit("The phone is there, but does not allow it yet. Unlock it, tap Allow on 'Allow USB debugging?', then run this again."
                 if state == "unauthorized" else f"The phone is not ready ({state}). Unplug it, plug it in again and run this again.")
    if int(shell("getprop", "ro.build.version.sdk") or 0) < OLDEST:
        sys.exit("This phone has Android " + shell("getprop", "ro.build.version.release") + ". Knut needs Android 11 or newer.")
    return " ".join([shell("getprop", "ro.product.manufacturer"), shell("getprop", "ro.product.model"), "with Android", shell("getprop", "ro.build.version.release")])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apk", help="use this file instead of downloading the newest app")
    p.add_argument("--home", action="store_true")
    p.add_argument("--kiosk", action="store_true")
    p.add_argument("--release", action="store_true")
    p.add_argument("--simple", action="store_true", help="show only Knut and the clock, without the bar at the right")
    a = p.parse_args()
    cfg = config.load()
    print("phone:", phone())
    if a.release:
        print(tell("RELEASE"))
        print("Choose the normal home screen in Settings > Apps > Default apps > Home app.")
        return
    if not cfg.key or not cfg.host:
        sys.exit("Run python tools/setup.py first.")
    with tempfile.TemporaryDirectory() as t:
        install(a.apk or newest_apk(t))
    allow()
    if (web := re.search(r"Current WebView package[^:]*: \(\S+, (\d+)", shell("dumpsys", "webviewupdate"))) and int(web[1]) < 111:
        print(f"This phone's web view is old ({web[1]}). Knut looks better after an update of 'Android System WebView' and Chrome in the Play Store.")
    pair(cfg.host, cfg.port, cfg.key, "echo" if a.simple else "phone")
    if a.kiosk:
        print(shell("dpm", "set-device-owner", f"{APP}/.Owner"))
        print("kiosk:", tell("KIOSK"))
    open_app(a.home or a.kiosk)
    if not allow_hands():
        print("Using other apps is still off: switch on Knut in Settings > Accessibility > Installed apps (or Downloaded apps)")
    print("done. Now look whether everything works: python tools/doctor.py")


if __name__ == "__main__":
    main()
