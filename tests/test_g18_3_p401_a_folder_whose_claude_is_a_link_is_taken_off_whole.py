"""P401 (G18.3): `uninstall --folder` where the .claude that setup made was moved since and a working link is in its
place. Seen 2026-12-23 on Linux in made homes, with 0.1.6 and the code of 0.1.7 and of 0.1.8: the plugin was off and the
settings were back, and then it stopped with "an error uninstall does not know", NotADirectoryError at that link, and
its one step was the line that takes Pit Board off the whole account.
"""
import shutil

import pytest

from conftest import make_link
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import PLAIN, listed, made  # noqa: F401
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import parts, row
from test_g18_3_uninstall import run_cli


@pytest.fixture
def moved(made, tmp_path):  # noqa: F811
    """The account set up, and a second folder whose .claude setup made; it is then elsewhere, with a link to it."""
    home, _, _ = made(PLAIN, account=True)
    folder, there = tmp_path / "work" / "second", tmp_path / "elsewhere"
    folder.mkdir()
    code, out, err = run_cli("setup", "--folder", str(folder), "--apply")
    assert code == 0, out + err
    shutil.move(str(folder / ".claude"), str(there))
    make_link(str(there), str(folder / ".claude"), target_is_directory=True)
    return home, folder, there


@pytest.mark.parametrize("road", ["that folder's", "the account's"])
def test_G18_3_P401_a_folder_whose_claude_is_a_working_link_is_taken_off_whole(moved, road):
    home, folder, there = moved
    argv = ("uninstall", *(("--folder", str(folder)) if road == "that folder's" else ()))
    for more in ((), ("--apply",)):                           # the plan says of the link what --apply does with it
        code, out, err = run_cli(*argv, *more)
        assert code == 0 and "Stopped" not in out and "NotADirectory" not in out, (code, out, err)
        assert "a link made since setup" in row(parts(out)[-1][0], L._short(str(folder / ".claude"))), out
    assert (folder / ".claude").is_symlink() and there.is_dir(), out                   # the person's own: both stay
    assert not (there / "pitboard-folder.json").exists() and not (there / "settings.local.json").exists(), out
    assert ("user" in listed(home)) is (road == "that folder's"), out                  # the account's install stands
    assert (home / ".pitboard").exists() is (road == "that folder's"), out


def test_G18_3_P401_a_stop_of_one_folders_uninstall_hands_that_folders_own_line(moved, monkeypatch):
    home, folder, there = moved

    def fails(*a):
        raise RuntimeError("made to fail")
    monkeypatch.setattr(L, "_first_failed", fails)
    code, out, _ = run_cli("uninstall", "--folder", str(folder), "--apply")
    block = parts(out)[-1][1]
    assert code == L.INCOMPLETE and "does not know" in out and "tell the person 1 of 1: " in block, out
    assert "--folder" in block and folder.name in block.split("--folder")[1], out      # never the whole account's
