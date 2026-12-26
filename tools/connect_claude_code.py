"""Lets Claude Code on this computer tell the phone when a session waits for you.

Adds seven hooks to ~/.claude/settings.json (a copy of the file is kept in data/) and stores a key only for them in
~/.knut/hook-key. Computers without that file skip the hooks silently.
The sixth concerns questions with choices, the seventh permission requests: the phone shows them too, and the first answer
counts. A permission is given once or denied, only by a tap on the phone; without one, the computer's own prompt decides.

python tools/connect_claude_code.py          show what would change
python tools/connect_claude_code.py --apply  change it
python tools/connect_claude_code.py --remove take it out again
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import config

FILE = Path.home() / ".claude" / "settings.json"
MARK = "127.0.0.1:10480/"
COMMAND = ('K=$(cat "$HOME/.knut/hook-key" 2>/dev/null) && curl -s -m 3 -o /dev/null -H "Authorization: Bearer $K" '
           f'--data-binary @- http://{MARK}hook || true')
QUESTION = ('K=$(cat "$HOME/.knut/hook-key" 2>/dev/null) && curl -s --connect-timeout 1 -m 3500 -H "Authorization: Bearer $K" '
            f'--data-binary @- http://{MARK}question || true')
PERMISSION = ('K=$(cat "$HOME/.knut/hook-key" 2>/dev/null) && curl -s --connect-timeout 1 -m 620 -H "Authorization: Bearer $K" '
              f'--data-binary @- http://{MARK}permission || true')
EVENTS = ("Notification", "Stop", "UserPromptSubmit", "PostToolUse", "SessionEnd")


def without(settings):
    hooks = settings.get("hooks", {})
    for event in list(hooks):
        hooks[event] = [g for g in hooks[event] if not any(MARK in h.get("command", "") for h in g.get("hooks", []))]
        if not hooks[event]:
            del hooks[event]
    return settings


def with_ours(settings):
    settings = without(settings)
    for event in EVENTS:
        settings.setdefault("hooks", {}).setdefault(event, []).append(
            {"hooks": [{"type": "command", "command": COMMAND, "async": True, "timeout": 5}]})
    settings["hooks"].setdefault("PermissionRequest", []).append(
        {"matcher": "AskUserQuestion", "hooks": [{"type": "command", "command": QUESTION, "timeout": 3600}]})
    settings["hooks"]["PermissionRequest"].append(
        {"matcher": "*", "hooks": [{"type": "command", "command": PERMISSION, "timeout": 630}]})
    return settings


def remember_key(key):
    if key:
        config.HOOK_KEY.parent.mkdir(exist_ok=True)
        config.HOOK_KEY.write_text(config.hook_key(key), "utf-8")
    else:
        config.HOOK_KEY.unlink(missing_ok=True)


def main():
    old = FILE.read_text("utf-8") if FILE.exists() else "{}"
    remove = "--remove" in sys.argv
    new = json.dumps((without if remove else with_ours)(json.loads(old)), indent=2, ensure_ascii=False) + "\n"
    if not remove and "--apply" not in sys.argv:
        print("Would add to", FILE, "for", ", ".join(EVENTS) + ":\n ", COMMAND, "\nand for questions (PermissionRequest, only AskUserQuestion):\n ", QUESTION, "\nand for permissions (PermissionRequest):\n ", PERMISSION)
        return
    config.DATA.mkdir(exist_ok=True)
    (config.DATA / f"settings-{time.strftime('%Y%m%d-%H%M%S')}.json").write_text(old, "utf-8")
    FILE.write_text(new, "utf-8")
    remember_key(None if remove else config.load().key)
    print("done")


if __name__ == "__main__":
    main()
