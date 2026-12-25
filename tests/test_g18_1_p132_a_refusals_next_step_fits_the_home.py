"""P132 (#212, G18.1): a refusal's next step fits the home it refused. In both homes, the default one and one the
variable names, the step said first is the move: move what the lines above name out of that folder, then run setup
once more. The words about PITBOARD_HOME are printed only where the variable is set, and there they also say that
asks kept in the refused folder stay in it and are not shown from another folder.

Seen 2026-11-26 in made homes with the 0.1.3 release head, PITBOARD_HOME not set: with a file of the person's own in
~/.pitboard, setup's refusal ended "Unset PITBOARD_HOME, or set it to a new, empty folder. Nothing changed." The
variable was not set, so it could not be unset; a setup with it set to a new folder went through and the asks kept in
~/.pitboard were shown no more. The step that fits, moving the named file out, was not said.

Each test builds its own home."""
import io
import os

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, make_link
from pitboard import cli

STEP = "Move what is not Pit Board's out of that folder, then run setup once more."   # P20: in the person's block
KEPT = "asks kept in the refused folder stay in it and are not shown from another folder"
VARIABLE = "PITBOARD_HOME"
HOMES = ["the default home", "a home the variable names"]


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def world(tmp_path, monkeypatch, which):
    """A made HOME where setup was run, one ask is kept, and a file of the person's own then stands in Pit Board's home."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_LANE", "alpha")
    if which == "the default home":
        monkeypatch.delenv(VARIABLE, raising=False)
        pb = home / ".pitboard"
    else:
        pb = home / "other-pb"
        monkeypatch.setenv(VARIABLE, str(pb))
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    code, out, err = run_cli("add", "--title", "may I go on", "--suggested", "yes", "--why", "a trial")
    assert code == 0 and "may I go on" in run_cli("list")[1], (code, out, err)
    (pb / "notes-of-mine.txt").write_text("mine\n")
    return home, pb


@pytest.mark.parametrize("which", HOMES)
def test_G18_1_P132_the_step_said_first_is_the_move_and_taken_it_lets_setup_through_with_the_asks_kept(
        tmp_path, monkeypatch, which):
    home, pb = world(tmp_path, monkeypatch, which)
    faults, named = [], []
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        code, out, err = run_cli(*argv)
        assert code == 2 and "setup refused" in err, (code, out, err)
        lines = err.rstrip().splitlines()
        at = [i for i, ln in enumerate(lines) if ln.startswith("  home: ")]
        why = [ln for ln in lines if ln.startswith("  why: it holds things that are not Pit Board's: ")]
        assert len(at) == 1 and len(why) == 1 and (pb / "notes-of-mine.txt").read_text() == "mine\n", err
        named = why[0].split(": ", 2)[2].split(", ")
        after, flat, said = lines[at[0] + 1:], " ".join(err.split()), " ".join(argv)
        first = " ".join(" ".join(after).split("tell the person 2 of ")[0].split())    # P20: the block's first line
        if not after or after[0] != "Nothing changed.":
            faults.append(f"{said}: the line after the home is not Nothing changed.: {after[:1]}")
        if "tell the person 1 of " not in first or not first.endswith(STEP):
            faults.append(f"{said}: the step said first, in the person's block, is not the move: {first!r}")
        if [ln for ln in lines if len(ln) > 100]:
            faults.append(f"{said}: a line is wider than 100 columns")
        if which == "the default home":
            if VARIABLE in err:
                faults.append(f"{said}: the variable is not set, and the refusal speaks of {VARIABLE}")
        else:
            if VARIABLE not in flat or KEPT not in flat:
                faults.append(f"{said}: the variable is set, and its words or what becomes of the kept asks are not said")
            elif STEP in flat and flat.index(VARIABLE) < flat.index(STEP):
                faults.append(f"{said}: the words about the variable come before the move step")
    # The step, taken as said: what the lines above name is moved out of that folder, then setup once more.
    assert named == ["notes-of-mine.txt"], named
    for name in named:
        os.rename(pb / name, home / name)
    code, out, err = run_cli("setup", "--minimal", "--apply")
    assert code == 0, (code, out, err)
    assert "may I go on" in run_cli("list")[1]              # the kept ask is shown as before
    assert (home / "notes-of-mine.txt").read_text() == "mine\n" and not (pb / "notes-of-mine.txt").exists()
    assert not faults, "\n".join(faults)


def test_G18_1_P132_a_home_that_is_the_persons_home_folder_names_nothing_to_move_and_keeps_its_line(
        tmp_path, monkeypatch):
    """The variable names the person's home folder: no line above names a thing to move, so the move is not said."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / "letter.txt").write_text("mine\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv(VARIABLE, str(home))
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        code, out, err = run_cli(*argv)
        assert code == 2 and "why: it is your home folder" in err, (code, out, err)
        assert STEP not in err and "Move " not in err, err
        assert " ".join(err.split()).endswith("Unset PITBOARD_HOME, or set it to a new, empty folder.") \
            and "\nNothing changed.\n" in err, err                                    # P20: the step in the block
    assert sorted(os.listdir(home)) == [".claude", "letter.txt"]


def test_G18_1_P132_the_default_home_leading_to_the_home_folder_is_refused_without_a_word_of_the_variable(
        tmp_path, monkeypatch):
    """The variable is not set and ~/.pitboard leads to the person's home folder: the words about the variable would
    fit nothing here, and no line names a thing to move or to take away."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / "letter.txt").write_text("mine\n")
    make_link(home, home / ".pitboard")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv(VARIABLE, raising=False)
    faults = []
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        code, out, err = run_cli(*argv)
        assert code == 2 and "why: it is your home folder" in err, (code, out, err)
        if VARIABLE in err:
            faults.append(f"{' '.join(argv)}: the variable is not set, and the refusal speaks of {VARIABLE}")
        if STEP in err or "Move " in err:
            faults.append(f"{' '.join(argv)}: a move is said where no line names a thing to move")
        if "\nNothing changed.\n" not in err or "tell the person 1 of 1: " not in err:      # P20: then the block
            faults.append(f"{' '.join(argv)}: the refusal does not say Nothing changed. before the person's block")
    assert sorted(os.listdir(home)) == [".claude", ".pitboard", "letter.txt"] and os.path.islink(home / ".pitboard")
    assert not faults, "\n".join(faults)
