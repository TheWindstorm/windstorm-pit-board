"""P293 (G18.3): uninstall --delete-asks-and-log says the asks and the log are gone only when it reads them back as gone.

Seen 2026-12-13 on Windows 11 (Python 3.13): a junction in place of the home's logs folder, leading to a folder of the
person's. The home's read did not name it (Windows would not let Python go through it: listing it failed with "untrusted
mount point", so it was neither a folder nor there), the delete passed over it, the home stayed, and the census said
"gone: your asks and the log of what Pit Board did". Nothing of the person's was lost; the word was not true. Read in
the code: the loop passes over what is neither a folder nor there, the home's own removal error is passed over, and
"gone" followed in every case; an error from the tree delete came out as a traceback with the asks already deleted.

Each test runs on every system: a link stands in for the junction (one that leads to a folder, and one that leads
nowhere, as Windows showed the junction), the home's read is made to miss it as the Windows read did, and the removal
of the home and the tree delete are made to fail.
"""
import os
import shutil

import pytest

from pitboard import leave


def home_with(tmp_path):
    home = tmp_path / "pb"
    (home / "lanes").mkdir(parents=True)
    (home / "lanes" / "a.jsonl").write_text('{"event": "add", "id": "A1", "text": "x"}\n')
    (home / "lanes.json").write_text("{}\n")
    (home / "logs").mkdir()
    (home / "logs" / "pitboard.log").write_text("a line\n")
    theirs = tmp_path / "theirs"
    theirs.mkdir()
    (theirs / "keep.txt").write_text("the person's own\n")
    return home, theirs


def run_delete(home):
    census = leave.Census(True)
    leave.delete_kept(str(home), leave.count_asks(str(home))[0], census)
    return census, [f"{st}: {w} ({y})" for st, w, y in census.rows]


def link_logs(home, theirs, leads):
    shutil.rmtree(home / "logs")
    try:
        os.symlink(str(theirs) if leads else str(theirs / "not-there"), str(home / "logs"), target_is_directory=True)
    except (OSError, NotImplementedError) as e:          # Windows without the right to make a link
        pytest.skip(f"no link can be made here: {e}")


@pytest.mark.parametrize("leads", [True, False], ids=["a link to the person's folder", "a link that leads nowhere"])
def test_G18_3_P293_a_link_in_place_of_logs_is_never_followed_and_never_said_gone(tmp_path, monkeypatch, leads):
    home, theirs = home_with(tmp_path)
    link_logs(home, theirs, leads)
    monkeypatch.setattr(leave, "home_read", lambda h: ([], []))     # as the Windows read missed the junction
    census, rows = run_delete(home)
    assert (theirs / "keep.txt").read_text() == "the person's own\n", rows
    assert os.path.islink(home / "logs") and not (home / "lanes").exists(), rows
    said = "\n".join(rows)
    assert "gone: your asks and the log" not in said, said
    assert any(r.startswith("kept: ") and r.split(" (")[0].endswith("logs") and "a link or a junction, not followed"
               in r for r in rows), said
    assert any(r.startswith("gone: ") and "lanes" in r for r in rows) and census.code == leave.INCOMPLETE, said


def test_G18_3_P293_a_home_that_cannot_be_removed_is_never_said_gone(tmp_path, monkeypatch):
    home, _ = home_with(tmp_path)
    real = os.rmdir

    def rmdir(path, *a, **k):
        if os.path.abspath(path) == str(home):
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **k)

    monkeypatch.setattr(leave.os, "rmdir", rmdir)
    census, rows = run_delete(home)
    said = "\n".join(rows)
    assert home.exists() and not (home / "lanes").exists() and not (home / "logs").exists(), said
    assert "gone: your asks and the log" not in said and census.code == leave.INCOMPLETE, said
    assert any(r.startswith("kept: ") and "still there" in r for r in rows), said


def test_G18_3_P293_a_tree_delete_that_fails_is_said_never_a_traceback(tmp_path, monkeypatch):
    home, _ = home_with(tmp_path)
    real = shutil.rmtree

    def rmtree(path, *a, **k):
        if os.path.basename(os.path.normpath(str(path))) == "logs":
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **k)

    monkeypatch.setattr(leave.shutil, "rmtree", rmtree)
    census, rows = run_delete(home)
    said = "\n".join(rows)
    assert (home / "logs" / "pitboard.log").exists() and not (home / "lanes").exists(), said
    assert "gone: your asks and the log" not in said and census.code == leave.INCOMPLETE, said
    assert any(r.startswith("kept: ") and r.split(" (")[0].endswith("logs") and "could not be deleted" in r
               and "PermissionError" in r for r in rows), said
    assert any(r.startswith("gone: ") and "lanes" in r for r in rows), said


def test_G18_3_P293_a_plain_home_is_deleted_and_said_gone_as_before(tmp_path):
    home, _ = home_with(tmp_path)
    census, rows = run_delete(home)
    assert not home.exists() and census.code == 0, rows
    assert any(r.startswith("gone: your asks and the log") for r in rows), rows
