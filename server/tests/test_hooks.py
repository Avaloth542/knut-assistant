import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location("connect", Path(__file__).resolve().parents[2] / "tools" / "connect_claude_code.py")
connect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connect)


def test_other_hooks_stay():
    mine = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "sync.sh"}]}]}}
    before = json.dumps(mine)
    twice = connect.with_ours(connect.with_ours(json.loads(before)))
    assert [len(twice["hooks"][e]) for e in (*connect.EVENTS, "PermissionRequest")] == [1, 2, 1, 1, 1, 2]
    assert twice["hooks"]["PermissionRequest"][0]["matcher"] == "AskUserQuestion"
    assert json.dumps(connect.without(twice)) == before
