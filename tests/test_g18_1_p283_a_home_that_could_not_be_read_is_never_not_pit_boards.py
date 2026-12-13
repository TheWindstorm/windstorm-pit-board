"""P283 (#442, G18.1): where setup cannot read Pit Board's home or a folder in it, it says which path could not be
read and why, never that something in it is not Pit Board's, and never to move anything out. Seen 2026-12-13 on Linux
(the home closed; its state folder closed) and on GitHub's Windows runners (a home whose path holds a double quote).
Uninstall's words read from the same list, and the step for a setup record that could not be read, are held to the
same. A folder that could not be read still keeps everything in it.
"""
import os
import sys

import pytest

from pitboard import leave as L
from conftest import native
from test_g21_4_p23_the_folder_installers_reads import NOT_ROOT, run, world  # noqa: F401
from told import told

ON_WINDOWS = sys.platform == "win32"
# A folder is closed by its mode on Linux and macOS. On Windows it is closed by its access list, and GitHub's runner
# lists a folder past a deny (its account holds the backup privilege), so these cases are read on Linux and macOS.
CLOSED_BY_MODE = pytest.mark.skipif(ON_WINDOWS, reason="P283: a folder closed to listing is made by its mode here; "
                                    "GitHub's Windows runner lists past an access-list deny (backup privilege)")
FALSE_WORDS = ("not Pit Board's: .", "not Pit Board's: state", "Move what is not Pit Board's out of that folder",
               "set it to a new, empty folder")


def _faults(code, said, *, closed, theirs=None):
    faults = [] if code == 6 else [f"exit {code}, wanted 6"]
    faults += [f"said {w!r}" for w in FALSE_WORDS if w in said]
    if "could not read" not in said or native(closed) not in said:
        faults.append(f"does not say that {closed} could not be read")
    for ln in said.splitlines():
        if "not Pit Board's" in ln and native(closed) in ln and "could not read" not in ln:
            faults.append(f"the closed path is said beside not Pit Board's: {ln!r}")
    if theirs and not any("not Pit Board's" in ln and theirs in ln for ln in said.splitlines()):
        faults.append(f"{theirs}, which is not Pit Board's, is not said as such")
    if "Nothing changed." not in said:
        faults.append("no 'Nothing changed.'")
    return faults


@NOT_ROOT
@CLOSED_BY_MODE
def test_G18_1_P283_a_home_closed_to_this_user_is_said_as_could_not_be_read_and_its_step_works(world):
    home, lane, close = world
    pb = home / ".pitboard"
    pb.mkdir()
    close(pb, 0)
    code, said = run("setup", "--minimal")
    faults = _faults(code, said, closed="~/.pitboard")
    got = told(said)
    if not got or "readable by this user" not in got[0][-1] or "Move" in got[0][-1]:
        faults.append(f"the step is not to make it readable: {got}")
    os.chmod(pb, 0o700)                                       # the step: the folder made readable, then setup again
    code, again = run("setup", "--minimal")
    faults += [] if code == 0 else [f"setup once more after the step: exit {code}\n{again}"]
    assert not faults, "\n".join(faults) + "\n" + said


@NOT_ROOT
@CLOSED_BY_MODE
@pytest.mark.parametrize("beside", [None, "notes.txt"])
def test_G18_1_P283_an_own_folder_closed_is_said_as_could_not_be_read_and_a_true_stranger_as_not_pit_boards(world, beside):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    (pb / "state").mkdir(exist_ok=True)
    if beside:
        (pb / beside).write_text("mine\n")
    close(pb / "state", 0)
    code, said = run("setup", "--minimal")
    faults = _faults(code, said, closed="~/.pitboard/state", theirs=beside)
    got = told(said)
    step = got[0][-1] if got else ""
    if "readable by this user" not in step:
        faults.append(f"the step is not to make it readable: {step!r}")
    if beside and "move what is not Pit Board's out of that home" not in step:
        faults.append(f"the step does not move the stranger out: {step!r}")
    if not beside and "move" in step.lower():
        faults.append(f"a step moves something: {step!r}")
    assert (pb / "state").is_dir() and not faults, "\n".join(faults) + "\n" + said


def test_G18_1_P283_a_home_path_that_is_a_file_is_said_as_a_file(world):
    home, lane, close = world
    (home / ".pitboard").write_text("a file of the person's\n")
    code, said = run("setup", "--minimal")
    faults = [] if code == 6 else [f"exit {code}, wanted 6"]
    faults += [f"said {w!r}" for w in FALSE_WORDS if w in said]
    if "it is a file, not a folder" not in said:
        faults.append("does not say that the home is a file")
    if (home / ".pitboard").read_text() != "a file of the person's\n":
        faults.append("the file was changed")
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.skipif(not ON_WINDOWS, reason="P283: a name holding a double quote is one Windows cannot hold; Linux and "
                    "macOS hold it, and P99's test reads that home there")
def test_G18_1_P283_on_windows_a_home_whose_path_holds_a_double_quote_names_the_character(world, monkeypatch):
    home, lane, close = world
    monkeypatch.setenv("PITBOARD_HOME", str(home / 'pb"home'))
    code, said = run("setup", "--minimal")
    faults = [] if code == 6 else [f"exit {code}, wanted 6"]
    faults += [f"said {w!r}" for w in FALSE_WORDS if w in said]
    if "a character this version cannot write" not in said or "'\"'" not in said:
        faults.append("the character is not named")
    assert not faults, "\n".join(faults) + "\n" + said


def test_G18_1_P283_a_refused_homes_character_is_never_cut_off_its_line():
    """Seen 2026-12-13 on GitHub's Windows runner: the refusal of a home holding a double quote was one 132-column
    line, cut to the width before the character it is there to name. Both sentences that refuse a home this version
    cannot write (the status line setting on Windows, and P99's one word) are held here on every system, as printed
    after "pitboard: setup: ", for every character Windows' check refuses and some the one-word check can meet."""
    from pitboard import cli, setup as S
    windows = '"$`' + "".join(chr(n) for n in range(32))
    one_word = ";!*?\\\t\n\x7f\u2028\u00a0"
    faults = []
    for where, chars in (("in the status line setting on Windows", windows), ("as one word", one_word)):
        for c in chars:
            said = "pitboard: setup: " + S.odd_words(os.path.join("home", "pb"), c, where)
            first = said.splitlines()[0]
            if cli.fit(said) != said or repr(c) not in first:
                faults.append(f"{where}, {c!r}: {first!r} ({len(first)} columns, {cli.WIDTH} the width)")
    assert not faults, "\n".join(faults)


@NOT_ROOT
@CLOSED_BY_MODE
def test_G18_1_P283_uninstalls_words_say_a_closed_folder_as_could_not_be_read(world):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    (pb / "state").mkdir(exist_ok=True)
    (pb / "notes.txt").write_text("mine\n")
    close(pb / "state", 0)
    why = L.not_deleted_why(str(pb))
    census = L.Census()
    L.delete_kept(str(pb), 0, census)
    kept = " ".join(str(x) for r in census.rows for x in r)
    faults = []
    for said in (why, kept):
        if "state (could not be read" in said or "state is there too" in said:
            faults.append(f"the closed folder is said as not Pit Board's: {said!r}")
        if native("~/.pitboard/state") not in said or "could not" not in said:
            faults.append(f"the closed folder is not said as could not be read: {said!r}")
        if "notes.txt" not in said:
            faults.append(f"the stranger is not said: {said!r}")
    if "readable by this user" not in why:
        faults.append(f"no step to make it readable: {why!r}")
    assert not faults, "\n".join(faults)


@NOT_ROOT
@CLOSED_BY_MODE
def test_G18_1_P283_a_setup_record_in_a_home_closed_to_this_user_is_never_to_be_moved_out(world):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    assert L.record_step(str(pb)).startswith("Move that file out")       # an open home: the file can be moved
    close(pb, 0)
    step = L.record_step(str(pb))
    assert "Move" not in step and "readable by this user" in step and native("~/.pitboard") in step, step


@NOT_ROOT
@CLOSED_BY_MODE
def test_G18_1_P283_a_folder_that_could_not_be_read_still_keeps_everything(world):
    home, lane, close = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    (pb / "state").mkdir(exist_ok=True)
    close(pb / "state", 0)
    found = L.foreign(str(pb))
    assert found == ["state (could not be read: PermissionError)"], found        # every road that deletes reads this
    assert L.home_read(str(pb))[0] == [] and [n for n, _ in L.home_read(str(pb))[1]] == ["state"]
