"""P312 (G18.3, FALSE): where the real path of Pit Board's home (or of the person's home folder) could not be read,
whether the home is the person's home folder could not be told. The action stays the safe one it was (setup refuses,
uninstall keeps, the asks are not deleted), and the words say what is true: Pit Board could not read whether that
folder is your home folder, with Windows' error number. Never "it is your home folder", "it is in your home folder"
or "your home folder is there too" on that answer.

Seen 2026-12-16 on a Windows 11 test laptop (build 26300, a standard account): over ssh, Windows refuses to follow a
link the account made (Windows error 448), and Python's os.path.realpath raises there. Release 0.1.6's is_home_folder
caught the error and answered yes, so setup said "it is your home folder" about a folder it could not read.

The stand-in world, on every system: os.path.realpath raises OSError 22 with Windows error 448 for the home itself, as
the seat's did through a link (the suite's own guard refuses a write under a path it cannot resolve, so the paths
under the home stay readable here; the whole world is P310's).
"""
import io
import os

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli, leave

UNTRUSTED = "The path cannot be traversed because it contains an untrusted mount point"
SAID = "could not read whether"
NEVER = ("it is your home folder", "it is in your home folder", "your home folder is there too")


def _refuse_under(monkeypatch, top):
    real = os.path.realpath
    top = os.path.abspath(str(top))

    def realpath(p, *a, **k):
        q = os.path.abspath(os.fspath(p))
        if q == top:
            e = OSError(22, UNTRUSTED, q)
            e.winerror = 448
            raise e
        return real(p, *a, **k)
    monkeypatch.setattr(os.path, "realpath", realpath)


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_LANE", "alpha")
    pb = tmp_path / "pb"
    (pb / "lanes").mkdir(parents=True)
    (pb / "lanes" / "a.jsonl").write_text('{"event": "add", "id": "A1", "text": "x"}\n')
    (pb / "lanes.json").write_text("{}\n")
    (pb / "logs").mkdir()
    (pb / "logs" / "pitboard.log").write_text("a line\n")
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    return home, pb


def _never(text):
    flat = " ".join(text.split())
    return [w for w in NEVER if w in flat]


def test_G18_3_P312_the_answer_could_not_tell_is_its_own(world, monkeypatch):
    home, pb = world
    assert leave.home_folder_answer(str(pb)) == ("no", None)
    assert leave.home_folder_answer(str(home)) == ("yes", None)
    _refuse_under(monkeypatch, pb)
    answer, err = leave.home_folder_answer(str(pb))
    assert answer == "could not tell" and getattr(err, "winerror", None) == 448
    assert leave.is_home_folder(str(pb))                       # acted on as the person's, as before


def test_G18_3_P312_setup_refuses_and_says_it_could_not_read_whether(world, monkeypatch):
    home, pb = world
    _refuse_under(monkeypatch, pb)
    monkeypatch.setenv("COLUMNS", "80")                       # a terminal's width: lines wrap, the block stays whole
    before = sorted(os.listdir(pb))
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(argv, stdout=out, stderr=err)
        err = err.getvalue()
        flat = " ".join(err.split())
        assert code == 2 and "setup refused" in flat and SAID in flat and "Windows error 448" in flat, (code, err)
        assert "\nNothing changed.\n" in err and "tell the person 1 of 1: " in err, err
        assert not _never(err), err
        assert "Unset PITBOARD_HOME, or set it to a new, empty folder this user can read." in flat, err
    assert sorted(os.listdir(pb)) == before


def test_G18_3_P312_asks_offered_for_deleting_name_why_not(world, monkeypatch):
    _, pb = world
    _refuse_under(monkeypatch, pb)
    why = leave.not_deleted_why(str(pb))
    assert SAID in why and "Windows error 448" in why and "so nothing there was deleted" in why, why
    assert not _never(why), why


def test_G18_3_P312_uninstall_keeps_and_says_it_could_not_read_whether(world, monkeypatch):
    _, pb = world
    (pb / "config.json").write_text("{}\n")                   # Pit Board's name, not in setup's record: kept with a why
    _refuse_under(monkeypatch, pb)
    census = leave.Census()
    try:
        leave.home_off(str(pb), census, True)
    except OSError as e:                                       # a later read of the same real path: not this row's
        pytest.fail(f"uninstall ended in an error: {e!r}; rows {census.rows}")
    kept = [f"{w}: {y}" for st, w, y in census.rows if st == "kept"]
    assert any(SAID in k and "Windows error 448" in k for k in kept), census.rows
    assert not _never("\n".join(kept)), kept
    assert (pb / "config.json").exists() and (pb / "logs" / "pitboard.log").exists()    # kept, as before


def test_G18_3_P312_the_asks_are_not_deleted_and_the_line_says_why(world, monkeypatch):
    _, pb = world
    expected = leave.count_asks(str(pb))[0]
    _refuse_under(monkeypatch, pb)
    census = leave.Census(True)
    leave.delete_kept(str(pb), expected, census)
    kept = [f"{w}: {y}" for st, w, y in census.rows if st == "kept"]
    assert any(SAID in k and "Windows error 448" in k and "nothing deleted" in k for k in kept), census.rows
    assert not _never("\n".join(kept)), kept
    assert (pb / "lanes" / "a.jsonl").exists()


def test_G18_3_P312_where_only_the_default_homes_path_cannot_be_read_the_kept_home_is_said_so(tmp_path, monkeypatch):
    home = tmp_path / "home"                                  # the home reads fine and is not the person's home
    (home / ".claude").mkdir(parents=True)                    # folder; only the default home's real path fails,
    monkeypatch.setenv("HOME", str(home))                     # so whether it is the folder Pit Board made cannot
    monkeypatch.setenv("USERPROFILE", str(home))              # be told: kept, and said so, never "it is yours"
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    pb = tmp_path / "pb"
    (pb / "lanes").mkdir(parents=True)                        # empty once Pit Board's own things are gone
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    assert leave.home_folder_answer(str(pb))[0] == "no"
    _refuse_under(monkeypatch, leave.default_home())
    census = leave.Census()
    try:
        leave.home_off(str(pb), census, True)
    except OSError as e:
        pytest.fail(f"uninstall ended in an error: {e!r}; rows {census.rows}")
    kept = [f"{w}: {y}" for st, w, y in census.rows if st == "kept"]
    line = " ".join("\n".join(kept).split())
    assert "could not read whether" in line and "is the folder it made" in line and "Windows error 448" in line, \
        census.rows
    assert "so it kept it" in line and "it is yours" not in line and "was there before setup" not in line, line
    assert pb.is_dir()                                        # kept, as before
