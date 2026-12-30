"""P20 (#144, G6.3): every stop the commands print says what happened first and the one next step once; where that
step is the person's, it is one numbered block ("tell the person 1 of N"), the last thing printed, with the line
that says to give it whole one line before it. A block is short, and no "Next step" line stands beside it.

Seen 2026-11-23, reading Pit Board against the family's rule that a tool carries what a person must hear: its stop
lines named a next step, but none was printed as the numbered block an agent pastes whole to the person.

This file holds setup's own stops (`setup --minimal`, the plan and the apply). Each is made to happen once, its words
are read, and then its step is taken as printed, in the state the stop left, and setup is run once more: it ends 0.
"""
import json
import os
import re

import pytest

from conftest import IS_ROOT, _UNREADABLE, a_path_alone, given_back, native, shut, unreadable

import modes
import winform as W
from claude_list import listed_for_the_account
from told import PASTE, head_faults
from pitboard import cli, leave, setup as S, store
from test_g18_1_p65_setup_stops import (CASES, FOLDER_MODE, NO_MODE_REFUSAL, ON_WINDOWS, file_no_write,  # noqa: F401
                                        for_the_shells, held_to_the_width, mark_cleared_as_printed,
                                        permission_goes_at_the_write, run, tmp_is_a_folder, world)

AFTER_A_WRITE = re.compile(r"pitboard: setup: stopped at step (\d+) of \d+ \(status line setting\): the system refused "
                           r"the write\.\n")
OWN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin", "pitboard")   # this checkout's
MOST = 7                                   # lines of a block: seen pasted whole by the smallest model, 2026-11-23


def block_faults(err, first="pitboard: "):
    """What is wrong with a stop's words by the rule, [] when nothing is. `first`: how the line that says what
    happened begins. On Windows a step said in each shell's own form is one step: its lines count as the one line it is
    on Linux and macOS, and only a shell's own line under its label may be wider than the CLI's width."""
    lines = err.rstrip("\n").split("\n")
    faults = []
    starts = [i for i, ln in enumerate(lines) if ln.startswith("tell the person 1 of ")]
    if len(starts) != 1:
        return [f"{len(starts)} numbered blocks, not one"]
    i = starts[0]
    n = int(lines[i][len("tell the person 1 of "):].split(":", 1)[0])
    if i < 2 or not PASTE.fullmatch(lines[i - 1]):
        faults.append(f"the line one before the block is {lines[i - 1] if i else None!r}, no head of a block")
    else:
        faults += head_faults(lines[i:], lines[i - 1])
    if not lines[0].startswith(first):
        faults.append(f"the first line does not say what happened: {lines[0]!r}")
    numbered = [ln.split(":", 1)[0] for ln in lines[i:] if ln.startswith("tell the person ")]
    if numbered != [f"tell the person {k} of {n}" for k in range(1, n + 1)]:
        faults.append(f"the block's numbers: {numbered}")
    if any(not (ln.startswith("tell the person ") or ln.startswith("  ")) for ln in lines[i:]):
        faults.append("something other than the block is printed after it")
    step = for_the_shells(lines[i:])
    most = len(lines) - i - len(step) + bool(step)
    if most > MOST:
        faults.append(f"the block is {most} lines, more than {MOST}")
    if any("Next step" in ln for ln in lines):
        faults.append("a Next step line stands beside the block")
    # The lines above are not P20's. A checkout's folder may be any length: measured as the home's own copy is named.
    if any(len(ln.replace(OWN, "~/.pitboard/bin/pitboard")) > cli.WIDTH
           for ln in held_to_the_width(lines[i - 1:]) if not a_path_alone(ln)):
        faults.append("a line of the block is over the CLI's width")
    return faults


def mended(home, pb):
    """The person's step for a read or write refused, or a file that is not JSON: their files as they were."""
    for back in list(_UNREADABLE):            # a file closed by Windows' access list opens by the list, not by a mode
        back()
    if home.exists():
        modes.chmod_folders(home, 0o755)
    claude = home / ".claude"
    claude.mkdir(exist_ok=True)
    sp = claude / "settings.json"
    if os.path.lexists(sp):
        os.chmod(sp, 0o644)
    sp.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))


def settled(home, pb, argv=("setup", "--minimal", "--apply")):
    """The step's last words, taken as printed: setup once more ends 0."""
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    code, out, err = run(*argv)
    return [] if code == 0 else [f"setup once more after the step: exit {code}\n{out}{err}"]


@pytest.fixture
def armed(world):
    home, pb = world
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command",
                                                                                "command": "echo mine"}}))
    os.chmod(home / ".claude" / "settings.json", 0o644)
    return home, pb


@pytest.mark.parametrize("case", CASES, ids=[c.__name__ for c in CASES])
def test_G6_3_P20_a_setup_that_stops_before_any_write_ends_with_one_block_and_its_step_works(armed, case):
    if ON_WINDOWS and case in FOLDER_MODE:
        pytest.skip(NO_MODE_REFUSAL)
    home, pb = armed
    want = native(case(home))                                 # P65's own words for this stop, whole
    faults = []
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
        code, out, err = run(*argv)
        faults += [] if err == want else [f"{' '.join(argv)}: what happened and the step are not said as:\n{want}"]
        faults += [f"{' '.join(argv)}: {f}" for f in ([f"exit {code}"] if code != 6 else []) + block_faults(err)]
    if ON_WINDOWS and case is file_no_write:                  # there the step has a line of its own: typed as printed
        faults += mark_cleared_as_printed(err, home / ".claude" / "settings.json")
    mended(home, pb)
    faults += settled(home, pb)
    assert not faults, "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_status_line_that_is_not_an_object_ends_with_one_block(armed):
    home, pb = armed
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": "echo mine"}))
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    mended(home, pb)
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_file_of_pit_boards_own_it_cannot_read_ends_with_one_block(armed):
    home, pb = armed
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    own = pb / "pitboard" / "leave.py"
    give_back = unreadable(own)
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    give_back()                                               # the step: read permission on that file
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_copy_of_pit_board_that_is_not_whole_ends_with_one_block(armed, monkeypatch):
    home, pb = armed
    real = S._read
    monkeypatch.setattr(S, "_read", lambda p: None if p.endswith("leave.py") else real(p))
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    monkeypatch.setattr(S, "_read", real)                     # the step: the plugin whole again
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


@pytest.mark.parametrize("fault", (tmp_is_a_folder, permission_goes_at_the_write), ids=lambda f: f.__name__)
def test_G6_3_P20_a_setup_that_stops_after_a_write_ends_with_one_block(armed, monkeypatch, fault):
    home, _ = armed
    pb = home / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    sp = home / ".claude" / "settings.json"
    real = leave.write_atomic
    fault(home, sp, monkeypatch)
    opened = given_back(home / ".claude", 0o755)
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    if not AFTER_A_WRITE.match(err):
        faults.append("the first line does not say at which step it stopped, and that the system refused the write")
    back = W.said([W.own_argv(pb, "uninstall", "--apply")]) if ON_WINDOWS else "~/pb/bin/pitboard uninstall --apply"
    if not W.ends_with_step(err, back):                       # the step's own line, whole, or each shell's
        faults.append("the block does not end with the line that takes the done steps back")
    monkeypatch.setattr(leave, "write_atomic", real)
    opened()
    for n in os.listdir(home / ".claude"):
        if n.endswith(".tmp") and os.path.isdir(home / ".claude" / n):
            os.rmdir(home / ".claude" / n)                    # the step: what the system refused, put right
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_home_that_cannot_be_made_ends_with_one_block(armed, monkeypatch):
    home, pb = armed
    closed = home / "shut"
    closed.mkdir()
    monkeypatch.setenv("PITBOARD_HOME", str(closed / "pb"))
    real = store.ensure_home

    def ensure_home():
        shut(closed, 0o555)
        return real()

    monkeypatch.setattr(store, "ensure_home", ensure_home)
    opened = given_back(closed, 0o755)
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    monkeypatch.setattr(store, "ensure_home", real)
    opened()                                                  # the step: put that right
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_record_setup_cannot_read_ends_with_one_block(armed):
    home, pb = armed
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    rec = pb / leave.SETUP_RECORD
    rec.write_text("{ not json")
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    os.rename(rec, home / "setup-record-moved-out.json")      # the step: move it out of the home, do not delete it
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_home_that_is_not_pit_boards_alone_ends_with_one_block(armed):
    home, pb = armed
    pb.mkdir()
    (pb / "notes.txt").write_text("mine\n")
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 2 else []) + block_faults(err)
    os.rename(pb / "notes.txt", home / "notes.txt")           # the step: move what it names out of that folder
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_setting_not_read_back_ends_with_one_block(armed, monkeypatch):
    home, pb = armed
    monkeypatch.setattr(S, "read_back", lambda *a: None)
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err, first="1. config file: ")
    if native("\nNOT done: the status line setting in ~/.claude/settings.json could not be read back.\n") not in err:
        faults.append("it does not say what was not done")    # P99: what it applied comes first
    code, out, more = run("uninstall", "--apply")             # the step: the way back it names, taken
    faults += [] if code == 0 and not pb.exists() else [f"uninstall after the stop: exit {code}\n{out}{more}"]
    assert not faults, "\n".join(faults) + "\n" + err


def test_G6_3_P20_a_setup_whose_commands_will_not_run_ends_with_one_block(armed):
    home, pb = armed                                          # P63 (c): no installed copy of Pit Board in this home
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err, first="1. config file: ")   # what it applied
    faults += [f"the install line is not printed: {ln}" for ln in S.INSTALL_LINES if f"\n  {ln}\n" not in err]
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err    # the step: installed, setup once more


def test_G6_3_P20_a_read_for_the_plan_that_fails_ends_with_one_block(armed, monkeypatch):
    home, pb = armed
    real = S.plan_minimal
    where = str(home / ".claude" / "settings.json")

    def refused(*a, **kw):                                    # made by hand: a read the plan makes, refused
        raise PermissionError(13, "Permission denied", where)
    monkeypatch.setattr(S, "plan_minimal", refused)
    code, out, err = run("setup", "--minimal", "--apply")
    faults = ([f"exit {code}"] if code != 6 else []) + block_faults(err)
    if native("~/.claude/settings.json") not in err.split("tell the person 1 of 1: ", 1)[-1]:
        faults.append("the block does not name the file it could not read")
    monkeypatch.setattr(S, "plan_minimal", real)              # the step: put that right
    assert not faults + settled(home, pb), "\n".join(faults) + "\n" + err
