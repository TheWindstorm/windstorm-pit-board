"""P328 (G18.3): a plan of `pitboard uninstall` whose read of a home failed says of --apply only what is so: that it
stops there, takes nothing away there, and that the step is in the block; never that Pit Board's files are removed.

Read 2026-12-18 on Linux, in a made home whose views folder could not be read, with an install Claude Code still
lists: the plan named the failed read, ended 11, and closed with "With --apply, Pit Board's own files are removed from
this account's home". --apply stops at that read and removes nothing in the home.

Each place is refused at the read itself, on every system (Windows has no mode-000 folder)."""
import builtins
import os

import pytest

from pitboard import leave as L
from test_g18_3_p286_a_plan_never_says_done import _install, _stranger, done_sentences
from test_g18_3_uninstall import Tty, run, world  # noqa: F401 - world is the fixture
from told import told

PLACES = {"the home itself": "", "the lanes folder": "lanes", "a lane's log": "lanes/api.jsonl",
          "a lane's lock file": "lanes/api.lock", "setup's record": L.SETUP_RECORD, "the page's folder": "views",
          "the state folder": "state", "the folder of the copies": "update", "the launcher's folder": "bin",
          "the code's folder": "pitboard"}


def refuse(monkeypatch, path):
    """Every listing and opening of this one path is refused, as a closed folder or file refuses it."""
    path = os.path.normcase(os.path.abspath(str(path)))

    def refused(real):
        def f(p=".", *a, **k):
            if isinstance(p, (str, os.PathLike)) and os.path.normcase(os.path.abspath(os.fspath(p))) == path:
                raise PermissionError(13, "Permission denied", str(p))
            return real(p, *a, **k)
        return f
    for name in ("listdir", "scandir", "open"):
        monkeypatch.setattr(os, name, refused(getattr(os, name)))
    monkeypatch.setattr(builtins, "open", refused(builtins.open))


def tree(top):
    return sorted(os.path.relpath(os.path.join(d, n), str(top)) for d, ds, fs in os.walk(str(top)) for n in ds + fs)


@pytest.mark.parametrize("listed", [False, True], ids=["nothing listed", "an install Claude Code still lists"])
@pytest.mark.parametrize("place", list(PLACES))
def test_G18_3_P328_a_plan_whose_read_of_a_home_failed_says_that_apply_stops_there(world, tmp_path, monkeypatch, place,
                                                                                  listed):
    home, pb, st = world
    for d in ("views", "state", "update"):
        (pb / d).mkdir(exist_ok=True)
    if listed:
        _install(home, tmp_path)
    before = tree(pb)
    with monkeypatch.context() as m:
        refuse(m, pb.joinpath(*PLACES[place].split("/")))
        code, out, err = run()
        flat = " ".join(out.split())
        assert code == L.INCOMPLETE and "(PermissionError)" in flat, (code, out, err)
        for wrong in ("files are removed", "goes off this computer", "Run again with --apply"):
            assert wrong not in flat, f"{wrong!r} said of a home that was not read:\n{out}"
        said = L._short(str(pb))
        assert f"With --apply, uninstall stops at {said}, where a read failed as named above, and takes nothing " \
               "away there." in flat and flat.count("With --apply,") == 1, out
        assert ("An install Claude Code still lists loads Pit Board again" in flat) == listed, out
        items, line = told(out) or ([], None)
        assert "the step in the numbered block below" in flat and items and line, out       # and the step is there
        assert not done_sentences(out), out
        assert run("--apply")[0] == L.INCOMPLETE                         # what the plan says of --apply is so
    assert tree(pb) == before


def test_G18_3_P328_a_home_that_was_read_is_never_said_to_go_off_beside_one_that_was_not(world, tmp_path, monkeypatch):
    """Two homes, the first read whole and holding a file of the person's, the second not read."""
    home, pb, st = world
    _stranger(pb)
    other = tmp_path / "other-pb"
    (other / "views").mkdir(parents=True)
    (other / "pitboard").mkdir()
    for n in ("launch.py", "leave.py"):
        (other / "pitboard" / n).write_text("# code\n")
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    with monkeypatch.context() as m:
        refuse(m, other / "views")
        code, out, err = run()
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE and "goes off this computer" not in flat, (out, err)
    assert f"With --apply, what it leaves in {L._short(str(pb))}, and why, is named above" in flat, out
    assert f"With --apply, uninstall stops at {L._short(str(other))}, where a read failed" in flat, out


def test_G18_3_P328_at_the_persons_own_terminal_the_sentence_points_at_no_step_the_block_does_not_hold(
        world, tmp_path, monkeypatch):
    """There the plan is shown above the block of what the person must hear, before Enter: that block has no step."""
    home, pb, st = world
    (pb / "views").mkdir(exist_ok=True)
    refuse(monkeypatch, pb / "views")
    code, out, err = run("--apply", stdin=Tty("no\n"), stdout=Tty())
    before = " ".join(out.split(L.PRESS)[0].split())
    assert L.PRESS in out and "tell the person 1 of" in before, out
    assert "where a read failed as named above, and takes nothing away there." in before, out
    assert "the step in the numbered block below" not in before, out


def test_G18_3_P328_a_plan_that_read_every_home_says_what_it_said_before(world, tmp_path):
    home, pb, st = world
    _install(home, tmp_path)
    code, out, err = run()
    assert L.IN_USE_PLAN in " ".join(out.split()) and "a read failed" not in out, out
