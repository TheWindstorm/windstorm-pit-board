"""P306: on Windows, the step uninstall hands for a home that is not the default one names that home in each shell's own
form also where the window's PITBOARD_HOME names it, so the step typed in a new window acts on the home it was made
for, as on Linux and macOS.

Read 2026-12-15 in the Windows legs of release 0.1.6's CI: the step left PITBOARD_HOME out when the home was the one
the window's PITBOARD_HOME named (leave.py next_step), so typed in a new window, where PITBOARD_HOME is not set, that
home's leave.py ran on the default home ("did not take that home off: nothing of Pit Board is here"); where the default
home holds Pit Board, the step takes Pit Board off the wrong home. P270 holds the step for a home that is not the one
PITBOARD_HOME names.

Built again 2026-12-15 from the real road (the maintainer's ruling, when the first build was withdrawn): a run stopped
with homes left hands a step for every one of them, each naming its own home, counted as steps, one for each home
(on Windows each step is a form for each shell, so its lines are more than its steps); and a run that leaves a home
with its files never says Pit Board is off this computer.
"""
import io
import os
import re
import shutil
import subprocess
import sys

import pytest

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import IS_ROOT, NO_CLAUDE_PATH, NOT_ON_WINDOWS_SH
from pitboard import cli, leave as L
import winform as W
from test_g21_p184_windows_lines_name_python import _home, _nt, _step
from test_g18_p216_every_line_runs_in_each_windows_shell import _env, _form_for, _run_in, _shells, forms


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


# The real road (the maintainer's ruling, 2026-12-15): the step is never built here by hand. An uninstall in a window whose
# PITBOARD_HOME names home A is stopped where the real road stops it, inside uninstall() before anything changed, and
# next_step gets whatever that road passes it. Read 2026-12-15 on Linux at 1a36f2b: the road passes the run's homes,
# the default one and A, and the step named the default home's launcher alone; typed in a new window it took the
# default home off and left A set up, its status line still running, with no word of A.

def _as(monkeypatch, user, pb):
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))


def _two_homes(tmp_path, monkeypatch):
    """Home A set up for real on an account of its own (two homes on one account are one status line chain: P133), the
    default home of the person's account set up for real beside it, with two open asks of the person's in it."""
    user, user_a = tmp_path / "user", tmp_path / "user A"
    default, a = user / ".pitboard", tmp_path / "home A" / "pb"
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    for pb, u in ((default, user), (a, user_a)):
        (u / ".claude").mkdir(parents=True)
        listed_for_the_account(u / ".claude")         # P63 (c): Pit Board installed, as on the README's road
        _as(monkeypatch, u, pb)
        err = io.StringIO()
        assert cli.main(["setup", "--minimal", "--apply"], stdout=io.StringIO(), stderr=err) == 0, err.getvalue()
        taken_off_by_claude_code(u / ".claude")       # P63 (c): then Claude Code's own uninstall took the plugin off
        assert (pb / "pitboard" / "launch.py").is_file()
    _as(monkeypatch, user, default)
    for n in (1, 2):
        words = tmp_path / f"ask{n}.txt"
        words.write_text(f"title: Ask {n} of the default home\nsuggested: yes\n", encoding="utf-8")
        err = io.StringIO()
        assert cli.main(["add", "--lane", "p306", "--kind", "question", "--stops-nothing", "--words", str(words)],
                        stdout=io.StringIO(), stderr=err) == 0, err.getvalue()
    return user, default, a


def _stopped_in_a_window_naming(a, monkeypatch):
    """The uninstall run in a window whose PITBOARD_HOME names A, stopped by an error it does not know inside
    uninstall() before anything changed. Returns (what it printed, the homes the road handed next_step)."""
    monkeypatch.setenv("PITBOARD_HOME", str(a))
    handed, real_next = [], L.next_step

    def spy(census, homes, apply):
        handed.append(list(homes))
        return real_next(census, homes, apply)

    def stop():
        raise OSError("stand-in: an error uninstall does not know")
    monkeypatch.setattr(L, "next_step", spy)
    monkeypatch.setattr(L, "claude_files", stop)
    o, e = io.StringIO(), io.StringIO()
    code = L.main(["--apply"], stdin=io.StringIO(""), stdout=o, stderr=e,
                  run=lambda args, **kw: subprocess.CompletedProcess(args, 0, "", ""))
    assert code != 0 and handed, o.getvalue() + e.getvalue()
    return o.getvalue() + e.getvalue(), handed[0]


def _one_homes_step(h):
    c = L.Census()
    c.failed, c.stopped = True, "OSError: x"
    return L.next_step(c, [str(h)], True)[2]


def _printed(text, *steps):
    """True where each step stands in what the run printed, in the order given. On Windows a step is a form for each
    shell, each on a line of its own, and the run prints those lines indented under its numbered tell block (seen on a
    Windows 10 seat, 2026-12-16): each line of each step is found in turn, after the one before."""
    at = 0
    for step in steps:
        for part in (x.strip() for x in str(step).splitlines()):
            if part:
                at = text.find(part, at)
                if at < 0:
                    return False
                at += len(part)
    return bool(steps)


def _steps_said(text):
    """The number of steps the words say are below, or None where they say none."""
    m = re.search(r"run the (\d+) steps below, one for each home, one after the other, each in the form for your "
                  r"window\.", " ".join(text.split()))
    return int(m.group(1)) if m else None


def _lone_colons(text):
    """Printed lines that are a colon alone: a path stands on a line of its own (P28), so a colon after it would be."""
    return [ln for ln in text.splitlines() if ln.strip() == ":"]


def test_G18_3_P306_the_step_of_a_stopped_run_names_every_home_it_has_each_with_its_own_setting(tmp_path,
                                                                                                monkeypatch):
    """(i) The step of the run stopped on the real road names every home the run has, A with its own PITBOARD_HOME,
    in the run's order; (iv) the default home's asks are not touched by the stop."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    text, homes = _stopped_in_a_window_naming(a, monkeypatch)
    assert [os.path.abspath(h) for h in homes] == [os.path.abspath(str(default)), os.path.abspath(str(a))], homes
    lines = [str(_one_homes_step(h)) for h in homes]
    assert all(lines), lines
    assert _printed(text, *lines), text                                        # each home's own line, in the run's order
    assert _steps_said(text) == len(lines) == 2, text                         # the words count the steps printed
    assert _lone_colons(text) == [], text                                     # no colon is left alone after a path:
    flat = " ".join(text.split())
    assert "For the first home: " in flat and "Then, for the next home: " in flat, text   # it stands before it
    assert "PITBOARD_HOME" in lines[1] and os.path.abspath(str(a)) in lines[1], lines[1]
    assert "Nothing changed." in text and (default / "lanes" / "p306.jsonl").is_file()


def test_G18_3_P306_on_every_system_the_windows_form_of_the_step_names_every_home(tmp_path, monkeypatch):
    """(i), the Windows form, read on every system (os.name nt stood in around the call only): from the homes the real
    road handed, each home's own line in each shell's form, A's setting PITBOARD_HOME."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    text, homes = _stopped_in_a_window_naming(a, monkeypatch)
    c = L.Census()
    c.failed, c.stopped = True, "OSError: x"
    with _nt(monkeypatch):
        lines, tell, line = L.next_step(c, homes, True)
        each = [str(_one_homes_step(h)) for h in homes]
    said = "\n".join(str(t) for t in tell)
    assert all(x and x in said for x in each), said
    assert _steps_said(said) == len(each) == said.count(W.PS_LABEL) == 2, said   # steps, one for each home: never the
    assert len([ln for ln in said.splitlines() if ln.startswith(("& ", '"', "cmd ", "env "))]) > 2, said   # lines
    assert said.find(each[0]) < said.find(each[1]) and "PITBOARD_HOME" in each[1], said


@NOT_ON_WINDOWS_SH
def test_G18_3_P306_typed_as_printed_in_a_new_window_every_home_comes_off_and_the_asks_stay(tmp_path, monkeypatch):
    """(ii) Each line of the step typed as printed in a new window of the person's account, which has no PITBOARD_HOME:
    every home comes off; (iv) the default home's asks are kept, readable, and named as kept."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    text, homes = _stopped_in_a_window_naming(a, monkeypatch)
    env = {k: v for k, v in os.environ.items() if k not in ("PITBOARD_HOME", "PITBOARD_LANE") + L.IN_SESSION}
    env.update(HOME=str(user), USERPROFILE=str(user))
    said = ""
    for h in homes:
        line = str(_one_homes_step(h))
        assert _printed(text, line), text
        r = subprocess.run(["sh", "-c", line], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=120)
        said += r.stdout + r.stderr
        assert r.returncode == 0, said
    assert not a.exists(), said                                              # A is taken off
    assert not (default / "pitboard").exists() and not (default / "bin").exists(), said   # the default home's own files
    assert (default / "lanes" / "p306.jsonl").read_text(encoding="utf-8").count("Ask ") == 2, said   # the asks stay
    assert "kept: 2 asks (2 open)" in said, said


@pytest.mark.skipif(sys.platform == "win32" or IS_ROOT, reason="a folder made read-only by its mode: Linux and macOS, "
                    "not as root")
def test_G18_3_P306_an_unfinished_run_never_says_pit_board_is_off_this_computer(tmp_path, monkeypatch):
    """(iii) A run that leaves a home of Pit Board's own with its files (A's folder cannot be changed) does not say
    "Pit Board is off this computer": it says Pit Board is not yet off, names that home, and hands its step."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    monkeypatch.setenv("PITBOARD_HOME", str(a))
    os.chmod(a, 0o555)
    try:
        o, e = io.StringIO(), io.StringIO()
        code = L.main(["--apply"], stdin=io.StringIO(""), stdout=o, stderr=e,
                      run=lambda args, **kw: subprocess.CompletedProcess(args, 0, "", ""))
    finally:
        os.chmod(a, 0o755)
    text = o.getvalue() + e.getvalue()
    assert code != 0 and (a / "pitboard" / "launch.py").is_file(), text
    assert "Pit Board is off this computer" not in text, text
    assert "Pit Board is not yet off this computer" in text and _printed(text, _one_homes_step(a)), text
    assert "Pit Board is not yet off this computer: the step below finishes it." in " ".join(text.split()), text


def _stopped(monkeypatch, pb, read_only):
    """The uninstall run in a window whose PITBOARD_HOME names pb, with those folders' modes set so it cannot finish."""
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    for f in read_only:
        os.chmod(f, 0o555)
    try:
        o, e = io.StringIO(), io.StringIO()
        code = L.main(["--apply"], stdin=io.StringIO(""), stdout=o, stderr=e,
                      run=lambda args, **kw: subprocess.CompletedProcess(args, 0, "", ""))
    finally:
        for f in read_only:
            os.chmod(f, 0o755)
    return code, o.getvalue() + e.getvalue()


@pytest.mark.skipif(sys.platform == "win32" or IS_ROOT, reason="a folder made read-only by its mode: Linux and macOS, "
                    "not as root")
def test_G18_3_P306_two_homes_left_say_the_steps_below_finish_it(tmp_path, monkeypatch):
    """(c), more than one step: both homes are left with their files, so the words name the steps, in the plural."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    code, text = _stopped(monkeypatch, a, [default, a])
    flat = " ".join(text.split())
    assert code != 0 and "Pit Board is off this computer" not in text, text
    assert flat.count("Pit Board is not yet off this computer: the steps below finish it. ") == 2, text
    assert "the step below finishes it" not in flat and _steps_said(text) == 2, text


@pytest.mark.skipif(sys.platform == "win32" or IS_ROOT, reason="a folder made read-only by its mode: Linux and macOS, "
                    "not as root")
def test_G18_3_P306_a_home_left_with_nothing_that_runs_points_to_no_step(tmp_path, monkeypatch):
    """(c), no step: the home's own code was gone before the run, so no step is handed, and the words point to none."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    for gone in ("pitboard", "bin"):
        shutil.rmtree(default / gone)
    code, text = _stopped(monkeypatch, default, [default])
    flat = " ".join(text.split())
    assert code != 0 and "nothing of Pit Board's that runs is left here" in flat, text
    assert "Pit Board is not yet off this computer. What it left in ~/.pitboard, and why, is named above" in flat, text
    assert "below finish" not in flat and "Pit Board is off this computer" not in text, text


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the forms are read on "
                    "every system above")
@pytest.mark.parametrize("shell", ["powershell", "cmd", "bash"])
def test_G18_3_P306_on_windows_each_line_typed_in_a_new_window_takes_its_home_off_and_the_asks_stay(
        tmp_path, monkeypatch, shell):
    """(ii) and (iv) on Windows: each home's line, in that shell's own form, typed in a new window of the person's
    account with no PITBOARD_HOME: every home comes off, the default home's asks are kept and named as kept."""
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    user, default, a = _two_homes(tmp_path, monkeypatch)
    text, homes = _stopped_in_a_window_naming(a, monkeypatch)
    env = _env(user, default)
    del env["PITBOARD_HOME"]                                                 # a new window: none
    root = os.environ.get("SystemRoot") or "C:\\Windows"                     # and, as every window has, Windows' own
    env["PATH"] = os.pathsep.join([env["PATH"], os.path.join(root, "System32"), root,       # folders: no claude here,
                                   os.path.join(root, "System32", "WindowsPowerShell", "v1.0")])  # cmd by its name
    said = ""
    for h in homes:
        line = _one_homes_step(h)
        assert _printed(text, line), text
        form = _form_for(shell, forms(line))
        assert form and len(form) == 1, line
        said += _run_in(shell, exe, form, env, str(tmp_path))
    assert not a.exists(), said
    assert not (default / "pitboard").exists(), said
    assert (default / "lanes" / "p306.jsonl").read_text(encoding="utf-8").count("Ask ") == 2, said
    assert _lone_colons(text) == [], text
    assert "kept: 2 asks (2 open)" in said, said
