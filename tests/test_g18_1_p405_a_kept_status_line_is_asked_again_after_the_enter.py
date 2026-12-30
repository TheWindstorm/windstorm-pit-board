"""P405 (G18.1): where the plan keeps the status line as it is, setup looks at it once more after the person's Enter.

Seen 2026-12-23 on Linux, in 0.1.7's code and in 0.1.8's: a home set up for the account, brought to a newer version by
`pitboard setup --minimal --apply`. Its plan says "keep (already points at the wrapper)". While the command waited for
the Enter, another program set another status line. Setup wrote its files, said "keep" once more, and ended with "NOT
done" and `pitboard uninstall` as its one step, though a second setup was all that it took."""
import json

import pytest

from pitboard import setup
from test_g18_1_p381_what_another_program_wrote_since_the_plan_is_kept import DENY, MINE, WAITS, put, run
from test_g18_1_p381_what_another_program_wrote_since_the_plan_is_kept import set_up, text, world  # noqa: F401

LINE = {"type": "command", "command": "echo new"}


def ours(world, got):  # noqa: F811
    """Setup's steps are done and the setting names the wrapper. Its exit is 6 here all the same, as its last words
    say: no plugin is installed in the made account."""
    assert "NOT done" not in got[1] + got[2] and "Claude Code has no installed copy" in got[2], got
    return "statusline" in json.loads(world.read_text(encoding="utf-8"))["statusLine"]["command"]


def in_a_home_with_files_to_write(world):  # noqa: F811
    """A home set up for the account, with an earlier launcher copy in it: the next setup's plan has a file to write."""
    put(world, text(**MINE))
    assert ours(world, run("setup", "--minimal", "--apply"))
    copy = world.parent.parent / "pb" / "bin" / "pitboard"
    copy.write_text("#!/bin/sh\nexit 3\n")
    code, plan, _ = run("setup", "--minimal")
    assert code == 0 and "keep (already points at the wrapper)" in plan and "launcher" in plan
    return copy


@pytest.mark.parametrize("case", ["another status line", "the status line taken out", "the file gone", "emptied"])
def test_G18_1_P405_a_kept_status_line_changed_before_the_enter_stops_setup_with_nothing_written(
        world, monkeypatch, case):  # noqa: F811
    copy = in_a_home_with_files_to_write(world)
    now = json.loads(world.read_text(encoding="utf-8"))
    now.pop("statusLine")
    newer = {"another status line": text(**now, statusLine=LINE), "the status line taken out": text(**now),
             "the file gone": None, "emptied": ""}[case]
    code, out, err = set_up(monkeypatch, WAITS, lambda: put(world, newer))
    said = " ".join(err.split())
    assert (code, out) == (6, "") and "Nothing changed." in err, (code, out, err)
    assert "exit 3" in copy.read_text() and not list(copy.parent.glob("*.bak-*")), err
    assert "changed since the plan was read" in said and setup.PLAN_ANEW in said and "uninstall" not in said, err
    assert err.count("tell the person 1 of 1: ") == 1, err
    if newer:
        assert ours(world, run("setup", "--minimal", "--apply"))      # the step, taken


def test_G18_1_P405_control_another_key_changed_before_the_enter_stops_nothing(world, monkeypatch):  # noqa: F811
    copy = in_a_home_with_files_to_write(world)
    newer = text(**json.loads(world.read_text(encoding="utf-8")), **DENY)
    got = set_up(monkeypatch, WAITS, lambda: put(world, newer))
    assert ours(world, got) and world.read_text(encoding="utf-8") == newer and "exit 3" not in copy.read_text(), got
