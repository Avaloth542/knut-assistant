import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parents[2] / "tools"))
from phone import ends, unexpected  # noqa: E402

INFO = """ACTIVITY MANAGER PROCESS EXIT INFO (dumpsys activity exit-info)
  package: app.knut
    Historical Process Exit for uid=10336
        ApplicationExitInfo #0:
          timestamp=2026-12-26 11:08:44.916 pid=16128 realUid=99031 packageUid=10336 definingUid=10267 user=0
          process=com.google.android.webview:sandboxed_process0:org.chromium.content.app.SandboxedProcessService0:0 reason=13 (OTHER KILLS BY SYSTEM) subreason=17 (ISOLATED NOT NEEDED) status=0
          importance=100 pss=0.00 rss=0.00 description=isolated not needed state=empty trace=null
        ApplicationExitInfo #1:
          timestamp=2026-12-26 11:08:43.000 pid=2514 realUid=10336 packageUid=10336 definingUid=10336 user=0
          process=app.knut reason=5 (APP CRASH(NATIVE)) subreason=0 (UNKNOWN) status=11
          importance=100 pss=0.00 rss=0.00 description=crash state=empty trace=null
        ApplicationExitInfo #2:
          timestamp=2026-12-26 11:08:42.000 pid=2600 realUid=99030 packageUid=10336 definingUid=10267 user=0
          process=com.google.android.webview:sandboxed_process0:org.chromium.content.app.SandboxedProcessService0:0 reason=3 (LOW_MEMORY) subreason=0 (UNKNOWN) status=0
"""


def test_only_an_unneeded_helper_may_end():
    got = ends(INFO)
    assert [e["pid"] for e in got] == [16128, 2514, 2600]
    assert [unexpected(e) for e in got] == [False, True, True]
    assert ends("") == []
    helper = {"process": "web:sandboxed_process0", "reason": "EXIT_SELF", "sub": "UNKNOWN"}
    assert not unexpected({**helper, "line": "reason=1 (EXIT_SELF) subreason=0 (UNKNOWN) status=0"})
    assert unexpected({**helper, "line": "reason=1 (EXIT_SELF) subreason=0 (UNKNOWN) status=5"})
    assert unexpected({**helper, "process": "app.knut", "line": "status=0"})
