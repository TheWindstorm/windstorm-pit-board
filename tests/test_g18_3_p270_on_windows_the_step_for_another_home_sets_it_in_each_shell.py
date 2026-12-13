"""P270: on Windows, where an uninstall's step is for a home that is neither the default nor the one PITBOARD_HOME
names, every part of the step is a line in each shell's own form, under that shell's name, so that pasted whole in
that shell the step finishes for that home whatever PITBOARD_HOME the window holds; never a part said only in words.

Seen 2026-12-12 on reading pitboard/leave.py (next_step): the person's block said "set PITBOARD_HOME to <home> first,
in the window you type the line in" in words only, and the lines under it carried no setting. A set PITBOARD_HOME wins
over the home a copy sits in (pitboard/launch.py), so in a window that held another home's PITBOARD_HOME the step as
printed took Pit Board off that other home, not the one it named.
"""
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import leave as L
import winform as W
from test_g21_p184_windows_lines_name_python import _home, _nt, _step
from test_g18_p216_every_line_runs_in_each_windows_shell import LAUNCH, _env, _form_for, _run_in, _shells, forms

WORDS = "in the window you type the line in"


@pytest.fixture
def win(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "leave-py-only"])
@pytest.mark.parametrize("window", ["no PITBOARD_HOME", "another home's PITBOARD_HOME"])
def test_G18_3_P270_the_step_for_another_home_sets_pitboard_home_in_each_shells_own_form(win, monkeypatch, launcher,
                                                                                           window):
    """Windows stood in (os.name nt) around the call only. The default home's step carries no setting, as before; the
    other home's step sets PITBOARD_HOME to that home in PowerShell's, Command Prompt's and Git Bash's own forms, each
    under its name, the window's value put back; nothing of it is said in words."""
    if window != "no PITBOARD_HOME":
        monkeypatch.setenv("PITBOARD_HOME", str(win / "a-third-home"))
    default, other = _home(win / ".pitboard", launcher), _home(win / "other-pb", launcher)
    for h in (default, other):
        with _nt(monkeypatch):
            lines, tell, line = _step(h)
        target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
        cmds = [[sys.executable, "-I", str(target)] + (["uninstall", "--apply"] if launcher else ["--apply"])]
        said = "\n".join(tell)
        assert WORDS not in said and "set PITBOARD_HOME to" not in said, said          # never in words only
        if h == default:
            assert line == W.said(cmds), line
            assert "PITBOARD_HOME" not in line and "PITBOARD_HOME" not in said, said
        else:
            assert line == W.said_for_home(cmds, str(h), L.NO_CMD_LINE), line
            got = forms(line)
            assert list(got) == [W.PS_LABEL, W.CMD_LABEL, W.BASH_LABEL], line            # each shell under its name
            assert said.endswith(line), said                                             # the block hands the line


@pytest.mark.skipif(os.name == "nt", reason="off Windows only: on Windows the step is the one the tests here read")
def test_G18_3_P270_off_windows_the_step_is_as_it_was(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(home / "a-third-home"))
    h = _home(home / "other-pb", launcher=False)
    lines, tell, line = _step(h)
    assert line.startswith(f"PITBOARD_HOME={h} python3 -I ") and WORDS not in "\n".join(tell)


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the forms are read on "
                    "every system above")
@pytest.mark.parametrize("shell", ["powershell", "cmd", "bash"])
def test_G18_3_P270_on_windows_each_form_run_in_its_own_shell_takes_off_the_home_it_names(tmp_path, monkeypatch, shell):
    """Two homes set up for real, each on an account of its own (two homes on one account are one status line chain,
    and uninstall follows a wrapper into the home it leads to: P133). The step is made for home A while this process
    names neither; its form for the shell is run in that shell, in a window of A's account whose PITBOARD_HOME is
    home B. A is taken off, B is still there, and the window's PITBOARD_HOME is B again after the line (PowerShell's
    finally; Command Prompt's child; Git Bash's env)."""
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    user, user_b = tmp_path / "user", tmp_path / "user B"
    user.mkdir()
    user_b.mkdir()
    a, b = tmp_path / "home A" / "pb", tmp_path / "home B" / "pb"
    for pb, u in ((a, user), (b, user_b)):
        r = subprocess.run([sys.executable, "-I", LAUNCH, "setup", "--minimal", "--apply"], env=_env(u, pb),
                           cwd=str(tmp_path), capture_output=True, timeout=120)
        assert r.returncode == 0 and (pb / "pitboard" / "launch.py").is_file(), r.stdout + r.stderr
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "a third home"))      # this process names neither A nor B
    lines, tell, line = _step(a)
    assert WORDS not in "\n".join(tell), tell
    form = _form_for(shell, forms(line))
    assert form and len(form) == 1, line
    show = {"powershell": "echo \"window: $env:PITBOARD_HOME\"", "cmd": "echo window: %PITBOARD_HOME%",
            "bash": 'echo "window: $PITBOARD_HOME"'}[shell]
    said = _run_in(shell, exe, form + [show], _env(user, b), str(tmp_path))
    assert not a.exists(), said                                             # the home the step names is taken off
    assert (b / "pitboard" / "launch.py").is_file(), said                   # the window's own home is still there
    assert f"window: {b}" in said, said                                     # and the window still names it
