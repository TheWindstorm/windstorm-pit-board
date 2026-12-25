"""P20 (#144, G6.3), the stops of `setup --folder` and `pitboard page` whose step is the person's: a folder for the
lane (the home folder, or a folder with more than one session), the undo of a setup for one folder that could not
put the folder back, and a page that cannot be written over what is not Pit Board's. Each ends with the one numbered
block, printed last; each is made to happen once, its words are read, and its step is taken as printed.
"""
import os
import shlex
import sys

import pytest

import winform as W
from pitboard import folder as F
from test_g21_4_p23_the_folder_installers_reads import MINE, NOT_ROOT, ls_of, rec_of, run, world  # noqa: F401
from test_g18_3_p122_stopped_in_the_middle import take
from test_g6_3_p20_one_block import block_faults
from told import step_line, told
from conftest import closed_or_skip, given_back, make_link, typed_in_the_shell


def words_typed(line):
    """What the printed line hands Pit Board, as a shell reads it: the words after the program. On Windows the line is
    Git Bash's of the step's forms, and its program is Python with -I and the home's launch.py."""
    words = [os.path.expanduser(w) for w in shlex.split(typed_in_the_shell(line))]
    return words[3:] if words[0] == sys.executable else words[1:]


def faults_of_the_form(line):
    """On Windows a line a person is handed is said in each shell's own form (P184, P216)."""
    if os.name != "nt" or (line or "").startswith(W.PS_LABEL + "\n"):
        return []
    return [f"the step is not said in each shell's own form, so not for PowerShell: {line!r}"]


def test_G6_3_P20_setup_for_one_folder_in_the_home_folder_ends_with_one_block(world):
    home, lane, close = world
    code, said = run("setup", "--folder", str(home), "--apply")
    faults = ([f"exit {code}"] if code != 2 else []) + block_faults(said)
    got = told(said)
    if not got or "Give the lane its own folder first." not in got[0][-1]:
        faults.append("the block does not give the step")
    code, plan = run("setup", "--folder", str(lane("own")))   # the step: a folder of its own; setup's plan there
    faults += [] if code == 0 else [f"setup --folder in a folder of its own: exit {code}\n{plan}"]
    assert not faults, "\n".join(faults) + "\n" + said


def test_G6_3_P20_setup_for_one_folder_with_two_sessions_in_it_ends_with_one_block(world, monkeypatch):
    home, lane, close = world
    shared = lane("shared")
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None:
                        [1, 2] if os.path.realpath(folder) == os.path.realpath(shared) else [])
    code, said = run("setup", "--folder", str(shared), "--apply")
    faults = ([f"exit {code}"] if code != 2 else []) + block_faults(said)
    got = told(said)
    if not got or "2 Claude Code sessions" not in got[0][-1] or "its own folder first." not in got[0][-1]:
        faults.append("the block does not say how many sessions, with the step")
    code, plan = run("setup", "--folder", str(lane("own")))   # the step: this lane in a folder of its own
    faults += [] if code == 0 else [f"setup --folder in a folder of its own: exit {code}\n{plan}"]
    assert not faults, "\n".join(faults) + "\n" + said


@NOT_ROOT
@pytest.mark.parametrize("ends", [0, 1])
def test_G6_3_P20_a_setup_for_one_folder_whose_undo_could_not_put_it_back_ends_with_one_block(world, monkeypatch, ends):
    home, lane, close = world
    a = lane("a", MINE)
    monkeypatch.setenv("P23_STAND_IN", f"shut{ends}")
    opened = given_back(ls_of(a), 0o600)
    code, said = run("setup", "--folder", str(a), "--apply")
    closed_or_skip(ls_of(a))
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(said)
    line = step_line(said)
    faults += faults_of_the_form(line)
    opened()                                                  # the step: what stops the file being read, put right
    monkeypatch.delenv("P23_STAND_IN")
    code, again = run(*words_typed(line)) if line else (None, "no line to type")      # then the line, as printed
    if code != 0 or ls_of(a).read_text() != MINE or rec_of(a).exists():
        faults.append(f"the line taken as printed ({line!r}): exit {code}, the folder not put back\n{again}")
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.parametrize("what", ["a file of the person's", "a link named views"])
def test_G6_3_P20_a_page_that_cannot_be_written_over_what_is_not_pit_boards_ends_with_one_block(world, what):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    views = home / ".pitboard" / "views"
    aside = home / "aside"
    aside.mkdir()
    if what == "a link named views":
        (aside / "theirs").mkdir()
        make_link(str(aside / "theirs"), str(views))
        mine = views
    else:
        views.mkdir(exist_ok=True)
        mine = views / "asks.html"
        mine.write_text("<p>my own notes</p>\n")
    code, said = run("page")
    faults = ([f"exit {code}"] if code != 1 else []) + block_faults(said)
    line = step_line(said)
    os.rename(str(mine), str(aside / ("moved-" + mine.name)))  # the step: move it somewhere else, then the line
    faults += faults_of_the_form(line)
    if line and os.name == "nt":                               # Windows' own form: by a real shell, as printed
        code, again = take(line, home)
    else:
        code, again = run(*words_typed(line)) if line else (None, "no line to type")
    faults += [] if code == 0 else [f"the line taken as printed ({line!r}): exit {code}\n{again}"]
    assert not faults, "\n".join(faults) + "\n" + said
