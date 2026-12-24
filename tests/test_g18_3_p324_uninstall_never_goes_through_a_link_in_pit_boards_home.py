"""P324 (G18.3, LOSES): on Windows, uninstall never goes into, nor deletes through, a junction or a link anywhere in Pit
Board's home.

Read 2026-12-18 in release 0.1.6's head (9cce4bc): on Windows os.path.islink is false for a directory junction, and a
standard account makes one with no privilege (mklink /J). Uninstall's walk of the home told a link by islink alone: the
home's own read (what is Pit Board's), the check on each of Pit Board's folders, and on each entry in them; and
os.walk goes through a junction. So a junction at .refresh-..., state, update/generation-shown, pitboard/__pycache__
or lanes was walked as Pit Board's, and --apply deleted files in the folder it leads to.

On Windows each test plants a real junction (_winapi.CreateJunction, what mklink /J makes). Elsewhere a symbolic link
stands in for it, with the two faces a junction shows Python on Windows: os.path.islink says false for it, and os.walk
goes through it. The cure reads a link by os.lstat (a symbolic link, or a name-surrogate reparse point), so the stand-in
holds for the code's own read on every system; the Windows leg holds it for the real junction.
"""
import os
import sys

import pytest

from pitboard import leave as L
from conftest import junction, make_link

PLACES = [".refresh-x", "state", "update/generation-shown", "pitboard/__pycache__", "lanes", ".refresh-y/inner"]
# what Pit Board writes in each place, so that every name in the target fits it: the walk's widest reach
NAMES = {".refresh-x": ["notes.txt", "Report 2026.docx", "photo.jpg"], "state": ["a.json", "b.json", "c.seg"],
         "update/generation-shown": ["IMG_0001.jpg", "report.pdf", "notes.txt"],
         "pitboard/__pycache__": ["a.pyc", "b.pyc", "c.pyc"], "lanes": ["a.lock", "b.lock", "c.lock"],
         ".refresh-y/inner": ["notes.txt", "photo.jpg", "x.py"]}


def plant(link, target, monkeypatch):
    """A junction at `link` leading to `target`, or its stand-in off Windows."""
    if sys.platform == "win32":
        junction(target, link)                              # or a skip by name, where Windows follows none of ours
        assert not os.path.islink(str(link)) and os.path.isdir(str(link))      # the face the walk read on Windows
        return
    make_link(str(target), str(link), target_is_directory=True)
    blind = os.path.abspath(str(link))
    real_islink, real_walk, real_path = os.path.islink, os.walk, os.path.realpath

    def islink(p):
        return False if os.path.abspath(os.fspath(p)) == blind else real_islink(p)

    def realpath(*a, **k):                                  # Windows' realpath follows a junction; an older Python's
        with monkeypatch.context() as m:                    # here (3.9.6, a Mac's own) asks islink whether to
            m.setattr(os.path, "islink", real_islink)
            return real_path(*a, **k)
    monkeypatch.setattr(os.path, "islink", islink)
    monkeypatch.setattr(os.path, "realpath", realpath)
    monkeypatch.setattr(os, "walk", lambda top, topdown=True, onerror=None, followlinks=False:
                        real_walk(top, topdown, onerror, followlinks=True))


def home_with(tmp_path, place):
    """A home setup made, holding Pit Board's own files, and the person's folder of three files."""
    home = tmp_path / "pb"
    for rel in ("bin/pitboard", "pitboard/launch.py", "pitboard/leave.py", "state/lane-a.json",
                "update/last-check.json"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text("x\n")
    if place.startswith(".refresh-y"):
        (home / ".refresh-y" / "pitboard").mkdir(parents=True)
        (home / ".refresh-y" / "pitboard" / "launch.py").write_text("x\n")
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    for n in NAMES[place]:
        (theirs / n).write_text("the person's own\n")
    link = home.joinpath(*place.split("/"))
    if link.exists():                                     # the place is a folder of Pit Board's: the link takes it
        for f in link.iterdir():
            f.unlink()
        link.rmdir()
    link.parent.mkdir(parents=True, exist_ok=True)
    return home, theirs, link


def off(home, apply):
    census = L.Census(apply)
    L.home_off(str(home), census, apply)
    return census, [f"{st}: {w} ({y})" for st, w, y in census.rows]


@pytest.mark.parametrize("place", PLACES)
def test_G18_3_P324_uninstall_never_deletes_through_a_link_in_pit_boards_home(tmp_path, monkeypatch, place):
    home, theirs, link = home_with(tmp_path, place)
    plant(link, theirs, monkeypatch)
    before = sorted(os.listdir(str(theirs)))
    plan, plan_rows = off(home, False)
    done, rows = off(home, True)
    assert sorted(os.listdir(str(theirs))) == before, rows                # nothing of the person's goes
    assert os.path.lexists(str(link)), rows                                # the link is kept, never removed
    said = "\n".join(rows)
    assert not any(r.startswith("gone: ") and os.path.basename(str(link)) in r.split(" (")[0] for r in rows), said
    assert any(r.startswith("kept: ") for r in rows), said                 # and it is said why
    assert [r.replace("would go: ", "gone: ") for r in plan_rows] == rows, (plan_rows, rows)   # the plan is --apply


def test_G18_3_P324_a_link_in_place_of_a_folder_of_pit_boards_is_named_as_not_pit_boards(tmp_path, monkeypatch):
    """The home's own read (P40) names a link at one of Pit Board's own names as not Pit Board's: setup refuses that
    home, and uninstall keeps it and names it."""
    home, theirs, link = home_with(tmp_path, "state")
    plant(link, theirs, monkeypatch)
    assert "state" in L.foreign(str(home))


def test_G18_3_P324_a_plain_home_still_goes_whole(tmp_path):
    """The control: with no link anywhere, uninstall takes Pit Board's files and the home as before."""
    home, theirs, link = home_with(tmp_path, "state")
    link.mkdir()
    (link / "lane-a.json").write_text("x\n")
    (home / ".refresh-z" / "pitboard").mkdir(parents=True)
    (home / ".refresh-z" / "pitboard" / "launch.py").write_text("x\n")
    done, rows = off(home, True)
    assert not home.exists() or not os.listdir(str(home)), rows           # all of Pit Board's went (a home setup did not
                                                                           # make stays, empty, as the person's: P40)
    assert sorted(os.listdir(str(theirs))) == sorted(NAMES["state"])


@pytest.mark.parametrize("place", ["state", "update", "views"])
def test_G18_3_P324_a_link_windows_will_not_go_through_is_kept_and_never_said_gone(tmp_path, monkeypatch, place):
    """Where Windows will not let a program go through the junction (Windows error 448, as read on a Windows 11 seat:
    stat and listdir through it refused, so isdir says false), the link at one of Pit Board's own names is still read
    as a link, by lstat, which does not go through it: named as not Pit Board's and kept, never removed as a file."""
    from test_g18_3_p310_a_home_whose_real_path_cannot_be_read_is_named_as_given import _refuse_reads_under
    home, theirs, link = home_with(tmp_path, "state")
    link = home / place
    if link.exists():
        for f in link.iterdir():
            f.unlink()
        link.rmdir()
    plant(link, theirs, monkeypatch)
    _refuse_reads_under(monkeypatch, link)
    done, rows = off(home, True)
    assert os.path.lexists(str(link)), rows
    assert sorted(os.listdir(str(theirs))) == sorted(NAMES["state"]), rows
    assert not any(r.startswith("gone: ") and r.split(" (")[0].endswith(os.sep + place) for r in rows), rows
