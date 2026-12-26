"""Starts Knut when you sign in to the computer, without a window. Nothing else is changed.

python tools/autostart.py            add it, and start Knut now if he is not running
python tools/autostart.py --remove   take it out again
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START = ROOT / "tools/start.py"


def windows(remove):
    """A shortcut in your own Startup folder."""
    link = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/Knut.lnk"
    exe = ROOT / ".venv/Scripts/pythonw.exe"
    if remove:
        link.unlink(missing_ok=True)
        return
    q = lambda s: "'" + str(s).replace("'", "''") + "'"
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({q(link)});"
                    f"$s.TargetPath = {q(exe)}; $s.Arguments = {q(chr(34) + str(START) + chr(34) + ' --log')};"
                    f"$s.WorkingDirectory = {q(ROOT)}; $s.Description = 'Knut'; $s.Save()"], check=True)
    subprocess.Popen([str(exe), str(START), "--log"], cwd=ROOT, close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_BREAKAWAY_FROM_JOB)


def linux(remove):
    """A service of your own user."""
    unit = Path.home() / ".config/systemd/user/knut.service"
    if remove:
        subprocess.run(["systemctl", "--user", "disable", "--now", "knut"])
        unit.unlink(missing_ok=True)
        return
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(f'[Unit]\nDescription=Knut\n[Service]\nWorkingDirectory={ROOT}\nExecStart="{ROOT}/.venv/bin/python" "{START}" --log\nRestart=always\nRestartSec=15\n'
                    "[Install]\nWantedBy=default.target\n", "utf-8")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "knut"], check=True)


def mac(remove):
    """A launch agent of your own user."""
    import plistlib
    plist = Path.home() / "Library/LaunchAgents/app.knut.plist"
    if plist.exists():
        subprocess.run(["launchctl", "unload", str(plist)])
    if remove:
        plist.unlink(missing_ok=True)
        return
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps({"Label": "app.knut", "ProgramArguments": [str(ROOT / ".venv/bin/python"), str(START), "--log"],
                                      "WorkingDirectory": str(ROOT), "RunAtLoad": True, "KeepAlive": True}))
    subprocess.run(["launchctl", "load", str(plist)], check=True)


away = "--remove" in sys.argv
{"win32": windows, "darwin": mac}.get(sys.platform, linux)(away)
print("removed" + ("; Knut goes on until you sign out" if sys.platform == "win32" else "") if away else "added: Knut starts by himself from now on")
