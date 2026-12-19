"""W-KILL (b) and (c) in the Windows plan (0.1.6): on Windows, folder.py asks Windows itself whether a process is there.

folder._lives asked with os.kill(pid, 0). On Windows signal 0 is CTRL_C_EVENT, sent to every process on the console, so
from a person's Claude Code console it would interrupt the session (the family's rule 52 (g)). Windows' own question is
OpenProcess and a wait of no time. folder._ps_lines called os.getuid and ps, which Windows has neither of: there it says
the sessions are not counted, which check() never takes for "no sessions" (P60).

The first tests run on every system with a stand-in for kernel32; the last runs only on the Windows leg, in the job's
own console, with os.kill made to fail, so a call that got through would show.
"""
import os
import subprocess
import sys

import pytest

from pitboard import folder as F


class Kernel32:
    """A stand-in for the three kernel32 calls: OpenProcess gives `handle` (0 = failed, with `error` as the last
    error), WaitForSingleObject gives `wait`. Every call is kept."""

    def __init__(self, handle=7, error=0, wait=258):
        self.handle, self.error, self.wait, self.calls = handle, error, wait, []

    def OpenProcess(self, access, inherit, pid):
        self.calls.append(("open", access, inherit, pid))
        return self.handle

    def WaitForSingleObject(self, h, ms):
        self.calls.append(("wait", h, ms))
        return self.wait

    def CloseHandle(self, h):
        self.calls.append(("close", h))
        return 1

    def pair(self):
        return self, lambda: self.error


def no_kill(*a, **k):
    raise AssertionError("os.kill reached on Windows")


def test_G18_1_WKILL_a_process_windows_says_is_running_lives_and_its_handle_is_closed():
    k = Kernel32(handle=7, wait=258)                       # WAIT_TIMEOUT: still running
    assert F._lives_on_windows(4321, k.pair()) is True
    assert k.calls == [("open", 0x00100000 | 0x1000, False, 4321), ("wait", 7, 0), ("close", 7)]


def test_G18_1_WKILL_a_process_that_has_ended_does_not_live_and_its_handle_is_closed():
    k = Kernel32(handle=7, wait=0)                         # WAIT_OBJECT_0: ended
    assert F._lives_on_windows(4321, k.pair()) is False
    assert k.calls[-1] == ("close", 7)


def test_G18_1_WKILL_no_process_with_that_id_does_not_live():
    k = Kernel32(handle=0, error=87)                       # ERROR_INVALID_PARAMETER
    assert F._lives_on_windows(4321, k.pair()) is False
    assert [c[0] for c in k.calls] == ["open"]


@pytest.mark.parametrize("error", [5, 0, 31], ids=["access-denied", "no-error-given", "another-error"])
def test_G18_1_WKILL_a_process_whose_state_could_not_be_read_is_taken_as_there(error):
    """The safe side, as an EPERM is on Linux and macOS: _cwd_of then says Uncounted, never "ended"."""
    assert F._lives_on_windows(4321, Kernel32(handle=0, error=error).pair()) is True


def test_G18_1_WKILL_on_windows_lives_asks_windows_and_never_os_kill(monkeypatch):
    k = Kernel32(handle=9, wait=258)
    monkeypatch.setattr(F.sys, "platform", "win32")
    monkeypatch.setattr(F, "_kernel32", k.pair)
    monkeypatch.setattr(os, "kill", no_kill)
    assert F._lives(4321) is True
    assert k.calls[0][0] == "open"


def test_G18_1_WKILL_on_windows_the_sessions_are_said_uncounted_without_ps_or_getuid(monkeypatch):
    monkeypatch.setattr(F.sys, "platform", "win32")
    monkeypatch.delattr(os, "getuid", raising=False)

    def no_ps(*a, **k):
        raise AssertionError("ps run on Windows")
    monkeypatch.setattr(F, "_asked", no_ps)
    with pytest.raises(F.Uncounted) as e:
        F._ps_lines()
    assert "Windows" in str(e.value)


def test_G18_1_WKILL_on_windows_setup_for_one_folder_stops_with_the_sessions_uncounted(tmp_path, monkeypatch):
    home, project = tmp_path / "home", tmp_path / "project"
    home.mkdir()
    project.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setattr(F.sys, "platform", "win32")
    monkeypatch.delattr(os, "getuid", raising=False)
    monkeypatch.setattr(os, "kill", no_kill)
    with pytest.raises(F.Refused) as e:
        F.check(str(project), home=str(home / ".pitboard"))
    said = str(e.value)
    assert "could not be counted" in said and "Windows" in said and said.endswith("Nothing changed.")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own process calls: the Windows leg")
def test_G18_1_WKILL_on_windows_itself_this_process_lives_and_an_ended_child_does_not(monkeypatch):
    monkeypatch.setattr(os, "kill", no_kill)
    assert F._lives(os.getpid()) is True
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=60)
    assert F._lives(child.pid) is False
