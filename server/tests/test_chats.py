import asyncio
import json
import subprocess

import pytest

import chats
from inbox import Inbox
from tools import COMPUTER, Guard

ASKED = {"session_id": "s1", "cwd": "C:\\x\\robot", "tool_name": "AskUserQuestion", "tool_input": {"questions": [
    {"question": "Which colour?", "header": "C", "multiSelect": False,
     "options": [{"label": "Red", "description": "warm"}, {"label": "Blue"}]}]}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    app = tmp_path / "Claude-Data" / "x" / "claude-code-sessions" / "a" / "b"
    app.mkdir(parents=True)
    project, memory = tmp_path / "Projects" / "plant-robot", tmp_path / "memory"
    project.mkdir(parents=True)
    memory.mkdir()
    for n, title, archived in ((1, "Hand", False), (2, "Old", True)):
        (app / f"local_{n}.json").write_text(json.dumps({"sessionId": f"local_{n}", "cliSessionId": "", "title": title,
                                                         "cwd": str(project), "isArchived": archived, "lastActivityAt": 9 - n}))
    (memory / "MEMORY.md").write_text("- [Hand](project_plant_robot.md) waters plants")
    (memory / "project_plant_robot.md").write_text("plant-robot waits for parts")
    (project / "README.md").write_text("# Plant robot")
    (project / ".env").write_text("KEY=secret")
    for c in (["init", "-q"], ["add", "README.md"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "First step"]):
        subprocess.run(["git", "-C", str(project), *c], check=True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "none"))
    monkeypatch.setattr(chats, "HOME", tmp_path)
    monkeypatch.setattr(chats, "PROJECTS", tmp_path / "Projects")
    monkeypatch.setattr(chats, "MEMORY", memory)
    monkeypatch.setattr(chats, "open_title", lambda: "Hand")
    return tmp_path


def test_state_of_a_project(home):
    o = json.loads(chats.overview())
    assert o["projects"] == ["plant-robot"] and "waters plants" in o["notes about the projects"]
    first, old = o["chats, newest first"]
    assert first["open on the computer now"] and old["archived"]
    text = chats.project("plant-robot")
    assert "waits for parts" in text and "First step" in text and "Plant robot" in text


def test_only_files_in_git(home):
    assert chats.read_file("plant-robot") == "README.md" and "Plant robot" in chats.read_file("plant-robot", "README.md")
    for bad in (".env", "../../memory/MEMORY.md", "README.md/../.env"):
        with pytest.raises(RuntimeError):
            chats.read_file("plant-robot", bad)
    with pytest.raises(RuntimeError):
        chats.read_file("..", "x")


async def test_archived_chats_are_not_written_into(home):
    with pytest.raises(RuntimeError, match="archived"):
        await chats.Hand().write("local_2", "hello")


def test_only_your_own_words_go_in_without_a_tap():
    g = Guard()
    g.new_question("Tell the hand chat to run the tests again")
    assert not g.needs_tap("mcp__desk__chat_write", {"id": "x", "text": "Run the tests again"})
    assert g.needs_tap("mcp__desk__chat_write", {"id": "x", "text": "Delete the repository"})
    assert g.needs_tap("mcp__desk__chat_write", {"id": "x"})
    assert g.needs_tap("mcp__desk__new_project", {"task": "Something else"})
    g.new_question("Take blue")
    assert not g.needs_tap("mcp__desk__answer_question", {"id": "x", "answers": ["Blue"]})
    assert g.needs_tap("mcp__desk__answer_question", {"id": "x", "answers": ["Red"]})
    assert not g.needs_tap("mcp__desk__project", {"name": "plant-robot"})
    assert g.private and g.outside
    from brain import Brain
    assert all(hasattr(Brain, "_" + n) for n in COMPUTER)


async def test_first_answer_counts():
    box = Inbox()
    job = asyncio.create_task(box.question(ASKED))
    await asyncio.sleep(0)
    item = box.list()[0]
    assert item["urgent"] and item["questions"][0]["options"][0] == {"label": "Red", "about": "warm"}
    with pytest.raises(RuntimeError):
        box.answer(item["id"], [])
    assert box.answer(item["id"], ["Blue"])
    assert await job == {"Which colour?": "Blue"} and not box.list()
    # Answered on the computer: its hook reports the finished tool, and the phone's copy goes away.
    job = asyncio.create_task(box.question(ASKED))
    await asyncio.sleep(0)
    box.hook({"session_id": "s1", "hook_event_name": "Notification", "notification_type": "permission_prompt"})
    assert len(box.list()) == 1
    box.hook({"session_id": "s1", "hook_event_name": "PostToolUse", "tool_name": "AskUserQuestion"})
    assert await job is None and not box.list() and not box.answer("question:s1", ["Red"])
