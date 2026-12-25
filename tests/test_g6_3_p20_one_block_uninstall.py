"""P20 (#144, G6.3), uninstall's own stops (P122, P128, P133): where the step is the person's, it is the one numbered
block printed last, with the line to type, if any, on a line of its own in it; where the step is the agent's own (the
line it ran, again, naming the home it is for), the Next step line stays and there is no block. Each stop is made to
happen once, its words are read, and its step is taken as printed.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

import winform as W
from conftest import claude_code_shell, native, with_python
from pitboard import leave, winline
from test_g18_3_p122_stopped_in_the_middle import (run as uninstall, take, whole,  # noqa: F401
                                                   world as set_up)
from test_g18_3_p133_a_home_the_status_line_setting_names import (NO_RECORD, PLUGINS, World, other_case,  # noqa: F401
                                                                    quiet)
from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import WORLDS
from test_g6_3_p20_one_block import block_faults
from told import step_line, told


def sh(w, line):
    """The line by a shell whose HOME is the made home, with no PITBOARD_HOME: (exit code, its words). On Windows, where
    `sh` is not on every PATH, by Git Bash, found as Claude Code finds it, with a Python on the PATH as a person has."""
    if os.name == "nt" and not winline.git_bash():
        pytest.skip("no Git Bash on this Windows computer: the plugin's own launcher is a sh file")
    env = with_python({"HOME": str(w.home), "PATH": w.path, "LANG": "C.UTF-8"})
    r = subprocess.run([claude_code_shell("sh"), "-c", line], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", timeout=120, cwd=str(w.home))
    return r.returncode, r.stdout + r.stderr


def test_G6_3_P20_an_uninstall_stopped_by_a_removal_refused_ends_with_one_block_and_its_line_finishes(tmp_path,
                                                                                                    monkeypatch):
    home, pb = set_up(tmp_path, monkeypatch)
    real = os.remove

    def refused(p, *a, **kw):
        if str(p).endswith("api.json"):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p, *a, **kw)
    with monkeypatch.context() as m:
        m.setattr(os, "remove", refused)
        code, err = uninstall("--apply")
    faults = ([f"exit {code}"] if code != leave.INCOMPLETE else []) + block_faults(err, first="census:")
    got = told(err)                                           # the block names what to put right, by itself
    if not got or native("~/.pitboard/state/api.json") not in got[0][-1] or "PermissionError" not in got[0][-1]:
        faults.append("the block does not name the removal refused and why")
    line = step_line(err)                                     # the step: the removal let through, then the line
    rc, said = take(line, home) if line else (None, "no line to type")
    faults += [] if rc == 0 and whole(home, pb)[0] else [f"the line taken as printed: exit {rc}\n{said}"]
    assert not faults, "\n".join(faults) + "\n" + err


def test_G6_3_P20_an_uninstall_stopped_by_an_error_it_does_not_know_ends_with_one_block(tmp_path, monkeypatch):
    home, pb = set_up(tmp_path, monkeypatch)

    def broken(h):
        raise RuntimeError("a fault nobody planned for")
    with monkeypatch.context() as m:
        m.setattr(leave, "count_asks", broken)
        code, err = uninstall("--apply")
    faults = ([f"exit {code}"] if code == 0 else []) + block_faults(err, first="census:")
    got = told(err)                                           # the block says what happened, by itself
    if not got or "stopped by an error it does not know (" not in got[0][-1] \
            or "a fault nobody planned for" not in got[0][-1]:
        faults.append("the block does not say what stopped it")
    line = step_line(err)
    rc, said = take(line, home) if line else (None, "no line to type")
    faults += [] if rc == 0 and whole(home, pb)[0] else [f"the line taken as printed: exit {rc}\n{said}"]
    assert not faults, "\n".join(faults) + "\n" + err


def test_G6_3_P20_an_uninstall_that_finds_nothing_that_runs_left_ends_with_one_block(tmp_path, monkeypatch):
    home, pb = set_up(tmp_path, monkeypatch)
    real = os.rmdir

    def refused(p, *a, **kw):
        if os.path.basename(str(p)) == "pitboard" and os.path.dirname(str(p)) == str(pb):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p, *a, **kw)
    with monkeypatch.context() as m:
        m.setattr(os, "rmdir", refused)
        code, err = uninstall("--apply")
    faults = ([f"exit {code}"] if code != leave.INCOMPLETE else []) + block_faults(err, first="census:")
    got = told(err)
    if not got or got[1] is not None or "nothing of Pit Board's that runs is left here" not in got[0][-1]:
        faults.append("the block does not say that nothing that runs is left, with no line to type")
    real(pb / "pitboard")                                     # the step: look at what stayed, then delete it
    rest = [n for n in whole(home, pb)[1] if n != "lanes"]
    faults += [f"left after the step and not named: {n}" for n in rest if f"~/.pitboard/{n}" not in err and n not in err]
    assert not faults, "\n".join(faults) + "\n" + err


def test_G6_3_P20_an_uninstall_stopped_at_a_record_it_cannot_read_ends_with_one_block(tmp_path, monkeypatch):
    home, pb = set_up(tmp_path, monkeypatch)
    rec = pb / leave.SETUP_RECORD
    rec.write_text("{ not json")
    code, err = uninstall("--apply")
    faults = ([f"exit {code}"] if code == 0 else []) + block_faults(err, first="census:")
    got = told(err)                                           # the block names what to put right, by itself
    if not got or native("~/.pitboard/setup-record.json") not in got[0][-1] or "do not delete it" not in got[0][-1]:
        faults.append("the block does not name the record and that it is moved, not deleted")
    os.rename(rec, home / "setup-record-moved-out.json")      # the step: move it out of the home, do not delete it
    line = step_line(err)
    rc, said = take(line, home) if line else (None, "no line to type")
    faults += [] if rc == 0 else [f"the line taken as printed: exit {rc}\n{said}"]
    assert not faults, "\n".join(faults) + "\n" + err


@pytest.mark.parametrize("which", WORLDS)
def test_G6_3_P20_an_uninstall_whose_step_is_the_agents_own_line_keeps_its_next_step_and_has_no_block(
        tmp_path, monkeypatch, which):
    """A home the account's setting names and this run does not act for, with a copy that runs: the step is the
    agent's own (the line it ran, again, naming that home), so the Next step line stays and there is no block."""
    w = World(tmp_path / "n", monkeypatch, which)
    other_case(w, NO_RECORD)
    rc, said = sh(w, PLUGINS + " uninstall --apply")
    lines = said.rstrip("\n").split("\n")
    steps = [ln for ln in lines if "Next step" in ln]
    step = 1                                                  # the lines to type under it: one
    if os.name == "nt":                                       # or the line for that home in each shell's own form
        step = len(lines)
        for name in ("python3.exe", "python.exe"):            # the launcher runs the first of the two that answers
            own = W.said_for_home([W.own_argv(w.other, "uninstall", "--apply", python=os.path.join(
                os.path.dirname(sys.executable), name))], str(w.other)).split("\n")
            step = len(own) if lines[-len(own):] == ["  " + ln for ln in own] else step
    faults = [what for what, wrong in [
        (f"exit {rc}, not 11", rc != 11),
        (f"{len(steps)} Next step lines, not one", len(steps) != 1),
        ("a numbered block is printed", any(ln.startswith("tell the person ") for ln in lines)),
        ("the Next step line and its line to type are not the last two",
         len(lines) <= step or lines[-step - 1] not in steps),
    ] if wrong]
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.parametrize("which", WORLDS)
def test_G6_3_P20_an_uninstall_that_names_a_home_with_nothing_that_runs_ends_with_one_block(
        tmp_path, monkeypatch, which):
    w = World(tmp_path / "n", monkeypatch, which)
    other_case(w, NO_RECORD)
    shutil.rmtree(w.other / "bin")
    shutil.rmtree(w.other / "pitboard")
    rc, said = sh(w, PLUGINS + " uninstall --apply")
    faults = ([f"exit {rc}"] if rc != 11 else []) + block_faults(said, first="census:")
    got = told(said)
    if not got or got[1] is not None or "statusLine.command" not in got[0][-1]:
        faults.append("the block does not name the setting to take the wrapper out of, with no line to type")
    sp = w.home / ".claude" / "settings.json"                 # the step: the wrapper out of statusLine.command
    d = json.loads(sp.read_text())
    d.pop("statusLine", None)
    sp.write_text(json.dumps(d))
    rc, again = sh(w, PLUGINS + " uninstall --apply")         # then uninstall once more
    faults += [] if rc == 0 else [f"uninstall once more: exit {rc}\n{again}"]
    assert not faults, "\n".join(faults) + "\n" + said
