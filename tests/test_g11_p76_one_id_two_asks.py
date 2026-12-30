"""P76 (G11): when two asks share an ID, the board, list and the SessionStart reminder say so in one line under
them, naming the ID and the command that tells them apart, and the board's Answer hint leaves that ID out.

Such a log comes only from an older copy of the tool: it cut an ask at a character it took for a line end, rebuilt,
and gave the number out again. Since 0.1.3 a command by that ID is refused and names both; the views showed two rows
with the same ID and nothing said why.
"""
import io
import itertools
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from conftest import before_windows_lines, display_zone
from pitboard import cli, contract as c, leave, store as s

SID = "00000000-0000-4000-8000-000000000076"
KEY = "api-server"                  # the lane key of the session name "API Server"
LINE = "A2 names 2 asks (an older copy gave the number twice): pitboard show A2 tells them apart"
NAMED = f"Answer in lane {KEY}'s own session, not in another one."
TO_THE_MODEL = ("A2 names 2 asks (an older copy gave the number twice): `pitboard show A2` tells them apart; "
                "in a command, give the ask's uid in place of the ID.")
_TICK = itertools.count(1)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.delenv("PITBOARD_HOME", raising=False)       # the default home: no view names a home (P39)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    display_zone(monkeypatch)                                # P185: named only where it is read
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin or "")
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue() + err.getvalue()


def ok(*argv):
    code, text = run(*argv, "--lane", KEY)
    assert code == 0, (argv, text)
    return text


def own_board(monkeypatch):
    """The board as this lane's own session reads it: no --lane (P426: with one, it offers no `ok` to type)."""
    with monkeypatch.context() as m:
        m.setenv("PITBOARD_LANE", KEY)
        code, text = run("board", "--plain")
    assert code == 0, text
    return text


def reminder(home):
    t = home / "t.jsonl"
    t.write_text(json.dumps({"type": "custom-title", "customTitle": "API Server", "sessionId": SID}) + "\n")
    obj = {"session_id": SID, "hook_event_name": "SessionStart", "source": "startup", "cwd": str(home),
           "transcript_path": str(t), "session_title": "API Server"}
    code, text = run("hook", "session-start", stdin=json.dumps(obj))
    assert code == 0, text
    return json.loads(text)["hookSpecificOutput"]["additionalContext"]


def old_line(**data):
    """One asked event as an older writer wrote it; each a millisecond after the last, all before any command's."""
    ts = c.ts_of(datetime.now(timezone.utc) - timedelta(seconds=60) + timedelta(milliseconds=next(_TICK)))
    ev = c.make_event("asked", uid=c.new_id(), ask=data.pop("ask"), lane=KEY, lane_name=KEY, machine="studio-1",
                      session_id=None, by="agent", ts=ts,
                      data=dict({"kind": "question", "severity": "blocking", "source": "agent"}, **data))
    return (json.dumps(c.prepare(ev), ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def doubled_log():
    """An older copy's log after it lost A2, rebuilt and gave A2 out again (both written whole here)."""
    s.ensure_home()
    lines = [old_line(ask="A1", title="one MPLAIN", suggested="yes one"),
             old_line(ask="A2", title="two MFIRST", suggested="yes two"),
             old_line(ask="A2", title="three MLATER", suggested="yes three"),
             old_line(ask="A3", title="four MLAST", suggested="yes four")]
    with open(s.log_path(KEY), "ab") as f:
        f.write(b"".join(lines))
    return [json.loads(x)["uid"] for x in lines]


def state_of(mode):
    """The cache as the write left it, or the state file gone."""
    if mode == "cache":
        s.rebuild_state(KEY)
    elif os.path.exists(s.state_path(KEY)):
        os.remove(s.state_path(KEY))


@pytest.mark.parametrize("mode", ("cache", "gone"))
def test_G11_P76_two_asks_under_one_id_are_said_on_the_board_the_list_and_the_reminder(home, mode, monkeypatch):
    monkeypatch.setenv("PITBOARD_LANE", KEY)       # P425: the reader's own lane; of another, each command names it
    uids = doubled_log()
    faults = []                                    # every view is read, so a red run names each one that fails

    def read(name, *argv):
        state_of(mode)
        if name == "reminder":
            return reminder(home).splitlines()
        text = own_board(monkeypatch) if name == "board" else ok(*argv)
        # P298: on Windows a view that names `pitboard` ends with PowerShell's lines
        return (before_windows_lines(text) if leave.TYPED.search(text) else text).splitlines()

    board = read("board")
    if [ln.split()[-1] for ln in board if ln.startswith("A2 ") and ln != LINE] != ["MFIRST", "MLATER"]:
        faults.append(f"board: not both asks under A2 are shown: {board}")
    if board[-2:] != [LINE, "Answer: ok A1 A3 · no A3 · or just reply · pb all = history"]:
        faults.append(f"board: its last two lines are {board[-2:]}")
    named = read("board --lane", "board", "--plain")         # P426: read from anywhere, it says where an answer counts
    if named[-2:] != [LINE, NAMED]:
        faults.append(f"board --lane: its last two lines are {named[-2:]}")
    for name, argv in (("board all", ("board", "--all", "--plain")), ("list", ("list",)), ("list --all", ("list", "--all"))):
        lines = read(name, *argv)
        last = lines[-2] if name == "board all" else lines[-1]             # the history view ends with its own hint
        if lines.count(LINE) != 1 or last != LINE:
            faults.append(f"{name}: the line is not said once, under the rows: {lines[-2:]}")
    text = read("reminder")
    if text.count(TO_THE_MODEL) != 1:
        faults.append(f"reminder: the line is not said once: {text}")
    elif not (text.index(TO_THE_MODEL) > max(i for i, ln in enumerate(text) if ln.startswith("- A"))
              and text.index(TO_THE_MODEL) < next(i for i, ln in enumerate(text) if ln.startswith("Rules: "))):
        faults.append(f"reminder: the line is not under the asks: {text}")

    # one of the two closed by its uid: the open views hold one A2 again and say nothing; the whole list still does
    ok("done", uids[2])
    board = read("board")
    if LINE in board or board[-1] != "Answer: ok A1 A2 A3 · no A3 · or just reply · pb all = history":
        faults.append(f"board, one A2 left open: {board[-2:]}")
    if LINE in read("list", "list") or any("names 2 asks" in ln for ln in read("reminder")):
        faults.append("list or reminder, one A2 left open: the line is still said")
    if read("list --all", "list", "--all")[-1] != LINE:
        faults.append("list --all, one A2 left open: both rows are shown and the line is not said")
    assert not faults, "\n".join(faults)
