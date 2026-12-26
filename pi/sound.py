"""Shows the microphones and speakers, lets you choose, and tries both: a sound, then three seconds of what the microphone hears."""
import json
import math
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

KINDS = {"Audio/Sink": "Speaker", "Audio/Source": "Microphone"}


def devices(dump) -> dict:
    """{"Audio/Sink": [(id, what it is called, whether it is the one in use)], ...}"""
    chosen = {}
    for o in dump:
        if o.get("type", "").endswith("Metadata") and o.get("props", {}).get("metadata.name") == "default":
            for m in o.get("metadata", []):
                if m.get("key") in ("default.audio.sink", "default.audio.source"):
                    chosen["Audio/" + m["key"].rsplit(".", 1)[1].capitalize()] = (m.get("value") or {}).get("name")
    out = {k: [] for k in KINDS}
    for o in dump:
        p = (o.get("info") or {}).get("props") or {}
        if p.get("media.class") in KINDS:
            kind = p["media.class"]
            out[kind].append((o["id"], p.get("node.description") or p.get("node.name", "?"), p.get("node.name") == chosen.get(kind)))
    return out


def run(*words):
    return subprocess.run(words, check=True, capture_output=True, text=True).stdout


def choose(kind, found):
    print(f"\n{KINDS[kind]}:")
    for n, (_, name, used) in enumerate(found, 1):
        print(f"  {n}  {name}{'   <- in use' if used else ''}")
    if not found:
        print("  none found. Is it plugged in firmly?")
    elif len(found) > 1:
        n = input("Choose a number, or just press Enter if it is right: ").strip()
        if n.isdigit() and 1 <= int(n) <= len(found):
            run("wpctl", "set-default", str(found[int(n) - 1][0]))
    return bool(found)


def tone(path):
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * (660 if i < 24000 else 880) * i / 48000) * min(1, (48000 - i) / 9000))) for i in range(48000)))


def main():
    try:
        found = devices(json.loads(run("pw-dump")))
    except (OSError, subprocess.CalledProcessError, ValueError):
        sys.exit("The system's sound does not run. Is the desktop on the display yet? If not: sudo reboot")
    out, mic = (choose(k, found[k]) for k in KINDS)
    with tempfile.TemporaryDirectory() as t:
        if out:
            run("wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0")
            tone(Path(t) / "a.wav")
            print("\nYou should hear two tones now.")
            run("pw-play", str(Path(t) / "a.wav"))
        if mic:
            run("wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "0")
            input("\nPress Enter and then speak for three seconds. ")
            p = subprocess.Popen(["pw-record", "--rate", "16000", "--channels", "1", "--format", "s16", str(Path(t) / "b.wav")])
            try:
                p.wait(3.3)
            except subprocess.TimeoutExpired:
                p.terminate()
                p.wait()
            if out:
                print("This is how it sounds:")
                run("pw-play", str(Path(t) / "b.wav"))
    print("\nQuieter or louder: knut volume 60")


if __name__ == "__main__":
    main()
