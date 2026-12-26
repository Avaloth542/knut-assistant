import numpy as np

from speech import lifted, once


def tone(rms, sec=1.0):
    return (np.sin(np.arange(int(16000 * sec)) * .1) * rms * 2 ** .5).astype(np.float32)


def level(a):
    return float(np.sqrt(np.mean(a ** 2)))


def test_quiet_speech_becomes_normal_and_normal_stays():
    assert abs(level(lifted(tone(.004))) - .08) < .005  # a whisper
    assert np.allclose(lifted(tone(.1)), tone(.1))
    assert np.abs(lifted(np.concatenate([tone(.002, 2), tone(.02, .5)]))).max() <= 1


def test_silence_and_very_short_sound_do_no_harm():
    assert not lifted(np.zeros(16000, np.float32)).any()
    assert len(lifted(tone(.01, .05))) == 800


def test_a_sentence_written_twice_was_once():
    s = "Knut stell einen Timer auf 10 Minuten."
    assert once(f"{s} {s}") == once(f"{s} {s} Knut stell einen Ti") == s
    assert once("Knut wie ist das Wetter heute? Knut wie ist das") == "Knut wie ist das Wetter heute?"
    for t in ("Ja ja", "Knut", "", "Es war sehr, sehr, sehr gut", "Was ist das und was ist das andere hier", "Wie spät ist es? Wie warm ist es?", "Spiel das Lied noch einmal, das Lied von gestern"):
        assert once(t) == t, t
