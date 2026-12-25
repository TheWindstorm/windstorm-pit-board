"""P400 (G18.3): the account's uninstall where a folder that Claude Code's list names was deleted. Seen 2026-12-23 with
the real Claude Code 2.1.356 on Linux in made homes, with 0.1.6 and the code of 0.1.7: `uninstall --apply` said "the
claude command is not on the PATH", which it was, and its one step was the same line again, each time. The program was
started in the folder that was not there, and that error was read as a program that was not there. The step now names
the folder: an empty one in its place, and the line finishes.
"""
import errno
import os
import shutil

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import NAME, PLAIN, listed, made  # noqa: F401
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import POINTS, parts, row
from test_g18_3_uninstall import run_cli

FALSE = ("not on the PATH", "was not found", "Pit Board is off", "own files are removed")


def one(text):
    return " ".join(text.split())


@pytest.mark.parametrize("account", [False, True], ids=["the folder alone", "the account too"])
def test_G18_3_P400_a_deleted_folder_is_named_with_its_step_and_never_a_missing_claude(made, account):  # noqa: F811
    home, lane, ls = made(PLAIN, account)
    pb, st = home / ".pitboard", home / ".claude" / "settings.json"
    shutil.rmtree(lane)
    for more in ((), ("--apply",)):                           # the plan says what --apply does
        code, out, err = run_cli("uninstall", *more)
        rows, block = parts(out)[-1]
        mine = row(rows, f"Pit Board in {L._short(str(lane))}")
        assert code == L.INCOMPLETE and "is not there" in mine and POINTS in mine, (code, out, err)
        assert not [w for w in FALSE if w in out] and f"cd {lane}" not in out, out         # no line that cannot work
        first, then = block.split("tell the person 2 of 2: ")
        assert "make an empty folder there" in one(first) and lane.name in first, out
        assert "uninstall --apply" in then, out
    assert pb.exists() and listed(home) == ["local"], out     # all else went: the account's install and its setting
    assert not st.exists() or "statusline" not in st.read_text(), out
    lane.mkdir()                                              # the step
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 0 and not pb.exists() and listed(home) == [], out


def test_G18_3_P400_where_the_folder_is_there_its_claude_off_the_path_is_said_as_before(made, monkeypatch):  # noqa: F811
    made(PLAIN)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    code, out, _ = run_cli("uninstall", "--apply")
    assert "not on the PATH" in out or "not found on the PATH" in out, out


def test_G18_3_P400_claude_is_not_started_in_a_folder_that_is_not_there(made, tmp_path):  # noqa: F811
    """Run for real on every system: on Windows the start itself would end in NotADirectoryError (WinError 267)."""
    made(PLAIN)
    calls = (tmp_path / "calls.log").read_text()
    ok, said, missing = L.claude(["plugin", "list"], str(tmp_path / "gone"))
    assert (ok, missing) == (False, False) and "gone is not there" in said, said
    assert (tmp_path / "calls.log").read_text() == calls


@pytest.mark.parametrize("error", ["Linux and macOS", "Windows"])
def test_G18_3_P400_a_folder_that_goes_while_claude_is_started_is_said_as_that(made, tmp_path, error):  # noqa: F811
    made(PLAIN)
    at = tmp_path / "goes"
    at.mkdir()

    def run(args, cwd=None, **kw):
        os.rmdir(cwd)
        if error == "Windows":
            e = NotADirectoryError(errno.EINVAL, "The directory name is invalid", args[0])
            e.winerror = 267
            raise e
        raise FileNotFoundError(errno.ENOENT, "No such file or directory", cwd)
    ok, said, missing = L.claude(["plugin", "list"], str(at), run)
    assert (ok, missing) == (False, False) and "goes is not there" in said, said


@pytest.mark.parametrize("account", [False, True], ids=["the folder alone", "the account too"])
def test_G18_3_P400_setup_says_on_in_that_folder_only_where_that_is_so(made, tmp_path, account):  # noqa: F811
    home, lane, ls = made(PLAIN, account)
    second = tmp_path / "work" / "second"
    second.mkdir()
    said = run_cli("setup", "--folder", str(second), "--apply")[1]
    assert f"Pit Board is on in {second}." in said, said      # the first folder has it too
    if not account:
        assert run_cli("uninstall", "--folder", str(second), "--apply")[0] == 0
        assert run_cli("uninstall", "--folder", str(lane), "--apply")[0] == 0
        said = " ".join(run_cli("setup", "--folder", str(lane), "--apply")[1].split())         # a long path ends its line
        assert f"Pit Board is on in {lane} only." in said, said
