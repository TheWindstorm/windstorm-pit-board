"""P415 (G18.3): of its own home folder, empty by then, uninstall says and does only what setup's record knows.

Seen 2026-12-23 on Linux by whole commands, a home set by PITBOARD_HOME: (a) setup made the folder; after an uninstall
that kept the asks, a second setup and the asks deleted, uninstall said of it "it was there before setup made anything
in it, so it is yours"; (b) `uninstall --apply --delete-asks-and-log` took away a folder that the person had made
before setup, and named it in no line. A folder whose record is gone is tested beside P48's own tests too."""
import json
import os
import shutil

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import leave
from test_g18_3_uninstall import Tty, census, run, run_cli

BEFORE = "empty; it was there before the last setup, so it stays"
UNKNOWN = ("empty; Pit Board does not know who made it, for setup's record is not there: it can be deleted by hand if "
           "nothing else uses it")


@pytest.fixture
def pbh(tmp_path, monkeypatch):
    """The path of a home that PITBOARD_HOME names; nothing is there yet."""
    (tmp_path / "home").mkdir()
    for k, v in {"HOME": str(tmp_path / "home"), "PITBOARD_HOME": str(tmp_path / "pb"), "PATH": NO_CLAUDE_PATH}.items():
        monkeypatch.setenv(k, v)
    return tmp_path / "pb"


def set_up(pbh):
    assert run_cli("setup", "--minimal", "--apply")[0] == 6      # P63 (c): no Claude Code here; the steps were done
    return json.loads((pbh / leave.SETUP_RECORD).read_text(encoding="utf-8"))


def ask():
    assert run_cli("add", "--lane", "lane-1", "--title", "Merge it?", "--suggested", "yes")[0] == 0


def test_G18_3_P415_a_later_setups_record_says_only_that_the_folder_was_there_before_that_setup(pbh):
    assert set_up(pbh)["made_home"] is True                      # setup made it
    ask()
    assert run("--apply")[0] == 0 and not (pbh / leave.SETUP_RECORD).exists()
    assert "made_home" not in set_up(pbh)                        # for this setup it was there
    for n in ("lanes", "logs"):
        shutil.rmtree(pbh / n, ignore_errors=True)
    if (pbh / "lanes.json").exists():
        (pbh / "lanes.json").unlink()
    for argv in ([], ["--apply"]):
        code, out, _ = run(*argv)
        assert code == 0 and f"  kept: {pbh} ({BEFORE})" in census(out) and "yours)" not in out, out
    assert os.listdir(pbh) == []


def typed():
    code, out, err = run("--apply", "--delete-asks-and-log", stdin=Tty("1\n"), stdout=Tty())
    assert code == 0 and "you typed the count" in out, (code, out, err)
    return out


@pytest.mark.parametrize("who, words", [("the person, before setup", BEFORE), ("setup, its record gone", UNKNOWN),
                                        ("no setup ran at all", UNKNOWN)],
                         ids=["the person", "setup, no record", "no setup"])
def test_G18_3_P415_the_delete_of_the_asks_keeps_a_folder_the_record_does_not_call_setups(pbh, who, words):
    if who == "the person, before setup":
        pbh.mkdir()
    if who != "no setup ran at all":
        set_up(pbh)
    ask()
    if who == "setup, its record gone":
        assert run("--apply")[0] == 0 and not (pbh / leave.SETUP_RECORD).exists()
    out = typed()
    assert pbh.is_dir() and os.listdir(pbh) == [], out
    assert f"  gone: your asks and the log of what Pit Board did, in {pbh} (you typed the count)" in census(out), out
    assert census(out).count(f"  kept: {pbh} ({words})") == 1, out
    assert "what is kept here" not in out and "They are yours" not in out, f"the asks went: {out}"


@pytest.mark.parametrize("where", ["a home PITBOARD_HOME names", "the default home"])
def test_G18_3_P415_the_delete_of_the_asks_takes_a_folder_that_is_pit_boards(pbh, monkeypatch, where):
    if where == "the default home":                              # Pit Board's by its name (P48)
        monkeypatch.delenv("PITBOARD_HOME")
        pbh = pbh.parent / "home" / ".pitboard"
        pbh.mkdir()
    set_up(pbh)
    ask()
    out = typed()
    assert not pbh.exists() and "empty; " not in out, out
