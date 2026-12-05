"""P184: a line Pit Board hands for Windows names `python`, never `python3`, and sets no variable by a
VAR=value prefix.

Read 2026-12-03 in the code: on a stock Windows 11, `python3` is the Microsoft Store's app alias, which prints Windows'
own "Python was not found" and exits 9009 without reaching the script. The launcher's words below the Python floor
said "put one first on PATH as python3" on Windows too, and an unfinished uninstall's next step was
`PITBOARD_HOME=... python3 -I <leave.py>`, which neither cmd nor PowerShell runs. Windows is stood in for here
(sys.platform win32, os.name nt), around the code only.
"""
import os
import subprocess
import sys

import pytest

from pitboard import launch
from pitboard import leave as L


def test_G21_P184_below_the_floor_on_windows_the_words_name_python(monkeypatch):
    monkeypatch.setattr(launch, "_found", lambda: (3, 8, 20))
    monkeypatch.setattr(sys, "platform", "win32")
    code, out, err = launch.floor_refusal(["version"])
    assert (code, out) == (10, "")
    assert err.splitlines()[-1] == "pitboard: install Python 3.9 or newer, or put one first on PATH as python"
    assert "python3" not in err.replace(sys.executable, "")


@pytest.fixture
def win(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setattr(os, "name", "nt")
    monkeypatch.setattr(sys, "platform", "win32")
    return home


def _home(top, launcher=True):
    (top / "pitboard").mkdir(parents=True)
    (top / "pitboard" / "leave.py").write_text("# leave\n")
    if launcher:
        (top / "bin").mkdir()
        (top / "bin" / "pitboard").write_text("#!/bin/sh\n")
        (top / "pitboard" / "launch.py").write_text("# launch\n")
    return top


def _step(home):
    c = L.Census()
    c.failed, c.stopped = True, "OSError: x"
    return L.next_step(c, [str(home)], True)


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "leave-py-only"])
def test_G21_P184_on_windows_the_uninstall_step_is_python_by_full_path_with_no_prefix(win, launcher):
    for h in (_home(win / ".pitboard", launcher), _home(win / "other-pb", launcher)):
        lines, tell, line = _step(h)
        target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
        assert line == subprocess.list2cmdline([sys.executable, "-I", str(target)]) + (
            " uninstall --apply" if launcher else " --apply")
        assert "python3" not in line.replace(sys.executable, "") and "PITBOARD_HOME=" not in line and "&&" not in line and "||" not in line
        said = "\n".join(tell)
        if h.name == "other-pb":                              # a home that is not the default is said in words
            assert f"set PITBOARD_HOME to {h} first" in said
        else:
            assert "PITBOARD_HOME" not in said


@pytest.mark.skipif(os.name == "nt", reason="off Windows only: on Windows the step is the one the tests above read")
def test_G21_P184_off_windows_the_step_is_as_it_was(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    h = _home(home / "other-pb", launcher=False)
    assert _step(h)[2].startswith(f"PITBOARD_HOME={h} python3 -I ")


SPACED = os.path.join(os.sep, "Program Files", "Python39", "python.exe")


def _two_shells(text):
    """The labelled forms of a step: (PowerShell's lines, Command Prompt's lines)."""
    lines = text.split("\n")
    assert lines.count("In PowerShell:") == 1 and lines.count("In Command Prompt:") == 1, text
    a, b = lines.index("In PowerShell:"), lines.index("In Command Prompt:")
    return lines[a + 1:b], lines[b + 1:]


def test_G21_P184_a_python_path_with_a_space_is_said_for_each_shell(win, monkeypatch):
    monkeypatch.setattr(sys, "executable", SPACED)
    h = _home(win / ".pitboard")
    line = _step(h)[2]
    ps, cmd = _two_shells(line)
    target = str(h / "pitboard" / "launch.py")
    assert ps == ["& " + subprocess.list2cmdline([SPACED, "-I", target, "uninstall", "--apply"])]
    assert cmd == [subprocess.list2cmdline([SPACED, "-I", target, "uninstall", "--apply"])]
    assert cmd[0].startswith('"') and "&" not in cmd[0]


@pytest.mark.parametrize("spaced", [False, True], ids=["plain", "spaced"])
def test_G21_P184_with_claude_off_the_path_on_windows_the_step_is_one_command_a_line(win, monkeypatch, spaced):
    """The path a real Windows machine hit (2026-12-03): claude at a place of its own, not on the PATH."""
    if spaced:
        monkeypatch.setattr(sys, "executable", SPACED)
    h = _home(win / ".pitboard")
    place = str(win / "mise" / "claude.exe")
    monkeypatch.setattr(L, "claude_place", lambda: (place, None))
    monkeypatch.setattr(L, "_path_folders", lambda: [])
    text, code = L.no_claude(L.Census(), [str(h)], "claude plugin uninstall windstorm-pit-board@thewindstorm --scope user")
    assert code == L.INCOMPLETE and "one after the other:" in text
    steps = text.split("one after the other:\n", 1)[1]
    want = [subprocess.list2cmdline([place, "plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "user"]),
            subprocess.list2cmdline([sys.executable, "-I", str(h / "pitboard" / "launch.py"), "uninstall", "--apply"])]
    if spaced:
        ps, cmd = _two_shells(steps)
        assert cmd == want and ps == [want[0], "& " + want[1]]
        assert all("&" not in c for c in cmd)
    else:
        assert steps.split("\n") == want
    for c in steps.split("\n"):
        assert "&&" not in c and "||" not in c and "~" not in c and "PITBOARD_HOME=" not in c


def test_G21_P184_inside_a_sentence_a_line_for_two_shells_is_said_in_words(win, monkeypatch):
    monkeypatch.setattr(sys, "executable", SPACED)
    h = _home(win / ".pitboard")
    said = L._again_said([str(h)])
    assert said == f"Python ({SPACED}) on {h / 'pitboard' / 'launch.py'}, with"


def test_G21_P184_the_step_for_a_folder_changes_the_drive_too(win, monkeypatch):
    """In Command Prompt, cd to a folder on another drive leaves the drive as it was, so the next line ran in the
    window's old folder; pushd changes the drive there and is Push-Location in Windows PowerShell 5.1."""
    h = _home(win / ".pitboard")
    folder = win / "work" / "a"
    folder.mkdir(parents=True)
    monkeypatch.setattr(L, "claude_place", lambda: (str(win / "mise" / "claude.exe"), None))
    monkeypatch.setattr(L, "_path_folders", lambda: [])
    text, _ = L.no_claude(L.Census(), [str(h)], "claude plugin uninstall windstorm-pit-board@thewindstorm --scope local",
                          str(folder))
    steps = text.split("one after the other:\n", 1)[1].split("\n")
    assert steps[0] == subprocess.list2cmdline(["pushd", str(folder)])
    assert not any(s == "cd" or s.startswith("cd ") for s in steps)
