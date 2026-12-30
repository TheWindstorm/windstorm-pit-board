"""P399 (G18.3): `uninstall --apply --delete-asks-and-log` asks for the count only where it can delete. Seen 2026-12-23
on Linux at a terminal, with 0.1.6 and with the code of 0.1.7 and of 0.1.8, claude not on the PATH: "This deletes 2
asks", the count typed, and nothing was deleted. No line said so, and the one line handed then takes Pit Board off
and keeps the asks, with no command of Pit Board's left that deletes them.
"""
import json
import os
import shlex

import pytest

import winform as W
from pitboard import leave as L
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import at_home, parts
from test_g18_3_uninstall import Tty, _hold, run, tree, world  # noqa: F401 - world is the fixture
from test_g21_p184_windows_lines_name_python import _home, _nt, _step, win  # noqa: F401 - win is the fixture

FLAG, ASKS = "--delete-asks-and-log", "your asks and the log of what Pit Board did, in "


def one(text):
    return " ".join(text.split())


def stay(pb, out):
    """The asks stand as they did, the census and the words above the block say so, the block's line keeps the flag."""
    assert (pb / "lanes" / "api.jsonl").read_text().count("asked") == 2, out
    rows, block = parts(out)[-1]
    mine = [r for r in rows if r.startswith("  kept: " + ASKS)]
    assert len(mine) == 1 and "nothing there was deleted" in mine[0], out
    assert "Nothing of yours was deleted" in out and FLAG in block, out
    assert "uninstall --apply" in block and "uninstall --apply\n" not in block + "\n", out     # no line without it


def test_G18_3_P399_no_count_is_asked_where_nothing_will_be_deleted_and_the_line_handed_does_it_all(
        world, tmp_path, monkeypatch):  # noqa: F811
    home, pb, st = world
    place = at_home(home, tmp_path, monkeypatch)
    code, out, _ = run("--apply", FLAG, stdin=Tty("\n"), stdout=Tty())
    heard = one(parts(out)[0][1])
    assert code == L.INCOMPLETE and "This deletes " not in out and "to do both" not in out, out
    assert "This run deletes nothing of yours" in heard and "Press Enter alone" in heard and "deleted too" not in heard, out
    stay(pb, out)
    block = parts(out)[-1][1]
    assert "tell the person 1 of 1: " in block and "--claude" in block, out
    if os.name != "nt":                                       # typed as printed: the words after the copy's own path
        words = shlex.split(block.strip().split("\n")[-1].strip().replace("~", str(home)))
        assert words[0] == str(pb / "bin" / "pitboard") and words[1] == "uninstall", words
    else:
        words = ["", "uninstall", "--apply", FLAG, "--claude", str(place)]
    code, out, _ = run(*words[2:], stdin=Tty("2\n"), stdout=Tty())
    assert code == 0 and "Type 2 to do both" in out and not pb.exists(), out


@pytest.mark.parametrize("road", ["claude's own uninstall fails", "a session is writing"])
def test_G18_3_P399_where_the_run_stops_after_the_count_it_says_that_nothing_was_deleted(
        world, monkeypatch, road):  # noqa: F811
    home, pb, st = world
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    fd = _hold(pb / "lanes" / "api.lock") if road == "a session is writing" else None
    try:
        code, out, _ = run("--apply", FLAG, stdin=Tty("2\n"), stdout=Tty(), fail=fd is None)
    finally:
        if fd is not None:
            os.close(fd)
    assert code in (L.INCOMPLETE, L.BUSY) and "Type 2 to do both" in out, out
    stay(pb, out)


def test_G18_3_P399_a_cause_put_right_while_the_run_waited_stops_it_before_any_change(world, monkeypatch):  # noqa: F811
    """No count was asked, so that run would take Pit Board off, keep the asks and leave no command that deletes them."""
    home, pb, st = world
    marked = [1]                                              # the settings file is read-only (Windows' mark, steered)
    monkeypatch.setattr(L, "file_marks", lambda p: marked[0] if os.path.realpath(p) == os.path.realpath(st) else 0)

    class PutRight(Tty):
        def readline(self, *a):
            marked[0] = 0                                     # the person takes the mark off, then presses Enter
            return super().readline(*a)
    before = tree(home)
    code, out, _ = run("--apply", FLAG, stdin=PutRight("\n"), stdout=Tty())
    assert marked == [0] and code == L.INCOMPLETE and tree(home) == before, out
    assert "This deletes " not in out and "Nothing changed." in out, out
    assert "tell the person 1 of 1: " in out and "Type the same line once more" in one(out), out
    code, out, _ = run("--apply", FLAG, stdin=Tty("2\n"), stdout=Tty())          # that step: the count, and all is gone
    assert code == 0 and "Type 2 to do both" in out and not pb.exists(), out


def test_G18_3_P399_the_advice_to_delete_them_too_names_claude_as_this_run_was_told(
        world, tmp_path, monkeypatch):  # noqa: F811
    home, pb, st = world
    place = at_home(home, tmp_path, monkeypatch)
    for more in ([], ["--apply"]):
        code, out, _ = run("--claude", str(place), *more, stdin=Tty("no\n"), stdout=Tty())
        said = out[out.index("To delete them too, run this in place of"):]
        line = next(ln for ln in said.split("\n") if FLAG in ln)
        assert code == 0 and f"--apply {FLAG} --claude " in line, out


def test_G18_3_P399_on_windows_each_shells_line_keeps_the_flag(win, monkeypatch):  # noqa: F811
    """Windows stood in, as in P184's tests: the lines handed off the PATH, after a stop, and in the advice."""
    h, place = _home(win / ".pitboard"), str(win / "my apps" / "claude.exe")
    monkeypatch.setattr(L, "claude_place", lambda: (place, None))
    monkeypatch.setattr(L, "_path_folders", lambda: [])
    monkeypatch.setattr(L, "_DELETE", [FLAG])
    with _nt(monkeypatch):
        census = L.Census(True)
        L.no_claude(census, [str(h)], "claude plugin uninstall x --scope user")
        again = L._home_line(str(h), " ".join([" --apply"] + L._DELETE))
        stopped = _step(h)[2]
        advice = L.home_steps(str(h), "uninstall", "--apply", FLAG, "--claude", place)
    whole = W.said([W.own_argv(h, "uninstall", "--apply", FLAG, "--claude", place)])
    assert str(census.claude_line) == whole == str(advice) and str(again) == str(stopped) == W.said(
        [W.own_argv(h, "uninstall", "--apply", FLAG)])


def test_G18_3_P399_the_line_for_another_program_keeps_it_too(world, tmp_path, monkeypatch):  # noqa: F811
    """--json at a terminal: no count there either, and its "next" is the same line."""
    home, pb, st = world
    at_home(home, tmp_path, monkeypatch)
    code, out, _ = run("--apply", FLAG, "--json", stdin=Tty(""), stdout=Tty())
    said = json.loads(out)
    assert code == L.INCOMPLETE and FLAG in json.dumps(said) and "--claude" in json.dumps(said), out
    assert (pb / "lanes" / "api.jsonl").exists() and ASKS in out, out


def test_G18_3_P399_a_run_without_the_flag_says_nothing_of_it(world, tmp_path, monkeypatch):  # noqa: F811
    home, pb, st = world
    at_home(home, tmp_path, monkeypatch)
    code, out, _ = run("--apply", stdin=Tty("\n"), stdout=Tty())
    assert code == L.INCOMPLETE and FLAG not in out and "of yours was deleted" not in out and ASKS not in out, out
