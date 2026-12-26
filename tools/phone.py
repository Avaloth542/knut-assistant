"""adb: talking to the phone over the USB cable (or to the emulator in tests)."""
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
APP = "app.knut"


def adb_path() -> str:
    own = ROOT / ".tools/platform-tools" / ("adb.exe" if sys.platform == "win32" else "adb")
    return str(own) if own.exists() else shutil.which("adb") or sys.exit("adb was not found. Run: python tools/setup.py")


def adb(*args, timeout=120, raw=False):
    r = subprocess.run([adb_path(), *args], capture_output=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"adb {args[0]}: {(r.stderr or r.stdout).decode(errors='replace').strip()[:400]}")
    return r.stdout if raw else r.stdout.decode(errors="replace").strip()


def ends(exit_info: str) -> list[dict]:
    """Every end of the app's processes that Android still knows, from `dumpsys activity exit-info`."""
    return [{"pid": int(m[1]), "process": m[2], "reason": m[3], "sub": m[4], "line": " ".join(m[0].split())[:300]} for m in re.finditer(
        r"timestamp=[^\n]*? pid=(\d+)[^\n]*\n\s*process=(\S+) reason=\d+ \((.*?)\) subreason=\d+ \(([^)]*)\)[^\n]*(?:\n(?!\s*(?:timestamp=|ApplicationExitInfo))[^\n]*){0,4}", exit_info)]


def unexpected(end: dict) -> bool:
    """Only the browser's helper process may end: when Android no longer needs it, or cleanly by itself after its page closed."""
    fine = end["sub"] == "ISOLATED NOT NEEDED" or end["reason"] == "EXIT_SELF" and " status=0 " in end["line"] + " "
    return end["process"] == APP or not fine


def shell(*args, **k):
    return adb("shell", " ".join(shlex.quote(a) for a in args), **k)


def tell(action, **extras):
    """Sends the app a setup message; only adb is allowed to."""
    more = []
    for k, v in extras.items():
        more += ["--ei" if isinstance(v, int) else "--es", k, str(v)]
    out = shell("am", "broadcast", "--receiver-foreground", "-n", f"{APP}/.Setup", "-a", "desk." + action, *more)
    return out.split('data="')[1].split('"')[0] if 'data="' in out else ""


def install(apk):
    if "isKeyguardShowing=true" in shell("dumpsys", "window"):
        print("unlock the phone, please; the installation then starts by itself", flush=True)
        while "isKeyguardShowing=true" in shell("dumpsys", "window"):
            time.sleep(2)
    print("installing; if the phone asks about it, confirm there", flush=True)
    try:
        adb("install", "-r", "-g", str(apk), timeout=1200)
    except RuntimeError as e:
        why = next((text for word, text in REFUSED.items() if word in str(e)), "")
        raise SystemExit(f"{e}\n{why}".strip())


REFUSED = {
    "USER_RESTRICTED": "The phone does not allow installing over USB. In the developer options switch on 'Install via USB' (Xiaomi, Redmi, Poco: also 'USB debugging (Security settings)'; "
                       "Oppo, Realme, OnePlus: 'Disable permission monitoring'), then run this again and confirm on the phone.",
    "OLDER_SDK": "This phone is too old for Knut: it needs Android 11 or newer.",
    "UPDATE_INCOMPATIBLE": "There is another build of Knut on the phone, signed with a different key. Remove it first (its lists and settings on the phone go with it): adb uninstall app.knut",
    "INSUFFICIENT_STORAGE": "There is not enough free space on the phone.",
    "NO_MATCHING_ABIS": "This phone's processor is not supported.",
}


def allow():
    """What the app needs beyond its normal permissions. Some makers forbid a part of it over USB: then it says what to do by hand."""
    for what, *cmd in (
            ("notifications: Settings > Notifications > Device and app notifications > Knut", "cmd", "notification", "allow_listener", f"{APP}/{APP}.Notes"),
            ("showing over other apps: Settings > Apps > Knut > Display over other apps", "appops", "set", APP, "SYSTEM_ALERT_WINDOW", "allow"),
            ("updates: Settings > Apps > Knut > Install unknown apps", "appops", "set", APP, "REQUEST_INSTALL_PACKAGES", "allow"),  # every update still asks
            ("", "settings", "put", "secure", "immersive_mode_confirmations", "confirmed"),  # no hint over the screen
            ("battery: Settings > Apps > Knut > Battery > Unrestricted", "dumpsys", "deviceidle", "whitelist", "+" + APP)):
        try:
            out = shell(*cmd)
            failed = "SecurityException" in out or "Exception occurred" in out
        except RuntimeError:
            failed = True
        if failed and what:
            print("please allow this on the phone by hand,", what, flush=True)


def allow_hands():
    """Using other apps. Android sometimes does not start the service after an installation, so this checks it."""
    hands = f"{APP}/{APP}.Hands"
    try:
        shell("settings", "put", "secure", "accessibility_enabled", "1")
    except RuntimeError:  # some makers forbid it over USB
        return False
    for _ in range(4):
        old = shell("settings", "get", "secure", "enabled_accessibility_services")
        others = [x for x in old.split(":") if x not in ("", "null", hands)]
        if hands in old:  # off and on again
            shell("settings", "put", "secure", "enabled_accessibility_services", ":".join(others) or '""')
            time.sleep(1)
        shell("settings", "put", "secure", "enabled_accessibility_services", ":".join([*others, hands]))
        shell("settings", "put", "secure", "accessibility_enabled", "1")
        for _ in range(8):
            time.sleep(1)
            if "hands=true" in tell("STATUS"):
                return True
    return False


def pair(host, port, key, screen=""):
    from cert import certificate
    if tell("PAIR", host=host, port=port, key=key, pin=certificate()[2], screen=screen or "phone") != "paired":
        raise RuntimeError("the app did not accept the pairing")


def open_app(home=False):
    """home: Knut also becomes the phone's home screen, so the home button leads to him."""
    if home:
        shell("cmd", "package", "set-home-activity", f"{APP}/.MainActivity")
        shell("am", "start", "-W", "-a", "android.intent.action.MAIN", "-c", "android.intent.category.HOME")
    else:
        shell("am", "start", "-W", "-n", f"{APP}/.MainActivity")
