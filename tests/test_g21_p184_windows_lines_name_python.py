"""P184: a line Pit Board hands for Windows names `python`, never `python3`, and sets no variable by a
VAR=value prefix.

Read 2026-12-03 in the code: on a stock Windows 11, `python3` is the Microsoft Store's app alias, which prints Windows'
own "Python was not found" and exits 9009 without reaching the script. The launcher's words below the Python floor
said "put one first on PATH as python3" on Windows too, and an unfinished uninstall's next step was
`PITBOARD_HOME=... python3 -I <leave.py>`, which neither cmd nor PowerShell runs. Windows is stood in for here
(sys.platform win32, os.name nt), around the code only.
"""
import contextlib
import os
import re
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
    return home


@contextlib.contextmanager
def _nt(monkeypatch):
    """Windows stood in around Pit Board's call only: pytest builds a red test's report after the test, and on Python
    3.9 and 3.10 a Path made while os.name is "nt" is a WindowsPath, which POSIX refuses (the whole run stops)."""
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        m.setattr(sys, "platform", "win32")
        yield


def _home(top, launcher=True):
    (top / "pitboard").mkdir(parents=True)
    (top / "pitboard" / "leave.py").write_text("# leave\n")
    if launcher:
        (top / "bin").mkdir()
        (top / "bin" / "pitboard").write_text("#!/bin/sh\n")
        (top / "pitboard" / "launch.py").write_text("# launch\n")
    return top


# P216 changed the Windows form (each shell's own quoting, PowerShell first); these tests read P184's promise through
# it. The rule is written here on its own, from P216's words, not taken from the code: a word stays bare only when no
# shell needs quotes for it; PowerShell quotes in '...' (its five quote characters doubled) with & in front of a quoted
# program; Command Prompt and Git Bash in "...".
_BARE_ARG = re.compile(r"[A-Za-z0-9_.:=+/-][A-Za-z0-9_.:=@+/-]*\Z")
_BARE_PROGRAM = re.compile(r"[A-Za-z0-9_.-]+\Z")


def _bare(i, w):
    return bool((_BARE_PROGRAM if i == 0 else _BARE_ARG).match(w))


def _ps(argv):
    words = [w if _bare(i, w) else "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", w) + "'"
             for i, w in enumerate(argv)]
    return ("& " if words[0].startswith("'") else "") + " ".join(words)


def _cmd(argv):
    return " ".join(w if _bare(i, w) else f'"{w}"' for i, w in enumerate(argv))


def _said(cmds):
    """The text of a step for these commands, for paths that need no shell's own form (no $ ` ! % " in them)."""
    ps, cmd = [_ps(c) for c in cmds], [_cmd(c) for c in cmds]
    if ps == cmd:
        return "\n".join(ps)
    return "\n".join(["In PowerShell:"] + ps + ["In Command Prompt or Git Bash:"] + cmd)


def _step(home):
    c = L.Census()
    c.failed, c.stopped = True, "OSError: x"
    return L.next_step(c, [str(home)], True)


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "leave-py-only"])
def test_G21_P184_on_windows_the_uninstall_step_is_python_by_full_path_with_no_prefix(win, launcher, monkeypatch):
    for h in (_home(win / ".pitboard", launcher), _home(win / "other-pb", launcher)):
        with _nt(monkeypatch):
            lines, tell, line = _step(h)
        target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
        assert line == _said([[sys.executable, "-I", str(target)] + (["uninstall", "--apply"] if launcher else ["--apply"])])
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
    """The labelled forms of a step: (PowerShell's lines, Command Prompt's and Git Bash's lines), PowerShell's first."""
    lines = text.split("\n")
    both = "In Command Prompt or Git Bash:"
    assert lines.count("In PowerShell:") == 1 and lines.count(both) == 1, text
    a, b = lines.index("In PowerShell:"), lines.index(both)
    assert a == 0 and b > a, text
    return lines[a + 1:b], lines[b + 1:]


def test_G21_P184_a_python_path_with_a_space_is_said_for_each_shell(win, monkeypatch):
    monkeypatch.setattr(sys, "executable", SPACED)
    h = _home(win / ".pitboard")
    with _nt(monkeypatch):
        line = _step(h)[2]
    ps, cmd = _two_shells(line)
    target = str(h / "pitboard" / "launch.py")
    assert ps == [_ps([SPACED, "-I", target, "uninstall", "--apply"])] and ps[0].startswith("& '")
    assert cmd == [_cmd([SPACED, "-I", target, "uninstall", "--apply"])]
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
    with _nt(monkeypatch):
        text, code = L.no_claude(L.Census(), [str(h)],
                                 "claude plugin uninstall windstorm-pit-board@thewindstorm --scope user")
    assert code == L.INCOMPLETE and "one after the other:" in text
    steps = text.split("one after the other:\n", 1)[1]
    want = [[place, "plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "user"],
            [sys.executable, "-I", str(h / "pitboard" / "launch.py"), "uninstall", "--apply"]]
    assert steps == _said(want)
    ps, cmd = _two_shells(steps)                              # every program is named by its full path: always two
    assert cmd == [_cmd(c) for c in want] and ps == [_ps(c) for c in want]
    assert all("&" not in c for c in cmd) and all(p.startswith("& ") for p in ps)
    for c in steps.split("\n"):
        assert "&&" not in c and "||" not in c and "~" not in c and "PITBOARD_HOME=" not in c


def test_G21_P184_inside_a_sentence_a_line_for_two_shells_is_said_in_words(win, monkeypatch):
    monkeypatch.setattr(sys, "executable", SPACED)
    h = _home(win / ".pitboard")
    with _nt(monkeypatch):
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
    with _nt(monkeypatch):
        text, _ = L.no_claude(L.Census(), [str(h)],
                              "claude plugin uninstall windstorm-pit-board@thewindstorm --scope local", str(folder))
    steps = text.split("one after the other:\n", 1)[1]
    ps, cmd = _two_shells(steps)
    assert ps[0] == _ps(["pushd", str(folder)]) and cmd[0] == _cmd(["pushd", str(folder)])
    assert not any(s == "cd" or s.startswith("cd ") for s in steps.split("\n"))
