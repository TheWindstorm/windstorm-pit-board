"""G20.3: the suite's own guard (conftest's watch over the home of the account running the suite) never stops a test on
a path whose real path cannot be read. It compares that path as written, and the run says which paths it could not
resolve, and why.

Read 2026-12-15 on a Windows 11 test laptop (a standard account, build 26300): os.path.realpath on a link the account
made in its own temp folder raises OSError 22, Windows error 448 ("the path cannot be traversed because it contains an
untrusted mount point"). The guard caught only TypeError and ValueError, so the OSError came out of the audit hook and
stopped every open, listing and copy under that link: eleven tests went red before their own lines ran, none of them
about links. Where Windows refuses to follow the link, nothing reaches the home through it, so the path as written is
what can be told.
"""
import os
import subprocess
import sys

import pytest

import conftest as C
from conftest import make_link

REFUSED = "refused-link"


def _refusing(monkeypatch):
    """os.path.realpath stood in: it raises as Windows does on a link it will not follow, for paths under REFUSED."""
    real = os.path.realpath

    def realpath(p, *a, **kw):
        if REFUSED in os.fsdecode(p):
            raise OSError(22, "The path cannot be traversed because it contains an untrusted mount point", os.fsdecode(p))
        return real(p, *a, **kw)
    monkeypatch.setattr(C, "_UNRESOLVED", {}, raising=False)    # set first: the open below runs the guard
    monkeypatch.setattr(os.path, "realpath", realpath)


def test_G20_3_the_guard_compares_a_path_it_cannot_resolve_as_written(tmp_path, monkeypatch):
    inside, real_root = tmp_path / REFUSED / "settings.json", os.path.realpath(str(tmp_path))   # (macOS: /private/var)
    _refusing(monkeypatch)
    assert C._under(str(inside), [os.path.abspath(str(tmp_path))]) is True                     # as written
    assert C._under(str(inside), [os.path.abspath(str(tmp_path / "elsewhere"))]) is False
    assert C._under(str(tmp_path / "plain"), [real_root]) is True                               # resolved as before
    said = C._UNRESOLVED.get(os.path.abspath(str(inside)), "")
    assert said.startswith("OSError") and "untrusted mount point" in said, C._UNRESOLVED


def test_G20_3_a_file_read_through_a_path_the_guard_cannot_resolve_is_read(tmp_path, monkeypatch):
    """The audit hook runs the guard on every open: a read or a listing through a path it cannot resolve is let through,
    and the path is named for the summary."""
    (tmp_path / REFUSED).mkdir()
    target = tmp_path / REFUSED / "kept.txt"
    target.write_text("ok", encoding="utf-8")
    _refusing(monkeypatch)
    with open(str(target), encoding="utf-8") as f:
        assert f.read() == "ok"
    assert os.listdir(str(tmp_path / REFUSED)) == ["kept.txt"]
    assert C._seen["hits"] == [], C._seen["hits"]
    assert os.path.abspath(str(target)) in C._UNRESOLVED


def _taken(hits):
    """The guard's hits, taken out of this test's record so the test can read them: a test that is about the guard."""
    said, C._seen["hits"] = list(hits), []
    return said


@pytest.mark.parametrize("how", ["write", "delete", "rename", "mkdir"])
def test_G20_3_a_change_through_a_path_the_guard_cannot_resolve_is_refused(tmp_path, monkeypatch, how):
    """Where the real path cannot be read, the guard cannot tell where a change lands (a link under the test's own
    folder may lead to the real home): a write, a delete, a rename or a new folder through it is refused, in the guard's
    words, with why it could not resolve the path."""
    (tmp_path / REFUSED).mkdir()
    target = tmp_path / REFUSED / "f.txt"
    target.write_text("x", encoding="utf-8")
    _refusing(monkeypatch)
    if how == "write":
        with open(str(target), "a", encoding="utf-8") as f:
            f.write("y")
    elif how == "delete":
        os.remove(str(target))
    elif how == "rename":
        os.rename(str(target), str(tmp_path / "moved.txt"))
    else:
        os.mkdir(str(tmp_path / REFUSED / "new"))
    said = _taken(C._seen["hits"])
    assert len(said) == 1 and REFUSED in said[0], said
    assert "could not resolve: OSError 22" in said[0] and "untrusted mount point" in said[0], said
    assert "rule 17" in C._guard_says(said), C._guard_says(said)


def test_G20_3_a_program_started_from_a_path_the_guard_cannot_resolve_is_refused(tmp_path, monkeypatch):
    (tmp_path / REFUSED).mkdir()
    _refusing(monkeypatch)
    try:
        subprocess.run([str(tmp_path / REFUSED / "prog")], capture_output=True, timeout=30)
    except OSError:
        pass                                                         # nothing there to start: the guard spoke first
    said = _taken(C._seen["hits"])
    assert any(REFUSED in h and "could not resolve" in h for h in said), said


class _Reporter:
    def __init__(self):
        self.lines = []

    def write_sep(self, sep, title=""):
        self.lines.append(title)

    def write_line(self, line, **kw):
        self.lines.append(line)


def test_G20_3_the_run_says_each_path_the_guard_could_not_resolve(monkeypatch):
    monkeypatch.setattr(C, "_UNRESOLVED", {})
    quiet = _Reporter()
    C.pytest_terminal_summary(quiet, 0, None)
    assert quiet.lines == []                                                     # nothing to say: says nothing
    monkeypatch.setattr(C, "_UNRESOLVED", {"/x/refused-link/a": "OSError 22: the path cannot be traversed"})
    rep = _Reporter()
    C.pytest_terminal_summary(rep, 0, None)
    text = "\n".join(rep.lines)
    assert "could not resolve 1 path" in text and "compared as written" in text, text
    assert "/x/refused-link/a: OSError 22: the path cannot be traversed" in text, text


# Entry-only calls (the owner's ruling, 2026-12-16): unlink, remove, rename and replace (both sides), mkdir, the new end
# of a symlink or link, and rmdir of a path that is itself a link or junction change an entry in the parent folder and
# never follow the path. Where the path cannot be resolved, the guard resolves its parent and adds the name; a parent
# that cannot be resolved either is a hit as before.

def _link_refused(monkeypatch, link, home_alias=None):
    """os.path.realpath stood in: the link itself (and what is under it) cannot be resolved; its parent can. With
    home_alias, that folder resolves to the real home of the account running the suite."""
    real, link = os.path.realpath, os.fsdecode(link)

    def realpath(p, *a, **kw):
        p = os.fsdecode(p)
        if p == link or p.startswith(link + os.sep):
            raise OSError(22, "The path cannot be traversed because it contains an untrusted mount point", p)
        if home_alias and os.path.abspath(p) == os.path.abspath(home_alias):
            return C.REAL_HOME
        return real(p, *a, **kw)
    monkeypatch.setattr(C, "_UNRESOLVED", {}, raising=False)
    monkeypatch.setattr(os.path, "realpath", realpath)


@pytest.mark.skipif(not hasattr(os, "symlink") or sys.platform == "win32", reason="a symlink stands in for the link "
                    "Windows will not follow: made by the test where any account may make one")
@pytest.mark.parametrize("how", ["unlink", "rmdir of the link"])
def test_G20_3_a_link_the_guard_cannot_resolve_is_taken_away_where_its_parent_is_the_tests_own(tmp_path, monkeypatch,
                                                                                               how):
    target = tmp_path / "target"
    target.mkdir()
    link = tmp_path / "refused-link"
    make_link(str(target), str(link))
    _link_refused(monkeypatch, link)
    if how == "unlink":
        os.unlink(str(link))
    else:
        try:
            os.rmdir(str(link))                                    # a link to a folder: Linux and macOS say it is none
        except OSError:
            os.unlink(str(link))
    said = _taken(C._seen["hits"])
    assert said == [], said
    assert target.is_dir()


def test_G20_3_an_unlink_whose_parent_resolves_to_the_home_is_still_refused(tmp_path, monkeypatch):
    alias = tmp_path / "a-name-for-the-home"
    alias.mkdir()
    gone = alias / "refused-link"
    _link_refused(monkeypatch, gone, home_alias=alias)
    try:
        os.unlink(str(gone))                                       # nothing there: the guard speaks before the call
    except OSError:
        pass
    said = _taken(C._seen["hits"])
    assert len(said) == 1 and said[0].startswith("os.remove ") and "refused-link" in said[0], said   # unlink's event


def test_G20_3_an_rmdir_of_a_real_folder_the_guard_cannot_resolve_is_still_refused(tmp_path, monkeypatch):
    folder = tmp_path / "refused-link"
    folder.mkdir()
    _link_refused(monkeypatch, folder)
    os.rmdir(str(folder))
    said = _taken(C._seen["hits"])
    assert len(said) == 1 and "could not resolve" in said[0], said
