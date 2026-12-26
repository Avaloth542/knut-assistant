"""Permission requests of Claude Code on this computer, written out for the card on the phone."""
import json
import unicodedata

ELSEWHERE = ("AskUserQuestion", "ExitPlanMode")  # a question has its own cards; a plan is too long for one tap
SHORTEN = ("content", "new_string", "old_string", "new_source", "edits", "description", "prompt")
WHOLE = 5000


def _seen(text: str) -> str:
    """Invisible characters could make a command look like another one."""
    return "".join(c if c in "\n\t" or unicodedata.category(c) not in ("Cc", "Cf", "Zl", "Zp") else f"<U+{ord(c):04X}>" for c in text.replace("\r\n", "\n"))


def describe(e: dict):
    """(title, detail) or None if it cannot be shown completely. Then only the computer asks."""
    name, given = str(e.get("tool_name") or ""), e.get("tool_input")
    if not name or name in ELSEWHERE or not isinstance(given, dict):
        return None
    lines = []
    for k, v in given.items():
        v = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        if k in SHORTEN and len(v) > 700:
            v = v[:700] + f"\n[... {len(v) - 700} more characters, see the computer]"
        lines.append(_seen(v) if k == "command" else f"{_seen(k)}: {_seen(v)}")
    detail = "\n\n".join(lines)
    if len(detail) > WHOLE:
        return None
    if len(rows := detail.splitlines()) > 9:
        detail = f"({len(rows)} lines, scroll to see all)\n\n" + detail
    folder = str(e.get("cwd") or "").replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or "Claude Code"
    return f"{_seen(folder)[:40]}: {_seen(name)[:70]}", detail + ("\n\nin " + _seen(str(e["cwd"])) if e.get("cwd") else "")
