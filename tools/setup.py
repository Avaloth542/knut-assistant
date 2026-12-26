"""First-time setup on this computer. Can be run again at any time: it changes nothing that is there already.

It makes .env with a random key and this computer's address, makes the server's certificate, gets Google's adb (which talks to
the phone over USB), adds the libraries for an NVIDIA card if there is one, and looks whether Claude Code is signed in.

python tools/setup.py                      set up
python tools/setup.py --set CITY=Oslo ...  also write settings into .env (see .env.example)
"""
import io
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))
SYSTEM = {"win32": "windows", "darwin": "darwin"}.get(sys.platform, "linux")


def address() -> str:
    """This computer's address in the home network."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))  # sends nothing, only picks the network card
        return s.getsockname()[0]


def with_setting(text: str, name: str, value: str) -> str:
    line = f"{name}={value}"
    new, n = re.subn(rf"^{re.escape(name)}=.*$", lambda _: line, text, flags=re.M)
    return new if n else text.rstrip("\n") + "\n" + line + "\n"


def settings(given: list[str]):
    env = ROOT / ".env"
    text = env.read_text("utf-8") if env.exists() else (ROOT / ".env.example").read_text("utf-8")
    for name, make in (("DESK_KEY", lambda: secrets.token_urlsafe(32)), ("HOST", address)):
        if not re.search(rf"^{name}=\S+", text, re.M):
            text = with_setting(text, name, make())
    for g in given:
        name, eq, value = g.partition("=")
        if not eq or not re.search(rf"^{re.escape(name)}=", (ROOT / ".env.example").read_text("utf-8"), re.M):
            sys.exit(f"There is no setting {name}. All settings are in .env.example.")
        text = with_setting(text, name, " ".join(value.split()))
    env.write_text(text, "utf-8")
    if os.name != "nt":
        env.chmod(0o600)


def adb():
    if (ROOT / ".tools/platform-tools").exists() or shutil.which("adb"):
        return
    print("getting adb from Google", flush=True)
    url = f"https://dl.google.com/android/repository/platform-tools-latest-{SYSTEM}.zip"
    (ROOT / ".tools").mkdir(exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url, timeout=300).read())) as z:
        z.extractall(ROOT / ".tools")
    if os.name != "nt":
        (ROOT / ".tools/platform-tools/adb").chmod(0o755)


def nvidia():
    """Speech recognition runs on an NVIDIA card if these are there: better and faster."""
    if sys.platform == "darwin" or not shutil.which("nvidia-smi"):
        return
    print("there is an NVIDIA card: getting its libraries for the speech recognition", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "nvidia-cublas-cu12", "nvidia-cudnn-cu12>=9,<10"])


def claude() -> str:
    """The Claude Code on this computer, or the same program as it comes with the Agent SDK."""
    if found := shutil.which("claude"):
        return found
    import claude_agent_sdk
    return str(Path(claude_agent_sdk.__file__).parent / "_bundled" / ("claude.exe" if os.name == "nt" else "claude"))


def signed_in() -> bool:
    import config
    if config.load().api_key:
        return True
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE"))}
    try:
        return subprocess.run([claude(), "auth", "status"], env=env, capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main():
    if sys.version_info < (3, 11):
        sys.exit("Knut needs Python 3.11 or newer.")
    settings(sys.argv[sys.argv.index("--set") + 1:] if "--set" in sys.argv else [])
    from cert import certificate
    certificate()
    adb()
    nvidia()
    print("ready: .env, the certificate and adb are there")
    if signed_in():
        print("ready: Claude is signed in")
    else:
        print(f'STILL TO DO: sign in to Claude Code, in a terminal of your own:\n  "{claude()}" auth login\n'
              "or put an API key into .env (ANTHROPIC_API_KEY), then run this again.")


if __name__ == "__main__":
    main()
