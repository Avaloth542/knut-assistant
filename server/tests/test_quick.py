import datetime as dt

import numpy as np

import desk as d
from names import after_call
from quick import quick
from speech import Endpoint
from test_asking import LOUD, login, phone
from test_desk import server, until  # noqa: F401

NOW = dt.datetime(2026, 12, 26, 9, 5)
SKY = {"now": 3.6, "cond": "sunny", "at": NOW.timestamp(), "days": [{"min": -1, "max": 5.2, "rain": 0, "cond": "sunny"}, {"min": 1, "max": 7, "rain": 60, "cond": "rainy"}]}
SILENCE = b"\0" * 3200


def say(text, lang="de"):
    q = quick(text, lang, SKY, NOW)
    return q and q.say


def test_what_needs_no_thinking():
    for t in ("Wie ist das Wetter heute?", "Wie wird das Wetter?", "wie ist denn das Wetter gerade", "Wie warm ist es draußen?"):
        assert say(t) == "Gerade sind es 4 Grad und es ist klar. Heute werden es höchstens 5 Grad.", t
    assert say("Wie wird das Wetter morgen?") == "Morgen wird es regnerisch, bei 1 bis 7 Grad. Die Regenwahrscheinlichkeit liegt bei 60 Prozent."
    assert say("What's the weather today?", "en").startswith("It is 4 degrees and clear") and "60 percent" in say("Will it rain tomorrow?", "en")
    assert say("Wie spät ist es?") == say("Wieviel Uhr ist es?") == "Es ist 09:05 Uhr."
    assert say("Welcher Tag ist heute?") == "Heute ist Samstag, der 26. Dezember."
    for t, n in (("Stell einen Timer auf zehn Minuten", 600), ("Stell bitte mal einen Timer auf 1 Minute.", 60), ("Timer 90 Sekunden", 90), ("stelle mir einen Timer für zwei Stunden", 7200), ("Mach einen 5 Minuten Timer", 300), ("Stell ein Thema auf 10 Minuten.", 600)):
        assert quick(t, "de", SKY, NOW).args == {"seconds": n}, t
    assert quick("Set a timer for five minutes.", "en", None, NOW).say == "Your timer is running, 5 minutes."


def test_everything_else_goes_to_claude():
    for t in ("Wie ist das Wetter in Berlin?", "Wie wird das Wetter am Montag?", "Stell einen Timer auf zehn Minuten und spiel Musik", "Wie spät ist es in Tokio?", "Timer", "Stell den Timer ab",
              "Wie ist das Wetter heute und morgen?", "Stell einen Timer auf 10 Minuten für die Nudeln", "Wie geht es dir?"):
        assert quick(t, "de", SKY, NOW) is None, t
    assert quick("Wie ist das Wetter?", "de", {**SKY, "at": NOW.timestamp() - 7200}, NOW) is None and quick("Wie ist das Wetter?", "de", None, NOW) is None


def test_the_name_heard_by_the_phone():
    assert after_call("Not wie ist das Wetter?") == "wie ist das Wetter?" and after_call("Nut, stell einen Timer") == "stell einen Timer"
    assert after_call("Knot") == after_call("Knut Knut Knot.") == ""
    for t in ("Not.", "The knot", "Not good.", "Note that this is new.", "Nur wie ist das?", "Die Not war groß."):
        assert after_call(t) is None, t


def test_the_tone_is_nobody_talking():
    ear = Endpoint(deaf=d.TONE)
    for _ in range(4):
        ear.feed(LOUD[:3200])
    assert not ear.heard_something and len(ear.audio) == 12800  # kept, in case somebody began at once
    for _ in range(4):
        ear.feed(LOUD[:3200])
    assert ear.heard_something


async def listening(server, monkeypatch, *texts):  # noqa: F811
    left = list(texts)

    async def text(pcm, careful=False):
        return left.pop(0) if len(left) > 1 else left[0], "de"
    monkeypatch.setattr(server.speech, "text", text)


async def test_only_the_name_and_it_listens_on_without_a_gap(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Knut.", "Knut.", "Wie spät ist es?")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        await ws.send_bytes(LOUD[:9600])
        await until(ws, "woke")
        for _ in range(5):
            await ws.send_bytes(SILENCE)
        _, seen = await until(ws, "ready")
        assert "listened" not in seen and "done" not in seen
        for _ in range(10):
            await ws.send_bytes(LOUD[:3200])
        for _ in range(6):
            await ws.send_bytes(SILENCE)
        said, _ = await until(ws, "said")
        assert "Uhr" in said["text"] and not server.brain.asked


async def test_said_in_one_breath(server, monkeypatch):  # noqa: F811
    """The beginning alone is not clear, the whole sentence is. Nothing is shown before that."""
    await listening(server, monkeypatch, "Nun.", "Knut, wie spät ist es?")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for _ in range(8):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.02)
        for _ in range(10):
            await ws.send_bytes(SILENCE)
        said, seen = await until(ws, "said")
        assert "Uhr" in said["text"] and "woke" not in seen and "ready" not in seen


async def test_a_wrong_call_shows_nothing(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Nun gehen wir nach Hause.")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for _ in range(8):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.02)
        for _ in range(10):
            await ws.send_bytes(SILENCE)
        m, seen = await until(ws, "done")
        assert m["quiet"] and not {"woke", "ready", "state", "said", "heard"} & set(seen)


async def test_a_sure_name_keeps_the_window_open(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Knut!", "")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        await ws.send_bytes(LOUD[:9600])
        await until(ws, "woke")
        for _ in range(12):
            await ws.send_bytes(SILENCE)
        m, _ = await until(ws, "done")
        assert m["listen"] and not m.get("quiet")


async def test_the_weather_is_spoken_ahead_and_only_the_name_may_be_unclear(server, monkeypatch):  # noqa: F811
    made = []

    async def audio(text):
        made.append(text)
        yield 22050, b"\1\0" * 100
    monkeypatch.setattr(server.speech, "audio", audio)
    server.lang = "de"
    await listening(server, monkeypatch, "Nun.", "Und wie ist das Wetter heute?")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "sky", "sky": {k: v for k, v in SKY.items() if k != "at"}})
        await d.asyncio.sleep(.1)
        assert len(made) == 2
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for _ in range(8):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.02)
        for _ in range(10):
            await ws.send_bytes(SILENCE)
        said, _ = await until(ws, "said")
        assert said["text"] == made[0] and "4 Grad" in made[0]
        await until(ws, "done")
        assert len(made) == 2 and not server.brain.asked


async def test_a_wrong_call_does_not_end_a_running_answer(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Nun gehen wir.")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "ask", "text": "long"})
        await until(ws, "state")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for _ in range(10):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.02)
        _, seen = await until(ws, "listened")
        await d.asyncio.sleep(.2)
        assert "hush" not in seen and not server.turn.done()


async def test_a_video_is_let_go_after_two_seconds(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Und dann gingen wir weiter.")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        began = d.time.time()
        for _ in range(26):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.08)
        _, seen = await until(ws, "done")
        assert "woke" not in seen and server.ear is None and d.time.time() - began < 3


async def test_a_long_sentence_shows_the_window_before_its_end(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Nun.", "Knut, schreib in den Drohnen-Chat")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for _ in range(24):
            await ws.send_bytes(LOUD[:3200])
            await d.asyncio.sleep(.08)
        await until(ws, "woke")
        assert server.ear.longest == Endpoint.LONGEST


async def test_a_pause_in_a_video_does_not_keep_the_phone_from_its_name(server, monkeypatch):  # noqa: F811
    await listening(server, monkeypatch, "Und dann gingen wir weiter.")
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await ws.send_json({"t": "listen", "wake": True, "bare": True})
        for i in range(48):
            if server.ear is None and i > 2:
                break
            await ws.send_bytes(SILENCE if 12 <= i < 18 else LOUD[:3200])  # quiet for .6 s when it looks
            await d.asyncio.sleep(.1)
        _, seen = await until(ws, "done")
        assert "woke" not in seen and i < 45
