"""P304 (G7.7, issue 459): on Windows, the sentence that says what to type in PowerShell stands on lines of its own,
wrapped at the width of the message it ends, and PowerShell's line follows on a line of its own, whole.

Read 2026-12-15 in CI on Windows: sentence and line were one line of 244 columns, so a terminal ran the sentence on into
the command to copy. Windows is stood in for here as P298's tests do (its one check, and the line it hands); the last
test reads this computer's own line, on the Windows leg.
"""
import json
import os

import pytest

from conftest import before_windows_lines
from pitboard import hooks, leave, render as R
from test_g7_7_p298_on_windows_every_typed_pitboard_line_has_powershells_form import (  # noqa: F401
    KEY, LINE, add_without_stops, pb, run, windows)

SENTENCE = "On Windows `pitboard` runs in Git Bash. In PowerShell, in place of `pitboard`, type:"
TITLE = "Choose the hall for the spring meeting, the one by the river or the one at the station"
VIEWS = [("board", "--lane", KEY, "--plain"), ("list", "--lane", KEY), ("list", "--all-lanes"),
         ("show", "A1", "--lane", KEY)]


def ends_with_the_sentence(text, width, line=LINE):
    """The sentence's own lines, read back from the end of `text`: PowerShell's line alone under them, once."""
    lines = text.rstrip("\n").split("\n")
    assert lines.count(line) == 1, text
    at = lines.index(line)
    start = next((i for i in range(at) if " ".join(lines[i:at]) == SENTENCE), None)
    assert start is not None, text
    said = lines[start:at]
    assert all(R.cols(ln) <= width for ln in said), (width, said)
    # wrapped, not broken anywhere: a line takes every word that fits
    assert all(len(a) + 1 + len(b.split(" ")[0]) > width for a, b in zip(said, said[1:])), (width, said)
    return lines[:start]


@pytest.mark.parametrize("width", [30, 40, 100])
def test_G7_7_P304_on_windows_the_sentence_fits_and_powershells_line_follows_it_whole(
        pb, monkeypatch, width):  # noqa: F811
    """The board, both lists and show, each at its own columns: every line of the sentence fits, the line after it is
    PowerShell's, and the message above it is the one every other system prints."""
    monkeypatch.setenv("COLUMNS", str(width))
    for n in range(3):
        assert run("add", "--lane", KEY, "--title", f"{TITLE} {n}", "--suggested", "yes", "--detail",
                   "see `pitboard list`")[0] == 0
    seen = 0
    for words in VIEWS:
        def elsewhere():
            with monkeypatch.context() as m:
                m.setattr(leave, "_windows", lambda: False)
                code, out, _ = run(*words)
            assert code == 0 and "PowerShell" not in out, (words, out)
            return out
        plain = [elsewhere()]
        with monkeypatch.context() as m:
            windows(m)
            code, out, _ = run(*words)
            told = json.loads(run(*words, as_json=True)[1])["message"]
        plain.append(elsewhere())                                  # once more: an age may have gone on meanwhile
        assert code == 0, (words, out)
        if not leave.TYPED.search(plain[0]):
            assert out in plain, words
            continue
        assert ends_with_the_sentence(out, width) in [p.rstrip("\n").split("\n") for p in plain], words
        assert ends_with_the_sentence(told, width), words
        with monkeypatch.context() as m:
            windows(m)
            assert before_windows_lines(out) in plain, words
        seen += 1
    assert seen >= 2, "no view named `pitboard` for someone to type"


def test_G7_7_P304_on_windows_the_boards_own_width_flag_counts(pb, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "100")
    add_without_stops()
    windows(monkeypatch)
    ends_with_the_sentence(run("board", "--lane", KEY, "--plain", "--width", "40")[1], 40)


def test_G7_7_P304_on_windows_every_other_message_takes_100_columns(pb, monkeypatch):  # noqa: F811
    """add's next steps, a refusal's way on and a hook's lines, in a terminal of any width."""
    monkeypatch.setenv("COLUMNS", "40")
    windows(monkeypatch)
    ends_with_the_sentence(add_without_stops()[1], 100)
    ends_with_the_sentence(run("add", "--title", "No lane", "--suggested", "yes")[2], 100)
    said = hooks._context("UserPromptSubmit", ["To see it: `pitboard show A1`"])["hookSpecificOutput"]
    said = said["additionalContext"]
    assert ends_with_the_sentence(said, 100) == ["To see it: `pitboard show A1`"]


def test_G7_7_P304_off_windows_nothing_is_added(pb, monkeypatch):  # noqa: F811
    monkeypatch.setattr(leave, "_windows", lambda: False)
    text = "run pitboard show A1 --lane api\n"
    assert leave.ps_beside(text, str(pb / "pb")) == text and "PowerShell" not in add_without_stops()[1]


@pytest.mark.skipif(os.name != "nt", reason="this computer's own line: the Windows leg")
def test_G7_7_P304_on_a_real_windows_the_real_line_stands_alone(pb):  # noqa: F811
    ends_with_the_sentence(add_without_stops()[1], 100, leave.ps_pitboard(str(pb / "pb")))
