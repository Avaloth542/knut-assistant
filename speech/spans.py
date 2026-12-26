"""Which words of a sentence belong to the other language, and how names are to be spoken.

Respelling an English word for a German voice hardly helps (measured: as far from the real sound as before). The voice speaks
31 languages, so the words are handed to it in their own language instead."""
import json
import re
from functools import lru_cache
from pathlib import Path

SAID = Path.home() / ".knut" / "pronounce.json"  # {"word": {"lang": "en", "say": "other spelling"}}, taught by voice
# Known in both languages, but only right in English.
ENGLISH = {"youtube", "whatsapp", "gmail", "spotify", "netflix", "google", "maps", "github", "claude", "minecraft", "discord", "iphone", "chatgpt", "tiktok", "snapchat", "playlist",
           "download", "downloads", "file", "files", "update", "updates", "screenshot", "screenshots", "tutorial", "tutorials", "browser", "podcast", "podcasts", "pull", "request", "smart", "home"}
# Plain words of one language that are more usual in the other.
OWN = {"de": {"national", "legal", "such", "held", "end", "bring", "wall", "fell", "ass", "rate", "potential", "final", "human", "hit", "led", "bill", "non", "half", "miss", "performance", "list", "match", "line", "board",
              "beat", "central", "hard", "report", "watt", "her", "son", "sage", "mode", "grab", "rang", "hub", "last"},
       "en": {"allen", "des", "bin", "von", "den", "alter", "stark", "halt", "angst", "euro", "gut"}}
WORD = re.compile(r"[^\W\d_]+(?:['’.-][^\W\d_]+)*")


@lru_cache(4000)
def common(word: str, lang: str) -> float:
    """How usual a word is, 0 to 8."""
    try:
        from wordfreq import zipf_frequency
        return zipf_frequency(word, lang)
    except ImportError:
        return 0.0


def taught(path=None) -> dict:
    try:
        return {k.lower(): v for k, v in json.loads((path or SAID).read_text("utf-8")).items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def _belongs(word: str, lang: str) -> float:
    """1: surely the other language. 0.5: only next to such a word. 0: no."""
    w = word.lower()
    if re.search("[äöüß]", w):
        return 0 if lang == "de" else 1
    if lang == "de" and w in ENGLISH:
        return 1
    if w in OWN[lang]:
        return 0
    here, there = common(w, lang), common(w, "en" if lang == "de" else "de")
    if there - here >= (0.9 if lang == "de" else 1) and there >= 2.8 and here < 4.4:
        return 1
    return 0.5 if there - here >= 0.25 and here < 6 else 0


def apart(pieces: list, lang: str, said=None) -> list[tuple[str, str]]:
    """Only what gains from it is spoken in the other language: three words or more in a row, such as a title, or a word the user taught that way."""
    own = {k for k, v in (taught() if said is None else said).items() if v.get("lang", lang) != lang}
    own |= {(v.get("say") or k).lower() for k, v in (taught() if said is None else said).items() if v.get("lang", lang) != lang}
    out = []
    for l, x in pieces:
        if l != lang and len(WORD.findall(x)) < 3 and not any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", x.lower()) for k in own):
            l = lang
        if out and out[-1][0] == l:
            out[-1] = l, f"{out[-1][1]} {x}"
        else:
            out.append((l, x))
    return out


def spans(text: str, lang: str, said=None) -> list[tuple[str, str]]:
    """(language, words) for a sentence that mixes German and English."""
    if lang not in ("de", "en"):
        return [(lang, text)]
    other, said = "en" if lang == "de" else "de", taught() if said is None else said
    known = {}
    for k, v in said.items():
        say = v.get("say") or k
        if say != k:
            text = re.sub(rf"(?<!\w){re.escape(k)}(?!\w)", lambda _: say, text, flags=re.I)
        for x in WORD.findall(say.lower()):
            known[x] = v.get("lang") or lang
    ws = list(WORD.finditer(text))
    mark = [float(known[m[0].lower()] == other) if m[0].lower() in known else _belongs(m[0], lang) for m in ws]

    def near(i, j):  # nothing but a space between them
        return re.fullmatch(r"[\s-]*", text[ws[min(i, j)].end():ws[max(i, j)].start()])
    for order, step in ((range(1, len(ws)), -1), (range(len(ws) - 2, -1, -1), 1)):
        for i in order:
            if mark[i] == 0.5 and mark[i + step] == 1 and near(i, i + step):
                mark[i] = 1
    for i in range(len(ws) - 1):  # "Ed Sheeran", "Henning Schlottmann": names of two words that lean to the other language
        if all(mark[k] == 0.5 and ws[k][0][0].isupper() for k in (i, i + 1)) and near(i, i + 1):
            mark[i] = mark[i + 1] = 1
    out, at, i = [], 0, 0
    while i < len(ws):
        if mark[i] == 1:
            j = i
            while j + 1 < len(ws) and mark[j + 1] == 1 and near(j, j + 1):
                j += 1
            out += [(lang, text[at:ws[i].start()]), (other, text[ws[i].start():ws[j].end()])]
            at, i = ws[j].end(), j
        i += 1
    joined = []
    for own, x in [*out, (lang, text[at:])]:
        sign = re.match(r"[^\w\s„“\"«»]*", x)[0]  # a comma belongs to what came before it
        if joined and sign:
            joined[-1] = joined[-1][0], joined[-1][1] + sign
            x = x[len(sign):]
        if re.search(r"\w", x):
            joined.append((own, x.strip()))
    return joined or [(lang, text)]
