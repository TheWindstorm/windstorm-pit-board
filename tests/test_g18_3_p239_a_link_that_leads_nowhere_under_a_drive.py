"""P239 (G18.3): on Windows, a link on the way to one of Claude Code's places that leads nowhere is said as "could not
be read" or "leads nowhere", never as "not here" (P58's three answers). The look built each step of the path from the
system's separator and joined the next part to it; on Windows a drive-rooted path came out of that as the drive with no
separator after it (C:Users\\...), a path from that drive's current folder, so the link was never looked at where it is.

Stand-in: on Linux and macOS no path has a drive. The tests named "through_ntpath" hold the steps there with Windows'
own path rules in Python (ntpath), the system's own lstat and stat answered from a planted map of what is where. Only
the Windows legs plant a real link under a real drive (the tests named "on_windows").
"""
import ntpath
import os
import shutil
import stat
import sys
import types

import pytest

from conftest import NO_CLAUDE_PATH, make_link
from pitboard import leave as L

LINK = stat.S_IFLNK | 0o777
FOLDER = stat.S_IFDIR | 0o755


def _windows_os(world):
    """The leave's os, with Windows' path rules (ntpath) and its lstat and stat answered from world: a path's kind, or
    "nowhere" for a link whose far end is not there. Every path not in world is not there."""
    def lstat(p):
        if p not in world:
            raise FileNotFoundError(p)
        return types.SimpleNamespace(st_mode=LINK if world[p] == "nowhere" else world[p])

    def stat_(p):
        if world.get(p) in (None, "nowhere"):
            raise FileNotFoundError(p)
        return types.SimpleNamespace(st_mode=world[p])
    return types.SimpleNamespace(path=ntpath, sep="\\", altsep="/", lstat=lstat, stat=stat_)


ROADS = {
    # name: (the path asked about, the planted world: every folder on the way, and the link that leads nowhere)
    "a drive-rooted path, the link at its end": (
        r"C:\Users\someone\.local\bin\claude.exe",
        {"C:\\": FOLDER, r"C:\Users": FOLDER, r"C:\Users\someone": FOLDER, r"C:\Users\someone\.local": FOLDER,
         r"C:\Users\someone\.local\bin": FOLDER, r"C:\Users\someone\.local\bin\claude.exe": "nowhere"}),
    "a drive-rooted path, the link a folder on the way": (
        r"C:\Users\someone\.local\bin\claude.exe",
        {"C:\\": FOLDER, r"C:\Users": FOLDER, r"C:\Users\someone": FOLDER, r"C:\Users\someone\.local": "nowhere"}),
    "a share path, the link a folder on the way": (
        r"\\server\share\someone\.local\bin\claude.exe",
        {"\\\\server\\share\\": FOLDER, r"\\server\share\someone": FOLDER, r"\\server\share\someone\.local": "nowhere"}),
}


@pytest.mark.parametrize("road", sorted(ROADS))
def test_G18_3_P239_through_ntpath_on_every_leg_a_link_on_the_way_that_leads_nowhere_is_unread(monkeypatch, road):
    path, world = ROADS[road]
    monkeypatch.setattr(L, "os", _windows_os(world))
    with pytest.raises(L.Unread, match="leads nowhere"):
        L._leads_nowhere(path)


def test_G18_3_P239_through_ntpath_on_every_leg_a_drive_rooted_path_with_nothing_on_the_way_is_not_here(monkeypatch):
    """The other side: every folder there, nothing at the end, no link. That is "not here", as before."""
    world = {"C:\\": FOLDER, r"C:\Users": FOLDER, r"C:\Users\someone": FOLDER}
    monkeypatch.setattr(L, "os", _windows_os(world))
    assert L._leads_nowhere(r"C:\Users\someone\.local\bin\claude.exe") is None


def _home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    for k in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv("PATHEXT", raising=False)
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    monkeypatch.setattr(L, "SYSTEM_PLACES", ())
    return home


@pytest.mark.skipif(sys.platform != "win32", reason="a real link under a real drive is on Windows only; the tests "
                    "named through_ntpath hold the same steps on every leg")
@pytest.mark.parametrize("where", ["the program's own name", "a folder on the way"])
def test_G18_3_P239_on_windows_a_real_link_that_leads_nowhere_under_a_drive_is_never_not_here(
        tmp_path, monkeypatch, where):
    home = _home(tmp_path, monkeypatch)
    # Run from a folder on the home's own drive, as a person does (their home folder, say): a step with no separator
    # after the drive (C:Users) is then read from that folder. From another drive's folder (a CI runner's work folder)
    # the drive's current folder is its root, and such a step lands on the right path by chance.
    monkeypatch.chdir(tmp_path)
    if where == "a folder on the way":
        shutil.rmtree(home / ".local")
        make_link(tmp_path / "gone", home / ".local", target_is_directory=True)
    else:
        make_link(tmp_path / "gone", home / ".local" / "bin" / "claude.exe")
    assert os.path.splitdrive(str(home))[0], home                    # the test's own home is under a drive
    found, why = L.claude_place()
    assert found is None and why and "leads nowhere" in why, (found, why)
