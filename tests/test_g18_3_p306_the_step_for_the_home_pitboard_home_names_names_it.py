"""P306: on Windows, the step uninstall hands for a home that is not the default one names that home in each shell's own
form also where the window's PITBOARD_HOME names it, so the step typed in a new window acts on the home it was made
for, as on Linux and macOS.

Read 2026-12-15 in the Windows legs of release 0.1.6's CI: the step left PITBOARD_HOME out when the home was the one
the window's PITBOARD_HOME named (leave.py next_step), so typed in a new window, where PITBOARD_HOME is not set, that
home's leave.py ran on the default home ("did not take that home off: nothing of Pit Board is here"); where the default
home holds Pit Board, the step takes Pit Board off the wrong home. P270 holds the step for a home that is not the one
PITBOARD_HOME names.
"""
import os
import subprocess
import sys

import pytest

from pitboard import leave as L
import winform as W
from test_g21_p184_windows_lines_name_python import _home, _nt, _step
from test_g18_p216_every_line_runs_in_each_windows_shell import LAUNCH, _env, _form_for, _run_in, _shells, forms


@pytest.fixture
def win(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home


def _cmds(h, launcher):
    target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
    return [[sys.executable, "-I", str(target)] + (["uninstall", "--apply"] if launcher else ["--apply"])]


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "launch-py-gone"])
def test_G18_3_P306_the_step_for_the_home_the_windows_pitboard_home_names_sets_it_in_each_shells_form(win, monkeypatch,
                                                                                                     launcher):
    """Windows stood in (os.name nt) around the call only, the window's PITBOARD_HOME naming the home itself: the step
    sets PITBOARD_HOME to that home in PowerShell's, Command Prompt's and Git Bash's own forms, as P270's step for a
    home it does not name does."""
    h = _home(win / "other-pb", launcher)
    monkeypatch.setenv("PITBOARD_HOME", str(h))
    with _nt(monkeypatch):
        lines, tell, line = _step(h)
    assert line == W.said_for_home(_cmds(h, launcher), str(h), L.NO_CMD_LINE), line
    assert list(forms(line)) == [W.PS_LABEL, W.CMD_LABEL, W.BASH_LABEL], line
    assert "\n".join(tell).endswith(line), tell


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "launch-py-gone"])
@pytest.mark.parametrize("window", ["no PITBOARD_HOME", "the default home's PITBOARD_HOME"])
def test_G18_3_P306_the_default_homes_step_still_carries_no_setting(win, monkeypatch, launcher, window):
    """The default home's step is as before: a new window's copy acts on the default home with no setting."""
    h = _home(win / ".pitboard", launcher)
    if window != "no PITBOARD_HOME":
        monkeypatch.setenv("PITBOARD_HOME", str(h))
    with _nt(monkeypatch):
        lines, tell, line = _step(h)
    assert line == W.said(_cmds(h, launcher)) and "PITBOARD_HOME" not in "\n".join(tell), line


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the forms are read on "
                    "every system above")
@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "launch-py-gone"])
@pytest.mark.parametrize("shell", ["powershell", "cmd", "bash"])
def test_G18_3_P306_on_windows_the_step_typed_in_a_new_window_takes_off_its_home_and_leaves_the_default_whole(
        tmp_path, monkeypatch, shell, launcher):
    """Home A set up for real on an account of its own (two homes on one account are one status line chain: P133),
    the default home of the person's account set up for real beside it. The step is made for A while this process's
    PITBOARD_HOME names A; its form for the shell is run in that shell in a new window of the person's account, which
    has no PITBOARD_HOME. A is taken off, and the default home is still there."""
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    user, user_a = tmp_path / "user", tmp_path / "user A"
    user.mkdir()
    user_a.mkdir()
    default, a = user / ".pitboard", tmp_path / "home A" / "pb"
    for pb, u in ((default, user), (a, user_a)):
        r = subprocess.run([sys.executable, "-I", LAUNCH, "setup", "--minimal", "--apply"], env=_env(u, pb),
                           cwd=str(tmp_path), capture_output=True, timeout=120)
        assert r.returncode == 0 and (pb / "pitboard" / "launch.py").is_file(), r.stdout + r.stderr
    if not launcher:
        (a / "pitboard" / "launch.py").unlink()
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(a))                              # this window names A
    lines, tell, line = _step(a)
    form = _form_for(shell, forms(line))
    assert form and len(form) == 1, line
    env = _env(user, default)
    del env["PITBOARD_HOME"]                                                 # a new window: none
    said = _run_in(shell, exe, form, env, str(tmp_path))
    assert not a.exists(), said                                              # the home the step names is taken off
    assert (default / "pitboard" / "launch.py").is_file(), said              # the default home is whole
