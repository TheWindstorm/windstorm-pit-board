"""P152 (G6.2): the CSV export quotes every cell, so a cell holding a carriage return, a line feed or a quote reads back
whole, and the export's bytes are the same on every Python the README names. Nothing is said of other characters: an
older Python's csv reader refuses a file that holds a NUL.

Seen 2026-11-30 in CI and on a workstation: on Python 3.9 and 3.10 (3.9.25 and 3.10.20), a cell holding a
carriage return was written without quotes, and a program reading the file read its row as two. Python 3.11.15, 3.12,
3.13 and 3.14 quoted it. Every cell is now quoted; the lines still end in a line feed. This changes the export's
bytes: a cell that had no quotes has them.
"""
import csv
import io
import json
import os
import sys

import pytest

from pitboard import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SID = "0f3a9c2e-1b2c-4d5e-8f90-123456789abc"
CR, LF, QUOTE = "\x0d", "\x0a", "\x22"
# texts that a writer quoting only what it must may leave bare on one Python and quote on another
HELD = {"title": "before" + CR + "after", "detail": "one" + LF + "two", "why": "a " + QUOTE + "word" + QUOTE + ", then",
        "suggested": "yes"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def ok(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        sys.stdin = old
    assert code == 0, (argv, code, out.getvalue(), err.getvalue())
    return out.getvalue()


def plant(monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    ok("hook", "session-start", stdin=json.dumps({"session_id": SID, "hook_event_name": "SessionStart",
                                                  "source": "startup", "cwd": "/tmp", "session_title": "api"}))
    ok("add", *(f"--{k}={v}" for k, v in HELD.items()), "--stops-nothing")
    ok("add", "--title=plain words", "--suggested=yes", "--stops-nothing")


def quoted(row):
    """A row as a writer that quotes every cell writes it, by the CSV standard's rule (a quote inside is doubled),
    with the line ending in a line feed. Built here by hand, so no Python version's csv module decides it."""
    return ",".join(QUOTE + ("" if c is None else str(c)).replace(QUOTE, QUOTE * 2) + QUOTE for c in row) + LF


def test_G6_2_P152_every_cell_of_the_csv_is_quoted_and_each_line_ends_in_a_line_feed(monkeypatch):
    plant(monkeypatch)
    out = ok("export", "--format", "csv")
    rows = list(csv.reader(io.StringIO(out, newline="")))
    assert out == "".join(quoted(r) for r in rows), out[:600]
    assert not out.endswith(CR + LF) and out.endswith(QUOTE + LF), repr(out[-40:])


def test_G6_2_P152_a_cell_holding_a_carriage_return_a_line_feed_or_a_quote_reads_back_whole(monkeypatch):
    plant(monkeypatch)
    rows = list(csv.reader(io.StringIO(ok("export", "--format", "csv"), newline="")))
    head = rows[0]
    assert [len(r) for r in rows] == [len(head)] * 3, [len(r) for r in rows]
    got = dict(zip(head, rows[1]))
    assert {k: got[k] for k in HELD} == HELD, {k: got[k] for k in HELD}
    assert dict(zip(head, rows[2]))["title"] == "plain words"


def test_G6_2_P152_the_plan_says_every_cell_is_quoted():
    with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:
        rows = [ln for ln in f if ln.startswith("| `export [--format")]
    assert len(rows) == 1, len(rows)
    assert "every cell is quoted and each line ends in a line feed" in rows[0], rows[0]
    assert "a cell holding a carriage return, a line feed or a quote reads back whole" in rows[0], rows[0]
    assert "any character" not in rows[0], rows[0]
