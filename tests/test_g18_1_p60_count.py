"""P60 (G18.1): a `ps` or `lsof` that did not answer makes `setup --folder` say that it could not count the sessions
there, and stop; it never reads that as "no sessions".

What `lsof` answers was seen on two real Macs on 2026-11-25 (macOS 13 on Intel, macOS 27 on Apple silicon), the same
on both: for a live process of the same account, exit 0 and three lines (p<pid>, fcwd, n<folder>), also when the
folder was removed, renamed or shut above it after the start; for a process that has ended, exit 1 and nothing; for a
process it may not read (another account's), exit 1 and nothing as well. So "exit 1 and nothing" says "ended" only
when the process is really gone.
"""
import io
import os
import subprocess
import sys
import time

import pytest

from pitboard import cli, folder as F

SAID = "could not be counted"
WINDOWS_WHY = "why: on Windows this version of Pit Board does not count them (Windows has no ps)"


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, lane = tmp_path / "home", tmp_path / "work" / "lane"
    (home / ".claude").mkdir(parents=True)
    lane.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home, lane


@pytest.fixture
def live():
    """A process of this account that lives through the test, and one that has ended."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
    gone = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
    gone.wait(timeout=60)
    yield p.pid, gone.pid
    p.kill()
    p.wait(timeout=60)


class Answer:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def tools(monkeypatch, ps=None, lsof=None):
    """Stand-ins for the two programs, by the first word of the command; each is an Answer, or an exception to raise."""
    def run(argv, **kw):
        ans = {"ps": ps, "lsof": lsof}[argv[0]]
        ans = ans(argv) if callable(ans) else ans
        if isinstance(ans, BaseException):
            raise ans
        return ans
    monkeypatch.setattr(F.subprocess, "run", run)


def stopped(lane):
    """The refusal's text when check() stops with "could not be counted", else None; the folder is never touched."""
    try:
        F.check(str(lane))
    except F.Refused as e:
        assert not (lane / ".claude").exists()
        return str(e) if SAID in str(e) else None
    return None


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no ps: setup counts no sessions there (P60)")
def test_G18_1_P60_a_ps_or_lsof_that_did_not_answer_stops_setup_folder(world, live, monkeypatch):
    home, lane = world
    pid, ended = live
    faults = []                                    # every case is read, so a red run names each one that fails
    one = Answer(0, f"  {pid} claude --name one\n  {ended} claude --name over\n")

    # ps itself
    for name, ps in (("ps cannot be started", FileNotFoundError(2, "No such file or directory: 'ps'")),
                     ("ps does not answer in time", subprocess.TimeoutExpired(["ps"], 20)),
                     ("ps ends with exit 1 and prints nothing", Answer(1, "", "ps: an error of its own"))):
        tools(monkeypatch, ps=ps)
        if not stopped(lane):
            faults.append(f"{name}: read as \"no sessions\"")

    # Linux: /proc says where a process is. One it may not read stops; one that ended is not a session
    tools(monkeypatch, ps=one, lsof=FileNotFoundError(2, "No such file or directory: 'lsof'"))
    monkeypatch.setattr(F, "_proc", lambda: True, raising=False)       # raising: the red on older code
    real = os.readlink
    monkeypatch.setattr(F.os, "readlink", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError(13, "denied", p))
                        if p.startswith("/proc/") else real(p, *a, **k))
    if not stopped(lane):
        faults.append("a live session whose folder /proc does not give: read as \"no sessions\"")
    monkeypatch.setattr(F.os, "readlink", real)

    # a Mac: no /proc, lsof says it, as seen
    monkeypatch.setattr(F, "_proc", lambda: False, raising=False)
    here = Answer(0, f"p{pid}\nfcwd\nn{os.path.realpath(lane)}\n", "lsof: WARNING: can't stat() a file system\n")
    nothing = Answer(1, "", "")

    def by_pid(for_live, for_ended=nothing):
        return lambda argv: for_live if argv[argv.index("-p") + 1] == str(pid) else for_ended

    for name, lsof in (("lsof cannot be started", FileNotFoundError(2, "No such file or directory: 'lsof'")),
                       ("lsof does not answer in time", subprocess.TimeoutExpired(["lsof"], 20)),
                       ("lsof: exit 1 and nothing, for a session that lives", by_pid(nothing)),
                       ("lsof: exit 0 and no folder line", by_pid(Answer(0, f"p{pid}\nfcwd\n", ""))),
                       ("lsof: exit 0 and a line that is no whole path", by_pid(Answer(0, f"p{pid}\nfcwd\nncwd\n", "")))):
        tools(monkeypatch, ps=one, lsof=lsof)
        if not stopped(lane):
            faults.append(f"{name}: read as \"no sessions\"")

    # and what did answer is counted as before: the session that ended is none, the live one is one, two are two
    tools(monkeypatch, ps=one, lsof=by_pid(here))
    try:
        if F.sessions_in(str(lane)) != [pid]:
            faults.append(f"a live session and an ended one: counted {F.sessions_in(str(lane))}, expected [{pid}]")
        F.check(str(lane))
    except F.Refused as e:
        faults.append(f"one live session in the folder: stopped with {e}")
    two = Answer(0, f"  {pid} claude --name one\n  {os.getpid()} claude --name two\n")
    tools(monkeypatch, ps=two, lsof=Answer(0, f"p1\nfcwd\nn{os.path.realpath(lane)}\n", ""))
    try:
        F.check(str(lane))
        faults.append("two live sessions in the folder: not refused")
    except F.Refused as e:
        if "2 Claude Code sessions" not in str(e):
            faults.append(f"two live sessions in the folder: stopped with {e}")
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("kind", ("exit 1", "not there"))
def test_G18_1_P60_the_command_stops_and_says_so_with_a_real_ps_that_does_not_answer(world, monkeypatch, tmp_path, kind):
    """The whole command, plan and --apply, with the `ps` on the PATH one that ends with exit 1, and with no `ps` on
    the PATH at all: exit 2, the reason in short lines, and nothing made in the folder or in Pit Board's home. Windows
    has no ps, and none is asked for there: whatever stands on the PATH, the reason is that one."""
    home, lane = world
    bindir = tmp_path / "bin"
    bindir.mkdir()
    if kind == "exit 1":
        (bindir / "ps").write_text("#!/bin/sh\nexit 1\n")
        (bindir / "ps").chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    for argv in (("setup", "--folder", str(lane)), ("setup", "--folder", str(lane), "--apply")):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(argv), stdout=out, stderr=err)
        said = err.getvalue()
        assert code == 2 and out.getvalue() == "", (argv, code, out.getvalue(), said)
        assert "the Claude Code sessions in this folder could not be counted" in said and "Nothing changed." in said, said
        why = "why: ps ended with exit 1" if kind == "exit 1" else "why: ps could not be started"
        assert (WINDOWS_WHY if sys.platform == "win32" else why) in said, said
        assert max(len(ln) for ln in said.splitlines()) <= 100, said
        assert "again" not in said
        assert not (lane / ".claude").exists() and not (home / ".pitboard").exists()


@pytest.fixture
def ended_not_collected():
    """A process that has ended and that its parent has not collected yet: its id is still held, and it has no folder."""
    p = subprocess.Popen([sys.executable, "-c", "pass"], stdin=subprocess.DEVNULL)
    if hasattr(os, "waitid"):
        os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT)
    else:                                                   # a Mac's Python before 3.13 has no waitid
        for _ in range(600):
            state = subprocess.run(["ps", "-o", "stat=", "-p", str(p.pid)], capture_output=True, text=True).stdout
            if state.strip().startswith("Z"):
                break
            time.sleep(0.1)
    yield p.pid
    p.wait(timeout=60)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no ps: setup counts no sessions there (P60)")
def test_G18_1_P365_a_session_that_ended_while_setup_counts_is_not_there_and_never_stops_it(
        world, live, ended_not_collected):
    """P365: `ps` listed it as `claude`, and it ended before its folder was read. Its id is held until its parent
    collects it, so "is this id there" says yes, and setup stopped with "the folder of process N could not be read"."""
    _, lane = world
    lines = [f"{ended_not_collected} claude"]
    assert F.sessions_in(str(lane), ps_lines=lines) == []
    assert F._cwd_of(live[0]) == os.path.realpath(os.getcwd()), "a live process still has its folder read"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no ps: setup counts no sessions there (P60)")
def test_G18_1_P365_a_live_session_whose_folder_cannot_be_read_still_stops_setup(world, live, monkeypatch):
    """The other side: "could not be read" is still never "ended" for a process that lives."""
    def refused(path, *a, **k):
        raise PermissionError(13, "Permission denied", path)
    if F._proc():
        monkeypatch.setattr(F.os, "readlink", refused)
    else:
        real = subprocess.run
        monkeypatch.setattr(F.subprocess, "run", lambda argv, **k: Answer(1) if argv[0] == "lsof" else real(argv, **k))
    with pytest.raises(F.Uncounted):
        F.sessions_in(str(world[1]), ps_lines=[f"{live[0]} claude"])
