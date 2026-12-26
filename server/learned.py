"""What Knut has learned: how the user says things, what is meant, and the steps that worked.

Kept as readable JSON in data/learned.json on this computer, never in git. It only advises: every step still goes through
the same confirmations as always."""
import json
import re
import time
import unicodedata
from difflib import SequenceMatcher

from config import DATA

MOST = 300
SECRET = re.compile(r"passwor[dt]|passwort|kennwort|passphrase|\bpin\b|\btan\b|\bpuk\b|one.time code|verification code|sicherheitscode|bestätigungscode|zugangscode|api.?key|\btoken\b|\bcvv\b|\biban\b", re.I)
# What follows is what a message says, not what is to be done.
CONTENT = re.compile(r",?\s+(?:dass|that)\s|:\s", re.I)
# The same thing in German and English, and in the forms speech recognition produces.
SAME = {}
for line in """write schreib schreibe schreiben schick schicke schicken send text message nachricht sag tell antworte antworten reply
open öffne öffnen aufmachen starte start launch
close schließ schließe schließen beende
search such suche suchen find finde finden look
play spiel spiele spielen abspielen
show zeig zeige zeigen
call ruf rufe anrufen anruf telefonier
mail email mails gmail
calendar kalender termin termine appointment appointments
music musik song lied songs lieder
light licht lampe lights
computer pc rechner laptop
read lies lese lesen vorlesen
timer wecker alarm
picture bild foto photo pictures bilder fotos photos
news nachrichten
weather wetter
list liste einkaufsliste
turn mach mache schalt schalte
on an ein
off aus""".splitlines():
    first, *others = line.split()
    SAME.update({w: first for w in (first, *others)})
SMALL = set("""hey knut please bitte mal the a an der die das den dem ein eine einen einer to at in im auf bei mit und and von vom of for für my mein meine meinen meiner mir me
ich i you du is ist can could kannst könntest would you're doch jetzt now noch dass that it es zu zum zur nach was what wie how so dann then""".split())


def _plain(word):
    return "".join(c for c in unicodedata.normalize("NFD", word.replace("ß", "ss")) if not unicodedata.combining(c))


SAME = {_plain(k): v for k, v in SAME.items()}


def _core(text: str) -> list[str]:
    words = [w for w in re.findall(r"\w+", text.lower()) if w not in SMALL]
    return list(dict.fromkeys(SAME.get(_plain(w), _plain(w)) for w in words))


def _like(a, b) -> bool:
    return a == b or min(len(a), len(b)) > 3 and SequenceMatcher(None, a, b).ratio() >= 0.8


def _discreet(text: str) -> str:
    """No codes and no message texts: longer quotations and long numbers are left out."""
    text = re.sub(r"[„“\"»«”]([^„“\"»«”]*)[„“\"»«”]", lambda m: m[0] if len(m[1].split()) < 4 else "…", " ".join(str(text).split()))
    return re.sub(r"\+?\d[\d /-]{3,}\d", "…", text)


class Learned:
    def __init__(self, path=DATA / "learned.json"):
        self.path = path

    def all(self) -> list[dict]:
        try:
            return json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, entries):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_suffix(".part")
        part.write_text(json.dumps(entries, ensure_ascii=False, indent=1) + "\n", "utf-8")
        part.replace(self.path)

    def _score(self, entry, text) -> float:
        """How much of a phrase learned before is in what was said now. Who or what it was about may differ."""
        said, steps = _core(text), entry["steps"].lower()
        # People change from one time to the next; an app that the steps use does not.
        names = [_plain(w) for n in entry["names"] if n.lower() not in steps for w in n.lower().split()]
        best = 0.0
        for phrase in entry["phrases"]:
            words = _core(CONTENT.split(phrase)[0]) or _core(phrase)
            for key in (words, [w for w in words if w not in names]):
                hits = sum(any(_like(k, s) for s in said) for k in key)
                if key and hits >= min(2, len(key)):
                    # A single common word is not enough, unless hardly anything else was said.
                    best = max(best, hits / len(key) * (1 if len(key) > 1 or len(said) <= 2 else 0.5))
        return best

    def find(self, text, most=3) -> list[dict]:
        found = sorted(((self._score(e, text), e.get("used", 0), i, e) for i, e in enumerate(self.all())), key=lambda x: x[:3], reverse=True)
        return [e for score, *_, e in found[:most] if score >= 0.6]

    def add(self, phrase, meaning, steps, names=()):
        if any(SECRET.search(str(x)) for x in (phrase, meaning, steps, *names)):
            raise RuntimeError("Passwords, codes and the like are never kept.")
        phrase, meaning, steps = _discreet(phrase)[:200], _discreet(meaning)[:300], _discreet(steps)[:900]
        if not phrase or not steps:
            raise RuntimeError("The phrase and the steps are missing.")
        entries, names = self.all(), [_discreet(n)[:60] for n in names if str(n).strip()][:8]
        old = next((e for e in entries if phrase.lower() in (p.lower() for p in e["phrases"]) or e["meaning"].lower() == meaning.lower()), None)
        if old:  # said differently, or done better than before
            old["phrases"] = list(dict.fromkeys([phrase, *old["phrases"]]))[:8]
            old.update(meaning=meaning, steps=steps, names=list(dict.fromkeys([*names, *old["names"]]))[:12], at=int(time.time()))
        else:
            entries.append({"phrases": [phrase], "meaning": meaning, "steps": steps, "names": names, "used": 0, "at": int(time.time())})
        self._save(sorted(entries, key=lambda e: e["at"])[-MOST:])

    def used(self, found):
        entries = self.all()
        for e in entries:
            if any(e["phrases"] == f["phrases"] for f in found):
                e["used"] = e.get("used", 0) + 1
        self._save(entries)

    def drop(self, text) -> list[str]:
        """Forgets the entry that is meant. Returns what was forgotten."""
        entries = self.all()
        gone = [e for e in entries if text.strip() and text.strip().lower() in " | ".join([*e["phrases"], e["meaning"], *e["names"]]).lower()] or self.find(text, 1)
        if len(gone) > 3:
            raise RuntimeError("That fits several things: " + "; ".join(e["phrases"][0] for e in gone[:6]) + ". Ask which one is meant.")
        self._save([e for e in entries if e not in gone])
        return [e["phrases"][0] for e in gone]

    def names(self) -> list[str]:
        """People, apps and other names, so that the speech recognition expects them. The newest first."""
        return list(dict.fromkeys(n for e in reversed(self.all()) for n in e["names"]))[:12]

    def advice(self, found) -> str:
        return "\n".join(f"- \"{e['phrases'][0]}\" means: {e['meaning']} What worked: {e['steps']}" + (f" Names: {', '.join(e['names'])}." if e["names"] else "") for e in found)
