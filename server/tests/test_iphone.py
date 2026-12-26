"""What is different when the phone is an iPhone."""
import asyncio

from brain import IPHONE_STYLE, Brain, Memory
from config import Config
from tools import NOT_ON_IPHONE, ON_IPHONE, PHONE, phone_tools


class Phone:
    pass


def brain(tmp_path):
    return Brain(Config(key="k"), Phone(), env={}, memory=Memory(tmp_path / "m"))


def test_tools_an_iphone_cannot_have_are_not_offered():
    assert phone_tools() is PHONE and NOT_ON_IPHONE | set(ON_IPHONE) <= set(PHONE)
    ios = phone_tools("ios")
    assert set(ios) == set(PHONE) - NOT_ON_IPHONE
    for name in ON_IPHONE:  # only the description differs, the page is the same
        assert ios[name][1] == PHONE[name][1] and ios[name][0] != PHONE[name][0]


def test_claude_is_told_only_on_an_iphone(tmp_path):
    b = brain(tmp_path)
    assert IPHONE_STYLE not in b._options().system_prompt
    b.platform = "ios"
    assert IPHONE_STYLE in b._options().system_prompt


def test_another_kind_of_phone_starts_a_new_conversation(tmp_path):
    async def go():
        b = brain(tmp_path)
        b.task = old = asyncio.create_task(asyncio.sleep(60))
        await b.use("")
        assert not old.done()
        await b.use("ios")
        assert old.cancelled() and b.platform == "ios"
    asyncio.run(go())
