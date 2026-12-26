"""Settings, read from .env in the project folder."""
import hashlib
import hmac
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UI = ROOT / "app" / "app" / "src" / "main" / "assets" / "ui"
LOCAL_PORT = int(os.environ.get("KNUT_LOCAL_PORT", 10480))  # only reachable from this computer: hooks, sending files, the screen in a browser


@dataclass
class Config:
    key: str = ""
    host: str = ""
    port: int = 10443
    speech_host: str = "127.0.0.1"
    # Names without a version always mean the newest model of that kind.
    easy_model: str = "haiku"
    model: str = "sonnet"
    hard_model: str = "opus"
    effort: str = "low"
    research_effort: str = "medium"
    max_per_day: int = 300
    connectors: bool = True
    calendar_minutes: int = 60
    city: str = ""
    computer: bool = False  # whether Knut may work on this computer: files, programs, Claude Code chats. Off until switched on.
    api_key: str = ""  # a Claude API key instead of the sign-in of Claude Code
    hub: bool = False  # running on a small computer of its own (Raspberry Pi) that only serves Knut
    screen: bool = False  # Knut also lives on a display of this machine itself (screen.py)
    downloads: str = ""
    bind: str = "0.0.0.0"  # the network the phone comes from
    pause: float = 0.9  # seconds of silence after which a request is over


HOOK_KEY = Path.home() / ".knut" / "hook-key"


def hook_key(key: str) -> str:
    """For Claude Code's hooks: can report and ask, but not reach the phone. The main key cannot be worked out from it."""
    return hmac.new(key.encode(), b"claude code hooks", hashlib.sha256).hexdigest() if key else ""


def load() -> Config:
    load_dotenv(ROOT / ".env")
    env = lambda k, d="": (os.environ.get(k) or d).strip()
    return Config(
        key=env("DESK_KEY"), host=env("HOST"), port=int(env("DESK_PORT", "10443")),
        speech_host=env("SPEECH_HOST", "127.0.0.1"), easy_model=env("EASY_MODEL", "haiku"),
        model=env("NORMAL_MODEL", "sonnet"), hard_model=env("HARD_MODEL", "opus"),
        effort=env("CLAUDE_EFFORT", "low"), research_effort=env("RESEARCH_EFFORT", "medium"),
        max_per_day=int(env("MAX_REQUESTS_PER_DAY", "300")), connectors=env("CONNECTORS", "true").lower() == "true" and not env("ANTHROPIC_API_KEY"),
        calendar_minutes=int(env("CALENDAR_MINUTES", "60")), city=env("CITY"),
        computer=env("COMPUTER_ACCESS").lower() == "true" and os.name == "nt", api_key=env("ANTHROPIC_API_KEY"), downloads=env("DOWNLOADS"),
        hub=env("HUB").lower() == "true", screen=env("SCREEN").lower() == "true",
        pause=max(.4, min(float(env("PAUSE_SECONDS", "0.9")), 4)))
