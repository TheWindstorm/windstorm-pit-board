"""P355 (G18.3): when the family's alarm goes, uninstall names the folders ~/.windstorm/holds and ~/.windstorm that it
takes, or says why one stays; it takes one only when it is empty and no link."""
import json
import os
import subprocess
import sys

import pytest

from pitboard import alarm, leave, store
from test_g22_1_p340_the_alarm_tells_what_waits import ROOT, hold, home, joined, own  # noqa: F401

HOLDS, BASE = os.path.join("~", ".windstorm", "holds"), os.path.join("~", ".windstorm")
WENT = "Windstorm's alarm: its timer, its line in the file your terminal reads, and its folder"


def went(d):
    return f"the folder {d}, empty"


def out(apply=True):
    said, left = alarm.leave("pit-board", apply)
    assert left == [], left
    return said


def test_G18_3_P355_the_empty_folders_go_and_are_named(own):
    joined(own)
    os.makedirs(os.path.join(alarm.base(), "holds"))
    plan = out(apply=False)
    assert plan[1:] == [went(HOLDS), went(BASE)] and os.path.isdir(os.path.join(alarm.base(), "holds"))
    assert out() == [WENT, went(HOLDS), went(BASE)]
    assert not os.path.lexists(alarm.base())


def test_G18_3_P355_a_folder_that_was_never_made_is_not_named(own):
    joined(own)
    assert out(apply=False)[1:] == out()[1:] == [went(BASE)]
    assert not os.path.lexists(alarm.base())


def test_G18_3_P355_another_skills_file_keeps_both_and_names_the_skill(own):
    joined(own)
    hold()
    hold("sync", skill="mirror")
    said = [f"the folder {HOLDS} stays: files of Mirror and Pit Stop are in it",
            f"the folder {BASE} stays: holds is in it"]
    assert out(apply=False)[1:] == said
    assert out() == [WENT] + said
    assert sorted(os.listdir(os.path.join(alarm.base(), "holds"))) == ["mirror.sync.json", "pit-stop.load.json"]


@pytest.mark.skipif(os.name == "nt", reason="Windows allows no line break in a file's name")
def test_G18_3_P355_something_else_beside_them_keeps_the_upper_folder(own):
    joined(own)
    os.makedirs(os.path.join(alarm.base(), "holds"))
    with open(os.path.join(alarm.base(), "notes of mine\n.txt"), "w", encoding="utf-8"):
        pass
    said = [went(HOLDS), f"the folder {BASE} stays: notes of mine .txt is in it"]
    assert out(apply=False)[1:] == said and out()[1:] == said
    assert os.listdir(alarm.base()) == ["notes of mine\n.txt"]


def test_G18_3_P355_a_link_is_never_taken_and_never_followed(own, tmp_path):
    joined(own)
    there = tmp_path / "elsewhere"
    there.mkdir()
    link(there, os.path.join(alarm.base(), "holds"))
    said = [f"the folder {HOLDS} stays: it is a link", f"the folder {BASE} stays: holds is in it"]
    assert out(apply=False)[1:] == said and out()[1:] == said
    assert there.is_dir() and os.path.lexists(os.path.join(alarm.base(), "holds"))


def link(to, at):
    if os.name == "nt":                                                   # a junction needs no right of its own
        subprocess.run(["cmd", "/d", "/c", "mklink", "/J", at, str(to)], check=True, capture_output=True)
    else:
        os.symlink(str(to), at)


def test_G18_3_P355_one_that_cannot_be_read_or_taken_is_said_as_that(own, monkeypatch):
    joined(own)
    h = os.path.join(alarm.base(), "holds")
    os.makedirs(h)
    real = os.listdir

    def no(d="."):
        if os.path.abspath(d) == os.path.abspath(h):
            raise PermissionError(13, "no")
        return real(d)
    with monkeypatch.context() as m:
        m.setattr(os, "listdir", no)
        assert out(apply=False)[1] == f"the folder {HOLDS} stays: it could not be read (PermissionError)"

    rmdir = os.rmdir

    def busy(d, **how):
        if os.path.abspath(d) == os.path.abspath(h):
            raise PermissionError(13, "no")
        return rmdir(d, **how)
    with monkeypatch.context() as m:
        m.setattr(os, "rmdir", busy)
        assert out()[1:] == [f"the folder {HOLDS} stays: it could not be taken away (PermissionError)",
                             f"the folder {BASE} stays: holds is in it"]


def test_G18_3_P355_while_another_tool_uses_the_alarm_all_of_it_stays(own):
    joined(own)
    alarm.join("mirror", "1.0.0")
    os.makedirs(os.path.join(alarm.base(), "holds"))
    assert out() == ["Windstorm's alarm stays: Mirror uses it"]
    assert os.path.isdir(os.path.join(alarm.base(), "holds"))


@pytest.mark.parametrize("theirs", [False, True], ids=["empty", "a hold of another skill"])
def test_G18_3_P355_uninstall_prints_each_in_its_census(home, theirs):
    ran = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);from pitboard import cli,store;"
                          "store.ensure_home();cli.alarm_join()", ROOT], capture_output=True, text=True)
    assert ran.returncode == 0, ran.stderr
    h = os.path.join(alarm.base(), "holds")
    os.makedirs(h)
    if theirs:
        with open(os.path.join(h, "pit-stop.load.json"), "w", encoding="utf-8") as f:
            json.dump({}, f)
    census = leave.Census(True)
    leave.alarm_off(census, True, [store.home()])
    rows = [(r[0], r[1]) for r in census.rows]
    assert rows[0][0] == "gone" and census.code == 0
    word = "kept" if theirs else "gone"
    assert [w for w, _ in rows[1:]] == [word, word] and HOLDS in rows[1][1] and BASE in rows[2][1], rows
    assert os.path.lexists(alarm.base()) == theirs
