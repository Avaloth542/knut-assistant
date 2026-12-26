"""On a Raspberry Pi: nothing offered that needs the Windows computer, and Claude is always ready."""
import importlib.util
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import brain as b
import config
from config import Config
from tools import COMPUTER

ROOT = Path(config.ROOT)


def names(cfg, monkeypatch):
    seen = []
    monkeypatch.setattr(b, "create_sdk_mcp_server", lambda name, tools: seen.extend(t.name for t in tools))
    b.Brain(cfg, type("Desk", (), {})())._server()
    return set(seen)


def test_settings(monkeypatch):
    monkeypatch.setattr(config, "load_dotenv", lambda *_: None)
    monkeypatch.setenv("HUB", "true")
    assert config.load().hub
    monkeypatch.delenv("HUB")
    assert not config.load().hub


def test_no_windows_tools(monkeypatch):
    hub, pc = names(Config(hub=True), monkeypatch), names(Config(computer=True), monkeypatch)
    assert not hub & set(COMPUTER) and pc - hub == set(COMPUTER)


def test_pairing_link():
    spec = importlib.util.spec_from_file_location("pair_phone", ROOT / "tools/pair_phone.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    u = urlsplit(m.link("knut.local", 10443, "a+b/c=&d", "0" * 64))
    assert (u.scheme, u.netloc) == ("knut", "pair")
    assert parse_qs(u.query) == {"host": ["knut.local"], "port": ["10443"], "key": ["a+b/c=&d"], "pin": ["0" * 64]}


async def test_claude_is_ready_again_after_a_conversation(monkeypatch):
    import asyncio
    started = []

    class Client:
        def __init__(self, options): ...

        async def __aenter__(self):
            started.append(self)
            return self

        async def __aexit__(self, *_):
            await asyncio.sleep(0.05)

        async def query(self, text): ...

        async def receive_response(self):
            yield m

    m = object.__new__(b.ResultMessage)
    m.is_error, m.terminal_reason, m.subtype, m.api_error_status = False, "completed", "success", None
    monkeypatch.setattr(b, "ClaudeSDKClient", Client)
    monkeypatch.setattr(b, "IDLE", 0.05)
    brain = b.Brain(Config(hub=True), type("Desk", (), {"say": lambda *_: None})())
    monkeypatch.setattr(brain, "_options", lambda: None)
    brain.warm()
    await asyncio.sleep(0.3)
    assert len(started) == 1, "nobody talked: the same one waits on"
    await brain.ask("Hallo", "de")
    await asyncio.sleep(0.3)
    assert len(started) == 2 and brain.client is started[1]
    await brain.close()
