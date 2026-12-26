"""Knut on a display of the Raspberry Pi itself. Chromium shows the page of the phone app, plays and records the sound and takes Knut's
own voice out of the microphone. This is the rest of what the app does on a phone: listening for the name, files and the machine."""
import asyncio
import json
import logging
import os
import re
import shutil
import time
from pathlib import Path

import aiohttp
from aiohttp import WSMsgType, web

import config
import touch
from listener import Listener

log = logging.getLogger("screen")
HERE = Path(__file__).with_name("screen")
MOST = 1 << 30  # bytes of one download


class Shelf:
    """The files kept here, and what the page keeps (timers, lists)."""

    def __init__(self, home: Path):
        self.home, self.files = home, home / "files"
        self.files.mkdir(parents=True, exist_ok=True)

    def existing(self, name) -> Path:
        f = self.files / str(name)
        if f.parent != self.files or f.is_symlink() or not f.is_file():
            raise RuntimeError("There is no such file.")
        return f

    def free(self, name) -> Path:
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(name)).strip(". ")[-120:] or "file"
        stem, end, n = Path(name).stem, Path(name).suffix, 1
        while (f := self.files / (f"{stem} ({n}){end}" if n > 1 else name)).exists():
            n += 1
        return f

    def list(self):
        out = [(f, f.stat()) for f in self.files.iterdir() if f.is_file() and not f.name.startswith(".")]
        return [{"name": f.name, "size": s.st_size, "at": int(s.st_mtime * 1000)} for f, s in sorted(out, key=lambda x: -x[1].st_mtime)]

    def load(self):
        try:
            return json.loads((self.home / "state.json").read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def save(self, state):
        part = self.home / "state.part"
        part.write_text(json.dumps(state, ensure_ascii=False), "utf-8")
        part.replace(self.home / "state.json")


async def run(*words) -> str:
    """The sound belongs to the signed-in user's session, which a service has to be pointed to."""
    env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}
    p = await asyncio.create_subprocess_exec(*words, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await asyncio.wait_for(p.communicate(), 10)
    if p.returncode:
        raise RuntimeError(f"{words[0]} did not work.")
    return out.decode()


class Screen:
    def __init__(self, desk, home=None, models=None):
        self.desk, self.cfg = desk, desk.cfg
        self.shelf = Shelf(home or config.DATA / "screen")
        self.models = models or config.ROOT / "models" / "vosk"
        self.ws: web.WebSocketResponse | None = None
        self.listener: Listener | None = None
        self.now = {"busy": False, "speaking": False, "linked": False}
        self.touching: asyncio.Task | None = None

    # ---- what the page calls. Names and arguments as in the phone apps; what the page can do itself is in screen/native.js

    async def do_status(self, a):
        total, _, free = shutil.disk_usage(self.shelf.home)
        try:
            warm = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000)
        except (OSError, ValueError):
            warm = None
        return {"device": "Raspberry Pi with its own display", "temperature": warm, "freeGB": round(free / 1e9, 1), "of": round(total / 1e9), "power": "plugged in, no battery"}

    async def do_load(self, a):
        return self.shelf.load()

    async def do_save(self, a):
        if not isinstance(a.get("state"), dict):
            raise RuntimeError("state is missing")
        self.shelf.save(a["state"])

    async def do_files(self, a):
        return self.shelf.list()

    async def do_readText(self, a):
        f = self.shelf.existing(a["name"])
        if f.stat().st_size > 2_000_000:
            raise RuntimeError("This file is too long to read.")
        return f.read_text("utf-8", "replace")

    async def do_writeText(self, a):
        f = self.shelf.free(a["name"])
        f.write_text(str(a["text"]), "utf-8")
        return f.name

    async def do_remove(self, a):
        self.shelf.existing(a["name"]).unlink()

    async def do_download(self, a):
        if not str(a["url"]).startswith("https://"):
            raise RuntimeError("Only https links can be saved.")
        part = self.shelf.files / f".part-{time.time_ns()}"
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=110, connect=15)) as s, s.get(a["url"]) as r:
                if r.status != 200 or r.url.scheme != "https":
                    raise RuntimeError(f"The page did not give the file ({r.status}).")
                room, size = min(MOST, shutil.disk_usage(self.shelf.home).free - (1 << 30)), 0
                with part.open("wb") as f:
                    async for chunk in r.content.iter_chunked(1 << 20):
                        size += len(chunk)
                        if size > room:
                            raise RuntimeError("The file is too large.")
                        await asyncio.to_thread(f.write, chunk)
            to = self.shelf.free(a["name"])
            part.rename(to)
            return to.name
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise RuntimeError("The download did not work.")
        finally:
            part.unlink(missing_ok=True)

    async def do_fetch(self, a):
        """A file dropped on localhost:10480/send."""
        path, name = self.desk.files.pop(str(a["path"]).rsplit("/", 1)[-1], (None, None))
        if not path:
            raise RuntimeError("There is no such file.")
        to = self.shelf.free(name)
        await asyncio.to_thread(shutil.copyfile, path, to)
        return to.name

    async def do_volume(self, a):
        await run("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{min(max(float(a['percent']), 0), 100) / 100:.2f}")

    async def do_place(self, a):
        if not self.cfg.city:
            raise RuntimeError("The town is not known here. Ask the user for it. CITY in the server's settings keeps it.")
        return self.cfg.city

    async def do_calendar(self, a):
        return {"allowed": False, "events": []}

    async def call(self, name, a):
        f = getattr(self, "do_" + str(name), None)
        if not f:
            raise RuntimeError("This display cannot do that.")
        try:
            return await f(a)
        except KeyError as e:
            raise RuntimeError(f"{e.args[0]} is missing")

    # ---- touch

    async def tell(self, **m):
        if self.ws is not None and not self.ws.closed:
            try:
                await self.ws.send_str(json.dumps(m, ensure_ascii=False))
            except (ConnectionError, RuntimeError):
                pass

    def crosses(self):
        """From the first cross, also when the page was opened anew in between: it does not know which cross was up."""
        old, self.touching = self.touching, None
        if old:
            old.cancel()
        self.touching = self.desk.job(self._crosses(old))

    async def _crosses(self, old=None):
        if old:
            await asyncio.wait([old])
        async def show(cross):
            await self.tell(cross=cross)
        ok = await touch.calibrate(show)
        log.info("the touch panel is measured" if ok else "the touch panel was not measured")
        if ok:
            (self.shelf.home / "touch").touch()

    # ---- the connection to the page

    async def socket(self, req):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=4 << 20)
        await ws.prepare(req)
        self.ws = ws
        if self.listener is None:
            try:
                self.listener = await asyncio.to_thread(Listener, self.models)
            except Exception as e:
                log.error("cannot listen for the name: %s", e)
        else:
            self.listener.reset()
        if touch.device() and not (self.shelf.home / "touch").exists():
            self.crosses()

        async def answer(m):
            try:
                v, ok = await self.call(m.get("name"), m.get("args") or {}), True
            except Exception as e:
                v, ok = str(e) or type(e).__name__, False
                log.info("%s: %s", m.get("name"), type(e).__name__)
            if m.get("id") is not None and not ws.closed:
                await ws.send_str(json.dumps({"id": m["id"], "ok": ok, "value": v}, ensure_ascii=False))
        async for m in ws:
            if m.type == WSMsgType.BINARY and self.listener:
                got = await asyncio.to_thread(self.listener.feed, bytes(m.data), **self.now)
                if got:
                    log.info("heard: %s", got["heard"])
                    await self.tell(**got)
            elif m.type == WSMsgType.TEXT:
                d = json.loads(m.data)
                if "now" in d:
                    self.now = {k: bool(d["now"].get(k)) for k in self.now}
                elif "log" in d:
                    log.info("page: %s", str(d["log"])[:300])
                else:
                    self.desk.job(answer(d))
        return ws

    # ---- the page

    async def page(self, req):
        """The phone's own page, with what stands in for the phone put before it."""
        html = (config.UI / "index.html").read_text("utf-8")
        ours = '<link rel="stylesheet" href="screen/screen.css">\n<script type="module" src="screen/native.js"></script>\n'
        return web.Response(text=html.replace('<script type="module" src="app.js">', ours + '<script type="module" src="app.js">'), content_type="text/html",
                            headers={"Cache-Control": "no-store"})

    async def kept(self, req):
        """Kept files never run as part of the page."""
        try:
            f = self.shelf.existing(req.match_info["name"])
        except RuntimeError:
            return web.Response(status=404)
        return web.FileResponse(f, headers={"Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})

    async def measure(self, req):
        if not touch.device():
            return web.json_response({"ok": False, "text": "No touch display was found."})
        if self.ws is None or self.ws.closed:
            return web.json_response({"ok": False, "text": "Knut is not on the display right now."})
        self.crosses()
        return web.json_response({"ok": True, "text": "Tap the five crosses on the display, best with a pen."})

    def add_to(self, app: web.Application):
        app.router.add_get("/screen", self.page)
        app.router.add_get("/screen/ws", self.socket)
        app.router.add_post("/screen/touch", self.measure)
        app.router.add_get("/files/{name}", self.kept)
        app.router.add_static("/screen", HERE)
