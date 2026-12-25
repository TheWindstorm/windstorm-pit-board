"""P124 (G6.3): an `add` that is refused leaves one line in Pit Board's own log.

Seen 2026-11-25 in a made home: three refused `add`s (a question with no suggested answer, a hand ask with no step,
a deadline that cannot be read; exit 6 each) left nothing in Pit Board's own log, which held lines from the hooks
only. So nobody could count how often an ask was turned away, or by which refusal.

The line: the time, `add`, the lane's key (`-` where no lane is known), `refused=` and a short code. Nothing of the
ask's text is in it. The refusal's own words and its exit stay as they are.
"""
import io
import os
import re
import sys

import pytest

from conftest import before_windows_lines
from pitboard import __version__, cli, contract, hooks, lane, leave, store

KEY = "api"
WORD = "zebra"                                   # in every text an ask here holds: the log is searched for it
LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z) add (\S+) refused=(\S+) v=(\S+) step=(\S+)$")
WIDE = "\U0001F600"                              # one character, four bytes


def text(field, n=None, ch="x"):
    """A text for `field` that holds WORD and the field's name; with n, exactly n characters long."""
    base = f"{WORD} {field} "
    return base if n is None else base + ch * (n - len(base))


TITLE, SUGGESTED = "--title=" + text("title"), "--suggested=" + text("suggested")
LANE = ("--lane", KEY)
# id: (the add's arguments, the exit, the code in the log's line, the key in the log's line, the refusal's words)
REFUSALS = {
    "a question with no suggested answer": (
        LANE + (TITLE, "--why=" + text("why")), 6, "no-suggested", KEY,
        "pitboard: --kind question needs --suggested (the answer you recommend)\n"),
    "a decision with no suggested answer": (
        LANE + (TITLE, "--kind", "decision", "--detail=" + text("detail")), 6, "no-suggested", KEY,
        "pitboard: --kind decision needs --suggested (the answer you recommend)\n"),
    "a hand ask with no step": (
        LANE + (TITLE, "--kind", "hand", "--yours=other: " + text("yours")), 6, "no-step", KEY,
        "pitboard: --kind hand needs at least one --step\n"),
    "a deadline that cannot be read": (
        LANE + (TITLE, SUGGESTED, "--deadline=" + text("deadline")), 6, "deadline", KEY,
        f"pitboard: deadline not understood: {text('deadline')}\n"),
    "a title over its limit": (
        LANE + ("--title=" + text("title", 121), SUGGESTED), 6, "contract:title", KEY,
        "pitboard: title must be 1 to 120 characters (it is 121)\n"),
    "a title, a detail and a why over their limits": (
        LANE + ("--title=" + text("title", 121), SUGGESTED, "--detail=" + text("detail", 2001),
                "--why=" + text("why", 501)), 6, "contract:title+detail+why", KEY,
        cli.by_words("pitboard: title must be 1 to 120 characters (it is 121); detail must be 0 to 2000 characters "
                "(it is 2001); why must be 0 to 500 characters (it is 501)") + "\n"),
    "a suggested answer over its limit": (
        LANE + (TITLE, "--suggested=" + text("suggested", 501)), 6, "contract:suggested", KEY,
        "pitboard: suggested must be 0 to 500 characters (it is 501)\n"),
    "a step over its limit": (
        LANE + (TITLE, "--kind", "hand", "--step=" + text("step"), "--step=" + text("step", 201)), 6,
        "contract:step", KEY, "pitboard: step 2 must be 1 to 200 characters\n"),
    "more steps than the limit": (
        LANE + (TITLE, "--kind", "hand") + tuple("--step=" + text(f"step {i}") for i in range(1, 12)), 6,
        "contract:steps", KEY, "pitboard: steps must be a list of 1 to 10 items\n"),
    "an ask whose line is over the limit in bytes, each field within its own": (
        LANE + (TITLE, "--kind", "hand", "--detail=" + text("detail", 2000, WIDE), "--why=" + text("why", 500, WIDE))
        + tuple("--step=" + text("step", 200, WIDE) for _ in range(10)), 6, "too-big", KEY,
        re.compile(r"^pitboard: the event is \d+ bytes; the limit is 16384\n$")),
    "no lane known": (
        (TITLE, SUGGESTED), 3, "no-lane", "-", None),
    "the lane busy": (
        LANE + (TITLE, SUGGESTED), 7, "lane-busy", KEY,
        f"pitboard: lane busy: {KEY}\n"
        "NOT recorded: your ask.\nRun the same command again: it waits for the other command again.\n"),
}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "PITBOARD_LAUNCH_STEP",
              "PITBOARD_LAUNCH_UNREAD"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdin
    sys.stdin = io.StringIO("")
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        sys.stdin = old
    return code, out.getvalue(), err.getvalue()


def log_lines(home):
    p = home / "pb" / "logs" / "pitboard.log"
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


def refused(name):
    """Runs the refusal `name`; returns (exit, stdout, stderr, the time before, the time after)."""
    argv = REFUSALS[name][0]
    before = contract.now_ts()
    if name == "the lane busy":
        with store.LaneLock(KEY, timeout=0.1):
            code, out, err = run("add", *argv)
    else:
        code, out, err = run("add", *argv)
    return code, out, err, before, contract.now_ts()


def words_expected(name):
    want = REFUSALS[name][4]
    if want is None:                             # no lane known: the words are the lane finder's own
        with pytest.raises(lane.NoLane) as e:
            lane.find(None)
        want = cli.by_words(str(e.value)) + "\n"     # P339: a stop is wrapped, never cut
    return want


@pytest.mark.parametrize("name", list(REFUSALS))
def test_G6_3_P124_a_refused_add_leaves_one_line_with_the_time_the_lane_and_the_refusals_code(name, home):
    _, exit_want, code_want, key_want, _ = REFUSALS[name]
    code, out, err, before, after = refused(name)
    lines = log_lines(home)
    faults = []
    if code != exit_want:
        faults.append(f"the exit is {code}, not {exit_want}")
    if len(lines) != 1:
        faults.append(f"the log holds {len(lines)} line(s), not one")
    m = LINE.match(lines[0]) if lines else None
    if lines and not m:
        faults.append("the log's line is not: the time, add, the lane's key, refused=CODE, v=, step=")
    if m:
        ts, key, what, ver, step = m.groups()
        if not before <= ts <= after:
            faults.append("the line's time is not the time of the run")
        if key != key_want:
            faults.append(f"the line's lane key is {key!r}, not {key_want!r}")
        if what != code_want:
            faults.append(f"the line's code is {what!r}, not {code_want!r}")
        if ver != __version__ or step != "?":
            faults.append("the line does not end as every line of this log ends (v= and step=)")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


@pytest.mark.parametrize("name", list(REFUSALS))
def test_G6_3_P124_nothing_of_the_asks_text_is_in_the_log(name, home):
    refused(name)
    lines = log_lines(home)
    whole = "\n".join(lines)
    faults = []
    if not any("refused=" in ln for ln in lines):
        faults.append("the log holds no line for the refusal, so there is nothing to read")
    if WORD in whole or WIDE in whole:
        faults.append("the log holds a word of the ask's text")
    if any(len(ln) > 120 for ln in lines):
        faults.append("a line of the log is longer than a line without text can be")
    if any(not re.fullmatch(r"[A-Za-z0-9 .:=+?_-]+", ln) for ln in lines):
        faults.append("a line of the log holds a character that the time, a lane's key and a code do not")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


@pytest.mark.parametrize("name", list(REFUSALS))
def test_G6_3_P124_the_refusals_own_words_and_its_exit_stay_as_they_are(name, home):
    """A control: green before the line was written too."""
    code, out, err, _, _ = refused(name)
    want = words_expected(name)
    if isinstance(want, str) and leave.TYPED.search(want):     # on Windows PowerShell's lines follow: test_G7_7_P298_on_windows_a_refusals_way_on_carries_it
        err = before_windows_lines(err)
    faults = []
    if code != REFUSALS[name][1]:
        faults.append(f"the exit is {code}, not {REFUSALS[name][1]}")
    if out:
        faults.append("the refusal wrote to the output for results")
    if not (want.match(err) if isinstance(want, re.Pattern) else err == want):
        faults.append(f"the refusal's words are not as they were: {err[:300]!r}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


@pytest.mark.parametrize("how", ["the folder for the log is a file", "the log is a folder", "the log's writer fails"])
def test_G6_3_P124_where_the_line_cannot_be_written_the_refusal_is_as_it_was(how, home, monkeypatch):
    """A control: the log is never a reason for another exit or other words."""
    pb = home / "pb"
    pb.mkdir()
    if how == "the folder for the log is a file":
        (pb / "logs").write_text("not a folder\n")
    elif how == "the log is a folder":
        (pb / "logs" / "pitboard.log").mkdir(parents=True)
    else:
        def fails(*a, **kw):
            raise RuntimeError("the writer of the log failed")
        monkeypatch.setattr(hooks, "log", fails)
    name = "a hand ask with no step"
    code, out, err, _, _ = refused(name)
    faults = []
    if code != 6 or err != REFUSALS[name][4] or out:
        faults.append(f"exit {code}, words {err[:300]!r}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


def test_G6_3_P124_an_add_that_is_taken_leaves_no_line_and_a_refused_one_recorded_no_ask(home):
    """A control."""
    refused("a hand ask with no step")
    code, out, err = run("add", *LANE, TITLE, SUGGESTED, "--stops-nothing")
    lines = log_lines(home)
    faults = []
    if code != 0 or not out.startswith("A1 recorded in lane api"):
        faults.append(f"the add after a refused one is not A1: exit {code}, {out[:80]!r} {err[:200]!r}")
    if sum("refused=" in ln for ln in lines) > 1:
        faults.append("the add that was taken left a line of a refusal")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


def test_G6_3_P124_two_refusals_are_two_lines_that_can_be_counted_by_code(home):
    for name in ("a hand ask with no step", "a deadline that cannot be read", "a hand ask with no step"):
        refused(name)
    codes = [m.group(3) for m in map(LINE.match, log_lines(home)) if m]
    faults = []
    if codes != ["no-step", "deadline", "no-step"]:
        faults.append(f"the codes in the log, in order, are {codes}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)


def test_G6_3_P124_the_code_of_a_refusal_by_the_contract_holds_names_of_a_closed_list_only():
    """Whatever a rule's line says, only a field's name from the list comes into the code, and each once."""
    make = getattr(cli, "_contract_code", None)
    faults = []
    if make is None:
        faults.append("cli.py has no maker of the code of a refusal by the contract")
    else:
        got = make(contract.ContractError(f"{WORD} must be text; title must be one line; {WORD}; why must be text; "
                                          "title must be 1 to 120 characters (it is 121)"))
        if got != "contract:title+why":
            faults.append(f"from rules that name title, why and title again, and two that begin otherwise: {got!r}")
        if make(contract.ContractError(f"{WORD} {WORD}")) != "contract":
            faults.append("a rule that names no field of the list does not give the bare code")
        if make(contract.ContractError("the event is 20000 bytes; the limit is 16384")) != "too-big":
            faults.append("a line over the limit in bytes does not give its own code")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join("  " + f for f in faults)
