"""P390 (G21.4): `pitboard version` never says that a session start refreshes the home's launcher copy when a file the
refresh reads first is there and cannot be read: it names that file and the reason, as the refresh's own log line does.

Seen 2026-12-23 on Linux: with bin/pitboard in the home at mode 000, each of three starts left the copy as it was and
wrote that to the hook log only, while `version` said each time that the next session start refreshes it. P317 covers a
file refused at the replace; a file of mode 000 (on Windows a deny in its access list) is refused at the read."""
import json

import pytest

from pitboard import cli, stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import DONE, NOT_ROOT, READ_ONLY_RELS, V, left, world  # noqa: F401
from test_g21_4_p317_a_file_of_the_copy_that_stays_refused_is_told_once import Starts

NEXT = "launcher copy from 0.1.5; the next session start refreshes it"
UNREAD = "launcher copy: no start refreshes it: {} could not be read (PermissionError)"


def said():
    """What `version` says of the launcher copy."""
    return [ln for ln in cli.cmd_version(None).message.split("\n") if ln.startswith("launcher copy")]


def closed_then_opened(w, start, path, logged_as, named):
    """`path` closed to reading: three starts and `version` after each; opened: the next start refreshes the copy."""
    assert said() == [NEXT]                                                 # the control: nothing closed
    before = {r: (start.pb / r).read_bytes() for r in READ_ONLY_RELS}
    w.close(path)
    for _ in range(3):
        told, logged, ran, text = start()
        assert not ran and len(logged) == 1 and logged[0].endswith(left(logged_as, "PermissionError")), logged
        assert said() == [UNREAD.format(named)]
    w.reopen()
    assert {r: (start.pb / r).read_bytes() for r in READ_ONLY_RELS} == before
    assert said() == [NEXT]
    told, logged, ran, text = start()
    assert ran and len(logged) == 1 and logged[0].endswith(DONE.format("0.1.5")), logged    # and so it does
    assert said() == []


@NOT_ROOT
@pytest.mark.parametrize("rel", READ_ONLY_RELS + ("pitboard/copied-from", "update/bad-versions"))
def test_G21_4_P390_version_never_says_a_start_refreshes_a_copy_with_a_file_it_cannot_read(
        world, monkeypatch, rel):  # noqa: F811
    """copied-from and bad-versions were said before too (P23): they are here so that all stay said by one function."""
    start = Starts(world, monkeypatch)
    (start.pb / "update" / "bad-versions").write_text("0.0.8\n")
    closed_then_opened(world, start, start.pb / rel, rel, rel)


@NOT_ROOT
@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G21_4_P390_a_file_of_the_installed_version_that_cannot_be_read_is_named_by_its_version(
        world, monkeypatch, rel):  # noqa: F811
    """`version` may be run by another version than the one whose start refreshes the copy: never "this version's"."""
    closed_then_opened(world, Starts(world, monkeypatch), world.ver / rel, f"this version's {rel}", f"{V}'s {rel}")


@NOT_ROOT
def test_G21_4_P390_the_file_is_named_where_the_copy_is_marked_as_this_versions_already(world):  # noqa: F811
    """The refresh reads the files before the mark, so it stops there too."""
    pb = world.fresh(marker=f"{V}\n".encode())
    for rel in READ_ONLY_RELS:
        (pb / rel).write_bytes((world.ver / rel).read_bytes())
    assert said() == [] and world.go() is None                              # the control: up to date
    world.close(pb / "pitboard" / "leave.py")
    assert world.go() == left("pitboard/leave.py", "PermissionError")
    assert said() == [UNREAD.format("pitboard/leave.py")]


@NOT_ROOT
def test_G21_4_P390_with_self_update_off_that_stays_the_reason(world):  # noqa: F811
    """With self_update off a start reads none of these files, so none of them is the reason."""
    pb = world.fresh(leave=b"# older\n", marker=b"0.1.5\n")
    (pb / "config.json").write_text(json.dumps({"self_update": False}))
    world.close(pb / "pitboard" / "leave.py")
    assert SC.refresh(str(pb), {"self_update": False}, root=str(world.ver), claude_dir=str(world.claude)) is None
    assert said() == ["launcher copy from 0.1.5; self_update is off, so no start refreshes it"]
