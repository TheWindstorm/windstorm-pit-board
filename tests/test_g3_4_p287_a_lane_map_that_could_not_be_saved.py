"""P287 (G3.4): a lane map that could not be SAVED is never silent (P220's twin, for the write).

Seen 2026-12-13 on a Windows 11 laptop of ours, on the release head: while another program read lanes.json in a loop,
51 of 200 session starts wrote no row and gave no reminder; the hook said nothing, and only Pit Board's log had
"error PermissionError". Tried the same day on Linux with a stand-in that refuses the move of lanes.json into place,
and with one that says the disk is full, on the release head and on 0.1.5: a session start by compaction or by resume
gave nothing, and the next prompt gave no reminder either; a new session of a lane with an open ask, the map refused
at its start and at its first prompt, took the operator's typed "ok A1" and recorded nothing and said nothing.

The lane is known in each case (the map's row, or the key a first sight works out), and the asks are in the lane's own
log, not in the map. These tests refuse the move of lanes.json into place, as Windows does for a file another program
holds open and as a full disk does, and read what each hook says and what the lane recorded.

"Whatever the error": two more worlds have real modes. Only the folder that holds lanes.json shut: the map cannot be
saved, the lane's log can, and a typed ok is recorded. Every folder and file of the home shut: the map's own lock
cannot be opened, and neither can the lane's; a typed ok, no or pb line is said not recorded, with its next step.
"""
import errno
import io
import json
import os

import pytest

import modes
from conftest import IS_ROOT
from pitboard import cli, lane as L, store

SIDS = [f"00000000-0000-4000-8000-00000000028{n}" for n in range(1, 4)]
NAME = "Map Not Saved"
FAULTS = {"refused": lambda p: PermissionError(errno.EACCES, "Access is denied", p),
          "full disk": lambda p: OSError(errno.ENOSPC, "No space left on device", p)}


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
    hook("session-start", SIDS[0])
    key = L.read_map()[SIDS[0]]["lane"]
    assert run("add", "--lane", key, "--title", "Merge now?", "--suggested", "yes")[0] == 0
    return key


def a1(key):
    return next(a for a in store.read_state(key)["asks"] if a["ask"] == "A1")


def refuse_the_map(monkeypatch, fault):
    real = os.replace

    def replace(src, dst, *a, **k):
        if os.path.basename(os.fspath(dst)) == "lanes.json":
            raise FAULTS[fault](os.fspath(dst))
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", replace)


@pytest.mark.parametrize("fault", sorted(FAULTS))
@pytest.mark.parametrize("case", ["compact", "resume", "a new session's start", "ok A1 in a new session"])
def test_G3_4_P287_a_lane_map_that_could_not_be_saved_is_never_silent(home, monkeypatch, fault, case):
    key = a_lane_with_one_open_ask()
    before = open(L.map_path(), encoding="utf-8").read()
    refuse_the_map(monkeypatch, fault)
    reminder = f'Pit Board: you are lane "{NAME}" (key {key})'
    faults = []
    if case in ("compact", "resume"):                    # the map holds this session's row: only last seen is lost
        said = hook("session-start", SIDS[0], source=case)
        if reminder not in said or "A1" not in said:
            faults.append(f"a session start by {case}, the map {fault}: no reminder with A1 in it: {said!r}")
        nxt = hook("user-prompt-submit", SIDS[0], prompt="What is next?")
        if reminder in nxt:
            faults.append(f"after a {case} start that gave the reminder, the next prompt gave it again: {nxt!r}")
    else:
        said = hook("session-start", SIDS[1])
        if reminder not in said or "A1" not in said:
            faults.append(f"a new session's start, the map {fault}: no reminder with A1 in it: {said!r}")
        if "lane map could not be saved" not in said or "again" not in said:
            faults.append(f"a new session's start, the map {fault}: not said, or no next step: {said!r}")
        if case == "ok A1 in a new session":
            said = hook("user-prompt-submit", SIDS[1], prompt="ok A1")
            recorded = a1(key)["status"] != "open"
            if not recorded and ("not recorded" not in said or "again" not in said):
                faults.append(f"'ok A1', the map {fault} at the start and the first prompt: neither recorded nor "
                              f"said not recorded with its next step: {said!r}")
            if recorded and "lane map could not be saved" not in said:
                faults.append(f"'ok A1' recorded, the map {fault}: the prompt does not say the map was not saved: "
                              f"{said!r}")
    if open(L.map_path(), encoding="utf-8").read() != before:
        faults.append("the lane map changed although every write of it was refused")
    assert not faults, "\n".join(faults)


def shut(top, folders, files):
    """Every folder and file under Pit Board's home, the home too, to these modes (by tests/modes.py, P79). On Windows
    a folder's mode does not stop a write in it; a file's makes it read-only, and Pit Board opens each of its lock
    files for writing."""
    modes.chmod_files(top, files)
    modes.chmod_folders(top, folders)


@pytest.mark.skipif(IS_ROOT, reason="root writes into a folder of mode 500")
@pytest.mark.parametrize("case", ["the session's row in the map", "a new session"])
@pytest.mark.parametrize("typed", ["ok A1", "no A1", "pb ok A1"])
def test_G3_4_P287_a_home_that_cannot_be_written_never_drops_a_typed_answer(home, case, typed):
    """Whatever the error: here no file of the home can be written, not the map, not the lane's log, not Pit Board's
    own log. The session start still gives its reminder, and the operator's typed answer is said not recorded, with
    its next step; no command is offered that would meet the same home."""
    key = a_lane_with_one_open_ask()
    top = os.environ["PITBOARD_HOME"]
    before = {p: open(p, "rb").read() for p in (L.map_path(), store.log_path(key))}
    sid = SIDS[0] if case == "the session's row in the map" else SIDS[1]
    reminder = f'Pit Board: you are lane "{NAME}" (key {key})'
    faults = []
    shut(top, 0o500, 0o400)
    try:
        if case == "a new session":
            said = hook("session-start", sid)
            if reminder not in said or "A1" not in said:
                faults.append(f"a new session's start in a home that cannot be written: no reminder with A1: {said!r}")
            if "lane map could not be saved" not in said:
                faults.append(f"a new session's start in a home that cannot be written: not said: {said!r}")
        said = hook("user-prompt-submit", sid, prompt=typed)
    finally:
        shut(top, 0o700, 0o600)
    if a1(key)["status"] != "open":
        faults.append(f"{typed!r}: A1 was recorded in a home that cannot be written")
    if "recorded" not in said or "could not write this lane's files" not in said or "typed again once" not in said:
        faults.append(f"{typed!r} in a home that cannot be written: not said not recorded with its next step: {said!r}")
    if L._short(store.lock_path(key)) not in said:
        faults.append(f"{typed!r}: the lane's lock is not named as Pit Board prints a path: {said!r}")
    if "To record it, run" in said:
        faults.append(f"{typed!r}: a command is offered that meets the same home: {said!r}")
    if {p: open(p, "rb").read() for p in before} != before:
        faults.append("the map or the lane's log changed in a home that cannot be written")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(IS_ROOT, reason="root writes into a folder of mode 500")
@pytest.mark.skipif(os.name == "nt", reason="on Windows a folder's mode does not stop a write in it: nothing to try")
def test_G3_4_P287_the_folder_of_the_map_alone_shut_still_records_a_typed_ok(home):
    """Only the folder that holds lanes.json cannot be written: the map cannot be saved, the lane's log (in lanes/)
    can. A new session's start gives its reminder and says so, and the operator's typed ok is recorded."""
    key = a_lane_with_one_open_ask()
    top = os.environ["PITBOARD_HOME"]
    before = open(L.map_path(), "rb").read()
    reminder = f'Pit Board: you are lane "{NAME}" (key {key})'
    os.chmod(top, 0o500)
    try:
        start = hook("session-start", SIDS[1])
        said = hook("user-prompt-submit", SIDS[1], prompt="ok A1")
    finally:
        os.chmod(top, 0o700)
    faults = []
    if reminder not in start or "lane map could not be saved" not in start:
        faults.append(f"a new session's start, the map's folder shut: no reminder, or not said: {start!r}")
    if a1(key)["status"] == "open" or "the operator approved A1" not in said:
        faults.append(f"'ok A1', the map's folder shut: not recorded, or not said recorded: {said!r}")
    if open(L.map_path(), "rb").read() != before:
        faults.append("the lane map changed although its folder could not be written")
    assert not faults, "\n".join(faults)
