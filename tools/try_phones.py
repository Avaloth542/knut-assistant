"""Tries the app on emulated phones on this computer, one after the other. It touches neither a real phone nor a running Knut.

python tools/try_phones.py --apk knut.apk            Android 11 and 15
python tools/try_phones.py --apk knut.apk 30 33 36   these API levels

Needs the Android SDK's command line tools (ANDROID_HOME) and Java. What is missing, about 2 GB for each version of Android, is
downloaded into the SDK. The emulated phones live in data/phones and are deleted afterwards."""
import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIN, PORT = os.name == "nt", 5582
SDK = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or (Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk" if WIN else Path.home() / "Android/Sdk"))
HOME = ROOT / "data/phones"
ENV = {**os.environ, "ANDROID_HOME": str(SDK), "ANDROID_SDK_ROOT": str(SDK), "ANDROID_AVD_HOME": str(HOME), "ANDROID_SERIAL": f"emulator-{PORT}",
       # ports of its own, so that a Knut that runs here goes on undisturbed
       "PATH": str(SDK / "platform-tools") + os.pathsep + os.environ.get("PATH", ""), "DESK_PORT": "10543", "KNUT_LOCAL_PORT": "10580", "PYTHONUTF8": "1"}
ADB = str(SDK / "platform-tools" / ("adb.exe" if WIN else "adb"))


def tool(name, *args, answer=""):
    found = sorted(SDK.glob(f"cmdline-tools/*/bin/{name}" + (".bat" if WIN else "")))
    if not found:
        sys.exit(f"{name} was not found in {SDK}. Install the Android SDK command line tools, or set ANDROID_HOME.")
    r = subprocess.run([str(found[-1]), *args], env=ENV, input=answer, text=True, capture_output=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit(f"{name} failed: {(r.stderr or r.stdout)[-1500:]}")


def booted(emulator, sec=420):
    end = time.time() + sec
    while time.time() < end and emulator.poll() is None:
        r = subprocess.run([ADB, "shell", "getprop", "sys.boot_completed"], env=ENV, capture_output=True, text=True)
        if r.stdout.strip() == "1":
            return True
        time.sleep(3)
    return False


def run(api, apk):
    name, image, out = f"knut-{api}", f"system-images;android-{api};google_apis;x86_64", ROOT / f"data/shots-{api}"
    print(f"--- Android API {api}: getting ready", flush=True)
    tool("sdkmanager", "emulator", "platform-tools", image, answer="y\n" * 20)
    HOME.mkdir(parents=True, exist_ok=True)
    tool("avdmanager", "create", "avd", "--force", "-n", name, "-k", image, "-d", "pixel_5", answer="no\n")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    with (out / "emulator.log").open("w") as log:
        emulator = subprocess.Popen([str(SDK / "emulator" / ("emulator.exe" if WIN else "emulator")), "-avd", name, "-port", str(PORT), "-no-window", "-no-audio", "-no-boot-anim",
                                     "-no-snapshot", "-memory", "3072", "-gpu", "swiftshader_indirect", "-camera-back", "emulated", "-camera-front", "emulated", "-no-metrics"],
                                    env=ENV, stdout=log, stderr=log)
        try:
            if not booted(emulator):
                print(f"the emulated phone did not start: see {out / 'emulator.log'}")
                return False
            for s in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
                subprocess.run([ADB, "shell", "settings", "put", "global", s, "0"], env=ENV)
            began = time.time()
            ok = subprocess.run([sys.executable, str(ROOT / "tools/phone_test.py"), "--apk", str(apk), "--host", "10.0.2.2", "--out", str(out)], env=ENV, cwd=ROOT).returncode == 0
            print(f"--- Android API {api}: {'all right' if ok else 'FAILED'} after {time.time() - began:.0f} s", flush=True)
            return ok
        finally:
            subprocess.run([ADB, "emu", "kill"], env=ENV, capture_output=True)
            try:
                emulator.wait(40)
            except subprocess.TimeoutExpired:
                emulator.kill()
            shutil.rmtree(HOME, ignore_errors=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--apk", required=True)
    p.add_argument("api", nargs="*", type=int, default=[30, 35])
    a = p.parse_args()
    results = {api: run(api, Path(a.apk).resolve()) for api in a.api}
    print(", ".join(f"API {api}: {'ok' if ok else 'FAILED'}" for api, ok in results.items()))
    sys.exit(not all(results.values()))
