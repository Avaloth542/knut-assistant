"""Knut on the Raspberry Pi's own display."""
import asyncio
import importlib.util
import json
import os
import re
import xml.dom.minidom
from pathlib import Path

import aiohttp
import pytest

import config
import desk as d
import touch
from brain import Memory
from config import Config
from screen import Screen, Shelf
from test_desk import FakeBrain, FakeSpeech
from listener import RULE, Listener
from tools import NOT_ON_PI, ON_PI, PHONE, phone_tools



# ---- what Claude is offered

def test_tools():
    pi = phone_tools("pi")
    assert set(pi) == set(PHONE) - NOT_ON_PI and NOT_ON_PI | set(ON_PI) <= set(PHONE)
    assert all(pi[n][1]["required"] == PHONE[n][1]["required"] for n in ON_PI)


# ---- files

def test_shelf_stays_in_its_folder(tmp_path):
    s = Shelf(tmp_path)
    (tmp_path / "state.json").write_text("{}")
    for name in ("../state.json", "..", "", "/etc/passwd", "a/../../state.json"):
        with pytest.raises(RuntimeError):
            s.existing(name)
        assert s.free(name).parent == s.files
    s.free("a.md").write_text("x")
    assert s.free("a.md").name == "a (2).md" and [f["name"] for f in s.list()] == ["a.md"]


# ---- touch

def test_fit_turns_mirrored_and_swapped_axes_right():
    raw = [(.9 - .8 * y, .05 + .9 * x) for x, y in touch.CROSSES]
    m, off = touch.fit(raw, touch.CROSSES)
    assert off < .001
    u, v = .9 - .8 * .3, .05 + .9 * .7
    assert abs(m[0] * u + m[1] * v + m[2] - .7) < .001 and abs(m[3] * u + m[4] * v + m[5] - .3) < .001
    raw[2] = (.5, .5)
    assert touch.fit(raw, touch.CROSSES)[1] > touch.WRONG


def test_touch_file_keeps_what_is_not_ours(tmp_path, monkeypatch):
    monkeypatch.setattr(touch.subprocess, "run", lambda *a, **k: None)
    f = tmp_path / "labwc" / "rc.xml"
    touch.write([1, 0, 0, 0, 1, 0], f)
    f.write_text(f.read_text().replace("</openbox_config>", "<theme/>\n</openbox_config>"))
    touch.write([0, 1, 0, 1, 0, .5], f)
    x = xml.dom.minidom.parse(str(f))
    assert len(x.getElementsByTagName("touch")) == len(x.getElementsByTagName("theme")) == 1
    assert x.getElementsByTagName("calibrationMatrix")[0].firstChild.data == "0.00000 1.00000 0.00000 1.00000 0.00000 0.50000"


def test_finds_the_panel():
    text = ('I: Bus=0019\nN: Name="pwr_button"\nH: Handlers=kbd event0 \n\n'
            'I: Bus=001c\nN: Name="ADS7846 Touchscreen"\nP: Phys=spi0.1/input0\nH: Handlers=mouse0 event5 \n')
    assert touch.device(text) == "/dev/input/event5" and touch.device("") is None


async def test_calibration_from_taps(tmp_path, monkeypatch):
    written, shown = [], []
    monkeypatch.setattr(touch, "write", written.append)
    path = tmp_path / "event"
    os.mkfifo(path)
    out = os.open(path, os.O_RDWR)
    event = lambda *a: touch.EVENT.pack(0, 0, *a)

    async def tap(x, y):  # on a panel that is mirrored from left to right
        await asyncio.sleep(.35)
        data = event(1, 330, 1)
        for i in range(5):
            data += event(3, 0, int((1 - x) * 4095) + i) + event(3, 1, int(y * 4095)) + event(0, 0, 0)
        os.write(out, data + event(1, 330, 0) + event(0, 0, 0))

    async def show(cross):
        shown.append(cross)
        if cross:
            taps.append(asyncio.create_task(tap(*cross)))

    async def nobody(cross): ...
    taps = []
    try:
        assert await touch.calibrate(show, str(path), 3)
        assert shown == [*touch.CROSSES, None] and abs(written[0][0] + 1) < .01
        assert not await touch.calibrate(nobody, str(path), .1)
    finally:
        os.close(out)


async def test_crosses_start_over_for_a_new_page(tmp_path, monkeypatch):
    began, ended = [], []

    async def calibrate(show):
        began.append(1)
        try:
            await asyncio.sleep(0 if len(began) == 2 else 60)
            return True
        finally:
            ended.append(1)
    monkeypatch.setattr(touch, "calibrate", calibrate)

    class Desk:
        cfg = None
        job = staticmethod(asyncio.create_task)
    s = Screen(Desk, home=tmp_path)
    s.crosses()
    await asyncio.sleep(0)
    s.crosses()
    await asyncio.wait_for(s.touching, 2)
    assert len(began) == len(ended) == 2 and (tmp_path / "touch").exists()


# ---- listening for the name

class Words:
    """Stands in for a speech model: every piece of sound is what it hears."""
    def __init__(self): ...
    def Reset(self): ...
    def AcceptWaveform(self, pcm):
        self.text = pcm.decode()
        return False
    def PartialResult(self):
        return json.dumps({"partial": self.text})


@pytest.fixture
def ears():
    rule = json.loads(RULE.read_text("utf-8"))
    ears = object.__new__(Listener)
    ears.wake, ears.bare, ears.stop = (re.compile(rule[k]) for k in ("wake", "bare", "stop"))
    ears.names, ears.stops = Words(), Words()
    ears.reset()
    ears.hey = next(w for w in rule["wakeWords"] if ears.wake.search(w)) if any(map(ears.wake.search, rule["wakeWords"])) else "hey knut"
    return ears


def heard(ears, word, times, **now):
    return [g for i in range(times) if (g := ears.feed(word.encode(), now=i / 20, **now))]


def test_the_name_has_to_stand_for_a_moment(ears):
    assert not heard(ears, "[unk]", 40) and not heard(ears, ears.hey, 1)
    ears.reset()
    got = heard(ears, ears.hey, 2)
    assert got == [{"heard": "name", "hey": True, "busy": False, "talking": False}]


def test_stop_counts_only_while_he_is_at_it(ears):
    assert not heard(ears, "stop", 20)
    ears.reset()
    assert heard(ears, "stop", 6, busy=True) == [{"heard": "stop"}]
    ears.reset()
    assert heard(ears, "stop", 10, speaking=True) == [{"heard": "maybe stop"}], "it may be his own voice"


def test_sound_devices():
    spec = importlib.util.spec_from_file_location("sound", config.ROOT / "pi/sound.py")
    sound = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sound)
    node = lambda id, kind, name: {"id": id, "type": "PipeWire:Interface:Node", "info": {"props": {"media.class": kind, "node.name": name, "node.description": name.upper()}}}
    dump = [node(40, "Audio/Sink", "box"), node(41, "Audio/Sink", "stick"), node(42, "Audio/Source", "mic"), {"id": 1, "type": "PipeWire:Interface:Core", "info": None},
            {"id": 30, "type": "PipeWire:Interface:Metadata", "props": {"metadata.name": "default"}, "metadata": [{"key": "default.audio.sink", "value": {"name": "stick"}}]}]
    assert sound.devices(dump) == {"Audio/Sink": [(40, "BOX", False), (41, "STICK", True)], "Audio/Source": [(42, "MIC", False)]}


# ---- the page and its way to the server

@pytest.fixture
async def screen(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "LOCAL_PORT", 21490)
    monkeypatch.setattr(touch, "device", lambda: None)
    one = d.Desk(Config(hub=True, connectors=False, city="Kiel"), brain=object(), speech=FakeSpeech())
    two = d.Desk(one.cfg, brain=object(), speech=one.speech)
    one.brain, two.brain = FakeBrain(one), FakeBrain(two)

    async def use(platform): ...
    two.brain.use = use
    s = Screen(two, models=tmp_path)
    runners = await d.start(one, outer=False, screen=s)
    yield s
    for t in [*one.jobs, *two.jobs]:
        t.cancel()
    for r in runners:
        await r.cleanup()


async def test_page(screen):
    async with aiohttp.ClientSession("http://localhost:21490") as s:
        async with s.get("/screen") as r:
            html = await r.text()
            assert html.index("screen/native.js") < html.index('src="app.js"')
        for path in ("/screen/native.js", "/screen/screen.css", "/app.js"):
            async with s.get(path) as r:
                assert r.status == 200, path
        async with s.get("/screen/ws", headers={"Origin": "https://example.com"}) as r:
            assert r.status == 403
        screen.shelf.free("x.html").write_text("<script>1</script>")
        async with s.get("/files/x.html") as r:
            assert r.status == 200 and r.headers["Content-Security-Policy"] == "sandbox"
        async with s.get("/files/..%2Fstate.json") as r:
            assert r.status == 404


async def test_calls(screen):
    async with aiohttp.ClientSession("http://localhost:21490") as s, s.ws_connect("/screen/ws") as ws:
        async def call(what, **args):
            await ws.send_json({"id": "1", "name": what, "args": args})
            r = await ws.receive_json(timeout=5)
            return r["ok"], r["value"]
        assert await call("load") == (True, None)
        await call("save", state={"n": 3})
        assert await call("load") == (True, {"n": 3})
        assert await call("writeText", name="a.md", text="ä") == (True, "a.md")
        assert await call("readText", name="a.md") == (True, "ä")
        assert await call("place") == (True, "Kiel")
        assert (await call("download", url="http://example.com/a", name="a"))[0] is False
        assert (await call("readText"))[1] == "name is missing"
        assert (await call("openApp", name="x"))[0] is False


async def test_the_display_has_a_conversation_of_its_own(screen):
    async with aiohttp.ClientSession("http://localhost:21490") as s, s.ws_connect("/ws") as ws:
        await ws.send_json({"t": "hello", "phone": True, "platform": "pi"})
        await ws.send_json({"t": "ask", "text": "hallo"})
        async with asyncio.timeout(5):
            while (m := await ws.receive()).type != aiohttp.WSMsgType.TEXT or json.loads(m.data)["t"] != "done":
                pass
    assert screen.desk.brain.asked == [("hallo", "en")]


async def test_the_server_keeps_the_memory(tmp_path):
    """An older list on one device must not wipe out what the other one was told."""
    desk = d.Desk(Config(hub=True, connectors=False), brain=object(), speech=FakeSpeech())
    desk.brain = FakeBrain(desk)

    async def use(platform): ...
    desk.brain.use = use
    memory = desk.brain.memory = Memory(tmp_path / "m")
    hello = {"t": "hello", "phone": True, "calendar": True, "memory": ["old"]}
    await desk._message(hello)
    assert memory.facts() == ["old"]
    memory.add("new")
    await desk._message(hello)
    assert memory.facts() == ["old", "new"]
