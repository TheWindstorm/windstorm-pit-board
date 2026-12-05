"""P89 (G6.8): on `pitboard board --lane KEY`, a line that is cut ends with a way that reads that ask whole from where
the board was run: `pitboard show ID --lane KEY`. Where the lane was not named by the flag, the way stays as it was.

Read in the code of the build for 0.1.5: the way named the ask only, so from another lane's session it showed that
lane's ask of the same number, or none."""
import re

from test_g6_8_p89_show_whole import KEY, home, run  # noqa: F401  the same home and asks


def cut_lines(board):
    return [x for x in board.splitlines() if "…" in x]


def test_G6_8_P89_a_cut_line_on_the_board_of_a_lane_named_by_the_flag_names_that_lane():
    board = run("board", "--lane", KEY, "--width", "100")
    lines = cut_lines(board)
    assert lines, board
    for x in lines:
        assert re.search(rf"… pitboard show A\d+ --lane {KEY}$", x), x


def test_G6_8_P89_a_cut_line_on_the_board_of_a_lane_not_named_by_the_flag_keeps_its_way(monkeypatch):
    monkeypatch.setenv("PITBOARD_LANE", KEY)
    board = run("board", "--width", "100")
    lines = cut_lines(board)
    assert lines, board
    for x in lines:
        assert re.search(r"… pitboard show A\d+$", x) and "--lane" not in x, x


def more_line(board):
    return [x for x in board.splitlines() if x.startswith("(+")]


def test_G6_8_P89_the_line_for_the_asks_not_shown_names_the_lane_the_flag_named(monkeypatch):
    """More open asks than the board shows: its line for the rest names the lane where the flag named it."""
    for n in range(40):
        run("add", "--lane", KEY, "--title", f"Ask {n}?", "--suggested", "yes")
    lines = more_line(run("board", "--lane", KEY, "--width", "100"))
    assert lines and all(re.fullmatch(rf"\(\+\d+ more: pitboard list --lane {KEY}\)", x) for x in lines), lines
    monkeypatch.setenv("PITBOARD_LANE", KEY)
    lines = more_line(run("board", "--width", "100"))
    assert lines and all(re.fullmatch(r"\(\+\d+ more: pitboard list\)", x) for x in lines), lines
