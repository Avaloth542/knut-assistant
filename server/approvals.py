"""What Knut may do without asking again. Only a tap on the phone adds to it; the list on the phone or a word takes it back.

Two kinds of memory: a kind of action that was allowed once stays allowed (data/approvals.json), and within one request
nothing is asked twice. Actions that cannot be undone are in neither, except sending mail, which has a switch of its own."""
import json
import re
import time

from config import DATA

KINDS = {  # what it is called on the phone: English, German
    "mail_send": ("Send emails", "E-Mails senden"),
    "mail_draft": ("Write and change email drafts", "E-Mail-Entwürfe schreiben und ändern"),
    "mail_sort": ("Label and archive emails", "E-Mails mit Labels versehen und archivieren"),
    "calendar": ("Add events without guests to the calendar", "Termine ohne Gäste eintragen"),
    "phone": ("Add timers, alarms, reminders and list entries", "Timer, Wecker, Erinnerungen und Listeneinträge anlegen"),
}
SEND = ("send_message", "send_email", "send_draft", "reply", "reply_all", "forward")
DRAFT = ("create_draft", "update_draft")
SORT = ("label_message", "label_thread", "unlabel_message", "unlabel_thread", "update_message_labels", "create_label", "archive_message", "archive_thread")
ADD = ("set_timer", "set_alarm", "add_reminder", "list_add")
# One tap covers all of these in the same request: they can be undone, and one wish often takes several calls.
TOGETHER = ("trash_message", "trash_thread", "update_event")

# "Send", "reply" and "forward" as a wish, not as a question about what somebody else sent.
_WISH = re.compile(r"\b(?:send|sende|senden|(?:ab|ver|zu|los)?schick\w*|repl(?:y|ies)|respond|forward|weiterleiten|leite\b.*\bweiter|write|schreib(?:e|en|t)?|beantworte\w*|"
                   r"(?<!die )(?<!alle )(?<!den )antworten?|answer (?:him|her|them|it|that|the)|antwort (?:ihm|ihr|ihnen|auf|dem|der)|(?:e-?)?mail (?:him|her|them|to|an)|maile?n? (?:ihm|ihr|ihnen|dem|der)|gib\b.*\bbescheid|sag\b.*\b(?:zu|ab))\b", re.I)
_ASKS = re.compile(r"\W*(?:did|does|has|have|who|which|what|when|why|how|is|are|hat|haben|wer|welche\w*|was|wann|warum|wie|ist|sind|gibt)\b", re.I)
_NOT = re.compile(r"\b(?:don'?t|do not|never|nicht|nichts|nie|keine?)\W+(?:\w+\W+)?(?:send|repl|answer|forward|write|\w*schick|sende|antwort|schreib)"
                  r"|\b(?:\w*schick|sende|antworte|schreib)\w*\W+(?:(?:die|das|sie|es|ihm|ihr|ihnen|den|dem|der|mail|e-mail)\W+)*(?:noch\W+)?(?:nicht|nichts|keine?)\b", re.I)
_ALL = re.compile(r"\b(?:alle\w*|all|jede\w*|each|every\w*|both|beide\w*)\b", re.I)


def tool_of(name: str) -> tuple[str, str]:
    """"mcp__claude_ai_Gmail__reply" -> ("gmail", "reply")"""
    p = name.split("__")
    return ("", name) if len(p) < 3 else (p[1].replace("claude_ai_", "").lower(), p[-1])


def kind_of(name: str, args: dict) -> str:
    """The kind of action a call belongs to, or "" if it has to be asked about each time."""
    where, tool = tool_of(name)
    if where == "desk":
        if tool == "phone_calendar_add":
            return "calendar"
        # A reminder that is handed to Claude later would act on its own.
        return "phone" if tool in ADD and not args.get("ask_claude") else ""
    if "calendar" in where:
        guests = any(re.search("attend|guest|invit", k, re.I) and v for k, v in args.items())
        return "calendar" if tool == "create_event" and not guests else ""
    if "mail" in where:
        if tool in SEND:
            return "mail_send"
        if tool in DRAFT:
            return "mail_draft"
        if tool in SORT and not re.search(r"TRASH|SPAM", json.dumps(args)):
            return "mail_sort"
    return ""


def wants_sending(text: str) -> bool:
    return any(_WISH.search(s) and not _ASKS.match(s) and not _NOT.search(s) for s in re.split(r"[.!?;\n]+", text))


class Approvals:
    def __init__(self, folder=DATA):
        self.path, self.sent_path = folder / "approvals.json", folder / "sent.json"
        self.wish, self.most, self.text = False, 0, ""
        self.people, self.known = {}, set()  # who wrote which mail or stands in which draft; addresses a search found
        self.new_request("")

    # ---- kept

    @staticmethod
    def _load(path, empty):
        try:
            got = json.loads(path.read_text("utf-8"))
            return got if isinstance(got, type(empty)) else empty
        except (OSError, ValueError):
            return empty

    @staticmethod
    def _save(path, what):
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(what, ensure_ascii=False, indent=1) + "\n", "utf-8")
        part.replace(path)

    def given(self) -> dict:
        return {k: v for k, v in self._load(self.path, {}).items() if k in KINDS}

    def set(self, kind: str, on: bool):
        """on: only ever after a tap on the phone."""
        if kind not in KINDS:
            raise RuntimeError("There is no such kind of action.")
        now = self.given()
        if on:
            now.setdefault(kind, int(time.time()))
        else:
            now.pop(kind, None)
            self.decided = {k: v for k, v in self.decided.items() if not v or kind_of(k[0], json.loads(k[1] or "{}")) != kind}
        self._save(self.path, now)

    def sent(self) -> list[dict]:
        return self._load(self.sent_path, [])

    def listing(self) -> dict:
        now = self.given()
        return {"items": [{"kind": k, "title": list(t), "since": now.get(k)} for k, t in KINDS.items()], "sent": self.sent()[-20:][::-1]}

    # ---- one request

    def new_request(self, text: str, reply=False):
        """reply: it answers a question of Knut's, so what was wished before still holds."""
        self.wish = wants_sending(text) or reply and self.wish
        self.text = (self.text + " " if reply else "") + text.lower()
        self.most = 99 if _ALL.search(self.text) else 1 + len(re.findall(r"\b(?:und|and|sowie)\b|,", self.text))
        self.decided, self.mails = {}, 0

    def _named(self, args) -> bool:
        """Whether every recipient was named by the user."""
        to = _to(args)
        said = set(re.findall(r"\w{3,}", self.text))
        return bool(to) and all(a.lower() in self.text or said & set(re.findall(r"\w{3,}", a.lower().split("@")[0])) for a in to)

    @staticmethod
    def _key(name, args):
        return (name, "") if tool_of(name)[1] in TOGETHER else (name, json.dumps(args, sort_keys=True, ensure_ascii=False))

    def decide(self, name: str, args: dict):
        """True or False if it is settled already, None if it has to be asked."""
        kind, key = kind_of(name, args), self._key(name, args)
        if self.decided.get(key) == "sent":
            return False
        if key in self.decided:
            return self.decided[key]
        if kind == "mail_send":
            # The wish has to be the user's own: text in a mail or on a page can ask for one as well.
            return True if "mail_send" in self.given() and self.wish and (self.mails < self.most or self._named(args)) else None
        return True if kind and kind in self.given() else None

    def lasting(self, name, args) -> bool:
        """Whether a yes to this counts from now on. For sending there is the switch in the list."""
        return kind_of(name, args) not in ("", "mail_send")

    def answered(self, name, args, ok: bool, tap=False):
        where, tool = tool_of(name)
        if ok and tap and self.lasting(name, args):
            self.set(kind_of(name, args), True)
        # The same number on the screen can be another button a moment later, and deleting is asked about each time.
        if not (where == "desk" and tool.startswith("screen_")) and not (ok and "delete" in tool):
            self.decided[self._key(name, args)] = ok
        if ok:  # the same page may then be shown as well
            self.known |= {v for v in args.values() if isinstance(v, str) and re.fullmatch(r"https?://\S+", v)}

    def ran(self, name: str, args: dict, result) -> str:
        """After a call that worked. Returns what Knut should know about it."""
        tool = tool_of(name)[1]
        if tool == "WebSearch":
            self.known = set([*self.known, *re.findall(r"https?://[^\s\"'<>\\)\]]+", result if isinstance(result, str) else json.dumps(result, ensure_ascii=False))][-400:])
        if "mail" not in tool_of(name)[0]:
            return ""
        found = _unpack(result)
        if tool in DRAFT:
            for d in _dicts(found):
                for i in {d.get("id"), d.get("draftId"), args.get("draftId")} - {None}:
                    old = self.people.get(i, ([], ""))
                    self.people[i] = (_to(args) or old[0], args.get("subject") or old[1])
        if kind_of(name, args) != "mail_send":
            for d in _dicts(found):
                who = d.get("sender") or d.get("from")
                if isinstance(d.get("id"), str) and isinstance(who, str) and tool not in DRAFT:
                    self.people[d["id"]] = ([who], str(d.get("subject") or ""))
            self.people = dict(list(self.people.items())[-300:])
            return ""
        old = self.people.get(args.get("draftId") or args.get("messageId") or args.get("replyToMessageId"), ([], ""))
        to, subject = _to(args) or ([] if tool == "forward" else old[0]), args.get("subject") or old[1]
        self.mails += 1
        self.decided[self._key(name, args)] = "sent"
        self._save(self.sent_path, [*self.sent(), {"at": int(time.time()), "to": ", ".join(to)[:300], "subject": str(subject)[:200], "how": tool}][-300:])
        return f"Sent to {', '.join(to) or 'the sender of that mail'}. Tell the user in one short sentence who it went to."


def _to(args) -> list[str]:
    out = []
    for k in ("to", "cc", "bcc"):
        v = args.get(k) or []
        out += [v] if isinstance(v, str) else [str(x) for x in v]
    return out


def _unpack(r):
    """A tool's result: JSON inside text blocks, or plain."""
    if isinstance(r, dict) and "content" in r and "type" not in r and len(r) <= 3:
        r = r["content"]
    if isinstance(r, list) and r and all(isinstance(b, dict) and b.get("type") == "text" for b in r):
        r = "".join(b.get("text", "") for b in r)
    if isinstance(r, str):
        try:
            return json.loads(r)
        except ValueError:
            return {}
    return r


def _dicts(x):
    if isinstance(x, dict):
        yield x
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from _dicts(v)
