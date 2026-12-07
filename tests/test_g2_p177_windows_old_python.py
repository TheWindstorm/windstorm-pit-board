"""P177 (G2): Pit Board writes its files on a Windows machine whose Python is older than 3.13.

Seen 2026-12-03 in the suite's own Windows job (Python 3.9), and the same day on a real Windows machine with Python
3.9: every whole-file write stopped with "AttributeError: module 'os' has no attribute 'fchmod'". `pitboard add`
appended the ask's line, then stopped at the state file, so it said "unexpected error" and exited 1 for an ask it had
recorded; other commands that write said the same, and the hooks' writes stopped (they say nothing by design). Windows has os.fchmod only from Python 3.13, and a new file there
reads back as mode 666 whatever mode it was opened with, so the narrowing step was always reached. Windows has no POSIX
mode bits to narrow: the step is now taken only off Windows.

These tests run on every Python and every system: they stand in for that machine with os.name "nt", no os.fchmod, and
a new file that reads back 666, and only around the write itself.
"""
import contextlib
import io
import os
import stat

import pytest

from pitboard import cli
from pitboard import contract as c
from pitboard import leave, page
from pitboard import store as s


@pytest.fixture(autouse=True)
def tmp_home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    for k in ("PITBOARD_MACHINE", "PITBOARD_TZ", "PITBOARD_HUB_URL", "PITBOARD_SELF_UPDATE"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path / "pb"


@contextlib.contextmanager
def windows_old_python(monkeypatch, tmpfile=True):
    """os.name "nt", no os.fchmod, and a regular file that reads back with mode 666, as Windows reports one."""
    real = os.fstat

    def fstat(fd):
        st = real(fd)
        if not stat.S_ISREG(st.st_mode):
            return st
        return os.stat_result(((st.st_mode & ~0o777) | 0o666,) + tuple(st)[1:10])

    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        m.delattr(os, "fchmod", raising=False)
        m.setattr(os, "fstat", fstat)
        if not tmpfile:
            m.delattr(os, "O_TMPFILE", raising=False)
        yield


def _left(folder):
    return sorted(os.listdir(folder))


def test_G2_P177_a_new_file_is_written_whole_where_python_has_no_fchmod(tmp_path, monkeypatch):
    d = tmp_path / "d"
    d.mkdir()
    p = str(d / "f")
    with windows_old_python(monkeypatch):
        leave.write_new(p, "whole\n")
    assert open(p, encoding="utf-8").read() == "whole\n"
    assert _left(d) == ["f"]


def test_G2_P177_a_whole_write_replaces_the_file_where_python_has_no_fchmod(tmp_path, monkeypatch):
    d = tmp_path / "d"
    d.mkdir()
    p = str(d / "lanes.json")
    with windows_old_python(monkeypatch):
        leave.write_atomic(p, "one\n")
        leave.write_atomic(p, "two\n")
    assert open(p, encoding="utf-8").read() == "two\n"
    assert _left(d) == ["lanes.json"]


@pytest.mark.parametrize("tmpfile", [False, True], ids=["by-name", "nameless"])
def test_G2_P177_the_page_is_written_where_python_has_no_fchmod(tmp_path, monkeypatch, tmpfile):
    """by-name is the road Windows takes (it has no nameless file); nameless reaches the same step on Linux."""
    if tmpfile and getattr(os, "O_TMPFILE", None) is None:
        pytest.skip("this system makes no nameless file, so the page is written by name only")
    d = tmp_path / "d"
    d.mkdir()
    p = str(d / "board.html")
    with windows_old_python(monkeypatch, tmpfile=tmpfile):
        page._write(p, "<p>board</p>\n")
    assert open(p, encoding="utf-8").read() == "<p>board</p>\n"
    assert _left(d) == ["board.html"]


def test_G2_P177_pitboard_add_records_the_ask_and_exits_0_where_python_has_no_fchmod(tmp_path, monkeypatch):
    """Seen on a real Windows machine with Python 3.9: the ask's line was appended, then the state file's whole write
    stopped, so `add` said "unexpected error" and exited 1 for an ask it had recorded."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    out, err = io.StringIO(), io.StringIO()
    with windows_old_python(monkeypatch):
        code = cli.main(["add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes"], stdout=out, stderr=err)
    assert (code, err.getvalue()) == (0, "")
    assert "A1" in out.getvalue()
    with open(s.log_path("api"), encoding="utf-8") as f:
        assert sum(1 for ln in f.read().split("\n") if '"Merge now?"' in ln) == 1
    assert os.path.exists(s.state_path("api"))


def test_G2_P177_an_ask_is_recorded_where_python_has_no_fchmod(monkeypatch):
    def build(view):
        return c.make_event("asked", uid=c.new_id(), ask=view.next_ask_id(), lane="api", lane_name="API",
                            machine="studio-1", session_id="s1", by="agent",
                            data={"kind": "decision", "severity": "blocking", "title": "Merge now?",
                                  "suggested": "yes", "source": "agent"})

    s.ensure_home()
    with windows_old_python(monkeypatch):
        s.append("api", build)
    with open(s.log_path("api"), encoding="utf-8") as f:
        lines = [ln for ln in f.read().split("\n") if ln]
    assert len(lines) == 1 and '"Merge now?"' in lines[0]
    assert os.path.exists(s.state_path("api"))


def test_G2_P177_a_write_that_fails_leaves_nothing_behind(tmp_path, monkeypatch):
    d = tmp_path / "d"
    d.mkdir()

    def fsync(fd):
        raise OSError(28, "No space left on device")

    with windows_old_python(monkeypatch):
        monkeypatch.setattr(os, "fsync", fsync)
        with pytest.raises(OSError):
            leave.write_new(str(d / "f"), "never\n")
        with pytest.raises(OSError):
            leave.write_atomic(str(d / "g"), "never\n")
    assert _left(d) == []


@pytest.mark.skipif(os.name == "nt", reason="Windows has no POSIX mode bits to set")
def test_G2_P177_on_linux_and_mac_a_new_file_still_gets_exactly_its_mode(tmp_path):
    old = os.umask(0o077)
    try:
        leave.write_new(str(tmp_path / "kept"), "x", 0o644)       # the umask took bits the mode keeps: set back
    finally:
        os.umask(0)
    try:
        leave.write_new(str(tmp_path / "private"), "x", 0o600)
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(tmp_path / "kept").st_mode) == 0o644
    assert stat.S_IMODE(os.stat(tmp_path / "private").st_mode) == 0o600
