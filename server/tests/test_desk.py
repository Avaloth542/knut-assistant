"""The whole server with a stand-in for Claude and for speech."""
import asyncio
import json
import ssl

import aiohttp
import pytest

import cert
import config
import desk as d
from config import Config

KEY = "k" * 32


class FakeBrain:
    def __init__(self, desk):
        self.desk, self.asked = desk, []

    memory = None

    def warm(self): ...

    def halt(self): ...

    async def stop(self): ...

    async def ask(self, text, lang="en", context=""):
        self.asked.append((text, lang))
        if text == "timer":
            r = await self.desk.phone("set_timer", {"seconds": 5})
            self.desk.say("Timer: " + r[0]["text"])
            return "Timer"
        if text == "send":
            self.desk.say("sent" if await self.desk.confirm("Gmail", "to: x") else "not sent")
            return "x"
        if text == "long":
            await asyncio.sleep(30)
        self.desk.say("Tea or coffee?")
        return "Tea or coffee?"


class FakeSpeech:
    async def text(self, pcm, careful=False):
        return "hallo", "de"

    async def audio(self, text):
        yield 22050, b"\1\0" * 100


@pytest.fixture
async def server(tmp_path, monkeypatch):
    monkeypatch.setattr(cert, "DATA", tmp_path)
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "LOCAL_PORT", 21480)
    desk = d.Desk(Config(key=KEY, port=21443, connectors=False), brain=object(), speech=FakeSpeech())
    desk.brain = FakeBrain(desk)
    runners = await d.start(desk)
    yield desk
    for t in list(desk.jobs):
        t.cancel()
    for r in runners:
        await r.cleanup()


def pinned():
    return aiohttp.Fingerprint(bytes.fromhex(cert.certificate()[2]))


async def until(ws, kind):
    seen = []
    while True:
        m = await ws.receive(timeout=5)
        if m.type == aiohttp.WSMsgType.BINARY:
            seen.append("sound")
            continue
        assert m.type == aiohttp.WSMsgType.TEXT, m
        m = json.loads(m.data)
        seen.append(m["t"])
        if m["t"] == kind:
            return m, seen


async def test_conversation(server):
    async with aiohttp.ClientSession(headers={"Authorization": "Bearer " + KEY}) as s:
        async with s.ws_connect("https://127.0.0.1:21443/ws", ssl=pinned()) as ws:
            await until(ws, "inbox")
            await ws.send_json({"t": "ask", "text": "timer"})
            tool, _ = await until(ws, "tool")
            assert tool["name"] == "set_timer" and tool["args"] == {"seconds": 5}
            await ws.send_json({"t": "result", "id": tool["id"], "ok": True, "text": "runs"})
            said, _ = await until(ws, "said")
            assert said["text"] == "Timer: runs"
            _, seen = await until(ws, "done")
            assert "audio" in seen and "sound" in seen

            await ws.send_json({"t": "ask", "text": "send"})
            c, _ = await until(ws, "confirm")
            await ws.send_json({"t": "confirmed", "id": c["id"], "ok": False})
            assert (await until(ws, "said"))[0]["text"] == "not sent"
            await until(ws, "done")

            # Speech: loud, then quiet
            import numpy as np
            await ws.send_json({"t": "listen"})
            loud = (np.sin(np.arange(16000) / 5) * 8000).astype(np.int16).tobytes()
            for i in range(0, len(loud), 3200):
                await ws.send_bytes(loud[i:i + 3200])
            for _ in range(12):
                await ws.send_bytes(b"\0" * 3200)
            assert (await until(ws, "heard"))[0]["text"] == "hallo"
            assert (await until(ws, "done"))[0]["listen"]  # it asked something back
            assert server.brain.asked[-1] == ("hallo", "de")

            # A new question replaces a slow one.
            await ws.send_json({"t": "ask", "text": "long"})
            await until(ws, "heard")
            await ws.send_json({"t": "ask", "text": "hi"})
            assert (await until(ws, "said"))[0]["text"].startswith("Tea")


async def test_strangers_stay_out(server):
    async with aiohttp.ClientSession() as s:
        async with s.get("https://127.0.0.1:21443/ws", ssl=pinned()) as r:
            assert r.status == 401
        with pytest.raises(aiohttp.ServerFingerprintMismatch):
            await s.get("https://127.0.0.1:21443/ws", ssl=aiohttp.Fingerprint(b"\0" * 32))
        base = "http://127.0.0.1:21480"
        async with s.post(base + "/hook", json={}) as r:
            assert r.status == 401
        for h in ({"Origin": "https://evil.example"}, {"Host": "evil.example:21480"}):
            async with s.get(base + "/", headers=h) as r:
                assert r.status == 403
        async with s.get(base + "/../../../../.env") as r:
            assert r.status in (403, 404)


async def test_sending_a_file(server, tmp_path):
    async with aiohttp.ClientSession(headers={"Authorization": "Bearer " + KEY}) as s:
        async with s.ws_connect("https://127.0.0.1:21443/ws", ssl=pinned()) as ws:
            await until(ws, "inbox")
            form = aiohttp.FormData()
            form.add_field("f", b"hello" * 1000, filename="a.txt")
            job = asyncio.create_task(s.post("http://127.0.0.1:21480/drop", data=form))
            m, _ = await until(ws, "fetch")
            url = "https://127.0.0.1:21443" + m["path"]
            async with s.get(url, ssl=pinned()) as r:
                assert await r.read() == b"hello" * 1000
            async with s.get(url, ssl=pinned()) as r:
                assert r.status == 404  # works once
            await ws.send_json({"t": "result", "id": m["id"], "ok": True})
            async with await job as r:
                assert (await r.json())[0]["ok"]
            assert not list((tmp_path / "outgoing").iterdir())


async def test_file_to_the_computer(server, tmp_path):
    server.cfg.downloads = str(tmp_path / "in")
    async with aiohttp.ClientSession(headers={"Authorization": "Bearer " + KEY}) as s:
        for want in ("a-..-b.pdf", "a-..-b (2).pdf"):
            async with s.post("https://127.0.0.1:21443/upload", params={"name": "../a/../b.pdf"}, data=b"x" * 3000000, ssl=pinned()) as r:
                got = (await r.json())["name"]
            assert "/" not in got and got.endswith(want.split("-", 1)[1]), got
    assert len(list((tmp_path / "in").iterdir())) == 2
    async with aiohttp.ClientSession() as s:
        async with s.post("https://127.0.0.1:21443/upload?name=x", data=b"x", ssl=pinned()) as r:
            assert r.status == 401


async def test_a_question_from_a_chat(server):
    ask = {"session_id": "s", "cwd": "C:/x/robot", "tool_name": "AskUserQuestion", "tool_input": {"questions": [
        {"question": "Which?", "header": "h", "multiSelect": False, "options": [{"label": "A"}, {"label": "B"}]}]}}
    url, key = "http://127.0.0.1:21480/question", {"Authorization": "Bearer " + config.hook_key(KEY)}
    async with aiohttp.ClientSession() as s:
        async with s.post(url, json=ask) as r:
            assert r.status == 401
        async with s.get("https://127.0.0.1:21443/ws", headers=key, ssl=pinned()) as r:
            assert r.status == 401  # the hooks' key does not reach the phone
        async with s.post(url, json={**ask, "tool_name": "Bash"}, headers=key) as r:
            assert await r.json() == {}  # permission to run something is never given here
        async with s.ws_connect("http://127.0.0.1:21480/ws") as ws:
            job = asyncio.create_task(s.post(url, json=ask, headers=key))
            while not (m := (await until(ws, "inbox"))[0])["items"]:
                pass
            await ws.send_json({"t": "answer", "id": m["items"][0]["id"], "answers": ["B"]})
            d = (await (await job).json())["hookSpecificOutput"]["decision"]
            assert d["behavior"] == "allow" and d["updatedInput"]["answers"] == {"Which?": "B"} and d["updatedInput"]["questions"]
            # Answered on the computer: Claude Code ends the hook, and the phone's copy goes away.
            job = asyncio.create_task(s.post(url, json=ask, headers=key))
            while not (await until(ws, "inbox"))[0]["items"]:
                pass
            job.cancel()
            while (await until(ws, "inbox"))[0]["items"]:
                pass
