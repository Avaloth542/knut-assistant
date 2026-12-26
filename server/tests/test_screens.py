"""Several screens at once, and keeping the computer awake."""
import asyncio
import time

import aiohttp
import pytest

import awake
import desk as d
from brain import Memory
from config import Config
from test_desk import KEY, FakeBrain, FakeSpeech, pinned, server, until  # noqa: F401

ECHO = "https://127.0.0.1:21443/ws?screen=echo"
PHONE = "https://127.0.0.1:21443/ws"
HEAD = {"Authorization": "Bearer " + KEY}


@pytest.fixture
def two(server):
    server.new_brain = FakeBrain
    return server


async def test_each_screen_has_its_own_talk(two):
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone, s.ws_connect(ECHO, ssl=pinned()) as echo:
        await until(phone, "inbox")
        await until(echo, "inbox")
        await phone.send_json({"t": "ask", "text": "long"})
        await until(phone, "heard")
        await echo.send_json({"t": "ask", "text": "timer"})  # does not end what the phone waits for
        tool, _ = await until(echo, "tool")
        await echo.send_json({"t": "result", "id": tool["id"], "ok": True, "text": "runs"})
        assert (await until(echo, "said"))[0]["text"] == "Timer: runs"
        await until(echo, "done")
        assert not two.turn.done() and two.linked
        two.inbox.put("a", "work", "x", "y")  # what waits is on both
        assert (await until(phone, "inbox"))[0]["items"] and (await until(echo, "inbox"))[0]["items"]
        with pytest.raises(aiohttp.WSServerHandshakeError):
            await s.ws_connect(PHONE + "?screen=other", ssl=pinned())


async def test_a_permission_goes_to_the_phone_or_else_to_the_other_screen(two):
    e = {"session_id": "s", "tool_name": "Bash", "tool_input": {"command": "dir"}, "cwd": "C:/x"}
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(ECHO, ssl=pinned()) as echo:
        await until(echo, "inbox")
        async with s.ws_connect(PHONE, ssl=pinned()) as phone:
            await until(phone, "inbox")
            job = asyncio.create_task(two.permission(e))
            c, _ = await until(phone, "confirm")
            await phone.send_json({"t": "confirmed", "id": c["id"], "ok": True, "tap": True})
            assert await job is True
        while two.linked:
            await asyncio.sleep(0.02)
        job = asyncio.create_task(two.permission(e))
        c, _ = await until(echo, "confirm")
        await echo.send_json({"t": "confirmed", "id": c["id"], "ok": True})  # without a tap it does not count as a no or a stop
        assert await job is True


async def test_only_one_of_two_screens_answers_what_both_heard(two):
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone, s.ws_connect(ECHO, ssl=pinned()) as echo:
        await until(phone, "inbox")
        await until(echo, "inbox")
        other = two.screens["echo"]
        two.spoke, other.spoke = 1000.0, 1000.4
        await two.heard(b"x")
        await other.heard(b"x")
        assert (await until(phone, "heard"))[0]["text"] == "hallo"
        done, seen = await until(echo, "done")
        assert done["quiet"] and "heard" not in seen
        other.spoke = 1010.0  # said later, to the other one
        await other.heard(b"x")
        await until(echo, "heard")


async def test_the_newer_memory_counts(two, tmp_path):
    m = two.brain.memory = Memory(tmp_path / "m")

    def new_brain(screen):
        b = FakeBrain(screen)
        b.memory = m
        return b
    two.new_brain = new_brain
    m.replace(["old"], 5_000)
    assert m.at == 5_000
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone, s.ws_connect(ECHO, ssl=pinned()) as echo:
        await echo.send_json({"t": "hello", "phone": True, "memory": []})  # a new screen knows nothing yet, and wipes nothing
        got, _ = await until(echo, "memory")
        assert got["facts"] == ["old"] and got["at"] == 5_000
        await echo.send_json({"t": "hello", "phone": True, "memory": ["older"], "memory_at": 4_000})
        assert (await until(echo, "memory"))[0]["facts"] == ["old"]
        await phone.send_json({"t": "hello", "phone": True, "memory": ["new"], "memory_at": 9_000})
        assert (await until(echo, "memory"))[0]["facts"] == ["new"] and m.at == 9_000
        await phone.send_json({"t": "hello", "phone": True, "memory": ["from an older app"]})
        await until(echo, "memory")
        assert m.facts() == ["from an older app"]


def test_the_time_as_the_small_speech_model_writes_it():
    from quick import quick
    assert quick("wie spät es ist.", "de") and quick("Wie spät ist es?", "de")


async def test_the_computer_stays_awake_only_while_needed(two):
    assert not two.busy()
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone:
        await until(phone, "inbox")
        await phone.send_json({"t": "timers", "until": (time.time() + 60) * 1000})
        while not two.timers:
            await asyncio.sleep(0.02)
        assert two.busy()
        await phone.send_json({"t": "timers", "until": 0})
        await phone.send_json({"t": "ask", "text": "long"})
        await until(phone, "heard")
        assert two.busy() and not two.timers
        two.turn.cancel()
        await asyncio.sleep(0.05)
        assert not two.busy()
        two.talked = time.time() - d.TALK + 5
        assert two.busy()
        two.talked = 0
        two.brain.working = lambda: True
        assert two.busy()


async def test_the_screens_hear_that_the_computer_goes_to_sleep(two):
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone:
        await until(phone, "inbox")
        t = asyncio.create_task(two.leave())
        await until(phone, "leaving")
        assert (await phone.receive(timeout=5)).type == aiohttp.WSMsgType.CLOSE
        await t


@pytest.mark.skipif(awake.os.name != "nt", reason="only on Windows")
def test_asking_windows_to_stay_awake():
    a = awake.Awake()
    a.keep(True)
    assert a.on
    a.keep(False)
    assert not a.on
    told = []
    call, *_ = awake.before_sleep(lambda: told.append(1))
    call(None, 18, None)
    call(None, 4, None)
    assert told == [1]


async def test_the_microphone_does_not_stay_open(two):
    async with aiohttp.ClientSession(headers=HEAD) as s, s.ws_connect(PHONE, ssl=pinned()) as phone:
        await until(phone, "inbox")
        await phone.send_json({"t": "listen", "offer": True})
        await phone.send_bytes(bytes(3200))
        await phone.send_json({"t": "stop"})
        await until(phone, "listened")
        for _ in range(14):  # on its way still
            await phone.send_bytes(bytes(3200))
        await phone.send_json({"t": "hello"})
        assert "listened" not in (await until(phone, "inbox"))[1]
        await phone.send_bytes(bytes(3200))  # it goes on: the phone has missed the end
        await until(phone, "listened")
