"""P403 (G18.3): a folder that `setup --folder` set up, and that cannot be reached now, is never "not set up" and never
passed over. Seen 2026-12-23 on Linux in made homes, with 0.1.6 and the code of 0.1.7 and of 0.1.8, its .claude a link
to a drive that was away: `uninstall --folder` said "setup --folder did not set up here"; the account's uninstall ended
0 with no word of the folder, whose settings then ran a status line file that was gone. The home's record names it, so
it is named as could not be read, with its step, and Pit Board's home stays until then.
"""
import json
import shutil

import pytest

from conftest import make_link
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import NAME, PLAIN, listed, made  # noqa: F401
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import POINTS, parts, row
from test_g18_3_uninstall import run_cli

FALSE = ("not on the PATH", "was not found", "did not set up here", "Pit Board is off", "own files are removed")


def out_of_reach(how, lane, away):
    """The folder goes out of reach; gives what brings it back."""
    if how == "deleted":
        shutil.move(str(lane), str(away))
        return lambda: shutil.move(str(away), str(lane))
    link = lane / ".claude" if how == "its .claude is a link" else lane
    shutil.move(str(link), str(away))                         # what the link leads to is not there, until it is back
    to = away.parent / "drive"
    make_link(str(to), str(link), target_is_directory=True)
    return lambda: shutil.move(str(away), str(to))


HOWS = ["deleted", "its .claude is a link", "the folder is a link"]


@pytest.mark.parametrize("account", [False, True], ids=["the folder alone", "the account too"])
@pytest.mark.parametrize("how", HOWS)
def test_G18_3_P403_a_folder_that_cannot_be_reached_is_named_with_its_step_and_the_rest_goes(
        made, tmp_path, how, account):  # noqa: F811
    home, lane, ls = made(PLAIN, account)
    pb, before = home / ".pitboard", ls.read_bytes()
    back = out_of_reach(how, lane, tmp_path / "away")
    for more in ((), ("--apply",)):                           # the plan says what --apply does
        code, out, err = run_cli("uninstall", *more)
        rows, block = parts(out)[-1]
        mine = row(rows, f"Pit Board in {L._short(str(lane))}")
        assert code == L.INCOMPLETE and POINTS in mine, (code, out, err)
        assert "is not there" in mine and "could not be read" in mine, out
        assert not [w for w in FALSE if w in out], out
        assert f"cd {lane}" not in out and "tell the person 1 of 2: " in block, out        # no line that cannot work
        assert " uninstall --apply" in block.split("tell the person 2 of 2: ")[1], out
    assert (pb / L.wrapper_name()).exists(), out              # the file that folder's status line runs
    assert listed(home) == ["local"], out                     # the account's own install went, with its setting
    st = home / ".claude" / "settings.json"
    assert not st.exists() or "statusline" not in st.read_text(), out
    back()                                                    # the step: it is back, and the same line finishes
    assert ls.read_bytes() == before
    code, out, err = run_cli("uninstall", "--apply")
    assert ls.read_text() == PLAIN and not (lane / ".claude" / "pitboard-folder.json").exists(), (code, out, err)
    assert code == 0 and not pb.exists(), (code, out, err)    # P404: of a folder that is a link, that row stays
    assert listed(home) == (["local"] if how == "the folder is a link" else []), out


@pytest.mark.parametrize("how", HOWS)
def test_G18_3_P403_uninstall_for_that_folder_says_why_and_never_that_setup_was_not_there(
        made, tmp_path, how):  # noqa: F811
    home, lane, ls = made(PLAIN)
    back = out_of_reach(how, lane, tmp_path / "away")
    for more in ((), ("--apply",)):
        code, out, _ = run_cli("uninstall", "--folder", str(lane), *more)
        rows, block = parts(out)[-1]
        assert code == L.INCOMPLETE and "is not there" in row(rows, str(lane)), out
        assert not [w for w in FALSE if w in out], out
        last = block.split("tell the person 2 of 2: ")[1]
        assert "--folder" in last and "--apply" in last and "nothing changed" in rows[0], out      # its own line: P388
    back()
    code, out, _ = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 0 and ls.read_text() == PLAIN, out


def test_G18_3_P403_a_folder_never_set_up_is_said_as_before_and_an_install_there_has_its_line(
        made, tmp_path):  # noqa: F811
    home, lane, ls = made(PLAIN)
    never = tmp_path / "work" / "never"
    never.mkdir()
    code, out, _ = run_cli("uninstall", "--folder", str(never), "--apply")
    assert code == L.INCOMPLETE and "setup --folder did not set up here; nothing changed" in out and "claude" not in \
        out.split("did not set up here")[1], out
    shutil.rmtree(lane)
    lane.mkdir()
    code, out, _ = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert "did not set up here" in out and f"claude plugin uninstall {NAME} --scope local" in out, out


def test_G18_3_P403_a_folder_taken_off_before_it_was_deleted_is_not_looked_for(made):  # noqa: F811
    home, lane, ls = made(PLAIN, account=True)
    assert run_cli("uninstall", "--folder", str(lane), "--apply")[0] == 0
    assert json.loads((home / ".pitboard" / "setup-record.json").read_text())["folders"] == []
    shutil.rmtree(lane)
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 0 and not (home / ".pitboard").exists() and str(lane) not in out, out


def test_G18_3_P403_a_folder_only_the_homes_record_names_is_named_too(made, tmp_path):  # noqa: F811
    """Claude Code's list has let go of the install (its own uninstall was typed first, say)."""
    home, lane, ls = made(PLAIN)
    (home / ".claude" / "plugins" / "installed_plugins.json").unlink()
    back = out_of_reach("its .claude is a link", lane, tmp_path / "away")
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == L.INCOMPLETE and "could not be read" in row(parts(out)[-1][0], "Pit Board in "), out
    back()
    code, out, _ = run_cli("uninstall", "--apply")
    assert ls.read_text() == PLAIN and not (home / ".pitboard").exists(), out
