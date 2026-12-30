"""P444 (G7.0): Claude Code ends a hook at the limit hooks/hooks.json names. At 5 seconds a slow Windows computer lost a
typed `ok A1`: the hook was ended before it had recorded the answer. The limit is there for a hook that hangs, and Pit
Board's own limits (P353's for the input, the locks' for another Pit Board command) end every wait of its own long before.
"""
import json
import os

import pytest

from pitboard import cli, lane, store
from test_g10_3_p353_status_and_the_hooks_never_wait_for_ever_for_their_input import EVENTS, SID, Call, home  # noqa: F401
from test_g10_5_p191_the_status_line_on_windows import installed, world  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SECONDS = 30


def test_G7_0_P444_each_hook_has_thirty_seconds():
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        h = json.load(f)["hooks"]
    got = {q["command"].split('launch.py" hook ', 1)[1].split(";")[0]: q["timeout"]
           for groups in h.values() for g in groups for q in g["hooks"]}
    assert got == dict.fromkeys(EVENTS, SECONDS)
    assert cli.INPUT_LIMIT_SECONDS + 5 * store.LOCK_WAIT_HOOK < SECONDS / 2      # its own waits, one after the other


@pytest.mark.parametrize("held", [("map",), ("lane",), ("map", "lane")], ids=" and ".join)
def test_G7_0_P444_a_hook_ends_by_itself_while_what_it_waits_for_is_held(home, held):  # noqa: F811
    """Another Pit Board command holds what a hook waits for, and never lets go: each hook ends by itself, exit 0."""
    given = dict(session_id=SID, cwd=str(home["pb"]), session_name="api-server", source="startup", prompt="ok A1",
                 stop_hook_active=False, reason="other", tool_name="CronCreate", tool_input={})
    locks = {"map": store.LaneLock(None, timeout=3, path=lane.map_lock_path()), "lane": store.LaneLock("api-server", timeout=3)}
    with locks[held[0]], locks[held[-1]] if len(held) > 1 else open(os.devnull):
        calls = {e: Call(home, "hook", e).say(json.dumps(given).encode()) for e in EVENTS}
        ends = {e: c.end() for e, c in calls.items()}
    assert {e: end and (end[0], end[2]) for e, end in ends.items()} == dict.fromkeys(EVENTS, (0, b""))
