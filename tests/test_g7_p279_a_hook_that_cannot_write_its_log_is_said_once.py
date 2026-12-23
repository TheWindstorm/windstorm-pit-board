"""P279 (G7): where a hook cannot write its line to Pit Board's log, the session's start says so to the agent, once per
session: the file and the error's name. Never in a session with no person in it; the hook ends 0 and does its work.

Read in the code of 0.1.7: the writer of that line caught the error and nothing said that the line was not written."""
import json
import os

import pytest

from conftest import shut
from pitboard import hooks, lane, store
from test_g21_4_p23_the_lists_and_the_pages_reads import A, B, NOT_ROOT, home, run  # noqa: F401

SAID = "Pit Board's log could not be written"


@pytest.fixture(autouse=True)
def a_persons_session(monkeypatch):
    for k in ("CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_PID"):
        monkeypatch.delenv(k, raising=False)


def start(sid=A[0], source="startup", **more):
    """What a session's start hands the agent; the hook ends 0 whatever happened to its log."""
    inp = {"hook_event_name": "SessionStart", "source": source, "session_title": "Alpha", **more}
    if sid:
        inp["session_id"] = sid
    code, out, err = run("hook", "session-start", stdin=json.dumps(inp))
    assert code == 0 and err == "", (code, err)
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def no_log():
    """Pit Board's home as it makes it, its logs folder closed to a new file."""
    store.ensure_home()
    return shut(os.path.join(store.home(), "logs"), 0o500)


@NOT_ROOT
def test_G7_P279_a_log_that_cannot_be_written_is_said_at_the_start_once_per_session(home):
    back = no_log()
    text = start()
    lines = [ln for ln in text.split("\n") if SAID in ln]
    assert len(lines) == 1, text
    where = lane._short(os.path.join(store.home(), "logs", "pitboard.log"))
    assert f"(PermissionError: {where})" in lines[0] and "Tell the operator this once" in lines[0], lines
    assert "pitboard add" in text and A[0] in lane.read_map(), "the hook did not do its work"
    for source in ("compact", "resume"):                                # once per session
        text = start(source=source)
        assert SAID not in text and "pitboard add" in text, text
    assert SAID in start(B[0])                                          # another session is told too
    back()
    assert SAID not in start("00000000-0000-4000-8000-000000000239")    # the log is written: nothing to say


@NOT_ROOT
def test_G7_P279_it_is_never_said_in_a_session_with_no_person_in_it(home, monkeypatch):
    no_log()
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")
    assert start() == ""


@NOT_ROOT
def test_G7_P279_a_start_that_gives_nothing_else_still_says_it(home, monkeypatch):
    """What only the log keeps: a start with no session id, and a reminder that could not be built."""
    no_log()
    assert SAID in start(sid=None)

    def broken(*a, **kw):
        raise ValueError("planted")
    monkeypatch.setattr(hooks, "_reminder", broken)
    assert SAID in start()


@NOT_ROOT
def test_G7_P279_where_the_session_cannot_be_marked_it_is_said_and_the_start_goes_on(home):
    """A home closed as a whole keeps no mark of what was told: said each time, never not at all."""
    start()
    shut(store.home(), 0o500)
    os.remove(os.path.join(store.home(), "logs", "pitboard.log"))
    shut(os.path.join(store.home(), "logs"), 0o500)
    for source in ("resume", "compact"):
        text = start(source=source)
        assert SAID in text and "pitboard add" in text, text


def test_G7_P279_a_full_disk_is_said_with_its_step(home, monkeypatch):
    import errno

    def full(path):
        raise OSError(errno.ENOSPC, "No space left on device", path)
    monkeypatch.setattr(hooks, "_open_log", full)
    text = start()
    assert SAID in text and "No space left on device" in text and "make room on that disk" in text, text
