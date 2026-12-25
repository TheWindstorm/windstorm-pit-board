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
from pitboard import folder as F, leave as L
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


@NOT_ROOT
@pytest.mark.parametrize("where", ["the default home", "another home"])
@pytest.mark.parametrize("copy", ["the home has its copy", "the home has none yet"])
@pytest.mark.parametrize("ends", ["its undo could not read the file", "its undo failed too"])
def test_G6_3_P20_the_step_after_a_folders_undo_that_failed_is_in_each_shells_own_form(
        world, monkeypatch, ends, copy, where):
    """Windows stood in from the undo's end on, where the step is made: setup for one folder refuses there today. On
    Linux and macOS the line starts a file that is there: a plain terminal knows no bare `pitboard` (P162)."""
    home, lane, close = world
    pb = home / (".pitboard" if where == "the default home" else "other pb")
    monkeypatch.setenv("USERPROFILE", str(home))
    if where == "another home":
        monkeypatch.setenv("PITBOARD_HOME", str(pb))
    if copy == "the home has its copy":
        assert run("setup", "--minimal", "--apply")[0] == 0
    real = F.undo

    def stopped(system):
        a = lane("a " + system, MINE)
        monkeypatch.setenv("P23_STAND_IN", "shut1" if copy == "the home has none yet" else "shut0")   # 1: it fails
        opened = given_back(ls_of(a), 0o600)
        with monkeypatch.context() as m:
            def undo(*args, **kw):
                try:
                    if ends == "its undo failed too":
                        raise PermissionError(13, "Permission denied", str(ls_of(a)))
                    return real(*args, **kw)
                finally:
                    if system == "win":
                        m.setattr(os, "name", "nt")
                        m.setattr(sys, "platform", "win32")
            m.setattr(F, "undo", undo)
            try:
                F.apply(str(a))
                said = "it went through"
            except F.NotUndone as e:
                said = e.tell[-1]
            except Exception as e:  # noqa: BLE001
                said = f"another error: {type(e).__name__}: {e}"
        opened()
        monkeypatch.delenv("P23_STAND_IN")
        return a, said

    a, said = stopped("win")
    launch = pb / "pitboard" / "launch.py" if copy == "the home has its copy" else os.path.join(
        os.path.dirname(os.path.abspath(F.__file__)), "launch.py")
    cmds = [[sys.executable, "-I", str(launch), "uninstall", "--folder", str(a), "--apply"]]
    want = W.said(cmds) if where == "the default home" else W.said_for_home(cmds, str(pb), L.NO_CMD_LINE)
    faults = [] if said.endswith(", then run:\n" + want) else [f"on Windows, wanted:\n{want}\nsaid:\n{said}"]
    if os.name == "nt":                                         # the words of the other systems are not made there
        assert not faults, "\n".join(faults)
        return
    a, said = stopped("posix")
    line = said.split("\n", 1)[-1]
    words = [os.path.expanduser(w) for w in shlex.split(line) if not w.startswith("PITBOARD_HOME=")]
    if not os.path.isfile(words[0]):
        faults.append(f"a plain terminal finds no such program: {line!r}")
    code, again = run(*words[1:])                               # the line, as printed
    if code != 0 or ls_of(a).read_text() != MINE or rec_of(a).exists():
        faults.append(f"the line taken as printed ({line!r}): exit {code}, the folder not put back\n{again}")
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("where", ["the default home", "another home"])
def test_G6_3_P20_the_way_back_setup_for_one_folder_names_is_in_each_shells_own_form(world, monkeypatch, where):
    home, lane, close = world
    pb = home / (".pitboard" if where == "the default home" else "other pb")
    a = lane("a b", MINE)
    before = F.must_hear(str(a), home=str(pb))[-1]
    if os.name != "nt":                                                      # the control: the one line elsewhere
        assert before.endswith(f"uninstall --folder {shlex.quote(str(a))} --apply") and "bin/pitboard" in before
    monkeypatch.setattr(F, "installed_here", lambda *x: False)
    monkeypatch.setenv("USERPROFILE", str(home))
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        m.setattr(sys, "platform", "win32")
        said = F.must_hear(str(a), home=str(pb))[-1]
    assert said.endswith("\n" + W.said([[
        sys.executable, "-I", str(pb / "pitboard" / "launch.py"), "uninstall", "--folder", str(a), "--apply"]])), said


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
