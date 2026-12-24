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


def stopped_at(monkeypatch, name, error, argv, call="write_atomic"):
    """Runs the command with `error` in the place of one step: the write of the file `name`, or its removal."""
    where = L if call == "write_atomic" else L.os
    real = getattr(where, call)

    def step(path, *a, **k):
        if str(path).endswith(name):
            raise error("stopped here")
        return real(path, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(where, call, step)
        if error is KeyboardInterrupt:
            with pytest.raises(KeyboardInterrupt):
                run_cli(*argv)
            return None
        return run_cli(*argv)


def named_by(home):
    return json.loads((home / ".pitboard" / L.SETUP_RECORD).read_text())["folders"]


@pytest.mark.parametrize("error", [KeyboardInterrupt, PermissionError], ids=["a Ctrl-C", "a refused write"])
def test_G18_3_P403_a_folders_uninstall_stopped_before_its_last_step_is_finished_by_the_same_line(
        made, monkeypatch, error):  # noqa: F811
    """The folder is off and its record gone; the home's record still names it. Seen 2026-12-23 on the code made for
    0.1.8: the same line once more ended 11 with "setup --folder did not set up here"."""
    home, lane, ls = made(PLAIN, account=True)
    line = ("uninstall", "--folder", str(lane), "--apply")
    stopped_at(monkeypatch, L.SETUP_RECORD, error, line)
    assert named_by(home) == [str(lane)] and not (lane / ".claude" / L.FOLDER_RECORD).exists()
    code, out, _ = run_cli(*line[:-1])                        # the plan says it, and changes nothing
    assert code == 0 and "did not set up here" not in out and named_by(home) == [str(lane)], out
    code, out, _ = stopped_at(monkeypatch, L.SETUP_RECORD, PermissionError, line)      # refused once more: said
    assert code == L.INCOMPLETE and "did not set up here" not in out and "could not be written" in out, out
    code, out, _ = run_cli(*line)
    assert code == 0 and "did not set up here" not in out and "already off" in out, out
    assert "this run only takes it out of that list" in " ".join(out.split()) and "is taken off too" not in out, out
    assert named_by(home) == [] and ls.read_text() == PLAIN, out
    code, out, _ = run_cli(*line)                             # nothing names it now: as before
    assert code == L.INCOMPLETE and "setup --folder did not set up here; nothing changed" in out, out


@pytest.mark.parametrize("name, call", [(L.SETUP_RECORD, "write_atomic"), (L.FOLDER_RECORD, "remove")],
                         ids=["at the home's record", "at the folder's record"])
def test_G18_3_P403_after_a_folders_uninstall_was_stopped_the_accounts_leaves_nothing_there(
        made, monkeypatch, name, call):  # noqa: F811
    """Why the folder's record goes first: Claude Code's list has let go of the folder by then, so with the home's
    record written first no list would name a folder that still holds setup's record."""
    home, lane, ls = made(PLAIN, account=True)
    stopped_at(monkeypatch, name, KeyboardInterrupt, ("uninstall", "--folder", str(lane), "--apply"), call)
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 0 and not (home / ".pitboard").exists() and ls.read_text() == PLAIN, out
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists(), out


@pytest.mark.parametrize("left", ["the status line", "the plugin's switch", "the home in env", "no JSON"])
def test_G18_3_P403_a_folder_that_still_holds_something_of_pit_boards_is_never_said_to_be_off(
        made, left):  # noqa: F811
    home, lane, ls = made(PLAIN, account=True)
    pb = home / ".pitboard"
    (lane / ".claude" / L.FOLDER_RECORD).unlink()
    (home / ".claude" / "plugins" / "installed_plugins.json").unlink()
    ls.write_text({"the status line": json.dumps({"statusLine": json.loads(ls.read_text())["statusLine"]}),
                   "the plugin's switch": json.dumps({"enabledPlugins": {NAME: True}}),
                   "the home in env": json.dumps({"env": {"PITBOARD_HOME": str(pb)}}), "no JSON": "{"}[left])
    was = ls.read_text()
    code, out, _ = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == L.INCOMPLETE and "already off" not in out, out
    assert ls.read_text() == was and named_by(home) == [str(lane)], out
