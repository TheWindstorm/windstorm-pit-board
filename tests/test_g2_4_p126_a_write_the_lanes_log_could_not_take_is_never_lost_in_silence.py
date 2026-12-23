"""P126 (#224, G2.4): an ask or an answer that Pit Board could not write to the lane's log is never lost in silence.

Seen 2026-11-25 with the 0.1.3 release head, and again 2026-12-20 in made homes on Linux, on the released 0.1.5 and on
0.1.6's release head: with the lane's log at mode 000, `add` and `ok` recorded nothing and ended 1 with "unexpected
error: PermissionError", cut before the file's name; the board showed the asks with no word of the log. Read in the code
2026-12-13: with a full disk the line says only "OSError"; a log that could not be cut back ends "unexpected error:
NotKnown: OSError, then OSError cutting it back", with no path and no step.

The maintainer's rulings, 2026-12-20: such a command ends 14 (G6.3: the lane's log could not be read or written; the
line says whether anything was recorded), with the file and the one next step, never "unexpected error". The words are
true by case. The log is written first and the state file after it, and a write that fails is cut back to the length
the log had, so where the log could not be read, or a write failed and was cut back, nothing was recorded, and that is
said. Where the cutting back failed too, a cut line may stand at the end of the log: that is said, never "nothing". A
write that went in whole and a step after it failed is recorded (P179), never 14. A view that shows the asks Pit Board
last saw while the log cannot be read says so in a line of its own.

The typed answer's half (the hook) is P287 and P289, built in 0.1.6; this is the commands' half. A hook and the
status line with a log that cannot be opened stay quiet, as P313 holds
(test_G7_2_P313_a_lane_whose_log_cannot_be_opened_is_never_answered_from_its_cache): 14 is for a command typed.
"""
import errno
import io
import json
import os
import sys

import pytest

from conftest import IS_ROOT, unreadable
from pitboard import cli, hooks, lane as L, store
from test_g2_4_p289_an_event_is_in_the_log_whole_or_not_at_all import Disk, a_lane_with_open_asks, hook, log_bytes
from test_g2_4_p289_an_event_is_in_the_log_whole_or_not_at_all import home  # noqa: F401  (the fixture)

LOG_UNWRITTEN = 14          # G6.3, the maintainer's ruling of 2026-12-20
NOTHING = "nothing was recorded"
NOT_KNOWN = "it is not known whether it was recorded"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO("")
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue() + err.getvalue()


def words(said):
    """A command's lines read as words: where Pit Board wraps a long line, its words are the same."""
    return " ".join(said.split())


def commands(key):
    return {"add": ["add", "--lane", key, "--title", "One more?", "--suggested", "yes"],
            "ok": ["ok", "A1", "--lane", key],
            "answer": ["answer", "A1", "--lane", key, "--answer", "agent wrote", "--by", "agent"]}


def state_bytes(key):
    with open(store.state_path(key), "rb") as f:
        return f.read()


def shut(log, write):
    """The lane's log made a file this account cannot open (conftest's unreadable, given back at the test's end)."""
    if IS_ROOT:
        pytest.skip("root opens a file whatever its mode")
    if write and sys.platform == "win32":
        pytest.skip("on Windows the test's deny entry holds back reading only, so a write to the log goes in")
    return unreadable(log)


WORLDS = {
    "the log cannot be opened": dict(cause="PermissionError", step="read and write", recorded=NOTHING),
    "a short write, then a full disk": dict(disk=dict(room=60), cause="full", step="make room", recorded=NOTHING),
    "no room at the first byte": dict(disk=dict(room=0), cause="full", step="make room", recorded=NOTHING),
    "a short write, and the cutting back refused": dict(
        disk=dict(room=60, cut_error=lambda: OSError(errno.EIO, "Input/output error")), cause="OSError",
        step="pitboard list", recorded=NOT_KNOWN),
}


def a_command_whose_write_failed_ends_14_with_the_file_its_step_and_true_words(home, monkeypatch, world, name):
    key = a_lane_with_open_asks(1)
    log, before, state = store.log_path(key), log_bytes(key), state_bytes(key)
    w = WORLDS[world]
    with monkeypatch.context() as m:
        if "disk" in w:
            Disk(m, log, **w["disk"])
            code, said = run(*commands(key)[name])
        else:
            give_back = shut(log, write=True)
            code, said = run(*commands(key)[name])
            give_back()
    said = words(said)
    faults = [] if code == LOG_UNWRITTEN else [f"exit {code}, not {LOG_UNWRITTEN}"]
    faults += [f"the log is not named as Pit Board prints a path ({L._short(log)})"] if L._short(log) not in said else []
    faults += [f"the cause is not said ({w['cause']})"] if w["cause"] not in said else []
    faults += [f"the step is not given ({w['step']})"] if w["step"] not in said else []
    faults += [f"it does not say {w['recorded']!r}"] if w["recorded"] not in said else []
    faults += [f"it says {NOTHING!r}, which is not known"] if w["recorded"] == NOT_KNOWN and NOTHING in said else []
    faults += ["it says unexpected error"] if "unexpected error" in said else []
    faults += ["a traceback"] if "Traceback" in said else []
    after = log_bytes(key)
    if w["recorded"] == NOTHING and after != before:
        faults.append(f"it says {NOTHING!r} and the log changed: {len(before)} bytes before, {len(after)} after")
    if w["recorded"] == NOT_KNOWN and len(after) != len(before) + 60:
        faults.append(f"the stand-in did not leave its 60 bytes: {len(after) - len(before)}")
    if state_bytes(key) != state:
        faults.append("the state file changed")
    assert not faults, f"{name}, {world}:\n" + "\n".join(faults) + "\n" + said


def a_write_that_went_in_whole_then_a_later_step_failed_is_recorded_never_14(home, monkeypatch, name):
    key = a_lane_with_open_asks(1)

    def refused(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(store, "write_json_atomic", refused)
        code, said = run(*commands(key)[name])
    assert code != LOG_UNWRITTEN and NOTHING not in said and "unexpected error" not in said, (code, said)
    assert len(log_bytes(key).splitlines()) == 2, said      # the ask and this command's line, whole (P179)


def a_view_of_asks_while_the_log_cannot_be_read_says_so_in_its_own_line(home, monkeypatch, view):
    key = a_lane_with_open_asks(1)
    log = store.log_path(key)
    monkeypatch.setenv("COLUMNS", "300")       # the test's temp path is long: the line whole, at any width (P89's wrap)
    shut(log, write=False)
    code, said = run(*{"board": ["board", "--plain", "--lane", key], "list": ["list", "--lane", key]}[view])
    lines = [ln for ln in said.splitlines() if L._short(log) in ln]
    assert len(lines) == 1 and "could not be read" in lines[0] and "PermissionError" in lines[0], (code, said)
    assert "A1" not in lines[0] and "Traceback" not in said, said        # a line of its own, never inside an ask's


def a_session_shown_asks_while_the_log_cannot_be_read_is_told_so_in_its_own_line(home, monkeypatch, road):
    """`pb` typed in a session, and the reminder at a session's start: each shows the asks of the state file, so each
    says that the log could not be read. With the log readable again the line is gone."""
    key = a_lane_with_open_asks(1)
    log = store.log_path(key)
    show = {"pb": lambda: hooks._board(key, key, False, store.config()),
            "the reminder": lambda: hooks._reminder(key, key, dict(store.config(), machine="here"))[0]}[road]
    before = show()
    give_back = shut(log, write=False)
    try:
        said = show()
    finally:
        give_back()
    at = [i for i, ln in enumerate(said.splitlines()) if "could not be read" in ln]
    assert "A1" in said and "Traceback" not in said, said
    assert len(at) == 1 and "The lane's log could not be read (PermissionError" in said.splitlines()[at[0]], said
    assert "A1" not in said.splitlines()[at[0]], said                    # a line of its own, never inside an ask's
    assert os.path.basename(log) in words(said).replace(" ", "") or os.path.basename(log) in said, said
    assert "could not be read" not in before and "could not be read" not in show(), before


def a_command_that_must_read_the_log_first_and_cannot_ends_14(home, monkeypatch, name):
    """The state file is gone, so the log is read before anything is written (store.Unread, P66): the maintainer's
    ruling of 2026-12-20 (one code for one fault): 14 there too. A write says nothing was recorded; a view says only
    what could not be read."""
    key = a_lane_with_open_asks(1)
    log, before = store.log_path(key), log_bytes(key)
    os.remove(store.state_path(key))
    give_back = shut(log, write=False)
    argv = dict(commands(key), board=["board", "--plain", "--lane", key], list=["list", "--lane", key])[name]
    code, said = run(*argv)
    give_back()
    said = words(said)
    write = name in commands(key)
    faults = [] if code == LOG_UNWRITTEN else [f"exit {code}, not {LOG_UNWRITTEN}"]
    for want in (L._short(log), "could not be read", "PermissionError") + ((NOTHING, "read and write") if write else ()):
        faults += [f"it does not say {want!r}"] if want not in said else []
    faults += [f"a view says {NOTHING!r}"] if not write and NOTHING in said else []
    faults += ["it says unexpected error"] if "unexpected error" in said else []
    faults += ["the log changed"] if log_bytes(key) != before else []
    assert not faults, f"{name}, the state file gone and the log unreadable:\n" + "\n".join(faults) + "\n" + said


def a_typed_answer_a_full_disk_could_not_take_says_the_disk_is_full_and_to_make_room(home, monkeypatch, world):
    """(a): the hook's line for a typed answer the disk could not take (P287, P289) says why and what to do."""
    key = a_lane_with_open_asks(1)
    before = log_bytes(key)
    with monkeypatch.context() as m:
        Disk(m, store.log_path(key), **WORLDS[world]["disk"])
        said = hook("user-prompt-submit", prompt="ok A1")
    assert "not recorded" in said and "full" in said and "make room" in said and "typed again" in said, said
    assert L._short(store.log_path(key)) in said and log_bytes(key) == before, said


def a_typed_answer_that_was_not_recorded_names_its_ask(home, monkeypatch, typed, named, how):
    """The hook's line names the ask, or what was typed for all of them, and the file (or that the lane was busy)."""
    key = a_lane_with_open_asks(2)
    if how == "the lane is busy":
        with store.LaneLock(key, timeout=0.1):
            said = hook("user-prompt-submit", prompt=typed)
    else:
        with monkeypatch.context() as m:
            cut = (lambda: OSError(errno.EIO, "Input/output error")) if how == "not known" else None
            Disk(m, store.log_path(key), room=60, **({"cut_error": cut} if cut else {}))
            said = hook("user-prompt-submit", prompt=typed)
        assert L._short(store.log_path(key)) in said, said
    line = [ln for ln in said.splitlines() if ("not known whether" if how == "not known" else "not recorded") in ln]
    assert len(line) == 1 and named in line[0], said


def g6_3_and_cli_py_hold_14_with_one_meaning(home, monkeypatch):
    """G6.3 and cli.py's own list hold 14 (P129's one-meaning test reads them whole)."""
    from test_g6_3_p129_one_meaning_per_exit_code import docstring_codes, plan_codes
    assert dict(plan_codes()).get(14, "").startswith("the lane's log could not be read or written"), plan_codes()
    assert dict(docstring_codes()).get(14, "").startswith("the lane's log could not be read or written")
    assert json.dumps(sorted(dict(plan_codes()))) == json.dumps(list(range(15)))


CASES = (
    [pytest.param(a_command_whose_write_failed_ends_14_with_the_file_its_step_and_true_words,
                  {"world": world, "name": name}, id=f"{name}, {world}") for world in WORLDS
     for name in ("add", "ok", "answer")]
    + [pytest.param(a_write_that_went_in_whole_then_a_later_step_failed_is_recorded_never_14, {"name": name},
                    id=f"{name}, written whole, then the state file refused") for name in ("add", "ok")]
    + [pytest.param(a_typed_answer_a_full_disk_could_not_take_says_the_disk_is_full_and_to_make_room, {"world": world},
                    id=f"a typed ok, {world}") for world in ("a short write, then a full disk", "no room at the first byte")]
    + [pytest.param(a_typed_answer_that_was_not_recorded_names_its_ask, {"typed": typed, "named": named, "how": how},
                    id=f"{typed} names its ask, {how}")
       for typed, named in (("ok A1", "ok on A1 "), ("no A2", "no on A2 "), ("ok A1, A2", "ok on A1, A2 "),
                            ("ok all", "ok on every open ask "))
       for how in ("a full disk", "not known", "the lane is busy")]
    + [pytest.param(a_view_of_asks_while_the_log_cannot_be_read_says_so_in_its_own_line, {"view": view},
                    id=f"{view}, the log cannot be read") for view in ("board", "list")]
    + [pytest.param(a_session_shown_asks_while_the_log_cannot_be_read_is_told_so_in_its_own_line, {"road": road},
                    id=f"{road} in a session, the log cannot be read") for road in ("pb", "the reminder")]
    + [pytest.param(a_command_that_must_read_the_log_first_and_cannot_ends_14, {"name": name},
                    id=f"{name}, the state file gone and the log unreadable")
       for name in ("add", "ok", "answer", "board", "list")]
    + [pytest.param(g6_3_and_cli_py_hold_14_with_one_meaning, {}, id="G6.3 and cli.py hold 14")])


@pytest.mark.parametrize("case, given", CASES)
def test_G2_4_P126_a_write_the_lanes_log_could_not_take_is_never_lost_in_silence(home, monkeypatch, case, given):
    """P126's row: each command, each way its write fails, read for its exit, its file, its step and true words; the
    views read while the log cannot be; and G6.3 holding 14."""
    case(home, monkeypatch, **given)

