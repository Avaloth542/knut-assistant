"""Questions that need no thinking: the weather, the time, a timer. Answered from what is on the screen anyway, in a second instead of many.
Only when that is all that was said. Everything else goes to Claude."""
import datetime as dt
import re
from dataclasses import dataclass

SKY = {"sunny": ("clear", "klar"), "partlycloudy": ("partly cloudy", "leicht bewölkt"), "cloudy": ("cloudy", "bewölkt"), "fog": ("foggy", "neblig"),
       "rainy": ("rainy", "regnerisch"), "pouring": ("very rainy", "sehr regnerisch"), "snowy": ("snowy", "verschneit"),
       "snowy-rainy": ("icy rain", "Schneeregen"), "lightning-rainy": ("stormy", "gewittrig")}
DAYS = (("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"), ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"))
MONTHS = (("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
          ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"))
ONES = dict(zip("ein eine einer einen eins zwei zwo drei vier fünf sechs sieben acht neun zehn elf zwölf fünfzehn zwanzig dreißig vierzig fünfundvierzig fünfzig sechzig neunzig "
                "a an one two three four five six seven eight nine ten eleven twelve fifteen twenty thirty forty fifty sixty ninety".split(),
                [1, 1, 1, 1, 1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 20, 30, 40, 45, 50, 60, 90, 1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 20, 30, 40, 50, 60, 90]))
_N = r"(\d{1,3}|" + "|".join(sorted(ONES, key=len, reverse=True)) + ")"
_SOFT = r"(?:\W*\b(?:bitte|mal|denn|eigentlich|please|jetzt|gerade|now|right now|so|mir|und|and)\b)*\W*"
_DAY = r"(?:\W+(?P<day>heute|morgen|today|tomorrow))?"
_OUT = r"(?:\W+(?:draußen|outside|hier|here))?"
WEATHER = re.compile(_SOFT + r"(?:wie (?:ist|wird|sieht)" + _SOFT + r"(?:das|der|es mit dem)? ?(?:wetter|metter|meta)(?: aus)?" + _DAY + _OUT + _SOFT + r"(?:aus|werden)?"
                     r"|wie (?:warm|kalt) (?:ist|wird) es" + _DAY.replace("<day>", "<day2>") + _OUT +
                     r"|(?:what(?: is|'s|s)|how(?: is|'s|s)) the weather(?: like| going to be)*" + _DAY.replace("<day>", "<day3>") + _OUT +
                     r"|how (?:warm|cold) is it" + _DAY.replace("<day>", "<day4>") + _OUT + ")" + _SOFT, re.I)
RAIN = re.compile(_SOFT + r"(?:(?:regnet|schneit) es" + _SOFT + _DAY + "|(?:wird|soll) es" + _DAY.replace("<day>", "<day2>") + r" (?:noch )?regnen|brauche ich" + _DAY.replace("<day>", "<day3>") + r" (?:einen|nen) (?:regen)?schirm"
                  r"|(?:will it rain|is it raining|do i need an umbrella)" + _DAY.replace("<day>", "<day4>") + ")" + _SOFT, re.I)
CLOCK = re.compile(_SOFT + r"(?:wie ?spät(?: es ist| ist| haben)?(?: es| wir)?(?: jetzt| gerade)?|wie ?viel uhr(?: ist| haben)?(?: es| wir)?(?: jetzt| gerade)?|what(?: time is it|'s the time| is the time))" + _SOFT, re.I)
DATE = re.compile(_SOFT + r"(?:welche[rsn]? (?:tag|datum) (?:ist|haben wir)(?: heute)?|der wie ?vielte ist heute|was ist heute für ein tag|what(?: day is(?: it)?|'s the date| is the date)(?: today)?)" + _SOFT, re.I)
# Said fast, "Timer" is written "Thema". With a time after it there is nothing else it could mean.
TIMER = re.compile(_SOFT + r"(?:(?:(?:stell|stelle|starte?|mach|mache|setz|setze|set|start)\W+)?" + _SOFT + r"(?:(?:ein|einen|nen|'nen|den|a|the|me a)\W+)?(?:timer|thema|theamer|teamer)(?:\W+(?:auf|für|von|for|of))?\W+(?P<a>" + _N + r")\W+(?P<u>sekunden?|minuten?|stunden?|seconds?|minutes?|hours?)"
                   r"|(?:(?:stell|stelle|starte?|mach|set|start)\W+)" + _SOFT + r"(?:(?:einen|nen|a)\W+)?(?P<a2>" + _N + r")[\W]+(?P<u2>sekunden?|minuten?|stunden?|seconds?|minutes?|hours?)\W*timer)(?:\W+(?:ein|an))?" + _SOFT, re.I)


@dataclass
class Quick:
    say: str
    tool: str = ""
    args: dict | None = None


def _day(m):
    d = next((v for k, v in m.groupdict().items() if k.startswith("day") and v), "")
    return 1 if d.lower() in ("morgen", "tomorrow") else 0


def _forecast(sky, day, de, rain):
    d = sky["days"][day]
    lo, hi, wet = round(d["min"]), round(d["max"]), round(d.get("rain") or 0)
    chance = (f"Die Regenwahrscheinlichkeit liegt bei {wet} Prozent." if de else f"The chance of rain is {wet} percent.") if rain or wet >= 30 else ""
    if rain:
        return chance
    what = SKY.get(d.get("cond"), SKY["cloudy"])[de]
    if day:
        head = f"Morgen wird es {what}, bei {lo} bis {hi} Grad." if de else f"Tomorrow will be {what}, {lo} to {hi} degrees."
    else:
        now, what = round(sky["now"]), SKY.get(sky.get("cond"), SKY["cloudy"])[de]
        head = f"Gerade sind es {now} Grad und es ist {what}. Heute werden es höchstens {hi} Grad." if de else f"It is {now} degrees and {what} right now, with a high of {hi} today."
    return f"{head} {chance}".strip()


def quick(text: str, lang: str, sky=None, now=None) -> Quick | None:
    """The answer, or None if Claude is needed. sky: what the phone shows, {now, cond, days: [{min, max, rain, cond}], at}."""
    de, now = lang == "de", now or dt.datetime.now()
    if lang not in ("de", "en"):
        return None
    fresh = bool(sky and sky.get("days") and now.timestamp() - sky.get("at", 0) < 3600)
    for rule, rain in ((WEATHER, False), (RAIN, True)):
        if fresh and (m := rule.fullmatch(text)) and len(sky["days"]) > _day(m):
            return Quick(_forecast(sky, _day(m), de, rain))
    if CLOCK.fullmatch(text):
        return Quick(f"Es ist {now:%H:%M} Uhr." if de else f"It is {now:%H:%M}.")
    if DATE.fullmatch(text):
        d, m = DAYS[de][now.weekday()], MONTHS[de][now.month - 1]
        return Quick(f"Heute ist {d}, der {now.day}. {m}." if de else f"Today is {d}, {m} {now.day}.")
    if m := TIMER.fullmatch(text):
        n, unit = (m["a"] or m["a2"]).lower(), (m["u"] or m["u2"]).lower()
        n = int(n) if n.isdigit() else ONES[n]
        kind = 0 if unit[0:2] == "se" else 1 if unit[0] == "m" else 2
        if not 0 < n * (1, 60, 3600)[kind] <= 86400:
            return None
        word = ((("Sekunde", "Sekunden"), ("Minute", "Minuten"), ("Stunde", "Stunden")) if de else (("second", "seconds"), ("minute", "minutes"), ("hour", "hours")))[kind][n != 1]
        shown = ("eine" if n == 1 else n) if de else n
        return Quick(f"Der Timer läuft, {shown} {word}." if de else f"Your timer is running, {n} {word}.", "set_timer", {"seconds": n * (1, 60, 3600)[kind]})
    return None
