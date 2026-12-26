import asyncio

import pytest

import brain
from brain import Brain, Memory
from config import Config


class Desk:
    def __init__(self): self.said = []
    def say(self, text): self.said.append(text)


@pytest.fixture
async def b(tmp_path, monkeypatch):
    monkeypatch.setattr(brain, "LOOK", .05)
    b = Brain(Config(key="k"), Desk(), memory=Memory(tmp_path / "m"))

    async def forever(): await asyncio.sleep(60)

    def warm(): b.inbox, b.task = asyncio.Queue(), asyncio.create_task(forever())
    b.warm = warm
    yield b
    b.task and b.task.cancel()


async def test_without_internet_it_says_so_at_once(b, monkeypatch):
    async def no(): return False
    monkeypatch.setattr(brain, "online", no)
    words = await asyncio.wait_for(b.ask("Wie hoch ist der Eiffelturm?", "de"), 5)
    assert "kein Internet" in words and b.desk.said == [words]


async def test_a_short_gap_does_not_end_an_answer(b, monkeypatch):
    looks = []

    async def gap():
        looks.append(1)
        if len(looks) == 4:
            b.inbox.get_nowait()[3].set_result(("Fertig.", None))
        return len(looks) != 2
    monkeypatch.setattr(brain, "online", gap)
    assert await asyncio.wait_for(b.ask("Wie hoch ist der Eiffelturm?", "de"), 5) == "Fertig."


async def test_the_first_question_after_a_sleep(b, monkeypatch):
    """The old Claude Code is dead and the network not there yet: it waits, starts anew and tries once more, without a word about it."""
    looks, starts, warm = [], [], b.warm

    async def later():
        looks.append(1)
        return len(looks) > 2

    def start():
        if b.task and not b.task.done():
            return
        warm()
        starts.append(1)

        async def reply(n=len(starts)):
            f = (await b.inbox.get())[3]
            f.set_result(("", "error") if n == 2 else ("Fertig.", None))
        b.reply = asyncio.create_task(reply())
    monkeypatch.setattr(brain, "online", later)
    b.warm = start
    b.warm()
    b.reply.cancel()
    b.slept = True
    assert await asyncio.wait_for(b.ask("Wie hoch ist der Eiffelturm?", "de"), 5) == "Fertig."
    assert len(looks) >= 3 and len(starts) == 3 and not b.slept and not b.desk.said
