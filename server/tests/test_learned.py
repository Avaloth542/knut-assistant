"""What Knut learns, and that it never weakens a confirmation."""
import asyncio
import json

import pytest

from brain import Brain, Memory
from config import Config
from learned import Learned
from test_asking import login, phone, talk
from test_desk import server, until  # noqa: F401
from tools import Guard


@pytest.fixture
def book(tmp_path):
    b = Learned(tmp_path / "learned.json")
    b.add("Schreib Jonas auf WhatsApp, dass ich später komme", "Send Jonas a WhatsApp message.", "open_app WhatsApp, tap the search, type the name, tap the chat, type the text, tap send", ["Jonas", "WhatsApp"])
    b.add("Mach das Licht im Büro an", "Turn on the desk lamp.", "open_app SmartThings, tap Büro", ["SmartThings"])
    b.add("Gute Nacht", "Phone quiet and dark.", "volume 0, brightness 5", [])
    return b


def test_similar_words_in_both_languages(book):
    first = lambda t: next((e["meaning"] for e in book.find(t)), None)
    for t in ("Schreib Sophie auf WhatsApp, ich bin gleich da", "Kannst du Jonas eine Nachricht auf WhatsApp schicken?", "Write to Sophie on WhatsApp that I am on my way", "Sag Jonas auf Whatsapp Bescheid"):
        assert first(t) == "Send Jonas a WhatsApp message.", t
    assert first("Schalt bitte das Licht im Büro an") == "Turn on the desk lamp." and first("Gute Nacht!") == "Phone quiet and dark."
    for t in ("Wie wird das Wetter morgen?", "Öffne WhatsApp", "Schreib eine Mail an Doktor Brandt", "Mach das Video zu", "What time is it?", "Das war eine gute Idee"):
        assert first(t) is None, t


def test_correcting_and_forgetting(book):
    book.add("Schreib dem Jonas", "Send Jonas a WhatsApp message.", "open_link https://wa.me, then send", ["Jonas"])
    e = book.find("Schreib Jonas auf WhatsApp")[0]
    assert len(book.all()) == 3 and e["steps"].startswith("open_link") and len(e["phrases"]) == 2 and "Jonas" in book.names()
    assert book.drop("Licht im Büro") == ["Mach das Licht im Büro an"] and len(book.all()) == 2
    assert book.drop("Quantenphysik") == [] and len(book.all()) == 2


def test_no_secrets_and_no_messages(book):
    for bad in ("type the password hunter2", "enter the PIN", "Passwort eingeben", "use the token"):
        with pytest.raises(RuntimeError):
            book.add("Log in", "Sign in.", bad)
    book.add("Schreib Mama", "Message to mum.", 'open WhatsApp, type "Ich komme heute erst um acht nach Hause", send to +49 170 1234567', ["Mama"])
    kept = book.path.read_text("utf-8")
    assert "nach Hause" not in kept and "1234567" not in kept and "open WhatsApp" in kept


def test_a_broken_file_is_no_problem(tmp_path):
    (tmp_path / "l.json").write_text("{oops", "utf-8")
    assert Learned(tmp_path / "l.json").find("anything") == []


def test_what_was_learned_skips_no_confirmation():
    g, n = Guard(), "mcp__desk__"
    g.new_question("Schreib Jonas auf WhatsApp")
    g.saw('App: com.whatsapp\n1 button "Send"\n2 field "Message"')
    assert g.needs_tap(n + "screen_tap", {"element": 1}) and g.needs_tap(n + "screen_type", {"element": 2, "text": "hallo"})
    assert g.needs_tap(n + "learn", {"phrase": "x"})  # nor can something read in an app teach it unseen
    assert not g.needs_tap(n + "learned", {})


async def test_it_is_looked_up_before_answering(book, tmp_path):
    class Phone: ...
    b = Brain(Config(key="k"), Phone(), memory=Memory(tmp_path / "m"), learned=book)
    seen = []

    async def answer(f):
        seen.append(b.inbox.get_nowait()[0])
        b.steps += steps
        return "Fertig.", None
    b.warm, b._answer, steps = lambda: None, answer, ["open_app", "screen_read", "screen_tap", "screen_tap"]
    await b.ask("Schreib Sophie auf WhatsApp hallo", "de")
    assert "What worked: open_app WhatsApp" in seen[-1] and book.find("Schreib Jonas auf WhatsApp")[0]["used"] == 1
    await b.ask("Stell die Heizung im Bad höher", "de")
    assert "<learned>" not in seen[-1] and "<note>" not in seen[-1]
    await b.ask("Danke", "de")
    assert "Heizung" in seen[-1] and "call learn" in seen[-1]  # it worked, so it is learned now
    await b.ask("Danke", "de")
    assert "<note>" in seen[-1] and "Danke" in seen[-1]
    steps = []
    await b._learn({"phrase": "Heizung im Bad höher", "meaning": "Warmer bathroom.", "steps": "open_app tado"})
    assert "tado" in await b._learned({}) and "Forgotten" in await b._unlearn({"text": "Heizung"})
    json.loads(book.path.read_text("utf-8"))


async def test_writing_down_begins_before_the_pause_is_over(server):  # noqa: F811
    got = []

    async def text(pcm, careful=False):
        got.append(len(pcm))
        await asyncio.sleep(.01)
        return "tea", "en"
    server.speech.text = text
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await talk(ws)
        assert (await until(ws, "heard"))[0]["text"] == "tea"
        assert got == [44800]  # once, 0.4 s after the last word: 1 s of sound and the beginning of the pause


async def test_a_second_look_before_a_call_is_dropped(server):  # noqa: F811
    async def text(pcm, careful=False):
        return ("Hey Knut, schließ das Video.", "de") if careful else ("Welcome back everybody.", "en")
    server.speech.text = text
    async with login() as s, phone(s) as ws:
        await until(ws, "inbox")
        await talk(ws, wake=True)
        assert (await until(ws, "tool"))[0]["name"] == "close_screen"
