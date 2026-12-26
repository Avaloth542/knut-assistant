"""What was said: the name, and short phrases that need no thinking."""
import re

# How the speech recognition writes "Knut". The loose ones only count after "hey".
NAME = r"(?:k\W?n[uo]{1,2}[td]h?e?|gnu[td]e?|[ck]an[uo]{1,2}te?)"
LOOSE = r"(?:nu[td]e?s?|noo[td]s?|newt|knot|gnu|kno|knu\w{0,3})"
# What a quick look makes of an unclear "Knut": worth a second, slower one.
NEARLY = re.compile(r"\bs?(?:k|g)?n(?:oo|u|o|eu|ew)t|\bkn[uo]", re.I)
HEY = r"(?:hey|hei|hej|ey|hi|he|ok|okay|hallo|hello)"
CALLED = re.compile(rf"\b(?:{HEY}|heilt?|kei|hai|high|hay)\W*{NAME}\b|\b{HEY}\W+{LOOSE}\b|\b(?P<bare>{NAME})\b", re.I)
# Without "hey" the name counts only where someone is spoken to: at the start of a sentence or before a comma. "Die Glut im
# Ofen" is easily heard as "Die Knut im Ofen", and people also talk about somebody called Knut.
_BEFORE = re.compile(r"(?:^|[.!?…,;:–-])\W*(?:(?:ja|na|so|also|und|du|oh|yes|yeah|and|so|well|bitte|please|danke|thanks)\W+)*$", re.I)

# Only this and nothing else. "Stop the music" goes to Claude.
STOP = re.compile(rf"\W*(?:{HEY}\W+)?(?:{NAME}\W+)?(?:(?:please|bitte)\W+)?"
                  r"(?:(?:stop|stopp|halt|hör auf|aufhören|sei still|ruhe|genug|abbrechen|cancel|quiet|be quiet|never mind|nevermind)\b\W*)+"
                  rf"(?:(?:it|that|now|jetzt|das|please|bitte|{NAME})\W*)*", re.I)

POLITE = r"(?:\W*\b(?:please|bitte|mal|ja|yes|doch|okay|ok|and|und|can you|could you|kannst du|just|einfach|now|jetzt)\b)*\W*"
READ = re.compile(POLITE + r"(?:"
                  r"read(?: (?:it|that|this|them|me|the (?:message|notification|text)))*(?: (?:out|aloud|loud|to me))*"
                  r"|(?:lies|lese|les)(?: (?:es|das|die|mir|sie|nachricht|benachrichtigung|mal|bitte|laut))*(?: vor)?|vorlesen|laut vorlesen"
                  r"|what|what(?: is|'s|s) (?:it|that|this|up|new|going on|the matter)|what (?:does|did) (?:it|they|he) (?:say|want)|what happened|tell me(?: more)?"
                  r"|was|wie bitte|was (?:ist|war|gibt)(?: (?:das|es|denn|los|neues|passiert))+|was (?:steht da|sagt (?:er|es|sie)|will (?:er|es|sie))(?: denn)?|erzähl(?: mir)?(?: mehr)?|sag(?: es)?(?: mir)?"
                  r"|aloud|loud|laut)" + POLITE, re.I)
READ_IN = re.compile(r"\bread (?:it|that|this)\b|\baloud\b|\bvorlesen\b|\blies (?:es|das|mir|sie)\b.*\bvor\b", re.I)
SHOW = re.compile(POLITE + r"(?:show(?: (?:me|it|that|this))+|zeig(?:e)?(?: (?:mir|es|das|her|mal))*|open it|öffne (?:es|das))" + POLITE, re.I)

# "Close the video", "turn the music off", with or without "and show me what is going on". Done at once, without asking Claude.
_THING = r"(?:(?:the|this|that|das|den|dieses|diese|die|mein|my)\W+)?(?:youtube\W*)?(?:videos?|youtube|film|movie|clip|player|app|music|song|radio|musik|lied)"
_ON = r"(?:\W+(?:on|in|auf|bei|from)\W+(?:the |dem |der )?(?:youtube|phone|handy))?"
CLOSE = re.compile(POLITE + r"(?:(?:close(?:[rd]?)(?: to)?|quit|exit|turn off|shut)\W+" + _THING + r"|turn\W+" + _THING + r"\W+off"
                   r"|(?:schl?ie(?:ß|ss)(?:e|en|t)?|beende|beenden)\W+" + _THING + r"|(?:mach|mache|schalt|schalte)(?:\W+(?:bitte|mal|jetzt))*\W+" + _THING + _ON + r"(?:\W+(?:bitte|mal|jetzt))*\W+(?:zu|aus))" + _ON +
                   r"(?P<show>\W+(?:(?:and|und|then|dann)\W+)*(?:show|zeig|tell|sag|what|was)\w*\b(?:(?!\b(?:pc|computer|rechner)\b).){0,45})?" + POLITE, re.I)


# How something said to Knut goes on. "Knödel mit Soße" and "knusprig" become "Knut mit Soße" and "Knut sprich".
_GOES_ON = re.compile(r"\s*(?:[,.!?;:…–-]|$)|\s+(?:mach|schl?ie|wie|was|wo|wer|wann|warum|welch|stell|zeig|spiel|öffne|lies|ließ|lese|sag|schick|schreib|such|ruf|kann|ich|bitte|gib|start|erinner|"
                      r"close|open|what|how|where|when|who|why|play|show|tell|send|set|read|can|could|turn|stop|please|search|remind|start)", re.I)


def surely_called(text: str) -> bool:
    """Whether a quick look is enough: "hey" before the name, a pause after it, or a request."""
    return any(not m["bare"] or _GOES_ON.match(text[m.end():]) for m in CALLED.finditer(text))


# "Knut wie ..." said fast is written "Not wie ...". That is enough only where the phone heard the name by itself.
_MISHEARD = re.compile(r"\W*(?:nu[td]e?|k?not|knit|knoten?|newt|noo[td]|gnu)\b(?=\W+(?:" + _GOES_ON.pattern.split("(?:", 2)[2].split(")", 1)[0] + r"))\W*", re.I)


_ONLY = re.compile(r"(?:\W*\b(?:kn[uo]+[td]h?|n(?:oo|u)t)\b)+\W*", re.I)  # nothing but the name, once or going round in circles


def after_call(text: str, hey=False):
    """Like after_name, for a moment in which the phone heard its name."""
    if _ONLY.fullmatch(text):
        return ""
    rest = after_name(text, hey)
    if rest is None and (m := _MISHEARD.match(text)):
        rest = text[m.end():]
    return rest


def after_name(text: str, hey=False):
    """What follows the name, or None if nobody was called. What came before it was not meant for the phone.
    hey: the phone heard "hey" before the name, so it counts anywhere."""
    m = next((m for m in CALLED.finditer(text) if hey or not m["bare"] or _BEFORE.search(text[:m.start()]) or re.match(r"\s*[,!?]", text[m.end():])), None)
    rest = text[m.end():].lstrip(" ,.!?;:-–…") if m else None
    return rest if rest is None or re.search(r"\w", rest) else ""


_WAITS = re.compile(r"\b(?:let me know|tell me (?:which|what|when|where|who|if|whether)|just say|say (?:yes|no|which)|which one|your choice|go ahead"
                    r"|sag(?:e)?,? (?:mir,? )?(?:(?:einfach|kurz|bitte|mir),? )*(?:bescheid|welche\w*|was|wann|wo|wer|ob|ja|nein)|gib (?:mir )?bescheid|such dir (?:eins|einen|eine) aus)\b", re.I)


def wants_reply(text: str) -> bool:
    """Whether an answer leaves something open, so that the reply needs no name. The question is not always the last sentence:
    "Shall I open it? Otherwise I'll leave it as it is." """
    last = [s for s in re.split(r"(?<=[.!?？…])\s+", text.strip()) if re.search(r"\w", s)][-2:]
    return any(s.rstrip(" \"'”“»«)*_").endswith(("?", "？")) for s in last) or bool(last and _WAITS.search(last[-1]))


def plain(text: str) -> str:
    """Markdown and code taken out, for reading aloud."""
    text = re.sub(r"```.*?(?:```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"^\s*\|?[\s:|-]+\|?\s*$", "", text, flags=re.M)
    text = re.sub(r"^\s*(?:[-*+]|#+|>)\s+", "", text, flags=re.M)
    text = re.sub(r"[*_`#~]+", "", text).replace("|", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\s*\n\s*", "\n", text)).strip()


HARD = re.compile(r"\b(?:prove|proof|bewei\w+|deriv\w+|herleit\w*|algorithm\w*|program(?:m|mier\w*)?|code|coding|debug\w*|essay|aufsatz|strateg\w+|analy[sz]\w+|"
                  r"evaluat\w+|abwäg\w*|bewert\w+|optimi\w+|olympia\w*|olympiad|contract|vertrag\w*|in detail|ausführlich|gründlich\w*|thorough\w*|architect\w*|"
                  r"pros and cons|vor- und nachteile|integral|theorem|equation|gleichung\w*|concept|konzept\w*)\b", re.I)
NORMAL = re.compile(r"\b(?:why|warum|wieso|weshalb|how (?:do|does|can|could|to|would)|wie (?:funktioniert|kann|macht|geht das|baut|soll)|explain\w*|erklär\w*|compar\w+|vergleich\w*|"
                    r"differen\w+|unterschied\w*|recommend\w*|empfiehl\w*|empfehl\w*|summar\w+|zusammen\w*|fass\w*|write|schreib\w*|e?-?mails?|translate|übersetz\w*|project\w*|"
                    r"proje[ck]t\w*|chats?|computer|pc|rechner|laptop|open|öffne|close|schließ\w*|youtube|videos?|search|such\w*|find\w*|download\w*|lade?|recipes?|rezept\w*|"
                    r"restaurants?|near me|nähe|plan\w*|and then|und dann|danach|research|recherch\w*|state of|stand|files?|datei\w*|ordner|folder|story|geschichte|should i|soll ich)\b", re.I)


def difficulty(text: str, lang="en") -> str:
    """A quick guess without asking a model, so simple things stay fast. Claude can still hand over (think_harder)."""
    n = len(text.split())
    if HARD.search(text) or n > 70:
        return "hard"
    if NORMAL.search(text) or n > (18 if lang in ("en", "de") else 8):
        return "medium"
    return "easy"


def words_of(text: str) -> list:
    return re.findall(r"\w+", text.lower())
