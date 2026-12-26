"""The display on the Raspberry Pi, the iPhone and the screens of a PC at one server: what they share, and whose tone is left out where."""
import asyncio

import desk as d
from brain import Memory
from config import Config
from test_screen import FakeSpeech


def hub(tmp_path):
    desk = d.Desk(Config(hub=True, connectors=False), speech=FakeSpeech())
    desk.brain.memory = Memory(tmp_path / "m")
    return desk, d.own_screen(desk).desk


async def test_the_display_shares_everything_but_the_talk(tmp_path, monkeypatch):
    monkeypatch.setattr(d.config, "DATA", tmp_path)
    phone, display = hub(tmp_path)
    assert display is phone.screens["pi"] and display.brain is not phone.brain
    assert display.inbox is phone.inbox and display.brain.memory is phone.brain.memory and display.speech is phone.speech
    phone.spoke, display.spoke = 100.0, 100.4
    assert display._mine() and not phone._mine(), "both heard the same words: one answers"
    phone.spoke = 110.0
    assert phone._mine()


async def test_a_dated_list_does_not_replace_what_the_server_knows(tmp_path, monkeypatch):
    monkeypatch.setattr(d.config, "DATA", tmp_path)
    phone, _ = hub(tmp_path)
    memory, got = phone.brain.memory, []
    memory.add("here")

    async def send(kind, **more):
        got.append((kind, more))
    phone.send, phone.brain.warm = send, lambda: None
    await phone._message({"t": "hello", "phone": True, "platform": "ios", "calendar": True, "memory": ["elsewhere"], "memory_at": memory.at + 9999})
    assert memory.facts() == ["here"] and ("memory", {"facts": ["here"], "at": memory.at}) in got


async def test_whose_tone_is_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(d.config, "DATA", tmp_path)
    for platform, deaf, name in (("ios", 0, True), ("pi", 0, True), (None, d.TONE, False)):
        phone, _ = hub(tmp_path)
        phone.brain.warm = lambda: None
        await phone._message({"t": "hello", "phone": True, "platform": platform, "calendar": True})
        await phone._message({"t": "listen"})
        assert (phone.ear.deaf, phone.ear.pause) == (deaf, phone.cfg.pause)
        await phone._message({"t": "listen", "wake": True, "hey": True})
        assert (phone.ear.deaf, phone.ear.name) == (0, name)
        for t in phone.jobs:
            t.cancel()
        await asyncio.sleep(0)
