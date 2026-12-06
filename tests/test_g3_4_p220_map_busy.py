"""P220 (G3.4): a busy lane map is never silent, at session start or on a prompt.

Read in the code 2026-12-06, not seen on a machine: the hooks take the lane map's lock to name a session's lane (at
session start always, on a prompt when the map holds no row for the session yet) and wait LOCK_WAIT_HOOK for it. A map
that cannot be read is said (P103); a map whose lock is still held after the wait was not: the hook ended with
nothing. At session start the session got no reminder and nothing said why; on a session's first prompt the
operator's typed ok, no or pb line was neither recorded nor said not recorded. These tests hold the map's lock past
the hooks' real wait (no wait is shortened) and read what the hook says and what the lane recorded.
"""
import io
import json

import pytest

from pitboard import cli, lane as L, store

SIDS = [f"00000000-0000-4000-8000-00000000022{n}" for n in range(1, 4)]
NAME = "Map Busy"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin or "")
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def hook(event, sid, **more):
    obj = dict({"session_id": sid, "hook_event_name": event, "source": "startup", "cwd": "/home/user/project",
                "session_title": NAME}, **more)
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert code == 0 and err == "", (code, err)
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def a_lane_with_one_open_ask():
    """A lane of one session, A1 open in it; the lane's key."""
    hook("session-start", SIDS[0])
    key = L.read_map()[SIDS[0]]["lane"]
    assert run("add", "--lane", key, "--title", "Merge now?", "--suggested", "yes")[0] == 0
    return key


def a1(key):
    return next(a for a in store.read_state(key)["asks"] if a["ask"] == "A1")


@pytest.mark.parametrize("prompt", ["ok A1", "no A1", "pb ok A1"])
def test_G3_4_P220_a_busy_lane_map_is_never_silent_at_session_start_or_on_a_prompt(home, prompt):
    key = a_lane_with_one_open_ask()
    assert SIDS[1] not in L.read_map()                     # this session's first prompt: the map holds no row for it
    with store.LaneLock(None, timeout=0, path=L.map_lock_path()):     # held past the hook's own wait
        said = hook("user-prompt-submit", SIDS[1], prompt=prompt)
    recorded = a1(key)["status"] != "open"
    faults = []
    if not recorded and ("not recorded" not in said or "lane map" not in said):
        faults.append(f"{prompt!r} on a first prompt: neither recorded nor said not recorded: {said!r}")
    if not recorded and "again" not in said:
        faults.append(f"{prompt!r} said not recorded with no next step: {said!r}")
    assert not faults, "\n".join(faults)


def test_G3_4_P220_a_session_start_with_the_lane_map_busy_says_why_it_shows_no_reminder(home):
    a_lane_with_one_open_ask()
    with store.LaneLock(None, timeout=0, path=L.map_lock_path()):
        said = hook("session-start", SIDS[2])
    assert said, "a session start with the lane map busy said nothing"
    assert "lane map" in said and "reminder" in said, said


def test_G3_4_P220_after_a_busy_session_start_the_first_prompt_gives_the_reminder_once(home):
    """What the busy session start says will happen, happens: with the map free again, the session's next message names
    the lane and gives the reminder, and the message after it does not give it again."""
    key = a_lane_with_one_open_ask()
    with store.LaneLock(None, timeout=0, path=L.map_lock_path()):
        assert "next message names the lane" in hook("session-start", SIDS[2])
    first = f'Pit Board: you are lane "{NAME}" (key {key})'
    said = hook("user-prompt-submit", SIDS[2], prompt="What is next?")
    assert said.count(first) == 1, said
    assert "A1" in said, said                                         # the reminder, with the lane's open ask in it
    again = hook("user-prompt-submit", SIDS[2], prompt="And then?")
    assert first not in again, again
