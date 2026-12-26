"""Runs Knut on this computer: speech (speech/server.py) and the server for the phone (server/desk.py). Starts one again if it ends.
With --log it writes to data/servers.log and shows no windows: this is how tools/autostart.py starts it.

The first start downloads the speech recognition and the voice, 1 to 2 GB."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
PYTHON = str(PYTHON if PYTHON.exists() else sys.executable)
PARTS = ["speech/server.py", "server/desk.py"]
HIDDEN = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
quiet = {}

# Held as long as this runs, so that it never runs twice.
only = socket.socket()
try:
    only.bind(("127.0.0.1", 10481))
except OSError:
    sys.exit("Knut is running already.")
if "--log" in sys.argv:
    path = ROOT / "data/servers.log"
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        path.replace(path.with_suffix(".old.log"))
    out = path.open("a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = out
    quiet = {"stdin": subprocess.DEVNULL, "stdout": out, "stderr": out, **HIDDEN}


def renew():
    """Once a week the newest Claude Code: it knows which models "haiku", "sonnet" and "opus" mean now. If the new one does
    not start, the old one comes back."""
    stamp = ROOT / "data/renewed"
    if "--log" not in sys.argv or stamp.exists() and time.time() - stamp.stat().st_mtime < 7 * 86400:
        return
    if not stamp.exists():  # just installed
        return stamp.touch()

    def pip(*a):
        return subprocess.run([PYTHON, "-m", "pip", *a], timeout=420, capture_output=True, text=True, **HIDDEN)
    try:
        old = next((l.split()[1] for l in pip("show", "claude-agent-sdk").stdout.splitlines() if l.startswith("Version")), "")
        if pip("install", "-q", "-U", "claude-agent-sdk").returncode:
            return  # no internet yet: next time
        ok = subprocess.run([PYTHON, "-c", "import sys; sys.path.insert(0, 'server'); import brain, config; brain.Brain(config.Config(key='k'), type('D', (), {})())._base('', 'low', None, False)"],
                            cwd=ROOT, timeout=60, **HIDDEN).returncode == 0
        if not ok and old:
            pip("install", "-q", "claude-agent-sdk==" + old)
        stamp.touch()
        print("Claude Code was renewed" if ok else "The new Claude Code did not start; the old one is back", flush=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        print("Claude Code was not renewed:", type(e).__name__, flush=True)


def run(script):
    return subprocess.Popen([PYTHON, str(ROOT / script)], cwd=ROOT, env={**os.environ, "PYTHONUTF8": "1"}, **quiet)


renew()
running = [[p, run(p), time.time()] for p in PARTS]
try:
    while True:
        time.sleep(2)
        for r in running:
            if r[1].poll() is not None and time.time() - r[2] > 15:  # not more often than every 15 seconds
                print("starting again:", r[0], flush=True)
                r[1], r[2] = run(r[0]), time.time()
except KeyboardInterrupt:
    pass
finally:
    for r in running:
        r[1].terminate()
