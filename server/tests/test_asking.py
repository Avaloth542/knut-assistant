"""The name without "hey", replies without the name, and permission requests that only a tap can answer."""
import asyncio
import json
import time

import aiohttp
import numpy as np

import config
import desk as d
import permits
from inbox import Inbox
from names import CLOSE, after_name, surely_called, wants_reply
from speech import Endpoint
from test_desk import KEY, pinned, server, until  # noqa: F401

LOUD = (np.sin(np.arange(16000) / 5) * 8000).astype(np.int16).tobytes()


def phone(s):
    return s.ws_connect("https://127.0.0.1:21443/ws", ssl=pinned())


def login():
    return aiohttp.ClientSession(headers={"Authorization": "Bearer " + KEY})


async def talk(ws, **how):
    await ws.send_json({"t": "listen", **how})
    for i in range(0, len(LOUD), 3200):
        await ws.send_bytes(LOUD[i:i + 3200])
    for _ in range(12):
        await ws.send_bytes(b"\0" * 3200)


def test_just_knut():
    for t, rest in (("Knut, wie spät ist es?", "wie spät ist es?"), ("Knut!", ""), ("Ja, Knut, lies es vor.", "lies es vor."), ("knut mach das Licht an", "mach das Licht an"),
                    ("Willkommen zurück. Knut, close the video.", "close the video.")):
        assert after_name(t) == rest, t
    for t in ("Die Knut im Ofen ist noch warm.", "Ich war mit Knut im Kino.", "Der Knut ist zu fest.", "Es war Knut aber gut.", "Mut!", "Knödel mit Soße, bitte."):
        assert after_name(t) is None, t
    assert after_name("Heil Knut schließt das Video.") == "schließt das Video."  # "Hey" under the sound of a video
    assert after_name("Die Knut, bitte", hey=True) == "bitte" and after_name("Und dann Knut schließ das Video", hey=True) == "schließ das Video"
    assert CLOSE.fullmatch("close to the video") and CLOSE.fullmatch("Closer the video.")


def test_when_an_answer_waits_for_a_reply():
    for t in ("Soll ich ihn öffnen?", "Soll ich ihn öffnen? Sonst lasse ich es so.", "I found two. Tell me which one.", "Sag mir einfach, welches.", "Really “that one?”"):
        assert wants_reply(t), t
    for t in ("", "Das Video ist zu.", "Is it late? It is nine. You have chess at five.", "I will let you know."):
        assert not wants_reply(t), t


def test_a_reply_may_take_longer_to_begin():
    room = b"\0" * 3200
    for e, sec in ((Endpoint(), 5), (Endpoint(nothing=d.REPLY), 8)):
        assert next(i for i in range(200) if e.feed(room)) + 1 == sec * 10


async def test_the_reply_needs_no_name(server):  # noqa: F811
    said = iter(["", "Tea."])

    async def text(pcm, careful=False): return next(said), "en"
    server.speech.text = text
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "ask", "text": "What is there?"})
        assert (await until(ws, "done"))[0]["listen"]
        assert server.left_open and not server.reply_until  # a long answer is still being spoken: no time is lost
        await talk(ws)  # a door slams: still listening
        assert (await until(ws, "done"))[0]["listen"] and len(server.brain.asked) == 1
        assert not server.left_open and server.reply_until > time.time() + d.REPLY_ALL - 5
        await talk(ws)
        assert (await until(ws, "heard"))[0]["text"] == "Tea."
        await until(ws, "done")
        server.left_open, server.reply_until = False, time.time() - 1  # too late
        server.speech.text = lambda pcm, careful=False: asyncio.sleep(0, ("", "en"))
        await talk(ws)
        assert not (await until(ws, "done"))[0]["listen"]


async def test_a_name_without_hey_is_checked_before_anything_is_interrupted(server):  # noqa: F811
    async def text(pcm, careful=False): return words, "de"
    server.speech.text = text
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "ask", "text": "long"})
        await until(ws, "state")
        words = "Die Knut im Ofen"
        await talk(ws, wake=True, bare=True)
        _, seen = await until(ws, "listened")
        await asyncio.sleep(.2)
        assert "woke" not in seen and "hush" not in seen and not server.turn.done()  # the answer goes on
        words = "Knut, tea?"
        await talk(ws, wake=True, bare=True)
        m, seen = await until(ws, "heard")
        assert m["text"] == "tea?" and "hush" in seen


ASK = {"session_id": "s", "cwd": "C:/x/robot", "hook_event_name": "PermissionRequest", "tool_name": "Bash", "tool_input": {"command": "echo hello > a.txt", "description": "Say hello"}}


def test_what_the_card_says():
    title, detail = permits.describe(ASK)
    assert title == "robot: Bash" and "echo hello > a.txt" in detail and "C:/x/robot" in detail
    assert "<U+202E>" in permits.describe({**ASK, "tool_input": {"command": "echo \u202e x"}})[1]
    assert permits.describe({**ASK, "tool_input": {"command": "x" * 6000}}) is None  # never half a command
    assert "300 more" in permits.describe({**ASK, "tool_name": "Write", "tool_input": {"file_path": "a", "content": "y" * 1000}})[1]
    assert permits.describe({**ASK, "tool_name": "ExitPlanMode"}) is None and permits.describe({**ASK, "tool_name": "AskUserQuestion"}) is None


async def test_permission_only_by_a_tap(server):  # noqa: F811
    url, key = "http://127.0.0.1:21480/permission", {"Authorization": "Bearer " + config.hook_key(KEY)}

    async def ask(s):
        async with s.post(url, json=ASK, headers=key) as r:
            return (await r.json()).get("hookSpecificOutput", {}).get("decision")
    async with aiohttp.ClientSession() as s:
        assert await ask(s) is None  # no phone: the computer asks alone
        async with s.post(url, json=ASK) as r:
            assert r.status == 401
        async with s.ws_connect("http://127.0.0.1:21480/ws") as ws:
            for reply, want in (({"ok": True, "tap": True}, {"behavior": "allow"}), ({"ok": False, "tap": True}, "deny"), ({"ok": False}, None)):
                job = asyncio.create_task(ask(s))
                m, _ = await until(ws, "confirm")
                assert m["tap"] and "echo hello > a.txt" in m["detail"]
                await ws.send_json({"t": "confirmed", "id": m["id"], **reply})
                got = await job
                assert got == want or got["behavior"] == want  # and nothing that would allow it for good
            # A spoken yes goes to Claude, not to the card; Knut's own question comes first; an answer on the computer ends it.
            job = asyncio.create_task(ask(s))
            await until(ws, "confirm")
            await ws.send_json({"t": "ask", "text": "yes, allow it"})
            await until(ws, "done")
            assert not job.done()
            own = asyncio.create_task(server.confirm("Gmail", "to: x"))
            while (m := (await until(ws, "confirm"))[0])["title"] != "Gmail":
                pass
            await ws.send_json({"t": "confirmed", "id": m["id"], "ok": True, "tap": True})
            assert await own is True
            assert (await until(ws, "confirm"))[0]["title"] == "robot: Bash"
            server.inbox.hook({**ASK, "hook_event_name": "PostToolUse"})
            assert await job is None and not server.inbox.permits
            await until(ws, "confirm_gone")


def test_notes_of_the_claude_app():
    i, chats = Inbox(), [{"title": "High-performance drone design", "code": "abc"}]
    i.app_note({"id": "1", "app": "Claude_x!Claude", "lines": ["Claude is waiting for you · example/plant-robot · “Plant robot”", "Claude wants to run a command."]}, chats)
    assert [(v["title"], v["text"], v["urgent"]) for v in i.list()] == [("plant-robot needs you", "Plant robot: Claude wants to run a command.", True)]
    i.app_note({"id": "2", "lines": ["Claude", "Claude finished the response"]}, chats)
    assert len(i.items) == 1
    i.app_note_gone("1")
    assert not i.items
    drone = {"id": "3", "lines": ["Claude is waiting for you · Claude Code · “High-performance dro…”", "Allow it?"]}
    i.app_note(drone, chats)
    assert list(i.items) == ["session:abc"]  # can be opened on the computer
    i.put("session:abc", "session", "drone", "What its own hook said")
    i.app_note(drone, chats)
    assert i.items["session:abc"]["text"] == "What its own hook said"


async def test_an_unclear_knut_gets_a_second_look(server, monkeypatch):  # noqa: F811
    looks = []

    async def text(pcm, careful=False):
        looks.append(careful)
        return ("Knut!" if careful else "Snoot"), "de"
    monkeypatch.setattr(server.speech, "text", text)
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "ask", "text": "long"})  # while an answer is under way; otherwise the rest of the sentence decides
        await until(ws, "state")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        await ws.send_bytes(LOUD[:3200])
        await until(ws, "woke")
    assert looks[:2] == [False, True]


def test_when_a_quick_look_is_enough():
    for t in ("Knut!", "Knut, stell einen Timer", "Knut wie spät", "Ja, Knut, lies", "Hey Knut mit Soße", "Knut close the video"):
        assert surely_called(t), t
    for t in ("Knut mit Soße", "Knut in sauce", "Knut spricht", "Knut det"):
        assert not surely_called(t), t


def test_what_is_nearly_the_name():
    for t in ("Noot", "Not schließt das wieder", "Nut, stell", "Snoot", "Knopf"):
        assert d.NEARLY.search(t), t
    for t in ("Guten Morgen", "Mut!", "Gut so", "Ich komme"):
        assert not d.NEARLY.search(t), t
