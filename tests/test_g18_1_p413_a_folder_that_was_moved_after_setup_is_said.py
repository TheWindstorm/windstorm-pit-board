"""P413 (G18.1): where a folder that `setup --folder` set up was moved, Pit Board says that its reminders do not run
there, and gives the one line that puts it right.

Seen 2026-12-23 with the real Claude Code 2.1.356 on Linux in made homes, with the code of 0.1.7 and of 0.1.8, with a
link left in the folder's old place and with none: Claude Code's plugin list keeps the old path, so no session there ran
a hook of Pit Board's. `pitboard version`, run there, said "status line runs", and `setup --folder` "already set up here.
Undo it first"; neither said a word of it. Claude Code's own install, run in the folder where it is now, brought the
hooks back.

The worlds are written by hand (a folder's record, Claude Code's list), so that they stand on Windows too.
"""
import json
import os
import subprocess

import pytest

from conftest import make_link
from pitboard import folder as F, leave as L
from scratch import scratch_env
from test_g18_1_folder import PLUGIN, run, world  # noqa: F401 - `world` is a fixture

NOT_THERE = pytest.mark.skipif(os.name == "nt", reason="setup for one folder stops on Windows: it counts no sessions")
SILENT = "Pit Board's reminders do not run: "
NOT_KNOWN = "Whether Pit Board's reminders run in this folder is not known"


def flat(text):
    return " ".join(text.split())


def listed(home, *rows):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 2, "plugins": {PLUGIN: [
        dict({"scope": scope, "installPath": str(home), "version": "0.1.8"}, **({"projectPath": str(at)} if at else {}))
        for scope, at in rows]}}))
    return p


@pytest.fixture
def lane(world, monkeypatch):  # noqa: F811
    """A folder with setup's record in it, in a place whose path holds a space; the run stands in it."""
    home, pb, work = world
    d = work.parent / "it is here now"
    (d / ".claude").mkdir(parents=True)
    d = d.resolve()
    (d / ".claude" / F.RECORD).write_text(json.dumps({"plugin": PLUGIN, "home": str(pb), "settings_local_before": None}))
    monkeypatch.chdir(d)
    return home, d


def version():
    code, out, err = run("version")
    assert code == 0, (code, out, err)
    return out


@pytest.mark.parametrize("link", [False, True], ids=["no link left", "a link left in its place"])
def test_G18_1_P413_version_in_a_folder_that_was_moved_says_it_and_gives_the_one_line(lane, link):
    home, d = lane
    old = d.parent / "old place"
    if link:
        make_link(str(d), str(old), target_is_directory=True)
    listed(home, ("local", old))
    said = version()
    assert SILENT in flat(said) and d.name in said and "Claude Code's plugin list does not name that folder" in flat(said), said
    lines = [ln.strip() for ln in said.splitlines() if "plugin install" in ln]
    assert lines and all(PLUGIN in ln and "--scope local" in ln for ln in lines), said
    assert NOT_KNOWN not in said, said
    if os.name != "nt":                                       # typed as printed, from another folder
        subprocess.run(["/bin/sh", "-c", lines[0]], cwd=str(home), timeout=60, check=True, stdin=subprocess.DEVNULL,
                       env=scratch_env({"HOME": str(home), "PATH": os.environ["PATH"],
                                        "STAND_IN_LOG": os.environ["STAND_IN_LOG"]}))
        assert SILENT not in flat(version())


@pytest.mark.parametrize("rows", ["the folder itself", "the account", "the folder's shared install"])
def test_G18_1_P413_where_the_list_names_it_or_the_account_nothing_is_said(lane, rows):
    home, d = lane
    listed(home, *{"the folder itself": [("local", d)], "the account": [("user", None), ("local", d.parent / "old")],
                   "the folder's shared install": [("project", d)]}[rows])
    said = flat(version())
    assert SILENT not in said and NOT_KNOWN not in said, said


def test_G18_1_P413_in_a_folder_setup_did_not_set_up_nothing_is_said(lane):
    home, d = lane
    listed(home, ("local", d.parent / "old"))
    (d / ".claude" / F.RECORD).unlink()
    said = flat(version())
    assert SILENT not in said and NOT_KNOWN not in said, said


@pytest.mark.parametrize("what", ["the list", "the record"])
def test_G18_1_P413_what_could_not_be_read_is_said_as_that_and_never_as_moved(lane, what):
    home, d = lane
    p = listed(home, ("local", d.parent / "old"))
    (p if what == "the list" else d / ".claude" / F.RECORD).write_text("{")
    said = flat(version())
    assert NOT_KNOWN in said and SILENT not in said and "plugin install" not in said, said


@NOT_THERE
def test_G18_1_P413_setups_refusal_there_gives_the_line_in_place_of_undo_it_first(lane):
    home, d = lane
    p = listed(home, ("local", d.parent / "old"))
    for more in ((), ("--apply",)):
        code, out, err = run("setup", "--folder", str(d), *more)
        assert code == 2 and "already set up here" in err and SILENT in flat(err), (code, out, err)
        assert "tell the person 1 of 1: " in err and "Undo it first" not in err, err
        assert err.rstrip().split("\n")[-1].strip().endswith(f"claude plugin install {PLUGIN} --scope local"), err
    p.write_text("{")
    code, out, err = run("setup", "--folder", str(d), "--apply")
    assert code == 2 and NOT_KNOWN in flat(err) and "Undo it first" in err and SILENT not in flat(err), (code, out, err)


@NOT_THERE
def test_G18_1_P413_setup_that_only_makes_the_home_whole_there_says_it_too(world, tmp_path):  # noqa: F811
    """P408's road: the folder is set up, was moved, and Pit Board's home was deleted: setup makes the home anew."""
    home, pb, work = world
    assert run("setup", "--folder", str(work), "--apply")[0] == 0
    now = tmp_path / "work" / "now"
    os.rename(work, now)
    (pb / "bin" / "pitboard").unlink()
    code, out, err = run("setup", "--folder", str(now), "--apply")
    assert code == 0 and SILENT in flat(out + err) and "Pit Board was on" not in out, (code, out, err)
    assert L._shell(str(now)) in out + err, (out, err)
