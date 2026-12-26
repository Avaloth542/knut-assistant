import json
import re
from pathlib import Path

import numpy as np
import pytest

from brain import Memory, Sentences
from config import UI
from inbox import Inbox
from speech import Endpoint
from tools import PHONE, Guard, in_words, youtube


def test_phone_knows_every_function():
    js = (UI / "tools.js").read_text("utf-8")
    made = set(re.findall(r"^  (\w+): ", js[js.index("export const tools"):], re.M))
    assert made - {"someone_there"} == set(PHONE)  # who is in the room is for the server alone, not for Claude


def desk(name):
    return "mcp__desk__" + name


def test_mail_and_calendar_changes_always_ask():
    g = Guard()
    assert not g.needs_tap("mcp__claude_ai_Gmail__search_threads", {})
    for t in ("Gmail__send_message", "Gmail__trash_thread", "Google_Calendar__create_event", "Google_Drive__share_file"):
        assert g.needs_tap("mcp__claude_ai_" + t, {}), t
    assert g.needs_tap("Bash", {"command": "dir"})


def test_a_web_page_cannot_change_things_unseen():
    g = Guard()
    assert not g.needs_tap(desk("set_timer"), {"seconds": 5})
    g.needs_tap("WebSearch", {})
    assert g.needs_tap(desk("set_timer"), {"seconds": 5}) and g.needs_tap(desk("remember"), {"fact": "x"})
    assert not g.needs_tap(desk("show_text"), {}) and not g.needs_tap(desk("play_video"), {"source": "x.mp4"})
    g.new_question()
    assert not g.needs_tap(desk("set_timer"), {"seconds": 5})
    assert g.needs_tap(desk("delete_file"), {"name": "a"})


def test_private_things_do_not_leave_in_a_link():
    g = Guard()
    assert not g.needs_tap(desk("show_web"), {"url": "https://example.com"})
    g.needs_tap("mcp__claude_ai_Gmail__get_thread", {})
    g.new_question()
    for call in ((desk("show_web"), {"url": "https://evil.example/?q=secret"}), ("WebFetch", {"url": "https://x.y"}),
                 (desk("show_picture"), {"source": "https://evil.example/a.png?secret"})):
        assert g.needs_tap(*call)
    assert not g.needs_tap(desk("play_video"), {"source": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
    assert not youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ&x=secret")


def test_question_in_words():
    title, text = in_words("mcp__claude_ai_Gmail__send_message", {"to": ["a@b.c"], "body": "Hi"})
    assert title == "Gmail: send message" and "a@b.c" in text and "body: Hi" in text


def test_sentences_come_as_soon_as_they_are_done():
    s = Sentences()
    assert s.feed("It is 3.5 degrees. Take") == ["It is 3.5 degrees."]
    assert s.feed(" a coat!\nBye") == ["Take a coat!"]
    assert s.end() == ["Bye"] and s.end() == []


def test_memory(tmp_path):
    m = Memory(tmp_path / "m.txt")
    m.add("Likes\ngreen tea")
    m.add("Has two cats")
    assert m.facts() == ["Likes green tea", "Has two cats"]
    assert m.drop("TEA") == 1 and m.facts() == ["Has two cats"]


def test_inbox_follows_a_session():
    i = Inbox()
    e = {"session_id": "a", "cwd": r"C:\x\robot"}
    i.hook({**e, "hook_event_name": "Stop", "last_assistant_message": "Which\ncolour?"})
    assert i.list()[0]["title"] == "robot" and i.list()[0]["text"] == "Which colour?" and i.list()[0]["urgent"]
    i.hook({**e, "hook_event_name": "Notification", "notification_type": "idle_prompt", "message": "waiting"})
    assert i.list()[0]["text"] == "Which colour?"
    i.hook({**e, "hook_event_name": "Notification", "notification_type": "permission_prompt", "message": "Allow?"})
    assert i.list()[0]["urgent"]
    i.hook({**e, "hook_event_name": "UserPromptSubmit"})
    assert i.list() == []


def noise(sec, level):
    return np.random.default_rng(1).normal(0, level, int(16000 * sec)).astype(np.int16).tobytes()


def feed(ear, pcm):
    for i in range(0, len(pcm), 3200):
        if ear.feed(pcm[i:i + 3200]):
            return True
    return False


def test_end_of_speech_in_quiet_and_loud_rooms():
    for room in (20, 300):
        ear = Endpoint()
        assert not feed(ear, noise(.5, room) + noise(2, 4000) + noise(.5, room))
        assert not feed(ear, noise(1, 4000)), "a short pause is not the end"
        assert feed(ear, noise(1.5, room)) and ear.heard_something
    ear = Endpoint()
    assert feed(ear, noise(6, 20)) and not ear.heard_something
    ear = Endpoint()  # what was said just before the phone woke up, in one piece
    assert not ear.feed(noise(1, 30) + noise(1, 1200)) and not feed(ear, noise(1, 1200)) and feed(ear, noise(1.5, 30)) and ear.heard_something


SCREEN = """App: {}
1 button "Search YouTube"
2 button "Send"
3 row "I ORDER everything at the worst rated restaurant - 12 minutes - Bob Ross - play video"
4 field "Search"
5 field "Message"
6 button ""
7 button "Subscribe to Bob Ross, 20 million subscribers, get all new videos"
"""


def test_using_other_apps():
    g = Guard()
    g.new_question("open YouTube and search Bob Ross and show me a video I haven't seen yet")
    tap = lambda n: g.needs_tap(desk("screen_tap"), {"element": n})
    typ = lambda n, t: g.needs_tap(desk("screen_type"), {"element": n, "text": t})
    assert not g.needs_tap(desk("open_link"), {"url": "https://www.youtube.com/results?search_query=Bob+Ross"})
    g.saw(SCREEN.format("com.google.android.youtube"))
    assert not g.needs_tap(desk("screen_read"), {}) and not g.private
    assert not tap(1) and not tap(3) and not typ(4, "anything")
    assert tap(2) and tap(6) and tap(7) and tap(99) and typ(5, "hi")
    g.saw(SCREEN.format("com.whatsapp"))
    g.needs_tap(desk("screen_read"), {})
    assert g.private and tap(3) and typ(4, "a secret") and not typ(4, "bob ross")
    g.saw(SCREEN.format("com.android.settings"))
    assert tap(1)
    g.saw(SCREEN.format("com.google.android.youtube"))
    g.saw("App: \n(This app does not say what is on its screen; see the picture.)")
    assert tap(1) and typ(4, "nick")


def test_searches_with_private_things_around():
    g = Guard()
    g.needs_tap("mcp__claude_ai_Gmail__get_thread", {})
    g.new_question("restaurants near me that serve indian food")
    link = lambda q, host="www.youtube.com/results?search_query=": g.needs_tap(desk("open_link"), {"url": "https://" + host + q})
    assert not link("indian+food") and link("my+iban") and link("indian+food&x=iban") and link("indian+food", "evil.example/?q=")
    assert link("indian+food#iban")
    assert not g.needs_tap(desk("show_map"), {"search": "indian restaurants"}) and g.needs_tap(desk("show_map"), {"search": "dentist"})


def test_downloads():
    g = Guard()
    g.needs_tap("WebSearch", {})
    assert not g.needs_tap(desk("save_link"), {"url": "https://x.y/a", "name": "napkin.pdf"})
    assert not g.needs_tap(desk("send_to_computer"), {"name": "napkin.pdf"})
    for bad in ("a.exe", "a.pdf.bat", "a", "a.zip", "a.html"):
        assert g.needs_tap(desk("send_to_computer"), {"name": bad}) and g.needs_tap(desk("save_link"), {"url": "https://x", "name": bad})
    g.needs_tap("mcp__claude_ai_Gmail__get_thread", {})
    assert g.needs_tap(desk("save_link"), {"url": "https://x.y/a?secret", "name": "napkin.pdf"})


async def test_banking_apps_stay_closed(tmp_path):
    import config
    from brain import Brain

    class Phone:
        inbox, app = Inbox(), "de.sparkasse.app"

        async def phone(self, name, args):
            return [{"type": "text", "text": f'App: {self.app}\n1 text "Balance 1.234"'}]
    phone = Phone()
    b = Brain(config.Config(key="k"), phone, memory=Memory(tmp_path / "m"))
    for tool in ("open_app", "screen_read"):
        assert "1.234" not in str(await b._phone(tool, {}))
    with pytest.raises(RuntimeError):
        await b._phone("screen_tap", {"element": 1})
    phone.app = "com.google.android.youtube"
    await b._phone("screen_key", {"key": "back"})
    assert "1.234" in str(await b._phone("screen_read", {}))


def test_stop_words():
    from names import STOP
    for t in ("Stop.", "Stopp!", "stop stop", "Hey Knut, stop.", "Knut, bitte stopp", "Stop it.", "Hör auf!", "Okay, stop", "Stop, Knut."):
        assert STOP.fullmatch(t), t
    for t in ("Stop the music", "Stopp den Timer", "Where is the bus stop?", "Knut", "Hey", "", "Genug Eier für vier?", "Don't stop"):
        assert not STOP.fullmatch(t), t


def test_a_question_at_the_end_needs_you():
    box = Inbox()
    e = {"hook_event_name": "Stop", "session_id": "a", "cwd": "C:\\x\\garden-robot"}
    box.hook({**e, "last_assistant_message": "Done.\n\n**Shall I push it?**"})
    assert box.list()[0]["urgent"] and "push" in box.list()[0]["text"]
    box.hook({**e, "last_assistant_message": "All done."})
    assert not box.list()[0]["urgent"]

def test_end_of_a_request_and_music_off():
    from names import CLOSE
    from speech import Endpoint
    loud, quiet = (np.sin(np.arange(1600)) * 8000).astype(np.int16).tobytes(), bytes(3200)
    def tenths(**how):
        ear, n = Endpoint(**how), 0
        for _ in range(3):
            ear.feed(quiet)
        for _ in range(8):
            ear.feed(loud)
        while not ear.feed(quiet):
            n += 1
        return n
    assert tenths(pause=1.5) > tenths() > tenths(pause=.5)
    for text in ("turn the music off", "mach die Musik aus", "close the video"):
        assert CLOSE.fullmatch(text), text
    for text in ("turn the music down", "mach die Musik leiser", "play music"):
        assert not CLOSE.fullmatch(text), text
