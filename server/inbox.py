"""What is waiting for you: Claude Code sessions, finished research, and Claude's own questions.

Claude Code reports by itself through its hooks (tools/connect_claude_code.py). Sessions in the cloud and in the
Claude app reach the phone as notifications of the Claude app, which the app adds on its side.
"""
import asyncio
import hashlib
import re
import time
from pathlib import PurePath

ASKS = {"permission_prompt": "needs your permission", "elicitation_dialog": "has a question",
        "elicitation_url_dialog": "has a question", "agent_needs_input": "needs your input",
        "idle_prompt": "is waiting for you"}
KEEP = 3 * 24 * 3600


def folder_of(e):
    return PurePath(str(e.get("cwd") or "").replace("\\", "/")).name or "Claude Code"


class Inbox:
    def __init__(self, changed=lambda: None):
        self.items, self.changed, self.open = {}, changed, {}
        self.permits: dict[str, dict] = {}  # session -> the permission request that the phone shows

    def put(self, id, kind, title, text, urgent=False, **more):
        self.items[id] = {"id": id, "kind": kind, "title": title[:80], "text": " ".join(text.split())[:300],
                          "urgent": urgent, "at": int(time.time()), "full": text.strip()[:6000], **more}
        self.changed()

    async def question(self, e: dict, gone=lambda: False, title=""):
        """A chat on the computer asks something. Waits for the answer from the phone; None if it was answered there."""
        asked = (e.get("tool_input") or {}).get("questions") or []
        if not asked or not e.get("session_id"):
            return None
        id = "question:" + str(e["session_id"])[:64]
        self.drop("session:" + str(e["session_id"])[:64])
        if id in self.open:
            self.open[id].cancel()
        f = self.open[id] = asyncio.get_running_loop().create_future()
        self.put(id, "question", title or folder_of(e), asked[0]["question"], urgent=True, questions=[
            {"question": q["question"], "many": bool(q.get("multiSelect")),
             "options": [{"label": o["label"], "about": o.get("description", "")[:200]} for o in q.get("options", [])]}
            for q in asked])
        try:
            while not gone():
                done, _ = await asyncio.wait({f}, timeout=1)
                if done:
                    return None if f.cancelled() else f.result()
            return None
        finally:
            if self.open.get(id) is f:
                del self.open[id]
                self.drop(id)

    def answer(self, id, answers) -> bool:
        f, item = self.open.get(id), self.items.get(id)
        if not f or f.done() or not item:
            return False
        answers = [str(a).strip()[:2000] for a in answers or []]
        if len(answers) != len(item["questions"]) or not all(answers):
            raise RuntimeError(f"There are {len(item['questions'])} questions, and each needs one answer.")
        f.set_result({q["question"]: a for q, a in zip(item["questions"], answers)})
        return True

    def drop(self, id):
        if (f := self.open.get(id)) and not f.done():
            f.cancel()
        if self.items.pop(id, None):
            self.changed()

    def list(self):
        old = time.time() - KEEP
        self.items = {k: v for k, v in self.items.items() if v["at"] > old}
        return sorted(self.items.values(), key=lambda i: (not i["urgent"], -i["at"]))

    def app_note(self, n: dict, chats=()):
        """A notification of the Claude app on this computer: the way to hear of project threads in the cloud, which run no
        hooks. A chat of this computer is left to its hooks if they have reported it."""
        lines = [" ".join(str(l).split()) for l in n.get("lines") or [] if str(l).strip()]
        if not lines or "Claude finished the response" in lines:
            return
        m = re.match("Claude is waiting for you \u00b7 (.+) \u00b7 [\u201c\"](.+?)[\u201d\"]?$", lines[0])
        where, name, text = m[1] if m else "", m[2] if m else lines[0], " ".join(lines[1:]) or "needs you"
        begin = name.rstrip("\u2026. ")
        chat = next((c for c in chats if c["code"] and (c["title"] == name or name.endswith("\u2026") and c["title"].startswith(begin))), None)
        if chat:
            sid = chat["code"][:64]
            if sid in self.permits or "question:" + sid in self.items or "session:" + sid in self.items:
                return
            return self.put("session:" + sid, "session", name, text, urgent=True, toast=n.get("id"))
        project = where.rsplit("/", 1)[-1] if where and where != "Claude Code" else ""
        id = "cloud:" + hashlib.sha256((where + name).encode()).hexdigest()[:20]
        self.put(id, "session", f"{project or name} needs you", f"{name}: {text}" if project else text, urgent=True, app=n.get("app"), toast=n.get("id"))

    def app_note_gone(self, toast):
        for id in [k for k, v in self.items.items() if v.get("toast") == toast]:
            self.drop(id)

    def hook(self, e: dict):
        """An event from a Claude Code hook."""
        event, sid = e.get("hook_event_name"), str(e.get("session_id", ""))[:64]
        if not sid:
            return
        id, folder = "session:" + sid, folder_of(e)
        if p := self.permits.get(sid):
            if event == "Notification":
                return  # the card on the phone says it already
            if event != "PostToolUse" or e.get("tool_name") == p["tool_name"] and e.get("tool_input") == p["tool_input"]:
                p["over"] = True  # answered on the computer
        if "question:" + sid in self.items:
            if event == "Notification":
                return  # that is this very question
            if event != "PostToolUse" or e.get("tool_name") == "AskUserQuestion":
                self.drop("question:" + sid)
        if event == "Notification" and e.get("notification_type") in ASKS:
            kind = e["notification_type"]
            if kind == "idle_prompt" and id in self.items:
                return  # what it said last is more useful than "is waiting"
            self.put(id, "session", folder, e.get("message") or ASKS[kind], urgent=kind != "idle_prompt")
        elif event == "Stop" and not e.get("stop_hook_active"):
            said = str(e.get("last_assistant_message") or "Finished, your turn").strip()
            asks = said.rstrip(" *_`)").endswith("?")
            self.put(id, "session", folder, said.split("\n\n")[-1] if asks else said, urgent=asks, full=said[:6000])
        elif event in ("UserPromptSubmit", "SessionEnd") or event == "PostToolUse" and id in self.items:
            self.drop(id)
