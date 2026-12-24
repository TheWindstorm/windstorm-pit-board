"""P386 (G11.2): where the board's first line is too long for the width, the lane's name is cut, never what the line
says of the lane, nor the time.

Seen 2026-12-23 on Linux: a session with a name of 67 characters read "· nothing waits on …" at width 100, and one of 64
characters no word of it at width 80. The line was cut from its end, whatever stood there."""
import io
import json
import re
import uuid
from datetime import datetime, timezone

import pytest

from pitboard import cli, hooks, render as R, store
from test_g11_board import NOW, NY, ask

LONG = ("Release train for the billing API, week of 21 December 2026, team of three " * 2)[:120]
WIDE = "請求書サービスの公開" * 6                                          # two columns a character
UTC = timezone.utc
CLOCK = {NY: "17NOV26 2:04 PM ET", UTC: "17NOV26 7:04 PM UTC+0"}
ASKS = [ask(n, f"Q{n}?", 1, suggested="yes") for n in range(1, 4)]
CLOSED = [ask(n, f"Q{n}?", 1, status="done", done_at="2026-11-17T18:00:00.000Z") for n in range(1, 61)]
HEADERS = {"nothing waits": ("nothing waits on you", lambda **k: R.board_open([], **k)),
           "a log not read whole": ("no open ask in what could be read", lambda **k: R.board_open([], whole=False, **k)),
           "open asks": ("3 open", lambda **k: R.board_open(ASKS, **k)),
           "the history": ("history · 60 asks (newest 50)", lambda **k: R.board_history(CLOSED, **k))}


def _first(text, clock):
    """The first line, or, where it is wrapped, its lines up to the one that ends with the time."""
    lines = text.split("\n")
    for n in range(1, 13):
        if " ".join(lines[:n]).endswith(clock):
            return lines[:n]
    return lines[:1]


@pytest.mark.parametrize("header", HEADERS)
def test_G11_2_P386_the_lanes_name_is_cut_and_never_the_verdict_or_the_time(header):
    says, board = HEADERS[header]
    faults = []
    for name in ("L", "API Server", LONG[:44], LONG[:64], LONG, WIDE):
        for tz, clock in CLOCK.items():
            for width in (20, 30, 40, 60, 80, 100, 150):
                lines = _first(board(lane_name=name, tz=tz, now=NOW, width=width, plain=True), clock)
                text, at = " ".join(lines), f"{name[:12]!r} of {len(name)} at {width}: {lines}"
                if not text.endswith(f" · {says} · {clock}") or any(R.cols(ln) > width for ln in lines):
                    faults.append(at)
                    continue
                shown = text[len("PIT BOARD · "):-len(f" · {says} · {clock}")]
                room = width - R.cols(f"PIT BOARD ·  · {says} · {clock}")
                if R.cols(name) <= room or (len(lines) > 1 and R.cols(name) <= R.LANE_COLUMN):
                    good = shown == name                                        # nothing is cut that fits
                else:
                    good = shown.endswith("…") and R.cols(shown) >= 11 and (      # a word wider than a line is broken
                        name.replace(" ", "").startswith(shown[:-1].replace(" ", "")))
                if not good or (len(lines) > 1) is not (R.cols(name) > room and room < 12):
                    faults.append(at)                                           # one line wherever 12 columns of it fit
    assert not faults, f"{len(faults)} of them, the first:\n" + "\n".join(faults[:6])


def test_G11_2_P386_a_session_with_a_long_name_reads_that_nothing_waits(tmp_path, monkeypatch):
    """The whole way: a session's start, then the board command as the person types it, at 100 and at 80."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.delenv("PITBOARD_LANE", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    sid = str(uuid.uuid4())
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    hooks.session_start({"session_id": sid, "session_title": LONG[:67], "cwd": str(tmp_path), "source": "startup"},
                        store.config())
    for width in ("100", "80"):
        out = io.StringIO()
        assert cli.main(["board", "--plain", "--width", width], stdout=out, stderr=io.StringIO()) == 0
        first = out.getvalue().split("\n")[0]
        assert first.startswith("PIT BOARD · Release train") and len(first) <= int(width), first
        assert re.search(r"… · nothing waits on you · \d\d[A-Z]{3}\d\d \d{1,2}:\d\d [AP]M \S+$", first), first
