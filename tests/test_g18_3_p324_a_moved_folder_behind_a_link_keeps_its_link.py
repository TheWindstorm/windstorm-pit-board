"""P324 (G18.3): a person moves a folder of Pit Board's to another drive and puts a junction in its place. Windows'
rmdir takes a junction itself away, where Linux and macOS refuse to: uninstall must take what Pit Board put into the
folder, and leave the junction, which it never made, and say so. Elsewhere a symbolic link stands in its place, with
Windows' two answers planted: rmdir takes it away, and os.path.islink does not see it."""
import os
import shutil

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, junction, still_leads
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import PLAIN, made  # noqa: F401
from test_g18_3_uninstall import Tty, run, run_cli


@pytest.fixture
def account(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_LANE", "alpha")
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home


@pytest.fixture
def move(tmp_path, monkeypatch):
    """A folder of Pit Board's, moved by the person, with a junction where it stood: where it is now."""
    def moved(at):
        to = tmp_path / "another drive"
        shutil.move(str(at), str(to))
        junction(to, at)
        if os.name != "nt":
            rmdir, islink = os.rmdir, os.path.islink
            monkeypatch.setattr(os, "rmdir", lambda p, *a, **k: (os.unlink if islink(p) else rmdir)(p, *a, **k))
            monkeypatch.setattr(os.path, "islink", lambda p: str(p) != str(at) and islink(p))
        return to
    return moved


@pytest.mark.parametrize("asks", ["no ask", "one ask, and its delete"])
def test_G18_3_P324_a_moved_home_goes_empty_and_its_link_stays(account, move, asks):
    pb = account / ".pitboard"
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    if asks != "no ask":
        assert run_cli("add", "--title", "may I go on", "--suggested", "yes", "--why", "a trial")[0] == 0
    to = move(pb)
    assert asks == "no ask" or "may I go on" in run_cli("list")[1]        # the moved home works as before
    code, out, err = run("--apply", *([] if asks == "no ask" else [L.DELETE_FLAG]), stdin=Tty("\n" if asks == "no ask" else "1\n"), stdout=Tty())
    assert os.path.lexists(pb), f"uninstall took the person's link away: {out}{err}"
    assert still_leads(pb, to) and os.listdir(to) == [], (code, out, err)
    said = " ".join(out.split())
    assert L.HOME_LINK in said and "something is in it now" not in said, out


def test_G18_3_P324_asks_that_could_not_be_deleted_behind_that_link_are_never_said_gone(account, move, monkeypatch):
    pb = account / ".pitboard"
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    assert run_cli("add", "--title", "may I go on", "--suggested", "yes", "--why", "a trial")[0] == 0
    to, real = move(pb), shutil.rmtree

    def refused(p, *a, **k):
        if os.path.basename(str(p)) == "lanes":
            raise PermissionError(13, "Permission denied", str(p))
        return real(p, *a, **k)
    monkeypatch.setattr(shutil, "rmtree", refused)
    code, out, err = run("--apply", L.DELETE_FLAG, stdin=Tty("1\n"), stdout=Tty())
    assert os.listdir(to / "lanes"), "the control: the asks are still there"
    assert os.path.lexists(pb), f"the link went while the asks are behind it: {out}{err}"
    assert "gone: your asks" not in out and "could not be deleted" in " ".join(out.split()), out
    assert code == L.INCOMPLETE and still_leads(pb, to), (code, out, err)


@pytest.mark.parametrize("run_it", ["the plan", "--apply"])
def test_G18_3_P324_a_claude_folder_whose_kind_cannot_be_read_is_said_and_nothing_is_touched(
        made, tmp_path, monkeypatch, run_it):  # noqa: F811
    made(PLAIN, account=True)
    folder = tmp_path / "work" / "second"
    folder.mkdir(parents=True)
    assert run_cli("setup", "--folder", str(folder), "--apply")[0] == 0
    cd, real = folder / ".claude", os.lstat
    before = {p.name: p.read_bytes() for p in cd.iterdir() if p.is_file()}

    def refused(p, *a, **k):
        if str(p) == str(cd):
            raise PermissionError(13, "Permission denied", str(p))
        return real(p, *a, **k)
    monkeypatch.setattr(os, "lstat", refused)
    code, out, err = run_cli("uninstall", "--folder", str(folder), *(["--apply"] if run_it == "--apply" else []))
    monkeypatch.setattr(os, "lstat", real)
    assert "Traceback" not in out + err and "does not know" not in out + err, (code, out, err)
    assert code == L.INCOMPLETE and "could not be read" in " ".join((out + err).split()), (code, out, err)
    assert {p.name: p.read_bytes() for p in cd.iterdir() if p.is_file()} == before, out
    assert run_cli("uninstall", "--folder", str(folder), "--apply")[0] == 0 and not cd.exists()     # the next run


def test_G18_3_P324_a_folders_own_claude_folder_that_setup_made_and_the_person_moved_keeps_its_link(
        move, made, tmp_path):  # noqa: F811
    made(PLAIN, account=True)
    folder = tmp_path / "work" / "second"
    folder.mkdir(parents=True)
    code, out, err = run_cli("setup", "--folder", str(folder), "--apply")
    assert code == 0, out + err
    to = move(folder / ".claude")
    code, out, err = run_cli("uninstall", "--folder", str(folder), "--apply")
    assert os.path.lexists(folder / ".claude"), f"uninstall took the person's link away: {out}{err}"
    assert still_leads(folder / ".claude", to) and os.listdir(to) == [], (code, out, err)


def test_G18_3_P324_a_folder_setup_made_on_the_way_and_the_person_moved_keeps_its_link(move, tmp_path):
    made = tmp_path / "made"
    made.mkdir()
    to = move(made)
    census = L.Census(True)
    L.made_dirs_off(str(made / "settings.json"), {"made_dirs": [str(made)]}, census, True)
    assert os.path.lexists(made) and still_leads(made, to), census.rows
    assert [r[0] for r in census.rows] == ["kept"], census.rows


def test_G18_3_P324_the_same_folders_not_moved_go_as_before(made, tmp_path):  # noqa: F811
    home, _, _ = made(PLAIN, account=True)
    folder = tmp_path / "work" / "second"
    folder.mkdir(parents=True)
    assert run_cli("setup", "--folder", str(folder), "--apply")[0] == 0
    assert run_cli("uninstall", "--folder", str(folder), "--apply")[0] == 0 and not (folder / ".claude").exists()
    code, out, err = run("--apply")
    assert not (home / ".pitboard").exists(), (code, out, err)
