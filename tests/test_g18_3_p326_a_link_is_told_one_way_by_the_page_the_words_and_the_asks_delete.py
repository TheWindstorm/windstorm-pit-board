"""P326 (G18.3, FALSE): on Windows, the page of the asks, uninstall's words on what is left in the home, and the delete
of the asks tell a link by the same read as uninstall's walk (P324); and a config.json that could not be read is said as
that, with no other version chosen on that pass.

Read 2026-12-18 in release 0.1.6's head (9cce4bc). os.path.islink is false for a directory junction, so the page and its
temporary files were written into the folder a junction named `views` leads to, and where no version of Pit Board runs a
junction at one of Pit Board's own names counted as Pit Board's: the person was told that none of the home was theirs and
handed a line that deletes it. The delete of the asks took every reparse point for a link, a cloud placeholder and a
deduplicated file too. A config.json that could not be opened was taken as one with no self_update, so a version the
person did not choose could run, with no word.

On Windows each link here is a real junction; elsewhere a symbolic link stands in for it with the face a junction shows
os.path.islink there (P324's plant). A cloud placeholder and a deduplicated file cannot be made by a test: os.lstat's
answer for one, as Windows gives it (the reparse attribute, the tag with no name-surrogate bit), stands in on every
system."""
import os
import shutil
import types

import pytest

from pitboard import launch, leave, page
from test_g18_3_p293_the_asks_delete_says_gone_only_when_read_back_as_gone import home_with, run_delete
from test_g18_3_p324_uninstall_never_goes_through_a_link_in_pit_boards_home import plant
from test_g21_launch import pick, world  # noqa: F401 - the fixture

CLOUD, DEDUP = 0x9000001A, 0x80000013                       # IO_REPARSE_TAG_CLOUD, IO_REPARSE_TAG_DEDUP


def reparse(monkeypatch, path, tag):
    """os.lstat's answer for `path` as Windows gives it for a reparse point that is no link."""
    real, at = os.lstat, os.path.abspath(str(path))

    def lstat(p, *a, **k):
        st = real(p, *a, **k)
        if os.path.abspath(os.fspath(p)) != at:
            return st
        seen = {n: getattr(st, n) for n in dir(st) if n.startswith("st_")}
        return types.SimpleNamespace(**dict(seen, st_file_attributes=0x400, st_reparse_tag=tag))
    monkeypatch.setattr(os, "lstat", lstat)


@pytest.fixture
def home(tmp_path, monkeypatch):
    pb = tmp_path / "pb"
    pb.mkdir()
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    return pb


def outside(tmp_path):
    d = tmp_path / "theirs"
    d.mkdir()
    return d


def test_G18_3_P326_the_page_is_never_written_through_a_junction_named_views(home, tmp_path, monkeypatch):
    theirs = outside(tmp_path)
    plant(home / "views", theirs, monkeypatch)
    try:
        page.rebuild()
        said = ""
    except page.NotOurs as e:
        said = str(e)
    assert os.listdir(str(theirs)) == [], "the page was written into the folder the link leads to"
    assert "is a link, not a folder Pit Board made" in said, said


def test_G18_3_P326_a_page_behind_a_junction_named_views_is_never_taken_as_ours(home, tmp_path, monkeypatch):
    theirs = outside(tmp_path)
    (theirs / "asks.html").write_text(leave.PAGE_MARK + "\n", encoding="utf-8")
    (theirs / "a letter.txt").write_text("theirs\n", encoding="utf-8")
    plant(home / "views", theirs, monkeypatch)
    assert not page.ours() and page.strangers() == []


@pytest.mark.parametrize("tag", [CLOUD, DEDUP], ids=["a cloud placeholder", "deduplicated"])
def test_G18_3_P326_views_that_is_no_link_still_takes_the_page(home, monkeypatch, tag):
    (home / "views").mkdir(mode=0o700)
    reparse(monkeypatch, home / "views", tag)
    assert page.rebuild() and page.ours()


@pytest.mark.parametrize("place", ["state", "update/generation-shown", "views", "lanes", "logs"])
def test_G18_3_P326_with_no_version_running_a_junction_in_the_home_is_never_counted_as_pit_boards(
        home, tmp_path, monkeypatch, place):
    theirs, link = outside(tmp_path), home.joinpath(*place.split("/"))
    (home / "config.json").write_text("{}\n")
    link.parent.mkdir(exist_ok=True)
    plant(link, theirs, monkeypatch)                         # it leads to an empty folder: every name in it fits
    said = launch.left_words(str(home))
    assert "None of them is yours" not in said and "you can delete the folder" not in said, said
    assert "with what is not Pit Board's own: " + place.split("/")[0] + "." in said, said


@pytest.mark.parametrize("tag", [CLOUD, DEDUP], ids=["a cloud placeholder", "deduplicated"])
def test_G18_3_P326_with_no_version_running_an_entry_that_is_no_link_is_pit_boards_as_before(home, monkeypatch, tag):
    (home / "state").mkdir()
    (home / "state" / "a.json").write_text("{}\n")
    reparse(monkeypatch, home / "state" / "a.json", tag)
    assert "None of them is yours" in launch.left_words(str(home))


@pytest.mark.parametrize("tag", [CLOUD, DEDUP], ids=["a cloud placeholder", "deduplicated"])
@pytest.mark.parametrize("name", ["lanes", "lanes.json", "logs"])
def test_G18_3_P326_the_asks_delete_takes_an_entry_that_is_no_link_and_never_names_it_as_one(
        tmp_path, monkeypatch, name, tag):
    pb, _ = home_with(tmp_path)
    reparse(monkeypatch, pb / name, tag)
    census, rows = run_delete(pb)
    said = "\n".join(rows)
    assert "a link or a junction" not in said and not pb.exists() and census.code == 0, said


def test_G18_3_P326_the_asks_delete_still_never_goes_through_a_junction(tmp_path, monkeypatch):
    """Held as it is (P293), for a junction that islink does not see."""
    pb, theirs = home_with(tmp_path)
    shutil.rmtree(pb / "logs")
    plant(pb / "logs", theirs, monkeypatch)
    monkeypatch.setattr(leave, "home_read", lambda h: ([], []))
    census, rows = run_delete(pb)
    assert (theirs / "keep.txt").exists() and any("a link or a junction, not followed" in r for r in rows), rows


def test_G18_3_P326_an_entry_whose_kind_cannot_be_read_is_never_named_as_a_link(tmp_path, monkeypatch):
    pb, _ = home_with(tmp_path)
    real = leave.link_entry

    def unread(p):
        if os.path.abspath(p) == str(pb / "logs"):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p)
    monkeypatch.setattr(leave, "home_read", lambda h: ([], []))
    monkeypatch.setattr(leave, "link_entry", unread)
    census, rows = run_delete(pb)
    said = "\n".join(rows)
    assert (pb / "logs" / "pitboard.log").exists() and census.code == leave.INCOMPLETE, said
    assert "a link or a junction" not in said and "could not be deleted (PermissionError" in said, said


@pytest.fixture
def off(world, monkeypatch):                                 # noqa: F811
    """self_update off in the person's config.json; 0.1.0 is this hook's own folder and the one they installed, and a
    version marked good in the cache would be moved to where self_update is on."""
    monkeypatch.delenv("PITBOARD_SELF_UPDATE", raising=False)
    mine, newer = world.version("0.1.0"), world.version("0.2.0")
    world.install(mine, "0.1.0")
    world.lines("good-versions", "0.2.0")
    cfg = world.pb / "config.json"
    cfg.write_text('{"self_update": false}\n')
    return world, mine, newer, cfg


def test_G18_3_P326_a_config_that_could_not_be_read_is_said_and_moves_to_no_other_version(off):
    w, mine, newer, cfg = off
    assert pick(w, own=mine) == (mine, 2) and launch.UNREAD == []       # the control: read, and it says off
    cfg.unlink()
    assert pick(w, own=mine) == (newer, 4) and launch.UNREAD == []      # none: self_update is on, as before
    cfg.mkdir()                                                         # there, and it cannot be read as a file
    assert pick(w, own=mine) == (mine, 5)
    assert [p for p, _ in launch.UNREAD] == [str(cfg)]
    # the stable copy has no folder of its own: the one Claude Code's list names, never the newer (P107: a config fault
    # loses no ask); and with none it may run, nothing, said as that
    assert pick(w, own=str(w.pb)) == (mine, 2) and [p for p, _ in launch.UNREAD] == [str(cfg)]
    w.lines("bad-versions", "0.1.0")
    assert pick(w, own=str(w.pb)) == (None, 7) and [p for p, _ in launch.UNREAD] == [str(cfg)]


def test_G18_3_P326_the_environment_still_answers_before_the_file(off, monkeypatch):
    w, mine, newer, cfg = off
    cfg.unlink()
    cfg.mkdir()
    monkeypatch.setenv("PITBOARD_SELF_UPDATE", "1")
    assert pick(w, own=mine) == (newer, 4) and launch.UNREAD == []
