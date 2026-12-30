"""P327 (G21.4): a refresh of the stable copy leaves no `.refresh-` folder in Pit Board's home; one that cannot be
removed is said in the hook log, once.

Seen 2026-12-18 on Windows 11: with a read-only file in the copy, each session start left one more folder holding a
read-only launch.py.old; the removal and the next start's clean up both passed over the error."""
import os
import shutil
import stat
import time

import pytest

from pitboard import stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import DONE, NOT_ROOT, OLD_LEAVE, READ_ONLY_RELS, world  # noqa: F401


def left(pb):
    return sorted(n for n in os.listdir(pb) if n.startswith(".refresh-"))


def older(pb, name=".refresh-older"):
    """What 0.1.6 left on Windows: a folder of an earlier start with a read-only staged file in it."""
    (pb / name / "pitboard").mkdir(parents=True)
    f = pb / name / "pitboard" / "launch.py.old"
    f.write_bytes(b"# an earlier launcher\n")
    os.chmod(f, stat.S_IREAD)
    os.utime(pb / name, (time.time() - 7200,) * 2)
    return pb / name


def as_windows(monkeypatch):
    """shutil.rmtree as Windows runs it: a file that its owner may not write is not removed (WinError 5)."""
    real = shutil.rmtree

    def rmtree(path, ignore_errors=False, *a, **k):
        held = [os.path.join(d, n) for d, _, fs in os.walk(path) for n in fs
                if not os.lstat(os.path.join(d, n)).st_mode & stat.S_IWRITE]
        if not held:
            return real(path, ignore_errors, *a, **k)
        if not ignore_errors:
            raise PermissionError(13, "Access is denied (a stand-in for Windows' read-only mark)", held[0])
    monkeypatch.setattr(SC.shutil, "rmtree", rmtree)


@pytest.mark.skipif(os.name != "nt", reason="the read-only mark that stops a removal is Windows' own (elsewhere a stand-in below)")
@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G21_4_P327_on_windows_a_read_only_file_and_a_refused_refresh_leave_no_folder(world, rel):  # noqa: F811
    pb = world.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n")
    older(pb)
    world.close(pb / rel, stat.S_IREAD)
    got = world.go(tell=[])                       # a person is there: with nobody there it is not tried (P256)
    assert f"{rel} could not be replaced (PermissionError)" in got, got     # the control: it was refused
    assert left(pb) == [] and "could not be removed" not in got, (left(pb), got)
    world.go()
    assert left(pb) == [], left(pb)


@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G21_4_P327_a_read_only_file_and_a_refused_refresh_leave_no_folder(world, monkeypatch, rel):  # noqa: F811
    """The same on every system, by a stand-in for Windows' two refusals."""
    pb, real = world.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n"), os.replace
    older(pb)
    os.chmod(pb / rel, 0o555 if rel.startswith("bin/") else 0o444)
    if os.name != "nt":
        as_windows(monkeypatch)

        def replace(src, dst, *a, **k):
            if str(dst) == str(pb / rel):
                raise PermissionError(13, "Access is denied (a stand-in for Windows' read-only mark)", str(dst))
            return real(src, dst, *a, **k)
        monkeypatch.setattr(os, "replace", replace)
    try:
        got = world.go(tell=[])                                             # a person is there (P256)
        assert f"{rel} could not be replaced (PermissionError)" in got, got
        assert left(pb) == [] and "could not be removed" not in got, (left(pb), got)
    finally:
        os.chmod(pb / rel, 0o755)


@NOT_ROOT
def test_G21_4_P327_a_folder_that_cannot_be_removed_is_said_once(world):  # noqa: F811
    """A real refusal on each system: a program holds a file in the folder open (Windows), or a folder in it is closed."""
    pb, held = world.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n"), []

    def hold():
        top = os.path.join(world.started[-1], "pitboard")
        path = os.path.join(top, "held", "x")
        os.mkdir(os.path.dirname(path))
        held.append(open(path, "w"))
        if os.name != "nt":
            world.close(os.path.dirname(path), 0o555)
    world.during = hold
    try:
        got = world.go()
        world.during, names = None, left(pb)
        assert len(names) == 1, names                                       # the control: it could not be removed
        assert got.startswith(DONE.format("0.1.5")), got
        assert f"{names[0]} in Pit Board's home could not be removed (" in got, got
        assert world.go() is None                                           # young: no other start touches it
        os.utime(pb / names[0], (time.time() - 7200,) * 2)
        assert world.go() is None and left(pb) == names                     # tried again; said already
    finally:
        held[0].close()
    world.reopen()
    os.utime(pb / names[0], (time.time() - 7200,) * 2)
    assert world.go() is None and left(pb) == []                            # and gone once it can go
    assert [n for n in os.listdir(pb / "update" / "generation-shown") if "refresh" in n] == []


@NOT_ROOT
def test_G21_4_P327_an_older_folder_that_cannot_be_removed_is_said_once(world):  # noqa: F811
    """One a killed hook left: nobody has said it yet, so the start that meets it does, also with the copy up to date."""
    pb = world.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n")
    assert world.go() == DONE.format("0.1.5")
    top = older(pb)
    f = open(top / "pitboard" / "launch.py.old")
    if os.name != "nt":
        world.close(top / "pitboard", 0o555)
        os.utime(top, (time.time() - 7200,) * 2)
    try:
        got = world.go()
        assert got and got.startswith("stable launcher: .refresh-older in Pit Board's home could not be removed ("), got
        assert world.go() is None and left(pb) == [".refresh-older"]
    finally:
        f.close()
