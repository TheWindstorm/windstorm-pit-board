"""P281 (G10.2): a page of every lane's open asks that could not be written anew after a write to a lane is said by
`pitboard board` and `pitboard page`, with its age and the error's name, whether or not asks are open, until it is
written.

Read in the code of 0.1.7: the write to the lane dropped the failed rewrite, and with no ask open nothing said it."""
import os
import time

import pytest

from conftest import shut
from pitboard import page
from test_g21_4_p23_the_lists_and_the_pages_reads import A, NOT_ROOT, ask, home, lane_of, run  # noqa: F401

BOARD = "The page of every lane's open asks could not be written anew"


def flat(text):
    return " ".join(text.split())


def answered_with_the_page_shut(there=True):
    """A lane with one ask, a page three hours old (or none), its folder closed to writes, then the ask answered."""
    key = lane_of(A)
    ask(key, "First ask?")
    if there:
        old = time.time() - 3 * 3600
        os.utime(page.path(), (old, old))
    else:
        os.remove(page.path())
    back = shut(os.path.dirname(page.path()), 0o500)
    code, out, err = run("answer", "A1", "--lane", key, "--answer", "yes", "--by", "operator")
    assert code == 0, (out, err)
    return key, back


@NOT_ROOT
def test_G10_2_P281_board_and_page_each_say_a_page_not_written_anew_until_it_is(home):
    key, back = answered_with_the_page_shut()
    code, out, err = run("page")
    assert code == 1, (out, err)
    assert "could not be written anew (PermissionError" in flat(out + err), (out, err)
    assert "The page there is 3 h old" in flat(out + err), (out, err)
    for more in ((), ("--all",)):                                       # nothing is open: said all the same
        code, out, err = run("board", "--lane", key, *more)
        assert code == 0, (out, err)
        assert f"{BOARD} (PermissionError: " in flat(out), (out, err)
        assert "the page there is 3 h old." in flat(out), (out, err)
        assert [ln for ln in out.split("\n") if ln.startswith("The page of every lane's")], "not in a line of its own"
    back()
    code, out, err = run("board", "--lane", key)                        # the rewrite succeeds: said no more
    assert code == 0 and BOARD not in flat(out), (out, err)
    assert not page.behind()
    assert BOARD not in flat(run("board", "--lane", key)[1])


@NOT_ROOT
def test_G10_2_P281_the_board_says_that_there_is_no_page(home):
    key, _ = answered_with_the_page_shut(there=False)
    code, out, err = run("board", "--lane", key)
    assert code == 0 and f"{BOARD} (PermissionError: " in flat(out), (out, err)
    assert "there is no page Pit Board wrote." in flat(out), (out, err)
    assert "What to do about it" not in out, out                        # `pitboard page` has no step for this one


@NOT_ROOT
@pytest.mark.skipif(os.name == "nt", reason="a file in a folder that is not listed answers by its name there")
def test_G10_2_P281_a_page_that_could_not_be_looked_at_is_never_said_as_none(home):
    key = lane_of(A)
    ask(key, "First ask?")
    shut(os.path.dirname(page.path()))
    run("answer", "A1", "--lane", key, "--answer", "yes", "--by", "operator")
    out = flat(run("board", "--lane", key)[1])
    assert f"{BOARD} (PermissionError: " in out, out
    assert "whether a page is there could not be seen (PermissionError)." in out, out


def test_G10_2_P281_a_strangers_file_in_the_pages_place_is_named_by_the_board(home):
    key = lane_of(A)
    ask(key, "First ask?")
    with open(page.path(), "w", encoding="utf-8") as f:
        f.write("a file of yours\n")
    board = run("board", "--lane", key)[1]
    out = flat(board)
    assert BOARD in out and "not known as a page Pit Board wrote" in out and "NotOurs" not in out, out
    if os.name != "nt":                         # there the line is each shell's own: test_g21_p200
        said = board.split("\n")
        n = next(i for i, ln in enumerate(said) if "page Pit Board wrote." in ln)
        assert said[n + 1:n + 3] == ["What to do about it is said by this command:", "  pitboard page"], board
        assert "Move it somewhere else, then run:" in flat("".join(run("page")[1:])), run("page")
    with open(page.path(), encoding="utf-8") as f:
        assert f.read() == "a file of yours\n"


def test_G10_2_P281_a_board_of_a_page_that_holds_the_lanes_writes_nothing(home):
    key = lane_of(A)
    ask(key, "First ask?")
    os.utime(page.path(), (time.time() + 5,) * 2)
    before = os.stat(page.path()).st_mtime_ns
    assert BOARD not in flat(run("board", "--lane", key)[1])
    assert os.stat(page.path()).st_mtime_ns == before


def test_G10_2_P281_a_board_in_a_home_with_no_ask_makes_no_page(home):
    key = lane_of(A)
    out = flat(run("board", "--lane", key)[1])
    assert BOARD not in out, out
    assert not os.path.lexists(os.path.dirname(page.path()))
