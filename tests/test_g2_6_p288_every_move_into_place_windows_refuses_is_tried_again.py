"""P288 (G2.6), Windows only: the other places that move a file into place, tried again as P373's write_atomic is: the
asks page, the stable copy, the kept status line segment, and the log's turn-over.

Seen 2026-12-13 on a Windows 11 laptop: Windows refuses a move onto a file another program holds open, if only to read
it. For less than half a second in all in a hook, the status line, and every write under a lock; for up to 5 seconds in
`pitboard page`, which a person types and which holds no lock on Windows.

Here Windows' refusal is stood in, with its number. On Windows a file is really held, by a plain open and read."""
import io
import os
import sys
import threading
import time

import pytest

from pitboard import cli, hooks as H, leave as L, page, setup, stablecopy as SC
from test_g21_4_p23_the_stable_copys_reads import DONE, OLD_LEAVE, READ_ONLY_RELS, world  # noqa: F401

LIMIT, TYPED = 0.5, 5.0
HELD = "The process cannot access the file because it is being used by another process"      # Windows' words for 32
PLACES = ["the asks page", "the page, typed", "the kept segment", "the stable copy", "the log", "an older log"]


def typed_page():
    out = io.StringIO()
    return cli.main(["page"], stdout=out, stderr=out), " ".join(out.getvalue().split())


@pytest.fixture
def place(request, tmp_path, monkeypatch):
    """(the file a program holds, the act that moves, whether it landed) for the place the test names."""
    pb = tmp_path / "pb"
    for k, v in (("PITBOARD_HOME", pb), ("HOME", tmp_path), ("USERPROFILE", tmp_path), ("PITBOARD_MACHINE", "one")):
        monkeypatch.setenv(k, str(v))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    if "page" in request.param:
        assert typed_page()[0] == 0
        p = pb / "views" / "asks.html"
        os.utime(p, (1, 1))
        act = typed_page if "typed" in request.param else page.rebuild_quietly
        return p, act, lambda: os.stat(p).st_mtime > 1
    p = pb / "logs" / "pitboard.log" if "log" in request.param else pb / "held"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"before\n")
    if "log" in request.param:
        monkeypatch.setattr(H, "LOG_MAX", 5)
        one, two = (p.parent / f"pitboard.log.{n}" for n in (1, 2))
        if request.param == "an older log":
            one.write_bytes(b"older\n")
            return one, lambda: H._shift(str(p)), lambda: two.exists() and one.read_bytes() == b"before\n"
        return p, lambda: H._shift(str(p)), lambda: one.exists() and not p.exists()
    act = (lambda: cli._write_kept(str(p), [b"after"], 10**18)) if "segment" in request.param else \
        (lambda: SC._write_whole(str(p), b"after\n", 0o600))
    return p, act, lambda: p.read_bytes() == b"after\n"


@pytest.fixture
def windows(monkeypatch):
    """refuse(path, times, number): Windows' refusal of a move of or onto that file, so often. Returns what was asked
    and slept; the clock does not wait."""
    asked, slept, plan = [], [], {}

    def stand_in(real):
        def move(src, dst, *a, **k):
            for p in (str(src), str(dst)):
                if plan.get(p):
                    asked.append(p)
                    plan[p][0] -= 1
                    if plan[p][0] >= 0:
                        e = PermissionError(13, HELD if plan[p][1] == 32 else "Access is denied", str(src))
                        e.winerror = plan[p][1]
                        raise e
            return real(src, dst, *a, **k)
        return move
    for name in ("replace", "rename"):
        monkeypatch.setattr(os, name, stand_in(getattr(os, name)))
    monkeypatch.setattr(time, "sleep", slept.append)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(L, "read_only_mark", lambda p: False)
    monkeypatch.setattr(L, "_MOVE_LEFT", [0.45])

    def refuse(path, times, number=5):
        plan[str(path)] = [times, number]
        return asked, slept
    return refuse


here = pytest.mark.skipif(os.name == "nt", reason="Windows is stood in here; the file is really held in the test below")


@here
@pytest.mark.parametrize("number", [5, 32])
@pytest.mark.parametrize("place", PLACES, indirect=True)
def test_G2_6_P288_a_move_windows_refuses_is_tried_again_at_every_place(place, windows, number):
    path, act, landed = place
    asked, slept = windows(path, 2, number)
    try:
        act()
    except OSError as e:
        pytest.fail(f"the move was made {len(asked)} time(s), then given up: {e}")
    assert landed() and len(asked) >= 3 and len(slept) == 2, (landed(), asked, slept)
    assert [n for n in os.listdir(path.parent) if n.endswith(".tmp")] == []


@here
@pytest.mark.parametrize("place", PLACES, indirect=True)
def test_G2_6_P288_it_ends_in_time_with_nothing_lost_and_nothing_of_ours_beside_it(place, windows, request):
    path, act, landed = place
    was = path.read_bytes()
    asked, slept = windows(path, 10**6, 32)
    typed, got = "typed" in request.node.callspec.params["place"], None
    try:
        got = act()
    except PermissionError:
        pass
    assert 0.1 < sum(slept) <= (TYPED if typed else LIMIT), (len(asked), sum(slept))
    assert not typed or sum(slept) > LIMIT
    assert not landed() and path.read_bytes() == was
    assert [n for n in os.listdir(path.parent) if n.endswith(".tmp")] == []
    if typed:                                                  # said as not written, with no cause: none is known
        assert got[0] == 1 and "could not be written anew (PermissionError)." in got[1], got
        assert "another process" not in got[1] and "used by" not in got[1], got


@here
@pytest.mark.parametrize("why", ["another error", "the read-only mark", "another system"])
@pytest.mark.parametrize("place", PLACES, indirect=True)
def test_G2_6_P288_nothing_else_is_tried_again(place, windows, monkeypatch, why):
    path, act, landed = place
    asked, slept = windows(path, 1, 17 if why == "another error" else 5)
    if why == "the read-only mark":
        monkeypatch.setattr(L, "read_only_mark", lambda p: True)
    if why == "another system":
        monkeypatch.setattr(sys, "platform", "linux")
    try:
        act()
    except PermissionError:
        pass
    assert len(asked) == 1 and not slept and not landed(), (asked, slept)


@here
def test_G2_6_P288_all_the_moves_of_one_hook_share_the_one_limit(tmp_path, windows):
    slept = []
    for n in range(3):
        p = tmp_path / f"held{n}"
        p.write_bytes(b"before\n")
        _, slept = windows(p, 10**6)
        with pytest.raises(PermissionError):
            SC._write_whole(str(p), b"after\n", 0o600)
    assert 0.1 < sum(slept) <= LIMIT, slept


@here
@pytest.mark.parametrize("rel", READ_ONLY_RELS)
def test_G2_6_P288_a_refresh_of_the_stable_copy_waits_for_a_file_held_a_moment(
        world, windows, monkeypatch, rel):  # noqa: F811
    monkeypatch.setattr(SC, "_answers", lambda *a: (True, ""))                  # no program starts under a made platform
    pb = world.fresh(leave=OLD_LEAVE, marker=b"0.1.5\n")
    asked, slept = windows(pb / rel, 2)
    got = world.go()
    assert got == DONE.format("0.1.5") and len(slept) == 2, (got, asked, slept)


def test_G2_6_P288_setup_never_says_that_another_program_holds_the_file():
    e = PermissionError(13, HELD)
    assert setup.why(e) == HELD                                # not a move's refusal: the system's own words, as before
    e.winerror = 32
    assert setup.why(e) == "PermissionError"


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a move onto an open file")
@pytest.mark.parametrize("held", ["a moment", "on"])
@pytest.mark.parametrize("place", PLACES, indirect=True)
def test_G2_6_P288_on_windows_a_file_held_a_moment_is_moved_and_one_held_on_is_said(place, monkeypatch, request, held):
    path, act, landed = place
    if hasattr(L, "_MOVE_LEFT"):
        monkeypatch.setattr(L, "_MOVE_LEFT", [0.45])
    typed, was, got = "typed" in request.node.callspec.params["place"], path.read_bytes(), None
    inside, let_go = threading.Event(), threading.Event()

    def reader():
        with open(path, "rb"):
            inside.set()
            let_go.wait(0.15 if held == "a moment" else 30)
    t = threading.Thread(target=reader)
    t.start()
    try:
        assert inside.wait(5)
        start = time.monotonic()
        try:
            got = act()
        except PermissionError as e:
            got = e
        took = time.monotonic() - start
    finally:
        let_go.set()
        t.join()
    print(f"{held}; took {took:.3f} s; {got}")
    if held == "a moment":
        assert landed(), got
    else:
        assert not landed() and path.read_bytes() == was, got
        assert took < (TYPED + 1 if typed else 1.0), took      # the page is built too, on a busy computer
        if typed:
            assert got[0] == 1 and "could not be written anew (PermissionError)." in got[1], got
            assert "another process" not in got[1], got
    assert [n for n in os.listdir(path.parent) if n.endswith(".tmp")] == []


@here
@pytest.mark.parametrize("number,tries", [(5, 3), (32, 3), (17, 1), (None, 1)])
def test_G2_6_P288_the_alarm_too_tries_only_what_windows_refuses_for_a_held_file(
        tmp_path, windows, monkeypatch, number, tries):
    """The alarm tried every refusal again on Windows, whatever its number. It imports nothing of Pit Board's."""
    from pitboard import alarm
    monkeypatch.setattr(alarm, "WINDOWS", True)
    p = tmp_path / "held"
    asked, slept = windows(p, 2, number)
    try:
        alarm.save(str(p), b"after")
    except PermissionError:
        pass
    assert (len(asked), len(slept)) == (tries, tries - 1) and p.exists() is (tries == 3), (asked, slept)
    assert [n for n in os.listdir(tmp_path) if n.endswith(".tmp")] == []


@here
@pytest.mark.parametrize("which", ["the key", "a module"])
def test_G2_6_P288_the_compiled_code_is_kept_after_a_file_held_a_moment(tmp_path, windows, monkeypatch, which):
    from pitboard import compiled as C
    folder = tmp_path / "kept"
    (tmp_path / "config.json").write_text("{}")
    folder.mkdir()
    if which == "the key":
        def no_link(*a, **k):
            raise OSError(1, "no hard link here (planted)")
        monkeypatch.setattr(os, "link", no_link)
        asked, slept = windows(folder / C.KEY, 2)
        assert len(C._key(str(tmp_path), str(folder), True) or b"") == C.SUM, (asked, slept)
    else:
        source = tmp_path / "small.py"
        source.write_text("x = 1\n# P417: the last line of small.py.\n")
        kept = folder / f"{C.FIRST}small.{sys.implementation.cache_tag}"
        asked, slept = windows(kept, 2)
        kind = type("Loader", (C.Loader,), {"folder": str(folder), "key": b"k" * C.SUM, "keep": True})
        assert kind("pitboard.small", str(source)).get_code("pitboard.small") and kept.is_file(), (asked, slept)
    assert len(asked) == 3 and slept and [n for n in os.listdir(folder) if n.endswith(".tmp")] == [], (asked, slept)


@here
def test_G2_6_P288_a_compiled_file_held_on_leaves_nothing_beside_it(tmp_path, windows):
    from pitboard import compiled as C
    tmp, to = tmp_path / "x.tmp", tmp_path / "x"
    tmp.write_bytes(b"new")
    asked, slept = windows(to, 10**6)
    with pytest.raises(PermissionError):
        C._move(str(tmp), str(to))
    assert sum(slept) <= LIMIT and os.listdir(tmp_path) == []
