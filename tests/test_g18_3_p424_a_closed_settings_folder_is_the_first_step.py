"""P424 (G18.3): where uninstall cannot write the settings because their folder is closed to the account, the first step
for the person names that folder, on every road, in the plan and the apply alike.

Seen 2026-12-23 on Linux: with ~/.claude closed after a good setup, no step named the folder. With claude at its place
but not on the PATH: "This one line takes both off", which that line cannot do there. With claude's own uninstall
failing for the same folder: its line and Pit Board's uninstall again, and typed, the same two came back each time.
With --claude: "Pit Board's own files are gone from this account's home" while they stayed. Nothing was lost.
"""
import errno
import os

import pytest

from conftest import shut
from pitboard import leave as L
from test_g18_3_p251_an_unfinished_leave_ends_with_its_steps_in_one_block import USER_ROW, _at_a_place, flat, split
from test_g18_3_uninstall import MINE_TEXT, registry, run, world  # noqa: F401 - world is the fixture

ROADS = ["on the PATH", "on the PATH, and it fails", "by its place", "by its place, and it fails", "not on the PATH"]
GONE = "own files are gone from this account's home"
ASKED = "Give yourself write permission there"


def leave_by(road, home, monkeypatch):
    """The arguments and the stand-in's answer of that road."""
    registry(home, USER_ROW)
    exe = _at_a_place(home, monkeypatch) if "PATH" not in road or road == "not on the PATH" else None
    return ["--claude", str(exe)] if road.startswith("by its place") else [], "fails" in road


@pytest.mark.parametrize("apply", [True, False], ids=["--apply", "the plan"])
@pytest.mark.parametrize("road", ROADS)
def test_G18_3_P424_the_closed_folder_is_the_first_step_and_with_it_open_the_leave_finishes(
        world, monkeypatch, road, apply):
    home, pb, st = world
    more, fail = leave_by(road, home, monkeypatch)
    before = st.read_bytes()
    back = shut(home / ".claude", 0o555)
    code, out, _ = run(*(["--apply"] if apply else []), *more, fail=fail)
    assert code == L.INCOMPLETE and st.read_bytes() == before and (pb / "bin" / "pitboard").exists(), out
    _, items = split(out)
    first = flat(items[0])
    assert L._short(str(home / ".claude")) + "." in first and ASKED in first, out
    assert "uninstall" not in first, out                                  # a step of its own, before every line to type
    assert len(items) > 1 and "uninstall" in items[-1], out
    assert flat(out).count(ASKED) == 1 and GONE not in flat(out), out
    back()
    code, out, _ = run("--apply", *more)                                  # the folder open, claude able to write too
    if road == "not on the PATH":                                         # its own step is what is left there
        assert code == L.INCOMPLETE and ASKED not in flat(out), out
    else:
        assert code == 0 and not (pb / "bin" / "pitboard").exists(), out
    assert st.read_bytes() == MINE_TEXT.encode(), out


def test_G18_3_P424_another_cause_names_no_folder(world, monkeypatch):
    """The folder is open and the write fails for another reason: the words of before, no word of a permission."""
    home, pb, st = world
    registry(home, USER_ROW)

    def busy(src, dst, *a, **k):
        raise OSError(errno.EBUSY, "busy", dst)
    monkeypatch.setattr(L, "_move", busy)
    code, out, _ = run("--apply")
    assert code == L.INCOMPLETE and "could not be written (OSError)" in out and "write permission" not in out, out


def test_G18_3_P424_the_files_are_said_to_be_gone_only_where_they_are(world, monkeypatch):
    """P247's row, its settings written: Pit Board's files went, and the row says so as before."""
    home, pb, st = world
    more, _ = leave_by("by its place, and it fails", home, monkeypatch)
    code, out, _ = run("--apply", *more, fail=True)
    assert code == L.INCOMPLETE and not (pb / "bin" / "pitboard").exists() and GONE in flat(out), out
