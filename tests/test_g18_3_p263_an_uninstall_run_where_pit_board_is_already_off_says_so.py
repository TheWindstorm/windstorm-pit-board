"""P263 (G18.3, due 0.1.6, issue #420): `pitboard uninstall --apply` run where Pit Board is already off.

Seen 2026-12-12 on two stock Windows seats with 0.1.5: after an uninstall that finished, the same command again, by the
plugin cache's launch.py, said only "no installed version found" and "Pit Board was removed by Claude Code" and ended 1.
Exit 1 says failed when the person's aim is met. Where Claude Code's plugin list has no Pit Board and Pit Board's home
holds none of Pit Board's own code and no setup record (only what the person keeps), the run says first that Pit Board
is already off this computer, then what is left as the person's, and ends 0. It ends 1 only where something of Pit
Board's own is left, with the step that finishes it; other commands from the orphaned copy keep exit 1.
"""
import json
import os
import shutil

import pytest

from test_g18_3_uninstall import _launch, _orphan, world  # noqa: F401 (world: a fixture)

OFF = "Pit Board is already off this computer"


def _left_by_a_whole_leave(world):
    """Claude Code's own uninstall (the cache folder orphaned), then the home's own uninstall, whole: the home holds
    only the person's asks and log, as the seats' did."""
    home, pb, st = world
    ver = _orphan(home)
    r = _launch(home, pb / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert sorted(os.listdir(pb)) == ["lanes", "logs"], sorted(os.listdir(pb))
    return home, pb, ver


def _lines(text):
    return [ln for ln in text.splitlines() if ln.strip()]


def test_G18_3_P263_an_uninstall_run_again_where_pit_board_is_already_off_says_so_and_ends_0(world):
    home, pb, ver = _left_by_a_whole_leave(world)
    before = {n: sorted(os.listdir(pb / n)) for n in os.listdir(pb)}
    r = _launch(home, ver / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    out = _lines(r.stdout)
    assert out[0].startswith(OFF), r.stdout                      # the outcome first
    said = " ".join(r.stdout.split())
    assert "What is left in " + os.path.abspath(str(pb)) + " is yours: lanes, logs." in said, r.stdout   # the person's
    assert "keep or delete what is yours" in said, r.stdout
    assert "still in" not in said and "no installed version found" not in said, r.stdout    # never the opposite said
    assert r.stderr == "", r.stderr
    assert not (home / "ORPHAN-RAN").exists()                    # no orphaned code ran
    assert {n: sorted(os.listdir(pb / n)) for n in os.listdir(pb)} == before    # nothing of the person's touched


def test_G18_3_P263_an_uninstall_run_again_with_no_home_left_says_already_off_and_ends_0(world):
    home, pb, ver = _left_by_a_whole_leave(world)
    shutil.rmtree(pb)                                            # the person deleted what was theirs
    r = _launch(home, ver / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    out = _lines(r.stdout)
    assert out[0].startswith(OFF), r.stdout
    gone = "Pit Board's home folder " + os.path.abspath(str(pb)) + " is not there."
    assert gone in " ".join(r.stdout.split()), r.stdout
    assert r.stderr == "" and not pb.exists() and not (home / "ORPHAN-RAN").exists(), r.stderr


def _own_left(pb, how):
    if how == "setup's record":
        noted = str(pb.parent / ".claude" / "settings.json")      # a setting setup changed, still to put back
        (pb / "setup-record.json").write_text(json.dumps({"files": [{"path": noted}], "folders": []}))
    else:                                                        # only Pit Board's own: the asks and the log gone
        shutil.rmtree(pb / "lanes")
        shutil.rmtree(pb / "logs")
        (pb / "config.json").write_text("{}")


@pytest.mark.parametrize("how", ["setup's record", "only Pit Board's own files"])
def test_G18_3_P263_an_uninstall_run_again_where_pit_boards_own_is_left_ends_1_with_the_step(world, how):
    home, pb, ver = _left_by_a_whole_leave(world)
    _own_left(pb, how)
    r = _launch(home, ver / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 1, r.stdout + r.stderr
    said = " ".join(r.stderr.split())
    assert OFF not in r.stdout + r.stderr, r.stdout + r.stderr
    assert "Pit Board's files are still in " + os.path.abspath(str(pb)) in said, r.stderr
    step = "run the same uninstall command" if how == "setup's record" else "you can delete the folder"
    assert step in said, r.stderr                                # the one step that finishes it
    assert not (home / "ORPHAN-RAN").exists()


@pytest.mark.parametrize("argv", [["board"], ["add", "--title", "t", "--kind", "permission"], ["uninstall"]])
def test_G18_3_P263_other_commands_where_pit_board_is_already_off_keep_exit_1_and_say_what_is_left(world, argv):
    home, pb, ver = _left_by_a_whole_leave(world)
    r = _launch(home, ver / "pitboard" / "launch.py", *argv)
    assert r.returncode == 1, r.stdout + r.stderr
    said = " ".join(r.stderr.split())
    assert OFF not in r.stdout + r.stderr and "lanes, logs" in said, r.stderr     # P247's words, as before
    assert not (home / "ORPHAN-RAN").exists()
