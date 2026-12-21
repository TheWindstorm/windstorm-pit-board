"""P103 (G3.4): a lane map that is there and cannot be read is never taken for an empty one and never written over.

Seen 2026-11-25 in a scratch home: the lane map held three sessions; cut to half its length it could not be read as
JSON. The next session start read it as empty and wrote a new map with its own row alone, so the three rows were
gone, and a session coming back under a new name got a new lane key. A session start now says that the map could not
be read and writes nothing to it; a command that needs the map says the same in its own line; a map that is not there
is still an empty one.
"""
import io
import json
import os

import pytest

from conftest import IS_ROOT, before_windows_lines, unreadable

from pitboard import cli, lane as L

SIDS = [f"00000000-0000-4000-8000-00000000010{n}" for n in range(1, 5)]
NAMES = ["API Server", "Web Shop", "Night Batch", "A Fourth"]
SAID = "the lane map could not be read"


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


def hook(event, sid, name, **more):
    obj = dict({"session_id": sid, "hook_event_name": event, "source": "startup", "cwd": "/home/user/project",
                "session_title": name}, **more)
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert code == 0 and err == "", (code, err)
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def cut_in_half(path, whole):
    with open(path, "wb") as f:
        f.write(whole[: len(whole) // 2])


def a_list(path, whole):
    with open(path, "wb") as f:
        f.write(b'["not", "an", "object"]\n')


_GIVE_BACK = []                                      # what gives the read back, the last made first


def no_permission(path, whole):
    _GIVE_BACK.append(unreadable(path))


FAULTS = {"not JSON": cut_in_half, "not an object": a_list, "no permission": no_permission}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_G3_4_P103_a_lane_map_that_cannot_be_read_is_never_taken_for_an_empty_one(home, monkeypatch, fault):
    if fault == "no permission" and IS_ROOT:
        pytest.skip("root reads a file of mode 000")
    for sid, name in zip(SIDS[:3], NAMES):
        hook("session-start", sid, name)
    path = L.map_path()
    whole = open(path, "rb").read()
    keys = {sid: row["lane"] for sid, row in json.loads(whole).items()}
    assert sorted(keys) == SIDS[:3]
    assert run("add", "--lane", keys[SIDS[0]], "--title", "Merge now?", "--suggested", "yes")[0] == 0
    FAULTS[fault](path, whole)

    def as_left():
        st = os.stat(path)
        if fault == "no permission":
            _GIVE_BACK.pop()()
        try:
            return open(path, "rb").read(), st.st_ino, st.st_mtime_ns
        finally:
            if fault == "no permission":
                no_permission(path, None)

    before = as_left()
    faults = []                                    # every road is read, so a red run names each one that fails

    def same(road):
        if as_left() != before:
            faults.append(f"{road}: the lane map was written")
            FAULTS[fault](path, whole)             # as it was planted, for the next road

    said = hook("session-start", SIDS[3], NAMES[3])                        # a session the map does not hold
    same("a new session's start")
    if SAID not in said or "lanes.json" not in said or "left as it is" not in said:
        faults.append(f"a new session's start does not say it: {said!r}")
    said = hook("session-start", SIDS[0], "A New Name")                    # a session it holds, under a new name
    same("a known session's start under a new name")
    if SAID not in said:
        faults.append(f"a known session's start does not say it: {said!r}")

    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SIDS[0])                  # a command that needs the map
    code, out, err = run("add", "--title", "Ship it?", "--suggested", "yes")
    same("add with no lane given")
    # it names `pitboard lanes`, so on Windows PowerShell's lines follow, whole (P254): test_G7_7_P298_on_windows_a_refusals_way_on_carries_it
    # P339: a stop is printed whole: the map's path in full, no line cut with the mark (a path may run past 100)
    if code != 3 or SAID not in err or "--lane" not in err or str(path) not in err \
            or any(ln.endswith("…") for ln in before_windows_lines(err).splitlines()):
        faults.append(f"add with no lane given: exit {code}, {err!r}")
    code, out, err = run("add", "--lane", keys[SIDS[0]], "--title", "Ship it?", "--suggested", "yes")
    same("add with its lane given")
    if code != 0:                                                          # the ask is still recorded
        faults.append(f"add with its lane given: exit {code}, {err!r}")
    code, out, err = run("list", "--lane", keys[SIDS[0]])
    if code != 0 or "Merge now?" not in out or "Ship it?" not in out:
        faults.append(f"list with its lane given: exit {code}, {out!r} {err!r}")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")

    said = hook("user-prompt-submit", SIDS[0], NAMES[0], prompt="ok A1")   # the operator's answer is never dropped
    same("the operator's ok")
    if SAID not in said or "not recorded" not in said:
        faults.append(f"the operator's ok: the agent is not told: {said!r}")
    for event in ("stop", "cwd-changed"):
        hook(event, SIDS[1], NAMES[1])
        same(f"the {event} hook")
    code, out, err = run("status", stdin=json.dumps({"session_id": SIDS[1], "session_name": "Renamed", "cwd": "/x"}))
    same("the status line")
    if code != 0:
        faults.append(f"the status line: exit {code}")

    while fault == "no permission" and _GIVE_BACK:
        _GIVE_BACK.pop()()
    with open(path, "wb") as f:                                            # put right: every session is its own lane
        f.write(whole)
    hook("session-start", SIDS[0], NAMES[0])
    now = {sid: row["lane"] for sid, row in json.loads(open(path, "rb").read()).items()}
    if now != keys:
        faults.append(f"after the file was put right: {now}, expected {keys}")
    assert not faults, "\n".join(faults)


def test_G3_4_P103_a_map_that_is_not_there_is_still_an_empty_one(home):
    assert not os.path.exists(L.map_path()) and L.read_map() == {}
    said = hook("session-start", SIDS[0], NAMES[0])
    assert SAID not in said and list(json.loads(open(L.map_path()).read())) == [SIDS[0]]
