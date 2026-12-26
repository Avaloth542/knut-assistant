"""Tries the real app on a connected phone or emulator, with a stand-in for Claude, and takes pictures of it.

python tools/phone_test.py --host 10.0.2.2 --out shots
"""
import argparse
import asyncio
import logging
import math
import re
import secrets
import struct
import sys
import time
import wave
from pathlib import Path

from phone import ROOT, adb, allow, allow_hands, ends, install, open_app, pair, shell, tell, unexpected

import aiohttp
import numpy as np

import config
from config import Config
from desk import Desk, start
from speech import RATE, Speech


class Nobody:
    def __init__(self): self.asked, self.long = [], 0
    def warm(self): ...
    def halt(self): ...
    async def stop(self): ...
    async def agenda(self): return []
    async def ask(self, text, lang="en", context=""):
        self.asked.append(text)
        for i in range(self.long):
            self.desk.say(f"This is sentence number {i} of a long answer, long enough to be spoken by itself.")
        if self.long:
            return "ok"
        self.desk.say("Your tea timer is running.")
        self.desk.say("Milk and eggs are on the list.")
        return "ok"


def black_edges():
    """How many rows and columns at each side are black from end to end."""
    for _ in range(6):  # a slow emulator sometimes sends only the beginning
        raw = adb("exec-out", "screencap", raw=True)
        w, h = struct.unpack("<II", raw[:8]) if len(raw) > 8 else (0, 0)
        if w and len(raw) > w * h * 4:
            break
        print(f"info  the screen picture has only {len(raw)} bytes, once more", flush=True)
        time.sleep(3)
    else:
        return None, (w, h)
    dark = np.frombuffer(raw[-w * h * 4:], np.uint8).reshape(h, w, 4)[:, :, :3].max(2) <= 2
    return [int((~line).argmax()) if not line.all() else len(line) for line in
            (dark.all(0), dark.all(0)[::-1], dark.all(1), dark.all(1)[::-1])], (w, h)


def drawn(limit=20):
    """Seconds until the app shows a picture after it came to the front. Before that everything is black."""
    t = time.time()
    while time.time() - t < limit:
        raw = adb("exec-out", "screencap", raw=True)
        if len(raw) > 100000 and (np.frombuffer(raw[16:16 + (len(raw) - 16) // 4 * 4], np.uint8).reshape(-1, 4)[::97, :3].max(1) > 8).mean() > .5:
            break
    return time.time() - t


class Tone:
    async def text(self, pcm): return f"I heard {len(pcm) / 32000:.1f} seconds", "en"
    async def audio(self, text):
        yield 22050, b"".join(struct.pack("<h", int(3000 * math.sin(i / 8))) for i in range(22050))


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("--apk", required=True)
    p.add_argument("--host", required=True)
    p.add_argument("--out", default="shots")
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    failed = []

    def check(name, ok, more=""):
        print(("ok    " if ok else "FAIL  ") + name, more, flush=True)
        if not ok:
            failed.append(name)

    async def run(f, *x, **k):
        return await asyncio.to_thread(f, *x, **k)

    async def shot(name):
        (out / f"{name}.png").write_bytes(await run(adb, "exec-out", "screencap", "-p", raw=True))

    async def until(f, sec):
        end = time.time() + sec
        while time.time() < end:
            if f():
                return True
            await asyncio.sleep(.3)
        return False

    async def phone(tool, want="", /, **args):
        try:
            r = await desk.phone(tool, args)
        except RuntimeError as e:
            check(tool, False, str(e))
            return []
        check(tool, re.search(want, r[0]["text"]) is not None, r[0]["text"][:160].replace("\n", " | "))
        return r

    cfg = config.load()
    cfg.key = cfg.key or secrets.token_urlsafe(32)  # without setup.py before it
    brain = Nobody()
    desk = Desk(Config(key=cfg.key, port=cfg.port, connectors=False, city="Berlin", computer=True, downloads=str(out / "downloads"), bind="127.0.0.1" if a.host == "10.0.2.2" else "0.0.0.0"), brain=brain, speech=Tone())
    brain.desk = desk
    await start(desk)
    await run(install, a.apk)
    await run(allow)
    await run(adb, "logcat", "-G", "16M")  # Android would throw the beginning away
    await run(adb, "logcat", "-c")
    await run(shell, "settings", "put", "global", "hide_error_dialogs", "1")  # other apps' crashes would cover ours
    await run(shell, "am", "broadcast", "-a", "android.intent.action.CLOSE_SYSTEM_DIALOGS")
    await run(shell, "am", "force-stop", "com.google.android.googlesdksetup")
    await run(shell, "cmd", "alarm", "set-timezone", "Asia/Tokyo" if time.gmtime().tm_hour < 11 else "America/New_York")  # by day
    await run(pair, a.host, cfg.port, cfg.key)
    await run(open_app, True)
    print("other apps:", await run(allow_hands))
    connected = await until(lambda: desk.ws is not None, 60)
    before = {e["pid"] for e in ends(await run(shell, "dumpsys", "activity", "exit-info", "app.knut"))}
    check("connects with the pinned certificate", connected)
    try:
        if not connected:
            sys.exit("the phone never connected")
        await asyncio.sleep(8)
        await shot("1-home")
        await phone("set_timer", "tea", seconds=1800, label="tea")
        await phone("add_reminder", "bins", text="Take the bins out", at=time.strftime("%Y-%m-%dT23:58"))
        await phone("list_add", list="Shopping", items=["Milk", "Eggs"])
        desk.inbox.put("t", "session", "garden-robot", "Claude needs your permission to run a command", urgent=True)
        await asyncio.sleep(2)
        await shot("2-home-busy")

        # A long answer is heard to its end. The phone says itself how much it played.
        desk.played.clear()
        brain.long = 25
        desk.start(desk.answer("tell me a lot"))
        await until(lambda: sum(x["sec"] for x in desk.played) > 24.5, 50)
        brain.long = 0
        check("a long answer is heard to its end", desk.played and abs(sum(x["sec"] for x in desk.played) - 25) < .3 and not any(x["why"] for x in desk.played), str(list(desk.played))[:300])

        await phone("show_text", title="Tea", markdown="| Tea | Minutes |\n|---|---|\n| Green | 2 |\n| Black | 4 |\n\nUse **fresh** water.")
        await asyncio.sleep(1)
        await shot("3-text")
        await phone("show_app", title="Dice", html="<body style='background:#201E2B;color:#fff;font:60px sans-serif;display:grid;place-content:center;height:90vh'><div id=o></div><script>o.textContent='native: '+typeof deskNative;try{o.textContent+=parent.document.title}catch{}</script>")
        await asyncio.sleep(2)
        await shot("4-app")
        await phone("close_screen")
        await phone("save_note", "Saved as", name="hello", text="Hello from Claude")
        await phone("read_file", "Hello from Claude", name="hello.md")
        await phone("save_note", r"hello \(2\)", name="hello", text="second")
        await phone("files", "hello.md", search="hello")
        await phone("status", "battery")
        await phone("volume", percent=40)
        await phone("brightness", percent=60)
        await phone("notifications")
        await phone("apps", "Settings")
        pic = await phone("look", camera="back", keep_as="test")
        check("the picture arrives", len(pic) == 2 and len(pic[1]["data"]) > 3000)
        await phone("show_picture", source="test.jpg")
        await asyncio.sleep(4)
        await shot("5-picture")
        await phone("close_screen")
        for bad in ("../state.json", ".part", "a/b"):
            try:
                await desk.phone("read_file", {"name": bad})
                check("refuses " + bad, False)
            except RuntimeError:
                check("refuses " + bad, True)

        # A file from the computer, and the wake phrases, listened to by the app itself.
        sounds = [out / "tone.wav"]
        with wave.open(str(sounds[0]), "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes((np.sin(np.arange(16000 * 6) * .17) * 6000).astype(np.int16).tobytes())
        try:  # with Knut's own voice, if the speech server runs here
            for name, text in (("pos_1", "Hey Knut, wie wird das Wetter morgen?"), ("pos_2", "Hey Knut, spiel bitte etwas Musik."), ("neg_1", "Guten Morgen, heute ist ein schöner Tag."), ("neg_2", "Kannst du mir bitte das Salz geben?")):
                rate, pcm = RATE, b""
                async for rate, part in Speech("127.0.0.1").audio(text):
                    pcm += part
                v = np.frombuffer(pcm, np.int16).astype(np.float32)
                v = np.interp(np.arange(int(len(v) * RATE / rate)) * rate / RATE, np.arange(len(v)), v).astype(np.int16)
                sounds.append(out / f"{name}.wav")
                with wave.open(str(sounds[-1]), "wb") as f:
                    f.setparams((1, 2, RATE, 0, "NONE", ""))
                    f.writeframes(bytes(RATE) + v.tobytes() + bytes(RATE))
        except OSError:
            print("info  the wake word was not tried: no speech server runs here", flush=True)
        async with aiohttp.ClientSession() as s:
            for f in sounds:
                form = aiohttp.FormData()
                form.add_field("f", f.read_bytes(), filename=f.name)
                async with s.post(f"http://127.0.0.1:{config.LOCAL_PORT}/drop", data=form) as r:
                    if not (await r.json())[0]["ok"]:
                        check("file transfer " + f.name, False)
        for f in sounds:
            kind = f.name.split("_")[0]
            if kind in ("near", "like"):
                continue
            heard = await run(tell, "HEAR", file=f.name)
            # "maybe" is only a guess at the name without "hey": the computer looks again before anything is interrupted.
            check("wake " + f.name, heard in {"pos": ("hey", "maybe"), "bare": ("hey", "maybe")}.get(kind, ("no", "maybe") if kind in ("neg", "talk") else ("no",)), heard)

        # Is somebody there? The model on the phone, with kept pictures, and the emulator's own camera, which shows no person.
        pics = sorted((ROOT / "test-pictures").glob("*.png"))
        async with aiohttp.ClientSession() as s:
            for f in pics:
                form = aiohttp.FormData()
                form.add_field("f", f.read_bytes(), filename=f.name)
                async with s.post(f"http://127.0.0.1:{config.LOCAL_PORT}/drop", data=form) as r:
                    await r.json()
        for f in pics:
            seen = await run(tell, "SEE", file=f.name)
            check("sees " + f.name, seen.split(" ")[0] == f.name.split("_")[0], seen)

        await phone("play_music", source=sounds[0].name)
        await run(shell, "screenrecord", "--time-limit", "3", "/data/local/tmp/v.mp4")
        clip = await run(adb, "exec-out", "cat", "/data/local/tmp/v.mp4", raw=True)
        async with aiohttp.ClientSession() as s:
            form = aiohttp.FormData()
            form.add_field("f", clip, filename="clip.mp4")
            await s.post(f"http://127.0.0.1:{config.LOCAL_PORT}/drop", data=form)
        await phone("play_video", source="clip.mp4")
        await asyncio.sleep(1.5)
        await shot("9-video")
        await phone("close_screen")
        try:  # YouTube turns some data centres away, so this only informs
            print("info  youtube", (await desk.phone("play_video", {"source": "https://www.youtube.com/watch?v=aqz-KE-bpKQ"}))[0]["text"])
        except RuntimeError as e:
            print("info  youtube", e)
        await shot("10-youtube")
        await phone("close_screen")

        # A file to the computer
        await phone("send_to_computer", "Sent", name="hello.md")
        got = out / "downloads" / "hello.md"
        check("the file is on the computer", got.exists() and got.read_text() == "Hello from Claude")

        # Other apps
        await run(adb, "emu", "geo", "fix", "13.405", "52.52")
        await phone("where_am_i")
        found = lambda r, word: next((int(m[1]) for m in re.finditer(r"^(\d+) (.*)$", r[0]["text"], re.M) if re.search(word, m[2])), 0) if r else 0
        r = await phone("open_app", r"App: com.android.settings", name="Settings")
        check("a picture of the screen", len(r) == 2 and len(r[1]["data"]) > 5000)
        await shot("a-settings")
        r = await phone("screen_tap", "App: com.android.settings", element=found(r, "Network|Connected|Apps"))
        await shot("b-tapped")
        job = asyncio.create_task(desk.confirm("Test", "Over another app"))
        await asyncio.sleep(4)
        await run(shell, "input", "keyevent", "0")
        size = sorted(int(x) for x in re.findall(r"\d+", (await run(shell, "wm", "size")).splitlines()[-1]))
        for y in range(95, 40, -5):
            if job.done():
                break
            focus = next((l for l in (await run(shell, "dumpsys", "window")).splitlines() if "mCurrentFocus" in l), "")
            if "app.knut" in focus:  # answered already: the tap would land in the other app
                await run(shell, "input", "tap", str(int(size[1] * .62)), str(int(size[0] * y / 100)))
                await asyncio.sleep(1.5)
        await asyncio.sleep(4)
        check("asks over another app", job.done() and job.result() is True)
        job.cancel()
        await phone("screen_read", "App: com.android.settings")
        await phone("screen_key", key="back")
        await phone("open_app", "App: com.android.settings", name="Settings")  # "back" may have left it
        await phone("screen_scroll", "App: com.android.settings", direction="down")
        r = await phone("screen_scroll", "App: com.android.settings", direction="up")
        n = found(r, "Search")
        if n:
            r = await phone("screen_tap", element=n)
            n = found(r, '^field')
            if n:
                await phone("screen_type", "display", element=n, text="display")
                await shot("c-typed")
        desk.start(desk.answer("Say something"))
        await asyncio.sleep(1.5)
        await shot("d-bubble")
        for name, args in (("open_link", {"url": "https://www.youtube.com/results?search_query=Bob+Ross"}), ("show_map", {"search": "indian restaurant"})):
            try:
                print("info ", name, (await desk.phone(name, args))[0]["text"][:700])
            except RuntimeError as e:
                print("info ", name, e)
            await asyncio.sleep(4)
            await shot("e-" + name)
        await phone("screen_key", "home", key="home")
        back = await run(drawn)
        check("the screen is there again after another app", back < 15, f"{back:.1f} s")

        # A typed question with an answer in sound, then a question before something is changed.
        desk.start(desk.answer("Start a tea timer"))
        await asyncio.sleep(2.5)
        await shot("6-answer")
        job = asyncio.create_task(desk.confirm("Google Calendar: create event", "summary: Dentist\nstart: 2026-12-28T09:00"))
        await asyncio.sleep(2)
        await shot("7-confirm")
        size = [int(x) for x in re.findall(r"\d+", (await run(shell, "wm", "size")).splitlines()[-1])]
        w, h = max(size), min(size)
        print("screen", w, h)
        for y in range(95, 40, -5):  # the right button: allow
            if job.done():
                break
            await run(shell, "input", "tap", str(int(w * .62)), str(int(h * y / 100)))
            await asyncio.sleep(.4)
        check("a tap allows it", job.done() and job.result() is True)
        job.cancel()
        await phone("set_timer", seconds=1, label="eggs")
        await asyncio.sleep(3)
        await shot("8-ringing")
        await desk.send("halt")
        await asyncio.sleep(1)
        await shot("8b-stopped")

        # What Claude shows comes to the front, on the only screen there is. What needs you does too.
        async def in_front():
            return next((l.strip() for l in (await run(shell, "dumpsys", "window")).splitlines() if "mCurrentFocus" in l), "")
        await desk.phone("open_app", {"name": "Settings"})
        check("another app is in front", "settings" in await in_front(), await in_front())
        await phone("show_text", title="Chicken burger", markdown="# Burger\n- Chicken")
        await asyncio.sleep(3)
        check("shown over another app", "app.knut" in await in_front(), await in_front())
        await shot("8c-recipe")
        for _ in range(10):  # the one before it closes itself, which takes a moment on a slow phone
            r = await run(shell, "dumpsys", "activity", "activities")
            n = len(set(re.findall(r"Hist +#\d+: ActivityRecord\{(\S+) u0 app.knut/.MainActivity", r)))
            if n == 1:
                break
            await asyncio.sleep(1)
        check("only one screen", n == 1, str(n))
        await desk.phone("open_app", {"name": "Settings"})
        desk.inbox.put("session:x", "session", "garden-robot", "Claude needs your permission to use Bash", urgent=True)
        await asyncio.sleep(12)
        check("something new leaves the other app in front", "settings" in await in_front(), await in_front())
        check("the server knows what popped up", (desk.news or {}).get("title") == "garden-robot", str(desk.news))
        check("listens for a moment after it", bool(desk.how.get("offer")), str(desk.how))
        await shot("8d-banner")
        await phone("show_waiting", id="session:x")
        await asyncio.sleep(2)
        check("comes to the front when asked", "app.knut" in await in_front(), await in_front())
        await shot("8d-shown")
        await phone("close_screen")
        check("on the home screen", "home screen" in (await desk.phone("status", {}))[0]["text"])
        await shot("8d-needed")
        desk.inbox.drop("session:x")
        await desk.phone("open_app", {"name": "Settings"})
        job = asyncio.create_task(desk.inbox.question({"session_id": "q", "cwd": "C:/x/robot", "tool_input": {"questions": [
            {"question": "Which colour?", "options": [{"label": "Black"}, {"label": "Orange"}, {"label": "White"}]}]}}))
        await asyncio.sleep(9)
        await phone("show_waiting", id="question:q")
        back = await run(drawn)
        check("a question is drawn over another app", back < 15, f"{back:.1f} s")
        await shot("8e-question")
        size = [int(x) for x in re.findall(r"\d+", (await run(shell, "wm", "size")).splitlines()[-1])]
        for y in range(45, 85, 8):
            if job.done():
                break
            await run(shell, "input", "tap", str(int(max(size) * .4)), str(int(min(size) * y / 100)))
            await asyncio.sleep(1.5)
        check("a chat's question is answered on the phone", job.done() and job.result() in (
            {"Which colour?": "Black"}, {"Which colour?": "Orange"}, {"Which colour?": "White"}))
        job.cancel()

        # What could not be done, with the button that has it built in.
        desk.inbox.put("fix:1", "fix", "Knut", "Water the plants")
        await asyncio.sleep(1)
        await phone("show_waiting", id="fix:1")
        await asyncio.sleep(1)
        await shot("8f-fix")
        desk.inbox.drop("fix:1")
        await phone("close_screen")

        # A new version of the app arrives over the network; Android asks before it installs it.
        async with aiohttp.ClientSession() as s:
            async with s.post(f"http://127.0.0.1:{config.LOCAL_PORT}/update", data=Path(a.apk).open("rb")) as r:
                got = await r.json()
        await asyncio.sleep(6)
        check("an update asks first", got["ok"] and "packageinstaller" in await in_front(), f"{got} {await in_front()}")
        await shot("8g-update")
        await run(shell, "input", "keyevent", "4")
        await asyncio.sleep(1)
        await phone("close_screen")

        # The connection comes back by itself.
        await desk.ws.close()
        check("goes away", await until(lambda: desk.ws is None or desk.ws.closed, 10))
        check("comes back", await until(lambda: desk.ws is not None and not desk.ws.closed, 30))

        # The picture reaches every edge, also beside a camera hole, on a long and narrow screen.
        await run(shell, "input", "keyevent", "KEYCODE_HOME")
        await run(open_app, True)
        await run(shell, "wm", "size", "1080x2340")
        await run(shell, "wm", "density", "480")
        await run(shell, "cmd", "overlay", "enable", "--user", "0", "com.android.internal.display.cutout.emulation.hole")
        await asyncio.sleep(6)
        edges, size = await run(black_edges)
        check("no black edges beside the camera", edges is not None and max(edges) <= 1, f"left, right, top, bottom: {edges} of {size}")
        await shot("2b-camera-side")
        await run(shell, "cmd", "overlay", "disable", "--user", "0", "com.android.internal.display.cutout.emulation.hole")
        await run(shell, "wm", "size", "reset")
        await run(shell, "wm", "density", "reset")
        await asyncio.sleep(5)
    finally:
        log = await run(adb, "logcat", "-d", "-s", "Knut:*", "AndroidRuntime:E", "chromium:E")
        (out / "log.txt").write_text(log, "utf-8")
        # Why the app ended, if it did: Android's own reasons, crash reports, the memory.
        why = {}
        for name, cmd in (("exits", ("dumpsys", "activity", "exit-info", "app.knut")), ("crashes", ("logcat", "-d", "-b", "crash")),
                          ("events", ("logcat", "-d", "-b", "events", "-s", "am_proc_died:*", "am_kill:*", "am_crash:*", "am_anr:*", "am_low_memory:*", "killinfo:*")),
                          ("memory", ("cat", "/proc/meminfo")), ("app-memory", ("dumpsys", "meminfo", "app.knut")), ("everything", ("logcat", "-d", "-b", "all"))):
            try:
                why[name] = await run(shell, *cmd)
            except Exception as e:
                why[name] = f"could not be read: {e}"
            (out / f"why-{name}.txt").write_text(why[name], "utf-8")
        gone = [e for e in ends(why["exits"]) if e["pid"] not in before and unexpected(e)]
        check("the app's end can be read", "exit-info" in why["exits"].lower() or "ACTIVITY MANAGER" in why["exits"], why["exits"][:120])
        check("the app never ended by itself", not gone, " || ".join(e["line"] for e in gone))
        if gone or failed:
            print("--- crash reports", why["crashes"][-9000:], "--- ends", why["events"][-4000:], "--- memory", why["memory"][:300], sep="\n")
        check("no crash", "FATAL EXCEPTION" not in log)
        check("the voice plays", "voice: " not in log)
        check("the microphone listens", "listening" in log)
        print("\n".join(log.splitlines()[-60:]))
        print(f"\n{len(failed)} failed: {failed}")
    sys.exit(bool(failed))

asyncio.run(main())
