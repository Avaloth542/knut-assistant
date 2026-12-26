import threading
from types import SimpleNamespace as NS

import numpy as np
import pytest
from wyoming.asr import Transcribe, Transcript
from wyoming.audio import AudioChunk, AudioStart, AudioStop
from wyoming.client import AsyncTcpClient
from wyoming.info import Describe, Info
from wyoming.tts import Synthesize

import server
from config import Config
from speech import Listener, Speaker, clean, doubled, in_words, sentences

def test_reading_aloud():
    assert clean("**Hi** [there](http://a.b) https://c.d `x`") == "Hi there x"
    assert sentences("One. Two! Drei?") == ["One.", "Two!", "Drei?"]


def test_units_are_spoken_like_a_person_would():
    assert in_words("9 °C und 20 % bei 50 km/h", "de") == "neun Grad und zwanzig Prozent bei fünfzig Kilometer pro Stunde"
    assert in_words("a high of 9°C", "en") == "a high of nine degrees"


@pytest.mark.parametrize("lang, given, said", [
    ("de", "Karl von Drais baute 1817 ein Laufrad.", "Karl von Drais baute achtzehnhundertsiebzehn ein Laufrad."),
    ("de", "Am 24. Dezember um 10:30 Uhr.", "Am vierundzwanzigsten Dezember um zehn Uhr dreißig."),
    ("de", "Vom 2. bis 5. Januar.", "Vom zweiten bis fünften Januar."),
    ("de", "Es sind 8,5 °C und 1.250 Euro.", "Es sind acht Komma fünf Grad und eintausendzweihundertfünfzig Euro."),
    ("de", "Das war 1:05 Uhr, mit iOS 26.2 und USB3.", "Das war ein Uhr fünf, mit iOS sechsundzwanzig Punkt zwei und USB3."),
    ("de", "Danach kommt Kapitel 3. Dann 7.", "Danach kommt Kapitel drei. Dann sieben."),
    ("en", "In 1817, at 9:05 pm, on the 3rd.", "In eighteen seventeen, at nine oh five pm, on the third."),
    ("en", "3.5 miles by 2026, flight LH123.", "three point five miles by twenty twenty-six, flight LH123."),
])
def test_numbers_are_written_out(lang, given, said):
    assert in_words(given, lang) == said


def test_a_sentence_stays_whole():
    from spans import apart, spans
    from speech import together
    for t in ("Der Pull Request ist fertig, alle Tests sind grün.", "Auf Spotify läuft Musik von Ed Sheeran."):
        assert apart(spans(t, "de", {}), "de", {}) == [("de", t)]
    assert [l for l, _ in apart(spans("Ich spiele Shape of You von Ed Sheeran.", "de", {}), "de", {})] == ["de", "en", "de"]
    said = {"zorbo": {"lang": "en", "say": "Zorbow"}}  # what the user taught still counts
    assert apart(spans("Das ist Zorbo, oder?", "de", said), "de", said) == [("de", "Das ist"), ("en", "Zorbow,"), ("de", "oder?")]
    assert together([("de", "Ja, das geht."), ("de", "Ich habe ihn gestellt."), ("en", "Good night.")]) == [("de", "Ja, das geht. Ich habe ihn gestellt."), ("en", "Good night.")]
    long = "Das Wetter bleibt heute grau und nass, " + "aber morgen kommt dann endlich wieder die Sonne heraus."
    assert [x for _, x in together([("de", long)])] == ["Das Wetter bleibt heute grau und nass,", "aber morgen kommt dann endlich wieder die Sonne heraus."]


def test_one_pitch_and_one_loudness():
    from speech import loud, pitch
    t = np.arange(44100) / 44100
    voice = lambda hz: sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 9)).astype(np.float32) * 0.2
    assert abs(pitch(voice(100), 44100)) < 0.3 and abs(pitch(voice(200), 44100) - 12) < 0.4 and pitch(np.zeros(44100, np.float32), 44100) is None
    s = Speaker.__new__(Speaker)
    s.natural, s.home = (NS(sample_rate=44100), None), 0.0
    s._tries = lambda text, lang, n: [voice(f) for f in (150, 104, 80, 200)][:n]
    assert np.array_equal(s._best("Ja, das geht.", "de"), voice(104))  # the one nearest to the usual pitch
    level = lambda b: np.sqrt((np.frombuffer(b, np.int16).astype(float) ** 2).mean())
    assert abs(level(loud(voice(100))) / level(loud(voice(100) * 3)) - 1) < 0.01


def test_every_sentence_in_its_own_language():
    s = Speaker(Config(languages=["en", "de", "nl", "fr"]))
    assert s.parts("Das Video ist geschlossen. The next one is about cooking rice.", "de") == [
        ("de", "Das Video ist geschlossen."), ("en", "The next one is about cooking rice.")]
    assert s.parts('Ich spiele jetzt „How to cook the perfect rice at home“ auf dem Handy.', "de") == [
        ("de", "Ich spiele jetzt"), ("en", "How to cook the perfect rice at home"), ("de", "auf dem Handy.")]
    assert s.parts("Okay.", "de") == [("de", "Okay.")]
    assert [l for l, _ in s.parts("Ich habe den Download auf deinem Computer gestartet.", "en")] == ["de"]


def test_without_the_natural_voice_piper_speaks():
    class Piper:
        def synthesize(self, text): return [NS(sample_rate=22050, audio_int16_bytes=b"12")]

    class Broken:
        sample_rate = 44100
        def synthesize(self, *a, **k): raise ValueError("unknown language")
    s = Speaker(Config())
    s.loaded, s.natural = {"de": Piper()}, (Broken(), None)
    assert list(s.speak("Guten Morgen zusammen.", "de")) == [(22050, b"12")]


def test_going_round_in_circles():
    assert doubled("Setz Milch auf die Liste. Setz Milch auf die Liste.") and not doubled("Nein, nein, nein, das war gut so.") and not doubled("")


def test_the_quick_way_and_the_thorough_one():
    l = Listener.__new__(Listener)
    l.cfg, l.lock, slow = Config(hotwords="Hey Knut"), threading.Lock(), []
    l.model = NS(detect_language=lambda a: ("de", 1, [("de", 1)]), transcribe=lambda a, **k: (slow.append(k["hotwords"]) or [NS(text=" Hallo", no_speech_prob=0)], None))
    assert l.transcribe(b"\0\0" * 32000) == ("", "en")  # silence is not even looked at
    import faster_whisper.vad as vad
    old, vad.get_speech_timestamps = vad.get_speech_timestamps, lambda a: [{"start": 0, "end": len(a)}]
    try:
        l._quick = lambda a, h: ("Guten Tag", "de", -.2)
        assert l.transcribe(b"\1\0" * 32000, ["Jonas"]) == ("Guten Tag", "de") and not slow
        assert l.transcribe(b"\1\0" * 32000, careful=True)[0] == "Hallo" and slow.pop() == "Hey Knut"
        l._quick = lambda a, h: ("Hm", "de", -1.5)
        assert l.transcribe(b"\1\0" * 32000, ["Jonas"]) == ("Hallo", "de") and slow == ["Hey Knut, Jonas"]
    finally:
        vad.get_speech_timestamps = old


class FakeListener:
    def transcribe(self, pcm, names=(), careful=False):
        self.got, self.names, self.careful = len(pcm), names, careful
        return "Hallo Claude", "de"


class FakeSpeaker:
    def speak(self, text, hint):
        self.hint = hint
        yield 22050, b"\0\0" * 5000
        yield 16000, b"\0\0" * 100


async def test_whole_turn_over_the_network():
    s = server.Shared(Config(languages=["en", "de"]), FakeListener(), FakeSpeaker())
    ports = (21300, 21200)
    await server.start(s, "127.0.0.1", ports)
    try:
        async with AsyncTcpClient("127.0.0.1", ports[0]) as c:
            await c.write_event(Transcribe(language="en", name="careful", transcript_names=["Jonas"]).event())
            await c.write_event(AudioStart(rate=16000, width=2, channels=1).event())
            await c.write_event(AudioChunk(rate=16000, width=2, channels=1, audio=b"\1\0" * 1600).event())
            await c.write_event(AudioStop().event())
            assert Transcript.from_event(await c.read_event()).text == "Hallo Claude"
        assert s.listener.got == 3200 and s.listener.names == ["Jonas"] and s.listener.careful

        async with AsyncTcpClient("127.0.0.1", ports[1]) as c:
            await c.write_event(Synthesize(text="Hallo!").event())
            kinds, n = [], 0
            while True:
                e = await c.read_event()
                kinds.append(e.type)
                if AudioChunk.is_type(e.type):
                    n += len(AudioChunk.from_event(e).audio)
                if AudioStop.is_type(e.type):
                    break
            assert kinds[0] == "audio-start" and n == 10200
        assert s.speaker.hint == "de"  # answers in the language that was just heard

        async with AsyncTcpClient("127.0.0.1", ports[1]) as c:
            await c.write_event(Describe().event())
            assert Info.from_event(await c.read_event()).tts[0].voices[0].name == "auto"
    finally:
        for srv in s.servers:
            await srv.stop()


def test_words_of_the_other_language():
    from spans import spans
    def foreign(text, lang, said={}):
        return [x for l, x in spans(text, lang, said) if l != lang]
    assert foreign("Ich habe YouTube geöffnet und das Tutorial gestartet.", "de") == ["YouTube", "Tutorial"]
    assert foreign("Ich spiele Shape of You von Ed Sheeran auf Spotify.", "de") == ["Shape of You", "Ed Sheeran", "Spotify."]
    assert foreign("Your meeting with Jürgen Müller in Tübingen starts at nine.", "en") == ["Jürgen Müller", "Tübingen"]
    for lang, t in (("de", "Heute ist es sonnig, am Abend hast du Training und dann Kino mit Tom."), ("de", "Die Bank am Wall hat bis vier auf, der Termin war also gut."), ("de", "Such bitte den Bus und bring das Ende."),
                    ("en", "It is nine and you have two emails from Tom and Anna."), ("nl", "Het is negen uur.")):
        assert spans(t, lang, {}) == [(lang, t)], t
    assert foreign("Das ist Zorbo, oder?", "de", {"zorbo": {"lang": "en", "say": "Zorbow"}}) == ["Zorbow,"]
    assert foreign("Das Tutorial ist da.", "de", {"tutorial": {"lang": "de"}}) == []
    text = "Der Download ist fertig, das File liegt da."
    assert " ".join(x for _, x in spans(text, "de", {})) == text  # nothing is lost


def test_a_word_again_and_again():
    from speech import once
    assert once("Knut Knut Knut Kn") == "Knut" and once("Hey Knut, Hey Knut, Hey") == "Hey Knut,"
    for t in ("Knut", "Knut, mach das Licht an", "ja ja", "Hey Knut", "very very good"):
        assert once(t) == t


def test_pieces_follow_without_silence():
    from speech import trimmed
    a = np.concatenate([np.zeros(4000), np.ones(4000), np.zeros(4000)]).astype(np.float32)
    assert abs(len(trimmed(a, 10000, 0.03, False)) - 4600) <= 2 and abs(len(trimmed(a, 10000, 0, True)) - 8150) <= 2


def test_no_gap_in_a_mixed_sentence_when_the_computer_is_busy():
    import threading
    import time
    from types import SimpleNamespace
    from speech import Speaker

    def spoken(delay):
        made = []

        def model(texts, style, steps, speed, lang):
            time.sleep(delay * len(texts))
            made.append(len(texts))
            return np.ones((len(texts), 2000), np.float32), np.ones(len(texts))
        s = Speaker.__new__(Speaker)
        s.lock, s.natural = threading.Lock(), (SimpleNamespace(sample_rate=1000, model=model), None)
        s.natural = s.natural[0], type("Style", (), {"__init__": lambda self, a=None, b=None: None, "ttl": np.zeros((1, 1)), "dp": np.zeros((1, 1))})()
        sound = s._mixed([("de", "Ich habe heute hier"), ("en", "YouTube"), ("de", "geöffnet und dann das"), ("en", "Tutorial"), ("de", "gestartet.")])
        next(sound)
        before = len(made)
        assert 1 + len(list(sound)) == 5 and sum(made) == 5
        return before
    assert spoken(0) == 1 and spoken(1.2) == 2  # the rest while it speaks, or everything first
