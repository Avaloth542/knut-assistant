"""The Claude Code chats and projects on this computer: reading them, opening them, writing into them.

Chats are read with the Claude Agent SDK, opened with the Claude app's own links, and written into the way you would do
it: the words go into the text field of the open chat (type_in_claude.ps1). It never touches permission requests."""
import asyncio
import ctypes
import datetime as dt
import glob
import json
import os
import re
import subprocess
import time
from pathlib import Path

HOME = Path.home()
PROJECTS = HOME / "Projects"
MEMORY = HOME / ".claude" / "memory"
QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
TYPE = Path(__file__).with_name("type_in_claude.ps1")
STATES = {"busy": "working", "idle": "idle", "waiting": "waits for the user"}


def _records():
    """What the Claude app keeps about each chat. Its folder looks different from inside the app and from outside."""
    local = os.environ.get("LOCALAPPDATA", "")
    seen = {}
    for base in (f"{local}/Claude-Data/*", f"{local}/Packages/Claude_*/LocalCache/Local/Claude-Data/*",
                 f"{local}/Packages/Claude_*/LocalCache/Roaming/Claude", f"{os.environ.get('APPDATA', '')}/Claude"):
        for f in glob.glob(f"{base}/claude-code-sessions/*/*/local_*.json"):
            try:
                d = json.loads(Path(f).read_text("utf-8"))
                seen.setdefault(d["sessionId"], d)
            except (OSError, ValueError, KeyError):
                continue
    return seen.values()


def _live():
    out = {}
    for f in (HOME / ".claude" / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text("utf-8"))
            out[d["sessionId"]] = d.get("status", "")
        except (OSError, ValueError, KeyError):
            continue
    return out


def open_title() -> str:
    """The title of the chat that the Claude app shows, or nothing."""
    if os.name != "nt":
        return ""
    found, user = [], ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(h, _):
        if user.IsWindowVisible(ctypes.c_void_p(h)):
            b = ctypes.create_unicode_buffer(300)
            user.GetWindowTextW(ctypes.c_void_p(h), b, 300)
            if m := re.fullmatch(r"(.+) [-\u2013\u2014] Claude", b.value):
                found.append(m[1])
        return True
    user.EnumWindows(each, None)
    return found[0] if found else ""


def ago(ms) -> str:
    return dt.datetime.fromtimestamp((ms or 0) / 1000).strftime("%Y-%m-%d %H:%M")


def chats() -> list[dict]:
    live, shown, out = _live(), open_title(), []
    for d in _records():
        out.append({"id": d["sessionId"], "code": d.get("cliSessionId") or "", "title": d.get("title") or "Untitled",
                    "folder": d.get("cwd") or "", "last": d.get("lastActivityAt") or 0,
                    "state": STATES.get(live.get(d.get("cliSessionId")), "closed" if d.get("cliSessionId") not in live else "open"),
                    "archived": bool(d.get("isArchived")), "on_screen": bool(shown) and shown == d.get("title")})
    return sorted(out, key=lambda c: (c["archived"], -c["last"]))


def find(id) -> dict:
    id = re.sub("^(session|question):", "", id)
    for c in chats():
        if id and id in (c["id"], c["code"]):
            return c
    raise RuntimeError("There is no chat with this id. Use the ids from the projects tool.")


def _texts(chat, last=12, search="") -> list[str]:
    from claude_agent_sdk import get_session_messages
    out = []
    for m in get_session_messages(chat["code"]) if chat["code"] else []:
        if m.parent_tool_use_id:
            continue
        content = (m.message or {}).get("content", "")
        parts = [content] if isinstance(content, str) else [b.get("text", "") for b in content if b.get("type") == "text"]
        text = re.sub(r"<(system-reminder|task-notification)\b.*?</\1[^>]*>", "", "\n".join(parts), flags=re.S).strip()
        if text and "[SYSTEM NOTIFICATION" not in text and not text.startswith("This session is being continued"):
            out.append(("User: " if m.type == "user" else "Claude: ") + text)
    if search:
        out = [t for t in out if all(w in t.lower() for w in search.lower().split())]
    return out[-last:]


def _git(folder, *args) -> str:
    try:
        r = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, timeout=10, **QUIET)
        return r.stdout.decode("utf-8", "replace").strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def folders() -> dict[str, Path]:
    return {p.name: p for p in sorted(PROJECTS.iterdir()) if p.is_dir() and p.name[0] not in "._"} if PROJECTS.exists() else {}


def _folder(name) -> Path:
    p = folders().get(name)
    if not p:
        raise RuntimeError("There is no project with this name. Use the names from the projects tool.")
    return p


def overview() -> str:
    index = MEMORY / "MEMORY.md"
    return json.dumps({
        "projects": list(folders()),
        "chats, newest first": [{k: v for k, v in {
            "id": c["id"], "title": c["title"], "project": Path(c["folder"].replace("\\", "/")).name[:60], "state": c["state"],
            "last used": ago(c["last"]), "archived": c["archived"], "open on the computer now": c["on_screen"]}.items() if v} for c in chats()[:40]],
        "notes about the projects": index.read_text("utf-8")[:14000] if index.exists() else ""}, ensure_ascii=False)


def project(name) -> str:
    p, out = _folder(name), []
    for c in [c for c in chats() if Path(c["folder"]) == p][:3]:
        said = _texts(c, 3)
        out.append(f"## Chat \"{c['title']}\" ({c['id']}, {c['state']}, last used {ago(c['last'])})\n" + "\n\n".join(t[:2500] for t in said))
    for f in sorted(MEMORY.glob("*.md")) if MEMORY.exists() else []:
        if f.name != "MEMORY.md" and name.lower() in (text := f.read_text("utf-8")).lower() and \
                re.sub(r"\W|_", "", name.lower()) in re.sub(r"\W|_", "", f.stem.lower()):
            out.append(f"## Note {f.stem}\n{text[:6000]}")
    out.append("## Last changes\n" + (_git(p, "log", "-10", "--date=short", "--format=%ad %s") or "none"))
    if changed := _git(p, "status", "--short"):
        out.append("## Not committed yet\n" + changed[:1000])
    for f in ("HANDOFF.md", "README.md"):
        if (p / f).exists():
            out.append(f"## {f}\n" + (p / f).read_text("utf-8", "replace")[:7000])
    return "\n\n".join(out)


def read_file(name, path="") -> str:
    """Only files that are in git: keys, sign-ins and personal data are kept out of it."""
    p = _folder(name)
    tracked = _git(p, "ls-files").splitlines()
    if not path:
        return "\n".join(tracked)[:20000] or "No files in git."
    path = path.replace("\\", "/")
    if path not in tracked or not (f := (p / path)).resolve().is_relative_to(p.resolve()):
        raise RuntimeError("This file is not part of the project's git repository.")
    raw = f.read_bytes()[:60000]
    if b"\0" in raw:
        raise RuntimeError("This is not a text file.")
    return raw.decode("utf-8", "replace")


def read_chat(id, search="") -> str:
    c = find(id)
    said = _texts(c, 30 if search else 12, search)
    return f"{c['title']} ({c['state']})\n\n" + ("\n\n".join(t[:4000] for t in said)[-40000:] or "Nothing found.")


class Hand:
    """Opens chats in the Claude app and writes into them. One at a time."""

    def __init__(self):
        self.lock = asyncio.Lock()

    async def _run(self, **job):
        async with self.lock:
            p = await asyncio.create_subprocess_exec(
                "powershell.exe", "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(TYPE),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=None if os.environ.get("DESK_DEBUG") else asyncio.subprocess.DEVNULL, **QUIET)
            try:
                out, _ = await asyncio.wait_for(p.communicate(json.dumps(job).encode("ascii")), 45)
            except asyncio.TimeoutError:
                p.kill()
                raise RuntimeError("The Claude app on the computer did not react in time.")
        said = out.decode("ascii", "replace").strip().splitlines()
        if not said or said[-1] != "ok":
            raise RuntimeError(WHY.get(said[-1] if said else "", "The Claude app on the computer did not react."))

    async def open(self, id):
        c = await asyncio.to_thread(find, id)
        await self._run(link=link(c), title=c["title"], text="", send=False)
        return c

    async def write(self, id, text, send=True):
        if not text.strip():
            raise RuntimeError("There is no text.")
        c = await asyncio.to_thread(find, id)
        if c["archived"]:
            raise RuntimeError("This chat is archived. The user can bring it back in the Claude app, or start a new one.")
        if c["state"] == STATES["waiting"]:
            raise RuntimeError("This chat waits for an answer or a permission. That comes first.")
        await self._run(link=link(c), title=c["title"], text=text.strip()[:6000], send=send)
        return c

    async def new_chat(self, task, send=True):
        """A chat without a folder: Claude makes the project's folder itself, by the rules in the user's CLAUDE.md. A folder
        made here would bring up the question whether it is trusted, which only the user should answer."""
        if not task.strip():
            raise RuntimeError("There is no task.")
        await self._run(link="claude://code/new", title="", text=task.strip()[:6000], send=send)


WHY = {
    "locked": "The computer is locked, so nothing can be opened there.",
    "no window": "The Claude app on the computer did not open.",
    "other chat": "The Claude app did not switch to that chat.",
    "no field": "The chat is open on the computer, but its text field cannot be used right now. Something there may wait for the user.",
    "draft": "There is unfinished text in that chat's text field. It was left alone.",
    "focus": "The user is busy with something else on the computer, so nothing was written.",
    "not typed": "The text did not arrive in the chat. Nothing was sent.",
    "not sent": "The text is in the chat's text field, but it was not sent.",
}


def link(c):
    return "claude://claude.ai/epitaxy/" + c["id"]
