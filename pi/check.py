"""Gets the speech models and measures how fast this machine understands a sentence. If the better model takes too long
for a conversation, it switches to the quick one."""
import dataclasses
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "speech"))
import config
from speech import Listener, Speaker

TOO_SLOW = 5.0  # seconds for one short sentence
SENTENCES = {"de": ("Hey Knut, wie wird das Wetter morgen in der Stadt?", "wetter"),
             "en": ("Hey Knut, what will the weather be like tomorrow in the city?", "weather")}


def measure(cfg, pcm):
    listener = Listener(cfg)
    listener.transcribe(pcm)  # the first time is slower
    began = time.time()
    text, _ = listener.transcribe(pcm)
    return time.time() - began, text


def main():
    cfg = config.load()
    lang = cfg.languages[0] if cfg.languages[0] in SENTENCES else "en"
    sentence, word = SENTENCES[lang]
    speaker = Speaker(cfg)
    for lang in cfg.languages:
        speaker.voice(lang)
    cfg = dataclasses.replace(cfg, languages=[lang])
    parts = [(c.sample_rate, c.audio_int16_bytes) for c in speaker.voice(lang).synthesize(sentence)]
    a, rate = np.frombuffer(b"".join(p for _, p in parts), np.int16).astype(float), parts[0][0]
    n = int(len(a) * 16000 / rate)
    pcm = np.concatenate([np.interp(np.arange(n) * rate / 16000, np.arange(len(a)), a), np.zeros(8000)]).astype(np.int16).tobytes()
    took, text = measure(cfg, pcm)
    print(f"It took {took:.1f} seconds to understand a sentence: {text}")
    if word not in text.lower():
        sys.exit("The speech recognition did not understand the test sentence.")
    if took > TOO_SLOW and cfg.whisper_model not in ("tiny", "base"):
        sys.path.insert(0, str(ROOT / "tools"))
        from setup import with_setting
        env = ROOT / ".env"
        env.write_text(with_setting(env.read_text("utf-8"), "WHISPER_MODEL", "base"), "utf-8")
        print(f"That is too slow, so the quicker model is used: {measure(dataclasses.replace(cfg, whisper_model='base'), pcm)[0]:.1f} seconds.")


if __name__ == "__main__":
    main()
