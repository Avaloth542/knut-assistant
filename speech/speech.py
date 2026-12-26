"""Speech in any configured language to text, and text back to speech in a matching voice."""
import logging
import os
import re
import site
import sys
import threading
import time
from pathlib import Path

import numpy as np

from config import MODELS, VOICES, Config
from spans import apart, spans

log = logging.getLogger("speech")
STEPS = 5  # more sound a little cleaner but take longer: each step is 0.15 s per sentence on four cores


TRIED = 90  # letters made at once to choose from: about a second of work
USUAL = [("de", "Dein nächster Termin ist um halb drei beim Zahnarzt."), ("en", "I will let you know when it is done.")]


def _cuda_dlls():
    """Let Windows find the NVIDIA libraries that were installed with pip."""
    if sys.platform != "win32":
        return
    for base in site.getsitepackages():
        for d in Path(base, "nvidia").glob("*/bin"):
            os.add_dll_directory(str(d))
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"


class Listener:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.lock = threading.Lock()
        self.model = self._load()

    def _size(self, usual):
        return usual if self.cfg.whisper_model == "auto" else self.cfg.whisper_model

    def _load(self):
        from faster_whisper import WhisperModel
        want = self.cfg.whisper_device
        if want in ("auto", "cuda"):
            _cuda_dlls()
            try:
                m = WhisperModel(self._size("large-v3-turbo"), device="cuda", compute_type="int8",
                                 download_root=str(MODELS / "whisper"))
                list(m.transcribe(np.zeros(16000, np.float32), language="en")[0])
                log.info("speech recognition runs on the graphics card")
                return m
            except Exception as e:  # no usable card or libraries
                if want == "cuda":
                    raise
                log.info("no usable graphics card (%s), using the processor", str(e)[:120])
        return WhisperModel(self._size("small"), device="cpu", compute_type="int8",
                            download_root=str(MODELS / "whisper"))

    def pick_language(self, probs) -> str:
        # The first two languages are the usual ones; another has to be heard clearly.
        allowed = {l: p * (1 if l in self.cfg.languages[:2] else 0.25) for l, p in probs if l in self.cfg.languages}
        return max(allowed, key=allowed.get) if allowed else self.cfg.languages[0]

    def _quick(self, audio, hints):
        """Whisper always looks at 30 seconds. Giving it only what was said, plus 4 seconds, takes a fraction of the time."""
        from faster_whisper.tokenizer import Tokenizer
        m = self.model
        f = m.feature_extractor(audio)
        n = min(3000, len(audio) // 160 + 400) // 2 * 2
        seen = m.encode(np.pad(f, ((0, 0), (0, max(0, n - f.shape[1]))))[:, :n])
        lang = self.cfg.languages[0]
        if len(self.cfg.languages) > 1:
            lang = self.pick_language([(code[2:-2], p) for code, p in m.model.detect_language(seen)[0]])
        words = Tokenizer(m.hf_tokenizer, True, task="transcribe", language=lang)
        prompt = m.get_prompt(words, [], without_timestamps=True, hotwords=hints)
        # A single word can make it go on repeating itself: nobody says more than about seven pieces of words a second.
        most = len(prompt) + int(len(audio) / 16000 * 9) + 10
        got = m.model.generate(seen, [prompt], beam_size=1, max_length=min(most, 224 + len(prompt), 440),
                               return_scores=True, return_no_speech_prob=True)[0]
        text = "" if got.no_speech_prob > 0.8 else once(words.decode(got.sequences_ids[0]).strip())
        return text, lang, got.scores[0]

    def transcribe(self, pcm: bytes, names=(), careful=False) -> tuple[str, str]:
        """16 kHz 16-bit mono PCM -> (text, language). names: people and apps that may be mentioned."""
        from faster_whisper.vad import get_speech_timestamps
        audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], np.int16).astype(np.float32) / 32768
        if len(audio) < 1600:
            return "", self.cfg.languages[0]
        hints = ", ".join([x for x in (self.cfg.hotwords, *names) if x]) or None
        with self.lock:
            audio = lifted(audio)
            talk = get_speech_timestamps(audio) or get_speech_timestamps(audio, threshold=0.25)
            if not talk:
                return "", self.cfg.languages[0]
            audio = audio[max(0, talk[0]["start"] - 4800):talk[-1]["end"] + 4800]
            text, lang, score = self._quick(audio, hints) if len(audio) < 25 * 16000 and not careful else ("", "", -9)
            if lang and not text:
                return "", lang
            if score < -1 or doubled(text):  # unsure, or going round in circles: the slow and thorough way
                lang = lang or self.pick_language(self.model.detect_language(audio)[2])
                segments, _ = self.model.transcribe(audio, language=lang, beam_size=3, condition_on_previous_text=False, hotwords=hints,
                                                     temperature=(0.0, 0.4))  # more tries take seconds and find nothing new
                text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.8).strip()
        return text, lang


def lifted(audio):
    """Quiet speech made as loud as normal speech. What decides whether somebody speaks at all took a quiet "Knut" for silence."""
    n = len(audio) // 1600 * 1600
    loudest = np.sort(np.sqrt(np.mean(audio[:n].reshape(-1, 1600) ** 2, 1)))[-3:].mean()
    return np.clip(audio * min(40.0, max(1.0, 0.08 / max(float(loudest), 1e-6))), -1, 1)


def once(text: str) -> str:
    """A text that is only the same words again and again, cut down to them: "Knut Knut Knut Kn" -> "Knut". Short sentences are often
    written twice too, the last time cut off."""
    w = text.split()
    k = [re.sub(r"\W", "", x).lower() for x in w]
    for n in range(1, len(w)):
        if len(w) >= max((2 if n < 3 else 1.5) * n, 3) and all(k[i] == k[i % n] for i in range(len(w) - 1)) and k[(len(w) - 1) % n].startswith(k[-1]):
            return " ".join(w[:n])
    return text


def doubled(text: str) -> bool:
    """Whether the same words come twice in a row, which the recognition does when it loses its way."""
    w = re.findall(r"\w+", text.lower())
    return any(w[i:i + n] == w[i + n:i + 2 * n] for n in range(4, len(w) // 2 + 1) for i in range(len(w) - 2 * n + 1))


def clean(text: str) -> str:
    """Drop what a voice should not read out."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_`#>|~]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


UNITS = {"de": [(r"°\s?C\b|°(?!\s?F)", " Grad"), (r"\bkm/h\b", "Kilometer pro Stunde"), (r"\bz\. ?B\.", "zum Beispiel"), (r"\s?%", " Prozent"), (r"\bClaude\b", "Klod"), (r"(?<=\d)\s?€", " Euro")],
         "en": [(r"°\s?C\b|°(?!\s?F)", " degrees"), (r"\bkm/h\b", "kilometers per hour"), (r"\be\. ?g\.", "for example"), (r"\s?%", " percent"), (r"(?<=\d)\s?€", " euros")]}


MONTHS = "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"


def numbers(text: str, lang: str) -> str:
    """Numbers written out. Given digits, the voice made 1717 of 1817."""
    try:
        from num2words import num2words
    except ImportError:
        return text
    de = lang == "de"

    def say(n, to="cardinal"):
        return num2words(n, lang=lang, to=to)

    def clock(m):
        h, mi = int(m[1]), int(m[2])
        if h > 24 or mi > 59:
            return m[0]
        if de:
            return ("ein" if h == 1 else say(h)) + " Uhr" + (f" {say(mi)}" if mi else "")
        return say(h) + (f" {'oh ' if mi < 10 else ''}{say(mi)}" if mi else " o'clock" if not re.match(r"\s?[ap]\.?m", text[m.end():], re.I) else "")
    text = re.sub(r"(?<![\d.,:])(\d{1,2}):(\d\d)(?![\d:])" + (r"(?:\s*Uhr)?" if de else ""), clock, text)
    if de:
        text = re.sub(r"\b(am|vom|zum|dem|den|bis|ab|seit)?( ?)\b(\d{1,2})\.(?=\s(?:(?:bis|und)\s(?:zum\s)?\d{1,2}\.\s)?(?:%s)\b)" % MONTHS,
                      lambda m: (m[1] or "") + m[2] + say(int(m[3]), "ordinal") + ("n" if m[1] else "r"), text, flags=re.I)
        text = re.sub(r"(?<!\d)(\d{1,3}(?:\.\d{3})+)(?![\d.])", lambda m: say(int(m[1].replace(".", ""))), text)
        text = re.sub(r"\b1(?=\s(?:Uhr|Grad|Liter|Kilometer|Euro|Prozent)\b)", "ein", text)
    else:
        text = re.sub(r"\b(\d{1,4})(?:st|nd|rd|th)\b", lambda m: say(int(m[1]), "ordinal"), text)
        text = re.sub(r"(?<!\d)(\d{1,3}(?:,\d{3})+)(?![\d,])", lambda m: say(int(m[1].replace(",", ""))), text)

    def one(m):
        whole, part = m[1], m[2]
        if len(whole) > 9 or whole[0] == "0" and len(whole) > 1:  # a phone number or a code: digit by digit
            return " ".join(say(int(d)) for d in whole + (part or ""))
        if part:
            return say(int(whole)) + (" point " if not de else " Komma " if "," in m[0] else " Punkt ") + " ".join(say(int(d)) for d in part)
        n = int(whole)
        return say(n, "year") if len(whole) == 4 and (1100 <= n < 2000 or not de and 2010 <= n < 2100) else say(n)
    return re.sub(r"(?<![\w.,])(\d+)(?:%s(\d+))?(?!\w)" % ("[.,]" if de else r"\."), one, text)


def in_words(text: str, lang: str) -> str:
    """Signs a voice stumbles over, the way a person would say them."""
    for sign, word in UNITS.get(lang, []):
        text = re.sub(sign, word, text)
    if lang in UNITS:
        text = numbers(text, lang)
    return re.sub(r"\s+", " ", text)


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+|(?<=[。！？।])", clean(text))
    return [p.strip() for p in parts if p and p.strip()]


def together(parts: list, first=70, later=140) -> list[tuple[str, str]]:
    """Short sentences of one language in one breath, so the voice keeps its melody. The first ones stay short, to be heard soon."""
    out = []
    for lang, words in parts:
        if out and out[-1][0] == lang and len(out[-1][1]) + len(words) < (first if len(out) == 1 else later) and re.search(r"[.!?…]$", out[-1][1]):
            out[-1] = lang, f"{out[-1][1]} {words}"
        else:
            out.append((lang, words))
    # A long first sentence would be heard late. A comma is where a speaker takes a breath anyway.
    if out and len(out[0][1]) > first:
        lang, words = out[0]
        at = next((m.end() for m in re.finditer(r"[,;:]\s", words) if 25 <= m.end() <= len(words) - 15), 0)
        if at:
            out[:1] = [(lang, words[:at].strip()), (lang, words[at:].strip())]
    return out


def several_languages(processor):
    """Lets one batch hold texts in different languages: \\x02en\\x02Hello"""
    one = processor._preprocess_text
    processor._preprocess_text = lambda text, lang=None: one(text[4:], text[1:3]) if text[:1] == "\x02" else one(text, lang)


def loud(sound) -> bytes:
    """Every sentence equally loud: by what is spoken in it, not by its single loudest moment."""
    part = sound[:len(sound) // 480 * 480].reshape(-1, 480)
    level = np.sqrt((part * part).mean(1)) if len(part) else np.zeros(1)
    level = np.sqrt((level[level >= 0.1 * level.max()] ** 2).mean())
    return (sound * min(4600 / max(0.005, float(level)), 31000 / max(0.05, float(np.abs(sound).max())))).astype(np.int16).tobytes()


def pitch(sound, rate: int) -> float | None:
    """The middle of a voice's pitch in semitones, or None where hardly anything is voiced."""
    step = max(1, rate // 11025)
    x, r = np.convolve(sound, np.ones(step) / step, "same")[::step], rate / step
    w = int(0.04 * r)
    if len(x) < 3 * w:
        return None
    a = np.lib.stride_tricks.sliding_window_view(x, 2 * w)[::int(0.015 * r)]
    a = a - a.mean(1, keepdims=True)
    a = a[np.sqrt((a * a).mean(1)) > 0.25 * np.sqrt((x * x).mean())]
    same = np.fft.irfft(np.abs(np.fft.rfft(a, 4 * w, axis=1)) ** 2, axis=1)[:, :w]
    same = same / (same[:, :1] + 1e-9) * (2 * w) / (2 * w - np.arange(w))
    lo, hi = int(r / 400), min(w - 1, int(r / 65))
    s = same[:, lo:hi]
    top = s.max(1) if len(s) else np.zeros(0)
    peak = (s[:, 1:-1] >= 0.9 * top[:, None]) & (s[:, 1:-1] >= s[:, :-2]) & (s[:, 1:-1] >= s[:, 2:])
    ok = (top > 0.5) & peak.any(1)  # the first high peak: a later one is an octave too low
    return float(np.median(12 * np.log2(r / (lo + 1 + peak[ok].argmax(1)) / 100))) if ok.sum() >= 8 else None


def trimmed(sound, rate: int, pause: float, last: bool):
    """Without the silence around it, so that the next piece follows as in one breath."""
    on = np.nonzero(np.abs(sound) > 0.015 * np.abs(sound).max())[0]
    if not len(on):
        return sound
    edge = int(0.015 * rate)
    sound = sound[max(0, on[0] - edge): len(sound) if last else on[-1] + edge].copy()
    n = min(edge, len(sound) // 2)
    sound[:n] *= np.linspace(0, 1, n)
    if not last:
        sound[-n:] *= np.linspace(1, 0, n)
        sound = np.concatenate([sound, np.zeros(int(pause * rate), sound.dtype)])
    return sound


class Speaker:
    def __init__(self, cfg: Config):
        import py3langid
        self.cfg = cfg
        self.lock = threading.Lock()
        self.loaded = {}
        self.home = 0.0  # the usual pitch of the voice
        self.natural = None  # Supertonic: one voice that speaks 31 languages
        self.ident = py3langid.langid.LanguageIdentifier.from_model_file(
            py3langid.langid.MODEL_FILE, norm_probs=True)
        self.ident.set_languages(cfg.languages)

    def language_of(self, text: str, hint: str) -> str:
        """The language of an answer. Short or unclear text is taken to be in the asker's."""
        if len(self.cfg.languages) == 1:
            return self.cfg.languages[0]
        lang, p = self.ident.classify(text)
        lang = str(lang)
        usual = lang == hint or lang in self.cfg.languages[:2]
        if hint in self.cfg.languages and (p < (0.9 if usual else 0.99) or len(text) < (12 if usual else 40)):
            return hint
        return lang if lang in self.cfg.languages else self.cfg.languages[0]

    def voice(self, lang: str):
        if lang not in self.loaded:
            from piper import PiperVoice
            from piper.download_voices import download_voice
            folder = MODELS / "piper"
            folder.mkdir(parents=True, exist_ok=True)
            name = VOICES[lang]
            if not (folder / f"{name}.onnx").exists() or not (folder / f"{name}.onnx.json").exists():
                log.info("downloading the voice %s", name)
                download_voice(name, folder)
            self.loaded[lang] = PiperVoice.load(folder / f"{name}.onnx")
        return self.loaded[lang]

    def warm(self):
        """Loads the natural voice before it is needed. Without it, or for a language it does not know, Piper speaks."""
        if self.cfg.voice.lower() == "piper" or self.natural is not None:
            return
        try:
            from supertonic import TTS
            # Downloaded the first time, about 400 MB. One core stays free: with all of them it waits for whatever else runs.
            tts = TTS(intra_op_num_threads=max(1, (os.cpu_count() or 4) - 1), inter_op_num_threads=1)
            style = tts.get_voice_style(self.cfg.voice)
            several_languages(tts.model.text_processor)
            self.natural = tts, style
            found = [pitch(x, tts.sample_rate) for l, t in USUAL for x in self._tries(t, l, 3)]
            self.home = float(np.median([p for p in found if p is not None]))
            self.parts("Das ist fertig.", "de"), spans("Das ist fertig.", "de")  # the word lists take a second the first time
        except Exception as e:
            log.error("the natural voice does not work (%s: %s), using Piper", type(e).__name__, str(e)[:120])
            self.natural = False

    def _tries(self, text: str, lang: str, n: int) -> list:
        """The same words n times. Each begins from other chance, which moves the pitch by up to seven semitones."""
        tts, style = self.natural
        many = type(style)(np.repeat(style.ttl, n, 0), np.repeat(style.dp, n, 0))
        sound, sec = tts.model([text] * n, many, STEPS, 1.05, lang)
        return [s.reshape(-1)[:int(d * tts.sample_rate)] for s, d in zip(np.asarray(sound), np.asarray(sec).reshape(-1))]

    def _best(self, text: str, lang: str):
        """The try closest to the voice's usual pitch. Short words stray most and are quickly made, so they get the most tries."""
        n = max(1, min(4, int(TRIED / max(1, len(text)))))
        tries = self._tries(text, lang, n)
        if n == 1:
            return tries[0]
        found = [pitch(x, self.natural[0].sample_rate) for x in tries]
        return tries[min(range(n), key=lambda i: 99 if found[i] is None else abs(found[i] - self.home))]

    def _say(self, text: str, lang: str) -> list:
        text = in_words(text, lang)
        with self.lock:
            self.warm()
            if self.natural:
                try:
                    rate, sound = self.natural[0].sample_rate, self._best(text, lang)
                    if text[-1:] in ",;:":  # the sentence goes on
                        sound = trimmed(sound, rate, 0.12, False)
                    return [(rate, loud(sound))]
                except Exception as e:
                    log.error("the natural voice failed (%s), Piper speaks this sentence", type(e).__name__)
            return [(c.sample_rate, c.audio_int16_bytes) for c in self.voice(lang).synthesize(text)]

    def _mixed(self, pieces: list):
        """Pieces of one sentence in different languages, by the same voice. The first ones are made together and heard while the
        others are made, as many of them as it takes to leave no gap."""
        tts, style = self.natural
        pieces = [(l, x) for l, p in pieces for x in re.split(r"(?<=[,;:])\s+", p)]
        rate, n = tts.sample_rate, len(pieces)

        def enough(k, spare=0.6):
            return sum(len(p) for _, p in pieces[:k]) / 14 >= spare + 0.3 * (n - k)
        # A comma is the best place to go on later: a moment of silence sounds natural there.
        k = next((k for k in range(1, n) if re.search(r"[,;:]$", pieces[k - 1][1]) and enough(k, 0)), 0) or next((k for k in range(2, n) if enough(k)), n)

        def make(first, last):
            some = pieces[first:last]
            texts = [f"\x02{l}\x02{p}" + ("" if re.search(r"[.,!?;:]$", p) or first + i + 1 == n else ",") for i, (l, p) in enumerate(some)]
            many = type(style)(np.repeat(style.ttl, len(some), 0), np.repeat(style.dp, len(some), 0))
            with self.lock:
                sound, sec = tts.model(texts, many, STEPS, 1.05, "na")
            return [(rate, loud(trimmed(s.reshape(-1)[:int(d * rate)], rate, 0.12 if re.search(r"[,;:]$", p) else 0.03, first + i + 1 == n)))
                    for i, ((_, p), s, d) in enumerate(zip(some, np.asarray(sound), np.asarray(sec).reshape(-1)))]
        began = time.monotonic()
        out = make(0, k)
        took, long = time.monotonic() - began, sum(len(x) for _, x in out) / 2 / rate
        if k < n and took / k * (n - k) > long + 0.3 * bool(re.search(r"[,;:]$", pieces[k - 1][1])):  # the computer is busy: rather begin later than stop in between
            out, k = out + make(k, n), n
        yield from out
        if k < n:
            yield from make(k, n)

    def parts(self, text: str, hint: str) -> list[tuple[str, str]]:
        """(language, words): every sentence in its own language, and so is a longer quotation, such as a video's title."""
        whole, out = self.language_of(clean(text), hint), []
        for s in sentences(text):
            lang = self.language_of(s, whole)
            for i, piece in enumerate(re.split(r"[„“”\"«»]", s)):
                own = lang
                if i % 2 and len(piece.split()) >= 3:
                    guess, p = self.ident.classify(piece)
                    own = str(guess) if p >= 0.9 and str(guess) in self.cfg.languages[:2] else lang
                if out and i and own == out[-1][0]:
                    out[-1] = own, out[-1][1] + piece
                elif re.search(r"\w", piece):
                    out.append((own, piece))
        return [(l, p.strip()) for l, p in out]

    def speak(self, text: str, hint: str):
        """Yields (rate, pcm bytes) sentence by sentence. A sentence stays whole and in one language: cut into pieces, every piece
        has a melody of its own, and English words came out no better."""
        for lang, words in together(self.parts(text, hint)):
            pieces = apart(spans(in_words(words, lang), lang), lang) if self.natural and {"de", "en"} <= set(self.cfg.languages) else [(lang, words)]
            if len(pieces) == 1:
                yield from self._say(pieces[0][1], pieces[0][0])
                continue
            made = False
            try:
                for sound in self._mixed(pieces):
                    made = True
                    yield sound
            except Exception as e:
                log.error("a mixed sentence failed (%s)", type(e).__name__)
                if not made:
                    yield from self._say(words, lang)
