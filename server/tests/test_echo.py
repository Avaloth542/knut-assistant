"""An answer must not end because the phone heard Knut's own voice, and must be spoken to its end."""
import asyncio
import json

import numpy as np
from test_asking import login, phone, server, until  # noqa: F401

from echo import Voice, without


def voice(sec, seed, rate=44100):
    """Something like speech: changing noise with pauses."""
    g = np.random.default_rng(seed)
    a = np.convolve(g.normal(size=int(sec * rate)), np.ones(12) / 12, "same")
    return (a * np.repeat(g.uniform(0, 1, int(sec * 8) + 1), rate // 8 + 1)[:len(a)] * 12000).astype(np.int16).tobytes()


def in_the_room(pcm, start, sec=2.1, seed=1):
    g = np.random.default_rng(seed)
    a = np.frombuffer(pcm, np.int16).astype(float)
    a = np.interp(np.arange(int(len(a) * 16000 / 44100)) * 44100 / 16000, np.arange(len(a)), np.convolve(a, np.ones(3) / 3, "same"))
    path = g.normal(size=800) * np.exp(-np.arange(800) / 150) * .1
    path[20] = .4
    a = np.convolve(a, path)[int(start * 16000):int((start + sec) * 16000)]
    return a + g.normal(size=len(a)) * a.std() * .05


def test_its_own_voice_is_told_from_somebody_else():
    said, v = voice(12, 3), Voice()
    for i in range(0, len(said), 8192):
        v.add(said[i:i + 8192], 44100)
    for start in (0, 3.3, 9):
        assert v.only(in_the_room(said, start).astype(np.int16).tobytes())
    both = in_the_room(said, 3.3)
    other = np.frombuffer(voice(1, 9, 16000), np.int16).astype(float)
    both[-len(other):] += other * both.std() / other.std()
    assert not v.only(both.astype(np.int16).tobytes())
    assert not v.only((other * .2).astype(np.int16).tobytes()) and not Voice().only(both.astype(np.int16).tobytes())
    assert without(b"\1\0" * 100, v.sound()) == b"\1\0" * 100


async def test_only_somebody_else_stops_it(server):  # noqa: F811
    said = voice(5, 4)
    server.mouth.add(said, 44100)
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        for clip, yes in ((in_the_room(said, 2), False), (np.frombuffer(voice(2.1, 8, 16000), np.int16), True)):
            await ws.send_json({"t": "stopped"})
            await ws.send_bytes(clip.astype(np.int16).tobytes())
            assert (await until(ws, "stopping"))[0]["yes"] is yes
        # The same for the name, said while Knut talks: its own voice changes nothing, "Hey Knut" of somebody else counts at once.
        for clip, last in ((in_the_room(said, 2), "listened"), (np.frombuffer(voice(2.1, 8, 16000), np.int16), "woke")):
            await ws.send_json({"t": "listen", "wake": True, "bare": True, "hey": True, "talking": True})
            await ws.send_bytes(clip.astype(np.int16).tobytes())
            _, seen = await until(ws, last)
            assert ("woke" in seen) == (last == "woke")


async def test_a_long_answer_is_spoken_to_its_end(server):  # noqa: F811
    tries, spoken = {}, []

    async def audio(text):
        tries[text] = tries.get(text, 0) + 1
        if "7." in text and tries[text] == 1:
            raise ConnectionError  # the voice fails once
        spoken.append(text)
        yield 22050, b"\1\0" * 1000
        yield 22050, b"\1\0" * 1000
    server.speech.audio = audio

    async def ask(text, lang="en", context=""):
        for i in range(40):
            server.brain.desk.say(f"Sentence {i}.")
        return "ok"
    server.brain.ask, server.brain.desk = ask, server
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "ask", "text": "long"})
        _, seen = await until(ws, "done")
        assert " ".join(spoken) == " ".join(f"Sentence {i}." for i in range(40))  # all of it, in order
        assert seen.count("said") == len(spoken) < 40 and seen.count("sound") == 2 * len(spoken)
        await ws.send_json({"t": "played", "sec": 3.5, "of": 3.6, "why": "stop"})
        for _ in range(20):
            await asyncio.sleep(.02)
            if server.played:
                break
        assert json.dumps(server.played[-1]) and server.played[-1]["why"] == "stop"
