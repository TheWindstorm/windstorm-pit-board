"""A red before its row: Claude Code's `claude` that runs past Pit Board's limit is stopped whole, on every system.

`claude` is often not Claude Code itself but a small program that starts it: npm's claude.cmd on Windows (cmd.exe,
then node), a version manager's shim, a sh file elsewhere. Python's subprocess.run(timeout=) ends only the program it
started. On Windows it then waits for that program's output to close, with no limit, and the real claude still holds
it, so the limit does not hold. Elsewhere it returns on time and leaves the real claude running. Here the stand-in
`claude` starts a Python program that writes its process id and sleeps; the limit is 3 seconds.
"""
import os
import signal
import sys
import time

import pytest

from pitboard import folder as F
from pitboard import leave as L

SLEEPS = 40          # seconds the stand-in's own child sleeps: far past the limit, and the test's own bound below it
LIMIT = 3

SLEEPER = r'''
import os, sys, time
with open(sys.argv[1], "w") as f:
    f.write(str(os.getpid()))
sys.stdout.write("started\n")
sys.stdout.flush()
time.sleep(float(sys.argv[2]))
'''


def _starter(folder, pidfile):
    """A stand-in `claude` that starts another program and does not hand over to it: a .cmd on Windows (as npm's),
    a sh file elsewhere with no exec."""
    folder.mkdir()
    sleeper = folder / "sleeper.py"
    sleeper.write_text(SLEEPER, encoding="utf-8")
    if sys.platform == "win32":
        p = folder / "claude.cmd"
        p.write_text('@"%s" "%s" "%s" %d\r\n' % (sys.executable, sleeper, pidfile, SLEEPS), encoding="ascii")
    else:
        p = folder / "claude"
        p.write_text('#!/bin/sh\n"%s" "%s" "%s" %d\necho ended\n' % (sys.executable, sleeper, pidfile, SLEEPS),
                     encoding="utf-8")
        p.chmod(0o755)
    return str(p)


def _lives(pid):
    """The test's own "is process pid there". On Windows OpenProcess and a wait of no time, never os.kill(pid, 0):
    signal 0 is CTRL_C_EVENT there, sent to every process on the console."""
    if sys.platform == "win32":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)           # SYNCHRONIZE, QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() != 87                      # 87: no process has that id
        try:
            return k.WaitForSingleObject(ctypes.c_void_p(h), 0) != 0  # 0: it has ended
        finally:
            k.CloseHandle(ctypes.c_void_p(h))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def _gone_within(pid, seconds):
    end = time.monotonic() + seconds
    while _lives(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def _by_leave(cwd):
    return L.claude(["plugin", "list"], cwd)[:2]


def _by_folder(cwd):
    return F._claude(["plugin", "list"], cwd)


@pytest.mark.parametrize("call", [_by_leave, _by_folder], ids=["leave", "folder"])
def test_G21_3_a_claude_past_its_limit_is_stopped_whole_and_on_time(tmp_path, monkeypatch, call):
    pidfile = tmp_path / "started.pid"
    exe = _starter(tmp_path / "bin", pidfile)
    monkeypatch.setattr(L, "other_config", lambda: None)
    monkeypatch.setattr(L, "claude_path", lambda: exe)
    monkeypatch.setattr(L, "CLAUDE_LIMIT_SECONDS", LIMIT)
    monkeypatch.setattr(F, "CLAUDE_LIMIT_SECONDS", LIMIT)
    pid = None
    try:
        t0 = time.monotonic()
        ok, said = call(str(tmp_path))
        took = time.monotonic() - t0
        pid = int(pidfile.read_text()) if pidfile.exists() else None
        assert pid, "the stand-in's own child never started"
        gone = _gone_within(pid, 5)
        assert (ok, took < LIMIT + 10, gone) == (False, True, True), (round(took, 1), gone, said)
    finally:
        if pid and _lives(pid):            # this test's own child, by its id: never left behind
            os.kill(pid, signal.SIGTERM)     # on Windows TerminateProcess, no console event
