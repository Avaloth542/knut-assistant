"""The server for the phone and other screens: keeps the encrypted connection, listens, speaks, and passes Claude's actions on."""
import asyncio
import datetime as dt
from collections import deque
import hmac
import json
import logging
import os
import re
import secrets
import ssl
import time
from pathlib import Path

from aiohttp import WSMsgType, web

import config
from awake import Awake, before_sleep
from brain import Brain, Sentences
from cert import certificate
from inbox import Inbox
import permits
from echo import Voice
from names import NEARLY, CLOSE, surely_called, READ, READ_IN, SHOW, STOP, after_call, after_name, plain, wants_reply, words_of
from quick import quick
from speech import Endpoint, Speech

log = logging.getLogger("desk")
MAX_FILE = 4 << 30
PERMISSION = 600  # seconds a permission request stays on the phone
REPLY, REPLY_ALL = 8.0, 25.0  # seconds: how long an answer may take to begin, and until when sounds without words are ignored


TONE = 0.45  # seconds after "listen" in which the phone's tone may still sound


SCREENS = ("phone", "echo", "pi")  # pi: the display on the machine this server runs on (screen.py)
TALK = 120  # seconds after an answer in which the computer does not go to sleep


class Desk:
    """One screen and the talk with it: each has its own Claude, so an answer goes to the screen that was spoken to. The first one,
    the phone, also holds what all of them share (home)."""

    def __init__(self, cfg, brain=None, speech=None, home=None, name="phone"):
        self.cfg, self.home, self.name = cfg, home or self, name
        self.screens: dict[str, Desk] = {name: self} if home is None else {}
        self.taken = None  # when the last request was spoken that a screen took, and which one
        self.spoke = self.talked = self.timers = 0.0  # when somebody last stopped talking; the last answer; until when a timer runs
        self.awake = Awake()
        self.ws: web.WebSocketResponse | None = None
        self.inbox = home.inbox if home else Inbox(self._inbox_changed)
        speech = speech or home and home.speech
        self.speech = speech or Speech(cfg.speech_host)
        self.brain = brain or (home.new_brain(self) if home else Brain(cfg, self))
        if learned := getattr(self.brain, "learned", None):
            self.speech.names = learned.names
        self.played: deque = deque(maxlen=50)
        self.mouth, self.halting = Voice(), False  # what was said last; whether the next sound is a "stop" to look at
        self.early: asyncio.Task | None = None  # writing down what was said, begun before the pause is over
        self.sky, self.ready, self.known = None, {}, ""  # the weather the phone shows; sentences spoken ahead; what was answered without Claude
        self.ended = 0.0  # when somebody stopped talking, to measure how long the answer takes
        self.waiting: dict[str, asyncio.Future] = {}
        self.ear: Endpoint | None = None
        self.deaf = TONE  # 0 for a screen that leaves the moment of its own tone out by itself
        self.stray = 0  # pieces of sound in a row that came while nobody listens
        self.lang, self.quiet = "en", False
        self.words: asyncio.Queue = asyncio.Queue()
        self.jobs: set[asyncio.Task] = home.jobs if home else set()
        self.files: dict[str, tuple] = home.files if home else {}  # token -> (path, name): sent once
        self.has_calendar, self.agenda, self.agenda_at = False, [], 0.0
        self.turn: asyncio.Task | None = None
        self.how = {}  # how the current listening began: by the name, by a tap, or after something popped up
        self.left_open = False
        self.reply_until = 0.0  # after a question of Knut's, the reply needs no name
        self.news, self.unread = None, False  # what popped up last
        self.pages: dict[str, dict] = {}
        self.card, self.card_wanted = asyncio.Lock(), 0  # one card at a time; Knut's own come first

    def new_brain(self, screen):
        b = Brain(self.cfg, screen, memory=self.brain.memory, learned=self.brain.learned)
        b.wishes = self.brain.wishes
        return b

    def screen(self, name):
        if name not in self.screens:
            self.screens[name] = Desk(self.cfg, home=self, name=name)
        return self.screens[name]

    @property
    def linked(self) -> bool:
        return self.ws is not None and not self.ws.closed

    def busy(self) -> bool:
        """Whether the computer must not go to sleep now: somebody talks with Knut, a timer runs or work goes on."""
        now = time.time()
        return any(s.turn and not s.turn.done() or s.ear or now - s.talked < TALK or s.linked and s.timers > now
                   or getattr(s.brain, "working", bool)() for s in self.screens.values())

    async def keep_awake(self):
        while True:
            self.awake.keep(self.busy())
            await asyncio.sleep(3)

    async def leave(self):
        """The computer goes to sleep. The screens hear it at once instead of noticing it after a minute."""
        log.info("the computer goes to sleep")
        for s in list(self.screens.values()):
            s.brain.slept = True
            if s.linked:
                await s.send("leaving")
                await s.ws.close(code=1001, message=b"going to sleep")

    def _mine(self) -> bool:
        """Two screens in one room hear the same words. The first that has understood them answers."""
        last = self.home.taken
        if last and last[1] is not self and abs(last[0] - self.spoke) < 1.5:
            log.info("another screen answers this")
            return False
        self.home.taken = self.spoke, self
        return True

    def job(self, coro):
        t = asyncio.create_task(coro)
        self.jobs.add(t)
        t.add_done_callback(self._job_done)
        return t

    def _job_done(self, t):
        self.jobs.discard(t)
        if not t.cancelled() and t.exception():
            log.error("a task failed: %r", t.exception())

    # ---- to the phone

    async def send(self, kind, **more):
        if self.ws is not None and not self.ws.closed:
            try:
                await self.ws.send_str(json.dumps({"t": kind, **more}, ensure_ascii=False))
            except (ConnectionError, RuntimeError):
                pass

    async def everyone(self, kind, **more):
        for s in list(self.home.screens.values()):
            await s.send(kind, **more)

    def _inbox_changed(self):
        self.job(self.everyone("inbox", items=self.inbox.list()))

    async def _request(self, kind, timeout, **more):
        if self.ws is None or self.ws.closed:
            raise RuntimeError("the phone is not connected")
        id = secrets.token_hex(8)
        f = self.waiting[id] = asyncio.get_running_loop().create_future()
        try:
            await self.send(kind, id=id, **more)
            return await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            raise RuntimeError("the phone did not answer in time")
        finally:
            self.waiting.pop(id, None)

    # What the brain needs:

    async def phone(self, name, args) -> list:
        r = await self._request("tool", 120 if name == "save_link" else 40, name=name, args=args)
        log.info("%s: %s", name, "ok" if r.get("ok") else "failed")
        if not r.get("ok"):
            raise RuntimeError(str(r.get("text") or "failed"))
        out = [{"type": "text", "text": str(r.get("text") or "Done.")[:60000]}]
        if r.get("image"):
            out.append({"type": "image", "data": r["image"], "mimeType": r.get("mime", "image/jpeg")})
        return out

    async def confirm(self, title, detail, keep=False):
        """Waits for a tap. keep: says on the card that a yes counts from now on; then "tap" is a yes given by hand."""
        if keep:
            detail += "\n\n" + ("Nach „Erlauben“ frage ich dafür nicht mehr." if self.lang == "de" else "After “Allow” I will not ask for this again.")
        self.card_wanted += 1
        async with self.card:
            self.card_wanted -= 1
            try:
                r = await self._request("confirm", 90, title=title, detail=detail)
                return "tap" if keep and r.get("ok") is True and r.get("tap") else bool(r.get("ok"))
            except RuntimeError:
                await self.send("confirm_gone")
                return False

    async def permission(self, e, gone=lambda: False):
        """A Claude Code session on this computer wants to use a tool. True or False only after a tap on the phone; None leaves
        it to the computer, which asks at the same time. Asked on the phone, or on another screen if the phone is away."""
        on = next((s for s in self.home.screens.values() if s.linked), self)
        what, sid, until = permits.describe(e), str(e.get("session_id") or "")[:64], time.time() + PERMISSION
        if not what or not sid or sid in self.inbox.permits:
            return None
        p = self.inbox.permits[sid] = {"tool_name": e["tool_name"], "tool_input": e["tool_input"], "over": False}
        over = lambda: p["over"] or gone() or time.time() > until or not on.linked
        try:
            while not over():
                async with on.card:
                    id = secrets.token_hex(8)
                    f = on.waiting[id] = asyncio.get_running_loop().create_future()
                    try:
                        await on.send("confirm", id=id, title=what[0], detail=what[1], tap=True)
                        while not over() and not on.card_wanted and not f.done():
                            await asyncio.wait({f}, timeout=0.5)
                        if f.done():
                            r = f.result()
                            # Older versions of the app also say no when they hear "stop". A no has to be a tap as well.
                            answer = True if r.get("ok") is True else False if r.get("tap") else None
                            if answer is not None:
                                self.inbox.drop("session:" + sid)
                            return answer
                        await on.send("confirm_gone")
                    finally:
                        on.waiting.pop(id, None)
                await asyncio.sleep(0.05)
            return None
        finally:
            del self.inbox.permits[sid]
            if time.time() > until and not gone():
                self.inbox.put("session:" + sid, "session", what[0], "needs your permission", urgent=True)

    def say(self, sentence):
        self.words.put_nowait(sentence)

    def state(self, word, detail=""):
        self.job(self.send("state", state=word, detail=detail))

    def page(self, title, markdown) -> str:
        """Keeps a page for the browser on this computer and gives its address."""
        id = secrets.token_urlsafe(12)
        home = self.home
        home.pages = {**dict(list(home.pages.items())[-20:]), id: {"title": title, "markdown": markdown}}
        return f"http://localhost:{config.LOCAL_PORT}/show/{id}"

    async def report(self, topic, markdown):
        note = {"name": topic + ".md", "text": markdown}
        for s in self.home.screens.values():
            if s is not self and s.linked:  # its card is on every screen
                s.job(s._tell_if_not(s.phone("save_note", note), quiet=True))
        await self.phone("save_note", note)

    async def finish(self, words=""):
        """The end of an answer. If it leaves something open, the phone listens on without the name."""
        listen, self.talked = wants_reply(words), time.time()
        self.left_open, self.reply_until = listen, 0.0  # the time runs once the phone has finished speaking and listens
        await self.send("done", listen=listen)

    # ---- a question

    def start(self, coro):
        """A new question replaces the one that is being answered."""
        old, self.turn = self.turn, None

        async def go():
            if old and not old.done():
                await self.hush()
                old.cancel()
                await asyncio.wait([old], timeout=5)
            await coro
        self.turn = self.job(go())

    async def hush(self):
        while not self.words.empty():
            self.words.get_nowait()
        await self.brain.stop()
        await self.send("hush")

    async def heard(self, pcm, by_name=False, offered=False, hey=False, early=None, sure=False, late=False):
        """sure: the name was checked already. Then nothing closes again only because the rest was hard to hear.
        late: the beginning did not sound like the name, so only something close to it is worth the slow look."""
        if not offered and (sure or not by_name):
            self.state("thinking")
        try:
            text, lang = await (early or self.speech.text(pcm))
        except OSError:
            log.error("the speech server is not running")
            if not offered:
                await self.send("said", text="I can't hear: the speech server on the computer is not running.")
            return await self.send("done", listen=False, keep=True)
        if offered:
            return await self.offered(text, lang)
        if not text:  # a cough or a door: the reply may still come
            again = sure or not by_name and time.time() < self.reply_until
            return await self.send("done", listen=again, quiet=by_name and not sure)
        rest = self._wish(text, lang, hey) if by_name else after_name(text, hey)
        if by_name and rest is None and not CLOSE.fullmatch(text) and (not late or NEARLY.search(text)):
            again = await self._carefully(pcm)
            if (r := self._wish(*again, hey)) is not None or CLOSE.fullmatch(again[0]):
                (text, lang), rest = again, r
        if by_name and rest is None and CLOSE.fullmatch(text):
            rest = text  # clear enough, even if a video drowned out the name
        if by_name and rest is None:  # the phone thought it heard its name; the better recognition did not
            log.info("the name was there, the rest was not clear" if sure else "not called after all")
            return await self.send("done", listen=sure, quiet=not sure)
        if rest == "":
            return await self.send("done", listen=True)  # only the name so far: the question comes now
        if not self._mine():
            return await self.send("done", listen=False, quiet=True)
        text = rest or text
        self.lang = lang
        log.info("heard %d characters in %s", len(text), lang)  # never the words themselves
        await self.answer(text)

    # ---- something popped up

    async def offered(self, text, lang):
        """The moment after the sound: "read it" works without the name. Everything else said in the room is dropped."""
        rest, new = after_name(text), self.news
        if rest is not None or (text and (STOP.fullmatch(text) or self.unread and (
                READ.fullmatch(text) or READ_IN.search(text) or SHOW.fullmatch(text) or self._choice(text)))):
            self.lang = lang
            if rest == "":
                return await self.send("done", listen=True)
            if not self._mine():
                return await self.send("done", listen=False, quiet=True)
            if new and self.unread and READ_IN.search(rest or text):
                return await self.read(new)
            return await self.answer(rest or text)
        await self.send("done", listen=False, quiet=True)

    def _choice(self, text):
        """The choice that was said, if a chat's question popped up last."""
        item = self.inbox.items.get((self.news or {}).get("id"), {})
        if len(item.get("questions", [])) == 1:
            return next((o["label"] for o in item["questions"][0]["options"] if words_of(o["label"]) == words_of(text)), None)

    async def show(self, new):
        try:
            await self.phone("show_waiting", {"id": new["id"]})
        except RuntimeError as e:
            log.info("could not show it: %s", e)

    async def read(self, new, title=True):
        """Reads something aloud, word for word and without asking Claude."""
        self.unread = False
        self.state("thinking")
        text = plain(str(self.inbox.items.get(new.get("id"), {}).get("full") or new["text"]))
        cut = Sentences()
        parts = [new["title"].rstrip(".") + "."] * bool(title and new["title"]) + cut.feed(text[:3000]) + cut.end()
        choices = self.inbox.items.get(new.get("id"), {}).get("questions") or []
        if len(choices) == 1:
            parts.append(", ".join(o["label"] for o in choices[0]["options"]) + "?")
        self.words = asyncio.Queue()
        for p in parts:
            self.words.put_nowait(p)
        self.words.put_nowait(None)
        await self._speak(self.words, False)
        await self.finish(" ".join(parts[-2:]))

    async def answer(self, text, quiet=False, context=""):
        if STOP.fullmatch(text):
            self.brain.halt()
            await self.send("halt")
            return await self.send("done", listen=False)
        new = self.news if self.news and time.time() - self.news["at"] < 600 else None
        close = CLOSE.fullmatch(text)
        if close:
            try:
                await self.phone("close_screen", {})
            except RuntimeError as e:
                log.info("could not close it: %s", e)
            else:
                if not close["show"]:
                    return await self.send("done", listen=False)
                if new:
                    await self.show(new)
                    return await self.read(new)
        if new and self._choice(text) and self.inbox.answer(new["id"], [self._choice(text)]):
            self.unread = False
            return await self.send("done", listen=False)
        if new and self.unread and SHOW.fullmatch(text):
            await self.show(new)
            return await self.read(new)
        if new and self.unread and READ.fullmatch(text):
            return await self.read(new)
        self.unread = False
        if new:
            context += f". Something popped up on the phone at {dt.datetime.fromtimestamp(new['at']):%H:%M}; its id for show_waiting is {new['id']}"
        await self.send("heard", text=text)
        self.state("thinking")
        self.words = asyncio.Queue()
        if (q := quick(text, self.lang, self.sky)) and await self._do(q):
            self.words.put_nowait(q.say)
            self.words.put_nowait(None)
            await self._speak(self.words, quiet)
            log.info("answered without Claude")
            self.known = f". Just before, this was answered without you: the user said {text[:200]!r}, the answer was {q.say!r}"
            return await self.finish()
        context, self.known = context + self.known, ""
        if self.sky and time.time() - self.sky["at"] < 3600:
            context += ". The weather on the screen (today first): " + json.dumps({k: v for k, v in self.sky.items() if k != "at"})
        words = await self._ask(text, quiet, context)
        await self.finish("" if quiet else words)

    async def _ask(self, text, quiet, context):
        self.words = asyncio.Queue()
        mouth = asyncio.create_task(self._speak(self.words, quiet))
        try:
            words = await self.brain.ask(text, self.lang, context)
            self.words.put_nowait(None)
            await mouth
            return words
        finally:
            mouth.cancel()

    async def _do(self, q):
        if q.tool:
            try:
                await self.phone(q.tool, q.args)
            except RuntimeError as e:
                log.info("%s did not work, Claude looks at it: %s", q.tool, e)
                return False
        return True

    async def _speak(self, words, quiet):
        more = True
        while more and (s := await words.get()) is not None:
            # Short sentences that are there already are spoken in one breath: the voice keeps its melody.
            while len(s) < 70 and not words.empty():
                if (another := words.get_nowait()) is None:
                    more = False
                    break
                s = f"{s} {another}"
            await self.send("said", text=s)
            if quiet or s.strip(" .!").lower() in ("okay", "ok"):
                continue
            for _ in range(2):  # a sentence whose voice fails before its first sound gets a second try
                rate = None
                try:
                    async for r, pcm in self._voice(s):
                        if self.ended:
                            log.info("first sound %.1f s after the last word", time.time() - self.ended)
                            self.ended = 0.0
                        if rate != r:
                            rate = r
                            await self.send("audio", rate=r)
                        self.mouth.add(pcm, r)
                        if self.ws is not None and not self.ws.closed:
                            await self.ws.send_bytes(pcm)
                except (OSError, RuntimeError) as e:
                    log.warning("the voice failed %s a sentence of %d characters (%s)", "within" if rate else "before", len(s), type(e).__name__)
                if rate:
                    break

    # ---- from the phone

    async def socket(self, req):
        name = req.query.get("screen", self.name)
        return await self.home.screen(name).talk(req) if name in SCREENS else web.Response(status=400)

    async def talk(self, req):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=24 << 20)
        await ws.prepare(req)
        if self.ws is not None and not self.ws.closed:
            await self.ws.close(code=4000, message=b"another screen took over")
        self.ws = ws
        log.info("the %s is connected", self.name)
        await self.greet()
        try:
            async for m in ws:
                if m.type == WSMsgType.BINARY and self.halting:
                    self.halting = False
                    self.job(self._halting(bytes(m.data)))
                elif m.type == WSMsgType.BINARY and not self.ear:
                    # Some sound is still on its way when listening ends. If it goes on, the phone missed that: its microphone must not stay open.
                    self.stray += 1
                    if self.stray % 15 == 0:
                        log.warning("sound came although nobody listens")
                        await self.send("listened", offer=True)
                elif m.type == WSMsgType.BINARY:
                    self.stray = 0
                    if self.how.get("bare") and "check" not in self.how:
                        self.how["check"] = self.job(self._named(self.how, bytes(m.data)))
                    if self.ear.feed(m.data):
                        await self._ear_done()
                    elif not self.ear.pausing:
                        self.early = None  # still talking
                    elif not self.early:
                        self.early = asyncio.create_task(self.speech.text(bytes(self.ear.audio)))
                        self.early.add_done_callback(lambda t, ear=self.ear: self._written(t, ear))
                elif m.type == WSMsgType.TEXT:
                    try:
                        msg = json.loads(m.data)
                    except ValueError:
                        continue
                    await self._message(msg)
        finally:
            if self.ws is ws:
                self.ws, self.ear = None, None
                for f in self.waiting.values():
                    if not f.done():
                        f.set_result({"ok": False, "text": "the phone went offline"})
                log.info("the %s is gone", self.name)
        return ws

    def _written(self, t, ear):
        """The words are there before the pause is over. If they need no waiting for more, this does not wait."""
        if t.cancelled() or t.exception() or t is not self.early or ear is not self.ear or self.how.get("bare") and not self.how.get("late") or self.how.get("offer"):
            return
        (text, lang), called = t.result(), bool(self.how.get("wake"))
        rest = self._wish(text, lang, "check" not in self.how) if called else text
        if called and rest == "":  # only the name: the phone goes on listening without a gap, and says so with its tone
            late, self.early, self.how, self.ear = self.how.get("late"), None, {"t": "listen"}, self._endpoint(deaf=self.deaf)
            self.ear.audio += ear.audio[-9600:]  # the next word may have begun softly
            self.job(self._ready(late))
        elif rest and (q := quick(rest, lang, self.sky)):
            self._ahead(q.say)
            self.job(self._ear_done())

    async def _ready(self, late):
        if late:
            await self.send("woke")
        await self.send("ready")

    def _ahead(self, sentence):
        """Has the voice begin while other things are still going on."""
        async def make():
            try:
                return [x async for x in self.speech.audio(sentence)]
            except (OSError, RuntimeError):
                self.ready.pop(sentence, None)
                return []
        if sentence not in self.ready:
            self.ready[sentence] = self.job(make())
            for old in list(self.ready)[:-20]:
                del self.ready[old]

    def _weather_ahead(self):
        """What the weather is gets asked most. Its sentence is spoken when the phone has new weather, so that it is there at once."""
        if self.sky:
            for ask in ("Wie ist das Wetter?", "Wie wird das Wetter morgen?") if self.lang == "de" else ("What is the weather?", "What is the weather tomorrow?"):
                if q := quick(ask, self.lang, self.sky):
                    self._ahead(q.say)

    def _wish(self, text, lang, hey=False):
        """What was asked after a call. The phone heard the name already: if only that was unclear here, but the rest is a known question, it counts."""
        rest = after_call(text, hey)
        if rest is None:
            rest = next((t for t in (text, re.sub(r"^\W*\w+\W+", "", text)) if quick(t, lang, self.sky)), None)
        return rest

    async def _voice(self, sentence):
        if (t := self.ready.get(sentence)) and (sound := await t):
            for x in sound:
                yield x
            return
        async for x in self.speech.audio(sentence):
            yield x

    async def greet(self):
        await self.send("welcome", city=self.cfg.city, connectors=self.cfg.connectors, computer=self.cfg.computer)
        await self.send("inbox", items=self.inbox.list())
        if self.home.agenda:
            await self.send("agenda", events=self.home.agenda)

    async def _carefully(self, pcm):
        """A second, slower look before a call is dropped: the quick one loses the name more often under the sound of a video."""
        try:
            return await self.speech.text(pcm, careful=True)
        except OSError:
            return "", self.lang

    async def _halting(self, pcm):
        """The phone thinks somebody said "stop" while Knut talks. It goes on if that was only its own voice."""
        own = await asyncio.to_thread(self.mouth.only, pcm)
        log.info("heard only myself, going on" if own else "told to stop")
        await self.send("stopping", yes=not own)

    async def _named(self, how, pcm):
        """The phone heard "Knut" without "hey", which "gut" or "Knoten" can sound like. The better recognition looks at just that
        moment, and until it agrees nothing is interrupted: no video, no answer."""
        try:
            own = bool(how.get("talking")) and await asyncio.to_thread(self.mouth.only, pcm)
            # "Hey Knut" said into an answer: if it was not Knut's own voice, it counts. Two voices at once are hard to write down.
            text = "" if own else "Hey Knut" if how.get("hey") else (await self.speech.text(pcm))[0]
            called = after_call(text) is not None
            sure = called and (surely_called(text) or after_name(text) is None)
            free = not how.get("talking") and not (self.turn and not self.turn.done())
            if not sure and free and self.how is how:
                # The whole sentence is easier to understand than its beginning. Nothing is shown before it is understood.
                if over := how.get("over"):
                    return self.start(self.heard(bytes(over[0].audio), by_name=True, early=over[1], late=True))
                if self.ear:
                    how["late"], self.ear.longest = True, 9.0
                    return self.job(self._later(how, self.ear))
            if not sure and (called or NEARLY.search(text)):  # into an answer: a second look decides, and until then the answer goes on
                called = after_call((await self._carefully(pcm))[0]) is not None
        except OSError:
            called = False
        if self.how is not how:
            return
        if called:
            how["bare"] = False
            if self.ear:
                if self.turn and not self.turn.done():
                    await self.hush()
                return await self.send("woke")
            if over := how.get("over"):  # it was finished before the check
                return self.start(self.heard(bytes(over[0].audio), by_name=True, early=over[1], sure=True))
        await self._not_called()

    async def _later(self, how, ear):
        """Somebody talks on after what may have been the name. If that is a video, the phone must soon listen for its name again."""
        while True:
            await asyncio.sleep(1.6)
            if self.ear is not ear:
                return  # the end of the sentence decided
            if not ear.pausing:
                break
        try:
            text = (await self.speech.text(bytes(ear.audio)))[0]
            if self.ear is ear and after_call(text) is None and NEARLY.search(text):
                text = (await self._carefully(bytes(ear.audio)))[0]
        except OSError:
            text = ""
        if self.ear is not ear:
            return
        if after_call(text) is None:
            return await self._not_called()
        how["late"] = how["bare"] = False
        ear.longest = Endpoint.LONGEST
        await self.send("woke")

    async def _not_called(self):
        log.info("not called after all")
        if self.ear:
            self.ear = None
            await self.send("listened", offer=True)
        if not self.turn or self.turn.done():
            await self.send("done", listen=False, quiet=True)

    def _endpoint(self, **how):
        return Endpoint(pause=self.cfg.pause, **how)

    async def _ear_done(self):
        ear, self.ear = self.ear, None
        early, self.early = self.early, None
        self.ended = self.spoke = time.time() - ear.quiet
        if self.how.get("late"):
            await self.send("listened", offer=True)
            return self.start(self.heard(bytes(ear.audio), by_name=True, early=early, late=True))
        if self.how.get("bare"):
            self.how["over"] = ear, early
            return await self.send("listened", offer=True)
        offered = bool(self.how.get("offer"))
        await self.send("listened", offer=offered)
        if ear.heard_something or self.how.get("wake"):
            self.start(self.heard(bytes(ear.audio), by_name=bool(self.how.get("wake")), offered=offered,
                                  hey=bool(self.how.get("wake")) and "check" not in self.how, early=early, sure="check" in self.how))
        else:
            await self.send("done", listen=False, quiet=offered)

    async def _message(self, m):
        t = m.get("t")
        if t == "listen":
            if self.turn and not self.turn.done() and not m.get("bare"):
                await self.hush()
            self.how = m
            self.early = None
            if self.left_open and not m.get("offer"):
                self.left_open, self.reply_until = False, 0.0 if m.get("wake") else time.time() + REPLY_ALL
            reply = not m.get("wake") and time.time() < self.reply_until
            deaf = 0.0 if m.get("wake") or m.get("offer") else self.deaf
            self.ear = self._endpoint(longest=9.0) if m.get("offer") else self._endpoint(nothing=REPLY, deaf=deaf) if reply else self._endpoint(
                deaf=deaf, name=bool(m.get("wake")) and not self.deaf)
        elif t == "sky" and isinstance(m.get("sky"), dict):
            self.sky = {**m["sky"], "at": time.time()}
            self._weather_ahead()
        elif t == "news":  # the phone made its sound for this
            self.news = {"at": time.time(), "id": str(m.get("id"))[:200], "title": str(m.get("title", ""))[:200], "text": str(m.get("text", ""))[:3000]}
            self.unread = True
        elif t == "read":
            self.start(self.read({"id": str(m.get("id")), "title": str(m.get("title", ""))[:200], "text": str(m.get("text", ""))[:3000]}))
        elif t == "on_pc" and self.cfg.computer:
            app = self.inbox.items.get(str(m.get("id")), {}).get("app")
            self.job(self._tell_if_not(self._claude_app(app) if app else self.brain.hand.open(str(m.get("id")))))
        elif t == "build" and self.cfg.computer:
            self.job(self._tell_if_not(self.brain.build(str(m.get("id")))))
        elif t == "stopped":  # the sound follows
            self.halting = True
        elif t == "played":  # how much of an answer was really heard
            self.played.append(m)
            log.info("spoke %.1f of %.1f s%s", float(m.get("sec", 0)), float(m.get("of", 0)), ", ended by " + str(m["why"])[:20] if m.get("why") else "")
        elif t == "listen_end" and self.ear:
            await self._ear_done()
        elif t == "timers" and isinstance(m.get("until"), (int, float)):  # when the last one on that screen rings
            self.timers = m["until"] / 1000
        elif t == "ask" and str(m.get("text", "")).strip():
            self.start(self.answer(str(m["text"])[:8000], bool(m.get("quiet")), context=str(m.get("why", ""))[:200]))
        elif t in ("result", "confirmed") and (f := self.waiting.get(m.get("id"))) and not f.done():
            f.set_result(m)
        elif t == "stop":
            if self.ear:
                self.ear = None
                await self.send("listened", offer=True)  # or the phone's microphone would stay open
            self.brain.halt()
            if self.turn and not self.turn.done():
                self.start(self.send("done", listen=False))
            else:
                await self.hush()
        elif t == "say":  # reminders are spoken in the same voice
            self.job(self._speak_alone(str(m.get("text", ""))[:500]))
        elif t == "answer":
            try:
                self.inbox.answer(str(m.get("id")), m.get("answers"))
            except RuntimeError:
                pass
        elif t == "approve":  # a tap in the list of approvals
            try:
                self.brain.approvals.set(str(m.get("kind")), m.get("on") is True)
            except RuntimeError:
                pass
            await self.send("approvals", **self.brain.approvals.listing())
        elif t == "approvals":
            await self.send("approvals", **self.brain.approvals.listing())
        elif t == "dismiss":
            self.inbox.drop(str(m.get("id")))
        elif t == "hello":
            self.has_calendar = bool(m.get("calendar"))
            platform = m["platform"] if m.get("platform") in ("ios", "pi") else ""
            self.deaf = 0.0 if platform else TONE
            if m.get("phone") and hasattr(self.brain, "use"):
                await self.brain.use(platform)
            memory = getattr(self.brain, "memory", None)
            # The screens carry it between the servers. The newer list counts; a phone that does not say how old its list is has the newer one.
            # A server of its own (hub) that knows something keeps that: it is where the user's facts live.
            facts, at = m.get("memory"), m.get("memory_at")
            newer = at > memory.at if memory and isinstance(at, (int, float)) else self.name == "phone"
            if memory and isinstance(facts, list) and newer and not (self.cfg.hub and memory.facts()):
                if facts != memory.facts() or at:
                    memory.replace(facts, at)
                    for s in self.home.screens.values():
                        if s is not self:
                            await s.send("memory", facts=memory.facts(), at=memory.at)
            elif memory and m.get("phone") and memory.at != at and (memory.facts() or facts):
                await self.send("memory", facts=memory.facts(), at=memory.at)
            self.brain.warm()
            await self.greet()  # the page may have been loaded anew while the connection stayed
            if not self.has_calendar and self.name != "echo":
                self.job(self.refresh_agenda())
        elif t == "agenda":
            self.job(self.refresh_agenda(force=True))

    async def _claude_app(self, app):
        """Windows does not tell which thread a notification belongs to, so this only brings the Claude app to the front."""
        if not re.fullmatch(r"Claude_\w+!Claude", app):
            raise RuntimeError("The Claude app was not found.")
        await asyncio.create_subprocess_exec("explorer.exe", "shell:AppsFolder\\" + app)

    async def keep_notes(self):
        """The Claude app's notifications on this computer."""
        while True:
            p = await asyncio.create_subprocess_exec(
                "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(Path(__file__).with_name("claude_notes.ps1")), "-Server", str(os.getpid()),
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, creationflags=0x08000000)
            while line := await p.stdout.readline():
                try:
                    n = json.loads(line)
                except ValueError:
                    continue
                if n.get("access"):
                    return log.info("Windows does not let programs read notifications: Settings > Privacy > Notifications")
                self.job(self._note(n))
            await asyncio.sleep(60)

    async def _note(self, n):
        if "gone" in n:
            return self.inbox.app_note_gone(n["gone"])
        await asyncio.sleep(4)  # a chat of this computer reports by itself, and knows more
        import chats
        self.inbox.app_note(n, await asyncio.to_thread(chats.chats))

    async def _tell_if_not(self, coro, quiet=False):
        try:
            await coro
        except RuntimeError as e:
            if quiet:
                return log.info("did not work: %s", e)
            await self._speak_alone(str(e), keep=True)

    def needs_login(self):
        self.inbox.put("login", "failed", "Claude", "Claude Code on the computer is not signed in. Run there: claude auth login")

    async def _speak_alone(self, text, keep=False):
        q = asyncio.Queue()
        q.put_nowait(text)
        q.put_nowait(None)
        await self._speak(q, False)
        await self.send("done", listen=False, keep=keep)

    async def refresh_agenda(self, force=False):
        if self.home is not self:
            return await self.home.refresh_agenda(force)
        every = self.cfg.calendar_minutes * 60
        if not self.cfg.connectors or not every or time.time() - self.agenda_at < (60 if force else every):
            return
        self.agenda_at = time.time()
        try:
            self.agenda = await asyncio.wait_for(self.brain.agenda(), 90)
            log.info("%d events in the next days", len(self.agenda))
            await self.everyone("agenda", events=self.agenda)
        except Exception as e:
            log.error("could not read the calendar: %s", type(e).__name__)

    async def keep_agenda(self):
        while True:
            await asyncio.sleep(60)
            if any(s.linked and not s.has_calendar and s.name != "echo" for s in self.screens.values()) and 6 <= dt.datetime.now().hour < 23:
                await self.refresh_agenda()


def right_key(cfg, given: str) -> bool:
    return bool(cfg.key) and hmac.compare_digest(given.encode(), cfg.key.encode())


def hooks_key(cfg, given: str) -> bool:
    return bool(cfg.key) and hmac.compare_digest(given.encode(), config.hook_key(cfg.key).encode())


def outer_app(desk: Desk) -> web.Application:
    """What the phone reaches, encrypted. Everything needs the key."""
    @web.middleware
    async def locked(req, handler):
        if not right_key(desk.cfg, req.headers.get("Authorization", "").removeprefix("Bearer ").strip()):
            await asyncio.sleep(0.5)
            return web.Response(status=401)
        return await handler(req)

    async def file(req):
        path, name = desk.files.pop(req.match_info["token"], (None, None))
        return web.FileResponse(path) if path and path.exists() else web.Response(status=404)

    async def upload(req):
        """A file from the phone, into Downloads/Knut."""
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", req.query.get("name", "")).strip(". ")[-150:] or "file"
        folder = Path(desk.cfg.downloads or Path.home() / "Downloads" / "Knut")
        folder.mkdir(parents=True, exist_ok=True)
        stem, end, n = Path(name).stem, Path(name).suffix, 1
        while (path := folder / (f"{stem} ({n}){end}" if n > 1 else name)).exists():
            n += 1
        part = folder / f".part-{secrets.token_hex(6)}"
        size = 0
        try:
            with part.open("wb") as f:
                async for chunk in req.content.iter_chunked(1 << 20):
                    size += len(chunk)
                    if size > MAX_FILE:
                        raise web.HTTPRequestEntityTooLarge(MAX_FILE, size)
                    await asyncio.to_thread(f.write, chunk)
            if req.content_length is not None and size != req.content_length:
                return web.Response(status=400)
            part.rename(path)
            if os.name == "nt":  # Windows then treats it like any other download
                Path(f"{path}:Zone.Identifier").write_text("[ZoneTransfer]\nZoneId=3\n")
        finally:
            part.unlink(missing_ok=True)
        log.info("a file came from the phone")
        return web.json_response({"name": path.name})
    app = web.Application(middlewares=[locked])
    app.router.add_get("/ws", desk.socket)
    app.router.add_post("/upload", upload)
    app.router.add_get("/file/{token}", file)
    return app


def inner_app(desk: Desk, screen=None) -> web.Application:
    """Only for programs and the browser on this computer. screen: Knut also lives on a display here."""
    def device():
        """Who gets a file: the phone if it is there, else the display."""
        return screen.desk if screen and screen.desk.linked and not desk.linked else desk
    port = config.LOCAL_PORT

    @web.middleware
    async def local(req, handler):
        # Other websites open in a browser here must not reach in, not even through a made-up host name.
        origin = req.headers.get("Origin")
        if req.host not in (f"127.0.0.1:{port}", f"localhost:{port}") or origin and origin not in (
                f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            return web.Response(status=403)
        return await handler(req)

    async def hook(req):
        if not hooks_key(desk.cfg, req.headers.get("Authorization", "").removeprefix("Bearer ").strip()):
            return web.Response(status=401)
        desk.inbox.hook(await req.json())
        return web.json_response({})

    async def question(req):
        """A chat asks something. The hook waits here while the same question is on the computer's screen; the first answer
        counts. An empty reply leaves it to the computer."""
        if not hooks_key(desk.cfg, req.headers.get("Authorization", "").removeprefix("Bearer ").strip()):
            return web.Response(status=401)
        e = await req.json()
        if e.get("tool_name") != "AskUserQuestion":
            return web.json_response({})
        answers = await desk.inbox.question(e, lambda: req.transport is None or req.transport.is_closing())
        if not answers:
            return web.json_response({})
        log.info("a question was answered on the phone")
        return web.json_response({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "allow", "updatedInput": {**e["tool_input"], "answers": answers}}}})

    async def permission(req):
        """A session wants to use a tool. Allows it once or denies it after a tap; an empty reply leaves it to the computer."""
        if not hooks_key(desk.cfg, req.headers.get("Authorization", "").removeprefix("Bearer ").strip()):
            return web.Response(status=401)
        ok = await desk.permission(await req.json(), lambda: req.transport is None or req.transport.is_closing())
        if ok is None:
            return web.json_response({})
        log.info("a permission was %s on the phone", "given" if ok else "denied")
        return web.json_response({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
            "behavior": "allow"} if ok else {"behavior": "deny", "message": "The user said no on their desk phone."}}})

    async def drop(req):
        """Sends a file from this computer to the phone."""
        folder = config.DATA / "outgoing"
        folder.mkdir(parents=True, exist_ok=True)
        done = []
        async for part in await req.multipart():
            if not part.filename:
                continue
            token = secrets.token_urlsafe(24)
            path = folder / token
            try:
                with path.open("wb") as f:
                    while chunk := await part.read_chunk(1 << 20):
                        await asyncio.to_thread(f.write, chunk)
                desk.files[token] = (path, part.filename)
                r = await device()._request("fetch", 3600, path=f"/file/{token}", name=part.filename)
                done.append({"name": part.filename, "ok": bool(r.get("ok")), "text": r.get("text", "")})
            except RuntimeError as e:
                done.append({"name": part.filename, "ok": False, "text": str(e)})
            finally:
                desk.files.pop(token, None)
                path.unlink(missing_ok=True)
        return web.json_response(done)

    async def update(req):
        """A new version of the app. The phone asks for one tap; Android takes only apps signed with the same key."""
        path, token = config.DATA / "update.apk", secrets.token_urlsafe(24)
        with path.open("wb") as f:
            async for chunk in req.content.iter_chunked(1 << 20):
                f.write(chunk)
        desk.files[token] = (path, "update.apk")
        try:
            r = await desk._request("update", 600, path=f"/file/{token}")
            return web.json_response({"ok": bool(r.get("ok")), "text": r.get("text", "")})
        except RuntimeError as e:
            return web.json_response({"ok": False, "text": str(e)})
        finally:
            desk.files.pop(token, None)
            path.unlink(missing_ok=True)

    async def restart(req):
        """Ends this program; tools/start.py starts it again with the new code."""
        asyncio.get_running_loop().call_later(0.3, os._exit, 0)
        return web.json_response({})

    async def show_page(req):
        return web.FileResponse(config.ROOT / "server" / "show.html") if req.match_info["id"] in desk.pages else web.Response(status=404)

    async def show_text(req):
        p = desk.pages.get(req.match_info["id"])
        return web.json_response(p) if p else web.Response(status=404)

    async def send_page(req):
        return web.FileResponse(config.ROOT / "server" / "send.html")

    async def page(req):
        return web.FileResponse(config.UI / "index.html")
    app = web.Application(middlewares=[local], client_max_size=MAX_FILE)
    app.router.add_post("/hook", hook)
    app.router.add_post("/question", question)
    app.router.add_post("/permission", permission)
    app.router.add_post("/drop", drop)
    app.router.add_get("/ws", (screen.desk if screen else desk).socket)
    app.router.add_get("/", page)
    app.router.add_get("/send", send_page)
    app.router.add_get("/show/{id}", show_page)
    app.router.add_get("/show/{id}/text", show_text)
    app.router.add_post("/update", update)
    app.router.add_post("/restart", restart)
    if screen:
        screen.add_to(app)
    app.router.add_static("/", config.UI)
    return app


def own_screen(desk: Desk):
    """A display on this machine is a second one beside the phone: a conversation of its own, and everything else shared."""
    from screen import Screen
    return Screen(desk.screen("pi"))


async def start(desk: Desk, outer=True, screen=None):
    runners = []
    async def serve(app, host, port, tls=None):
        r = web.AppRunner(app, access_log=None)
        await r.setup()
        await web.TCPSite(r, host, port, ssl_context=tls).start()
        runners.append(r)
    await serve(inner_app(desk, screen), "127.0.0.1", config.LOCAL_PORT)
    if outer:
        crt, key, _ = certificate()
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.minimum_version = ssl.TLSVersion.TLSv1_3
        tls.load_cert_chain(crt, key)
        await serve(outer_app(desk), desk.cfg.bind, desk.cfg.port, tls)
    desk.job(desk.keep_agenda())
    return runners


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    logging.getLogger("claude_agent_sdk").setLevel(logging.WARNING)
    cfg = config.load()
    if len(cfg.key) < 24:
        raise SystemExit("DESK_KEY is missing in .env. Run: python tools/setup.py")
    desk = Desk(cfg)
    await start(desk, screen=own_screen(desk) if cfg.screen else None)
    if os.name == "nt":
        if cfg.computer:
            desk.job(desk.keep_notes())
        desk.job(desk.keep_awake())
        loop = asyncio.get_running_loop()

        def sleeping():
            try:
                asyncio.run_coroutine_threadsafe(desk.leave(), loop).result(1.5)
            except Exception as e:
                log.warning("could not say goodbye: %s", type(e).__name__)
        desk.sleep_call = before_sleep(sleeping)  # kept, or Windows would call into nothing
    log.info("ready for the phone on port %s, for this computer on http://localhost:%s", cfg.port, config.LOCAL_PORT)
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
