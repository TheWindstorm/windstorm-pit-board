"""P373 (G2.6), Windows only: a move onto a file that another program holds open is refused with error 5 or 32, for as long
as it reads. The whole-or-nothing write tries that move again for a short while, and no other fault, and never for a file
with the read-only mark. On Linux and macOS a move onto an open file is never refused, and nothing here runs twice."""
import os
import sys
import threading
import time

import pytest

from pitboard import leave as L

ON_WINDOWS = os.name == "nt"
LIMIT = 0.5                                    # for all the moves of one command: a hook waits 1 second for a lane's lock
MARGIN = 0.25                                  # what a busy Windows adds to the sleeps, whose clock ticks 16 ms


def refused(number):
    e = PermissionError(13, "Access is denied (planted)")
    e.winerror = number
    return e


@pytest.fixture
def moves(monkeypatch, tmp_path):
    """The move into place, refused as often as the test says; what was asked of it, and a clock that does not wait."""
    real, asked, slept, plan = os.replace, [], [], []

    def replace(src, dst, *a, **k):
        asked.append(os.path.basename(dst))
        if plan:
            raise plan.pop(0)
        return real(src, dst, *a, **k)
    monkeypatch.setattr(L.os, "replace", replace)
    monkeypatch.setattr(time, "sleep", slept.append)
    monkeypatch.setattr(L, "read_only_mark", lambda p: False)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(L, "_MOVE_LEFT", [L._MOVE_LEFT[0]] if hasattr(L, "_MOVE_LEFT") else [0], raising=False)
    to = tmp_path / "state.json"
    to.write_text("before")
    return to, plan, asked, slept


@pytest.mark.parametrize("number", [5, 32])
def test_G2_6_P373_a_move_windows_refuses_is_tried_again_and_the_write_lands(moves, number):
    to, plan, asked, slept = moves
    plan += [refused(number)] * 2
    L.write_atomic(str(to), "after")
    assert to.read_text() == "after" and len(asked) == 3 and len(slept) == 2, (asked, slept)
    assert os.listdir(to.parent) == ["state.json"]


def test_G2_6_P373_it_ends_well_before_a_hook_stops_waiting_for_the_lock_and_gives_the_error_as_it_came(moves):
    to, plan, asked, slept = moves
    last = refused(5)
    plan += [refused(5)] * 40
    plan[-1:] = [last]
    with pytest.raises(PermissionError) as e:
        L.write_atomic(str(to), "after")
    assert e.value.winerror == 5 and to.read_text() == "before"
    assert 2 < len(asked) < 20 and 0.1 < sum(slept) <= LIMIT, (len(asked), slept)
    assert os.listdir(to.parent) == ["state.json"]           # P250: nothing of ours is left beside it


def test_G2_6_P373_all_the_moves_of_one_command_share_the_one_limit(moves):
    """One hold of a lane's lock can make two moves (the state file, what was told): their waits are one sum."""
    to, plan, asked, slept = moves
    for n in range(3):
        plan[:] = [refused(5)] * 40
        with pytest.raises(PermissionError):
            L.write_atomic(str(to), "after")
    assert 0.1 < sum(slept) <= LIMIT, slept
    plan.clear()
    L.write_atomic(str(to), "after")                         # and a move that is not refused is made as ever
    assert to.read_text() == "after"


@pytest.mark.parametrize("case", ["another error", "the read-only mark", "another system"])
def test_G2_6_P373_nothing_else_is_tried_again(moves, monkeypatch, case):
    to, plan, asked, slept = moves
    plan += [refused(17 if case == "another error" else 5)] * 3
    if case == "the read-only mark":
        monkeypatch.setattr(L, "read_only_mark", lambda p: True)
    if case == "another system":
        monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(PermissionError):
        L.write_atomic(str(to), "after")
    assert len(asked) == 1 and not slept and to.read_text() == "before"


@pytest.mark.skipif(not ON_WINDOWS, reason="only Windows refuses a move onto an open file")
@pytest.mark.parametrize("held", [0.12, 2.0, "read-only"])
def test_G2_6_P373_on_windows_a_file_held_for_a_moment_is_written_and_one_held_on_is_not(tmp_path, monkeypatch, held):
    if hasattr(L, "_MOVE_LEFT"):                               # the code before has none: it is to fail at the held file
        monkeypatch.setattr(L, "_MOVE_LEFT", [L._MOVE_LEFT[0]])
    to = tmp_path / "state.json"
    to.write_text("before")
    inside = threading.Event()

    def reader():
        with open(to, "rb"):
            inside.set()
            time.sleep(held)
    if held == "read-only":
        os.chmod(to, 0o444)
    else:
        t = threading.Thread(target=reader)
        t.start()
        assert inside.wait(5)
    start = time.monotonic()
    if held == 0.12:
        L.write_atomic(str(to), "after")
        took = time.monotonic() - start
        t.join()
        assert to.read_text() == "after" and took >= 0.05, took
    else:
        with pytest.raises(PermissionError) as e:
            L.write_atomic(str(to), "after")
        took = time.monotonic() - start
        assert e.value.winerror == 5 and to.read_text() == "before"
        assert took < 0.05 if held == "read-only" else 0.3 < took < LIMIT + MARGIN, took
        os.chmod(to, 0o666) if held == "read-only" else t.join()
    print(f"held: {held}; took {took:.3f} s")
    assert os.listdir(tmp_path) == ["state.json"]
