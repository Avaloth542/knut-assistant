"""Everything Claude can do on the phone, and what needs a tap on its screen first."""
import re
from urllib.parse import parse_qsl, unquote_plus, urlsplit

from approvals import KINDS

S, N, B = {"type": "string"}, {"type": "number"}, {"type": "boolean"}
WHEN = {"type": "string", "description": "Local time, YYYY-MM-DDTHH:MM"}
REPEAT = {"type": "string", "enum": ["", "daily", "weekdays", "weekly", "monthly"]}


def d(about, /, **props):
    need = [k for k in props if not k.endswith("_")]
    return about, {"type": "object", "properties": {k.rstrip("_"): v for k, v in props.items()}, "required": need}


# A trailing _ marks an optional argument.
PHONE = {
    # Putting things on the screen
    "show_text": d("Fills the screen with a page you write in Markdown: answers with detail, tables, recipes, plans. "
                   "Say only the gist out loud.", title=S, markdown=S),
    "show_app": d("Fills the screen with a small app or picture you write as one complete HTML document (inline CSS and "
                  "JS, no internet access): a chart, game, quiz, dashboard, calculator. Dark background, landscape, "
                  "about 850x390, large touch targets. With keep, it stays on the phone and can be opened again by name.",
                  title=S, html=S, keep_=B),
    "show_web": d("Opens a web page on the screen.", url=S),
    "play_video": d("Plays a video: a YouTube link or id (find it with a web search first), a direct video link, or the "
                    "name of a file on the phone.", source=S, title_=S),
    "play_music": d("Plays an audio file on the phone or a radio stream link.", source=S, title_=S),
    "show_picture": d("Shows a picture: an https link or the name of a file on the phone.", source=S, caption_=S),
    "close_screen": d("Closes what is showing or playing, also a video in the YouTube app, and goes back to the home screen."),
    "show_waiting": d("Goes to the home screen and opens something that waits for the user: a chat's question with its "
                      "choices, a finished task, a message. id from the waiting tool; without it just the home screen.", id_=S),
    "player": d("Controls the running video or music.", action={"type": "string",
                "enum": ["pause", "play", "forward", "back", "stop"]}),
    # Time
    "set_timer": d("Starts a countdown.", seconds=N, label_=S),
    "set_alarm": d("Sets an alarm that rings until it is stopped.", at=WHEN, label_=S, repeat_=REPEAT),
    "add_reminder": d("Reminds the user out loud and on the screen. With ask_claude, the text is instead handed to you "
                      "as a request at that time, for example a morning briefing.",
                      text=S, at=WHEN, repeat_=REPEAT, ask_claude_=B),
    "list_times": d("Lists timers, alarms and reminders with their ids."),
    "remove_time": d("Deletes a timer, alarm or reminder.", id=S),
    # Lists and files
    "lists": d("Reads all lists, such as shopping and to-do."),
    "list_add": d("Adds entries to a list, which is made if needed.", list=S, items={"type": "array", "items": S}),
    "list_remove": d("Takes entries off a list. No items empties it.", list=S, items_={"type": "array", "items": S}),
    "files": d("Lists the files kept on the phone and the free space.", search_=S),
    "read_file": d("Reads a text file or looks at a picture kept on the phone.", name=S),
    "save_note": d("Saves text as a file on the phone.", name=S, text=S),
    "save_link": d("Downloads a link into a file on the phone.", url=S, name=S),
    "delete_file": d("Deletes a file from the phone for good.", name=S),
    # The phone
    "look": d("Takes a picture and shows it to you.", camera={"type": "string", "enum": ["front", "back"]},
              keep_as_=S),
    "volume": d("Sets the volume, 0 to 100.", percent=N),
    "brightness": d("Sets the screen brightness, 0 to 100, or -1 for automatic.", percent=N),
    "phone_calendar": d("Events from the calendars on the phone itself.", start=WHEN, end=WHEN),
    "phone_calendar_add": d("Adds an event to the phone's calendar.", title=S, start=WHEN, end=WHEN, place_=S),
    "status": d("Battery, temperature, storage, network and what is on the screen."),
    "notifications": d("The notifications waiting on the phone."),
    "apps": d("Lists the installed apps."),
    "open_app": d("Opens an installed app by name, then use the screen_ tools in it.", name=S),
    # Around here
    "where_am_i": d("The place of the phone: town and coordinates, for anything near the user."),
    "show_map": d("Opens Google Maps with a search around here, or the way to a place.", search=S, directions_=B),
    # Any other app, used like a person would
    "open_link": d("Opens an https link in the app it belongs to, e.g. a YouTube search "
                   "(https://www.youtube.com/results?search_query=...) in the YouTube app, else in the browser.", url=S),
    "screen_read": d("Reads the app in front: numbered elements and a picture of the screen."),
    "screen_tap": d("Taps the element with this number from the last reading, then reads the screen again.", element=N,
                    long_=B),
    "screen_type": d("Writes text into the field with this number, replacing what is there. submit presses the "
                     "keyboard's enter or search key.", element=N, text=S, submit_=B),
    "screen_scroll": d("Scrolls and reads the screen again.", direction={"type": "string",
                       "enum": ["down", "up", "left", "right"]}),
    "screen_key": d("Presses back or home, or opens the list of recent apps.", key={"type": "string",
                    "enum": ["back", "home", "recents"]}),
    "watched": d("The videos already played through you, newest first."),
    "send_to_computer": d("Sends a file kept on the phone to the user's computer, into Downloads/Knut. If the "
                          "computer is off, it goes there as soon as it is on.", name=S),
}
# iOS keeps apps apart: none can read or use another one, or see its notifications.
NOT_ON_IPHONE = {"screen_read", "screen_tap", "screen_type", "screen_scroll", "screen_key", "notifications"}
ON_IPHONE = {
    "close_screen": d("Closes what is showing or playing on your own screen and goes back to the home screen."),
    "volume": d("Sets how loud you speak, 0 to 100. The iPhone's own volume can only be changed with its buttons.", percent=N),
    "brightness": d("Sets the screen brightness, 0 to 100.", percent=N),
    "apps": d("Lists the apps you can open. There may be more on the phone."),
    "open_app": d("Opens an app by name. It then covers you, and you can do nothing in it.", name=S),
    "open_link": d("Opens an https link in the app it belongs to, else in the browser. It then covers you, and you can do nothing in it.", url=S),
    "show_map": d("Opens a map with a search around here, or the way to a place. It then covers you.", search=S, directions_=B),
}


# The small display on the Raspberry Pi: no apps, no camera, and nowhere to send anything to.
NOT_ON_PI = NOT_ON_IPHONE | {"look", "apps", "open_app", "open_link", "show_map", "show_web", "phone_calendar", "phone_calendar_add", "send_to_computer"}
ON_PI = {
    "show_app": d("Fills the screen with a small app or picture you write as one complete HTML document (inline CSS and JS, no internet access): a chart, "
                  "game, quiz, calculator. The screen is tiny and slow: 480x320 pixels, about ten pictures a second. Dark background, few things, text of at least "
                  "18px, touch targets of at least 56px, no constant movement. With keep, it stays here and can be opened again by name.", title=S, html=S, keep_=B),
    "volume": d("Sets the volume of the speaker, 0 to 100.", percent=N),
    "brightness": d("Darkens the picture, 0 to 100.", percent=N),
    "status": d("Temperature, storage and what is on the screen."),
    "where_am_i": d("The town, for anything near the user."),
}


def phone_tools(platform="") -> dict:
    """What the connected phone can do."""
    if platform == "pi":
        return {k: v for k, v in {**PHONE, **ON_PI}.items() if k not in NOT_ON_PI}
    return {k: v for k, v in {**PHONE, **ON_IPHONE}.items() if k not in NOT_ON_IPHONE} if platform == "ios" else PHONE


# Only on a screen that shows nothing but Knut.
ECHO = {
    "panel": d("Shows or hides the bar at the right with what waits, timers, alarms and appointments. Only when the user asks for it; "
               "for something new and for timers it comes by itself.", show=B),
}
SERVER = {
    "remember": d("Keeps a lasting fact about the user or home for all later conversations. For what a phrase or name means, or how something is done: learn.", fact=S),
    "forget": d("Drops remembered facts that contain this text. For a phrase or a way of doing something: unlearn.", text=S),
    "learn": d("Keeps how the user says something, what is meant by it and the steps that worked, so that it goes right and quickly "
               "next time. phrase: the user's words. steps: apps, buttons and tools in order, general enough for the next time. "
               "names: people, apps and other names in it. Never passwords, codes or the text of a message.",
               phrase=S, meaning=S, steps=S, names_={"type": "array", "items": S}),
    "unlearn": d("Forgets something that was learned. text: words from the phrase, its meaning or a name.", text=S),
    "learned": d("Everything that was learned so far."),
    "approvals": d("What you may do without asking, and the emails you sent. Also puts the list on the phone, where a tap changes it."),
    "ask_again": d("Takes an approval back, so that this kind of action asks first again.", kind={"type": "string", "enum": list(KINDS)}),
    "waiting": d("What needs the user: Claude Code sessions, finished research, open questions."),
    "think_harder": d("Hands the user's request to a stronger model, which then answers instead of you. Call it first, "
                      "before saying anything, when the request needs more than you can do well. hard: careful reasoning, "
                      "maths, code, planning, weighing things up. medium: several steps, using apps, nuance.",
                      level={"type": "string", "enum": ["medium", "hard"]}),
    "pronounce": d("Keeps how a word or name is to be spoken from now on. language: the one it comes from; the voice then says it natively, "
                   "which works better than any spelling. say: only if the user explains the sound, spelled the way that language reads it. "
                   "Without both it is forgotten.", word=S, language_={"type": "string", "enum": ["de", "en"]}, say_=S),
    "research": d("Starts thorough web research in the background. The report appears on the screen's list when it is "
                  "ready, in some minutes. For quick facts search yourself.", topic=S, question=S),
}

# Only while the computer runs the desk: the computer itself, and its Claude Code chats and projects.
COMPUTER = {
    "computer_do": d("Works on the user's computer with their rights: finds, changes, moves and makes files, downloads, "
                     "installs, changes settings, uses programs. Describe the whole task with every detail the user gave. "
                     "Longer work goes on in the background and shows up only if there is a problem or an answer; waiting tells how it ended. follow_up continues the last task.",
                     task=S, difficulty={"type": "string", "enum": ["easy", "medium", "hard"]}, follow_up_=B),
    "computer_stop": d("Stops the work going on on the computer."),
    "computer_open": d("Opens something on the computer's screen at once: a web address, a full path of a file or folder, or "
                       "the name of a program.", what=S),
    "computer_show": d("Shows a page you write in Markdown on the computer's screen.", title=S, markdown=S),
    "cannot_do": d("Notes that something the user asked for is not possible yet, and puts a card on the screen that lets them "
                   "have it built in.", missing=S),
    "debug_with_claude": d("Opens a Claude Code chat on the computer that builds a missing or broken function into you. Use it "
                           "when the user says yes to that, or asks for a new function of yours. id from cannot_do.",
                           id_=S, wish_=S),
    "projects": d("The projects and Claude Code chats on the user's computer: names, what each chat is doing, which one is "
                  "open on the computer now, and short notes about every project. Start here."),
    "project": d("The state of one project: the last messages of its chats, notes, last changes and its readme.", name=S),
    "project_file": d("Reads a file of a project. Without a path it lists the files.", name=S, path_=S),
    "chat_read": d("The last messages of a chat, or with search the messages that contain these words.", id=S, search_=S),
    "chat_open": d("Opens a chat in the Claude app on the computer's screen.", id=S),
    "chat_write": d("Writes a message into a chat on the computer and sends it, as the user. Use the user's own words "
                    "without additions; other wording waits for a tap.", id=S, text=S),
    "new_project": d("Starts a new chat on the computer with a task for a new project. Claude Code there creates the "
                     "folder and does the work. Use the user's own words; other wording waits for a tap.", task=S),
    "answer_question": d("Answers a question a chat on the computer asks (see waiting). One answer per question, in the "
                         "same order: the exact label of an option, or the user's own words.", id=S,
                         answers={"type": "array", "items": S}),
}

LOOKS = {"panel", "approvals", "ask_again", "learned", "computer_show", "computer_stop", "cannot_do", "think_harder", "show_waiting", "projects", "project", "project_file", "chat_read", "chat_open",
         "list_times", "lists", "files", "read_file", "look", "phone_calendar", "status", "notifications", "apps",
         "waiting", "close_screen", "player", "volume", "brightness", "show_text", "show_app", "show_picture",
         "play_video", "play_music", "show_web", "research", "where_am_i", "watched", "open_link", "show_map",
         "open_app"}
PRIVATE = {"computer_do", "projects", "project", "project_file", "chat_read", "lists", "read_file", "look", "phone_calendar", "notifications", "waiting"}
ALWAYS_ASK = {"delete_file"}
SPEAKS = {"chat_write": "text", "new_project": "task", "answer_question": "answers"}
FETCHES = {"show_web", "show_picture", "play_video", "play_music", "save_link", "open_link", "computer_open"}
# Files that only hold content. Others (programs, scripts, archives) wait for a tap.
CONTENT = {"pdf", "epub", "txt", "md", "csv", "jpg", "jpeg", "png", "webp", "gif", "mp3", "m4a", "ogg", "wav", "flac",
           "mp4", "webm", "mkv", "mov"}
# Apps for watching and finding: long labels there are titles of videos and places, not buttons.
BROWSING = ("com.google.android.youtube", "com.google.android.apps.youtube.music", "com.google.android.apps.maps")
SYSTEM = ("com.android.settings", "packageinstaller", "permissioncontroller", "com.android.vending", "com.android.systemui")
NEVER = re.compile(r"bank|sparkasse|paypal|wallet|authenticator|password|bitwarden|1password|keepass|lastpass|trade|crypto|"
                   r"coinbase|binance|n26|revolut|klarna|samsung.*pay", re.I)
WEIGHTY = re.compile(r"\b(send|sende|senden|post|posten|publish|veröffentlich\w*|share|teilen|buy|kauf\w*|pay|bezahl\w*|zahlen|"
                     r"order|bestell\w*|checkout|kasse|subscribe|abonnier\w*|join|beitreten|delete|lösch\w*|remove|entfern\w*|"
                     r"install\w*|uninstall|deinstall\w*|accept|agree|akzept\w*|zustimm\w*|allow|erlaub\w*|zulassen|sign ?in|"
                     r"sign ?up|log ?in|log ?out|anmeld\w*|abmeld\w*|registrier\w*|transfer|überweis\w*|confirm|bestätig\w*|"
                     r"book|buchen|reserv\w*|call|anruf\w*|reply|antwort\w*|comment|kommentier\w*|submit|absenden|follow|folgen|"
                     r"ok|yes|ja|done|fertig|continue|weiter)\b", re.I)
SEARCH = re.compile(r"search|such|url|address|adress|find", re.I)
READING = ("list", "get", "search", "read", "query", "guide", "suggest", "download", "export")


class Guard:
    """Decides which calls run at once and which wait for a tap on the screen.

    A web page or an email can hold text written to steer Claude. So:
    - sending, changing or deleting in Gmail, Calendar and Drive always asks,
    - after reading something from outside, changing anything on the phone asks,
    - once something private was read, opening a link asks, since an address can carry it away.
    """

    def __init__(self):
        self.outside = self.private = False
        self.words = set()
        self.app, self.labels = "", {}
        self.known = set()  # addresses a web search found: they carry nothing away

    def new_question(self, text=""):
        self.outside = False  # private stays: it is still in the conversation
        self.words = words(text)

    def own_words(self, text) -> bool:
        """True if the user just said all of it, so nothing else can be hidden in it."""
        return bool(self.words) and words(text) <= self.words

    def saw(self, listing: str):
        """Remembers which app is in front and what its elements are called."""
        if listing.startswith("App: "):
            self.app = listing.split("\n")[0][5:].strip() or "unknown"
            self.labels = {int(n): "" if label.endswith(' ""') else label for n, label in re.findall(r"^(\d+) (.*)$", listing, re.M)}
            self.outside = True
            self.private = self.private or not self.app.startswith(BROWSING)

    def _screen(self, tool, args) -> bool:
        if tool == "screen_key":
            return False
        if tool in ("screen_read", "screen_scroll"):
            return False
        label = self.labels.get(int(args.get("element", -1)), "")
        self.outside = True
        if any(s in self.app for s in SYSTEM) or not label:
            return True
        if tool == "screen_type":
            return not SEARCH.search(label) or self.private and not self.own_words(str(args.get("text", "")))
        if self.app.startswith(BROWSING) and len(label.split()) > 7:
            # A title may contain any word, but "Subscribe to ..." begins with what it does.
            label = " ".join(re.sub(r'^\w+( \(\w+\))? "', "", label).split()[:1])
        return bool(args.get("long") or WEIGHTY.search(label))

    def needs_tap(self, name: str, args: dict) -> bool:
        if name in ("WebSearch", "ToolSearch"):
            self.outside = self.outside or name == "WebSearch"
            return False
        if name == "WebFetch":
            self.outside = True
            return self.private and not self._found(args.get("url"))
        if name.startswith("mcp__desk__"):
            tool = name[len("mcp__desk__"):]
            link = str(args.get("source") or args.get("url") or args.get("what") or "")
            if tool.startswith("screen_"):
                return self._screen(tool, args)
            if tool in FETCHES and "://" in link and self.private and not self._found(link) and not youtube(link) and not self._plain_search(link):
                return True
            if tool == "show_map" and self.private and not self.own_words(str(args.get("search", ""))):
                return True
            if tool in ("save_link", "send_to_computer"):
                return str(args.get("name", "")).rsplit(".", 1)[-1].lower() not in CONTENT
            if tool in SPEAKS:  # into Claude Code, which can do a lot: only what the user just said goes without a tap
                said = args.get(SPEAKS[tool]) or ""
                return not said or not self.own_words(said if isinstance(said, str) else " ".join(map(str, said)))
            asks = tool in ALWAYS_ASK or self.outside and tool not in LOOKS and not (tool == "computer_open" and re.match("https?://", link))
            if tool in PRIVATE:
                self.private = True
            if tool in ("notifications", "waiting", "projects", "project", "project_file", "chat_read"):
                self.outside = True
            return asks
        if name.startswith("mcp__"):  # Gmail, Calendar, Drive
            self.outside = self.private = True
            return not name.split("__")[-1].startswith(READING)
        return True


    def _found(self, link) -> bool:
        """A page a search found or the user allowed, or the front page of such a site: the address itself tells nobody anything."""
        same = lambda x: re.sub(r"^https?://(www\.)?|/$", "", str(x or ""))
        known = {same(k) for k in self.known}
        return bool(link) and (same(link) in known or "/" not in same(link) and same(link) in {re.split("[/?#]", k)[0] for k in known})

    def _plain_search(self, link) -> bool:
        """A search on YouTube or Google with only words the user said."""
        u = urlsplit(link)
        return u.scheme == "https" and u.netloc in ("www.youtube.com", "www.google.com") and not u.fragment and \
            u.path in ("/results", "/search") and all(k in ("search_query", "q") and self.own_words(v) for k, v in parse_qsl(u.query))


def words(text: str) -> set:
    return set(re.findall(r"\w+", unquote_plus(text).lower()))


def youtube(link: str) -> bool:
    return bool(re.fullmatch(r"https://(www\.|m\.)?(youtube\.com/watch\?v=|youtu\.be/)[\w-]{11}", link))


def in_words(name: str, args: dict) -> tuple[str, str]:
    """What the screen asks before a call runs."""
    parts = name.split("__")
    where = parts[1].replace("claude_ai_", "").replace("_", " ") if len(parts) == 3 else ""
    title = parts[-1].replace("_", " ").capitalize()
    if where and where != "desk":
        title = f"{where}: {title.lower()}"
    lines = []
    for k, v in args.items():
        v = v if isinstance(v, str) else __import__("json").dumps(v, ensure_ascii=False)
        lines.append(f"{k.replace('_', ' ')}: {v}")
    return title, "\n".join(lines)[:1500]
