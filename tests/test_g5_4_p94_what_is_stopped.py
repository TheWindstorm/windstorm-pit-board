"""P94 (G5.4): asks are ranked by what they stop, and every line says how long it has waited and what it stops.

(a) Inside each of P92's two lists the order is by what is stopped: all of the lane's work, then one named piece of
work, then nothing yet. Three levels only. (b) Inside a level an ask that is urgent or due within 24 hours stands
first, then the longest waiting. A deadline shows its flag and never moves an ask to another level. (c) Every line, in
every view, carries its waiting time in plain units (13 days, 4 h, 25 min) and what it stops, in a few words.

The maintainer's two rulings of 2026-11-25 on how the lane says it: an ask is never refused for what it does not
say (it is recorded, stands at the middle level as "stops: not said", and add's own output gives the one line that
says it); and the level is a field of its own, never read from the first words of a text.

Seen 2026-11-25 by the skill's owner on their own machine: asks should be "ranked in the order of how much they're
blocking progress", with "something that's causing no progress ... at the very top", and every line should carry
how long it has been waiting, in "weeks, days, hours, minutes". The row moves only by the owner's word.
"""
import io
import json
import re
import shlex
from datetime import datetime, timedelta, timezone

import pytest

from conftest import before_windows_lines
from pitboard import cli, contract as c, flags, page, render as R, store, timefmt

NY = timefmt.zone("America/New_York")
NOW = datetime(2026, 11, 17, 19, 4, tzinfo=timezone.utc)
SHORT = re.compile(r"(?<![\w#.])\d+[mhd](?![\w.])")                    # 0m, 40h, 2d: a unit a person has to work out


def ask(n, lane="api", kind="question", severity="blocking", stopped=None, stops="", **ago):
    deadline = ago.pop("due_in_hours", None)
    a = {"uid": f"{n:032x}", "ask": f"A{n}", "status": "open", "kind": kind, "severity": severity,
         "title": f"Title of ask {n}?", "suggested": "" if kind == "hand" else "yes",
         "steps": ["Do it"] if kind == "hand" else [], "yours": "device" if kind == "hand" else "",
         "deadline": c.ts_of(NOW + timedelta(hours=deadline)) if deadline is not None else None,
         "detail": "", "why": "", "asked_at": c.ts_of(NOW - timedelta(**ago)), "answer": None, "answered_via": None,
         "answered_at": None, "done_at": None, "withdrawn_at": None, "withdrawn_reason": None,
         "machine": "studio-1", "lane": lane, "lane_name": "API Server"}
    if stopped is not None:                                             # an ask of an older copy has neither field
        a.update(stopped=stopped, stops=stops)
    return a


# What each ask stops, how long it has waited (in P155's two units), and what its line must say. In the order of the asks' numbers, which
# is not the order of any list.
PLANTED = [
    (ask(1, severity="can-wait", stopped="none", days=13), "13 days 0 h", "stops nothing yet"),
    (ask(2, stopped="one", stops="the nightly import", hours=4), "4 h 0 min", "stops: the nightly import"),
    (ask(3, stopped="all", stops="the 0.1.5 release", minutes=25), "25 min", "stops all: the 0.1.5 release"),
    (ask(4, severity="urgent", stopped="all", stops="the docs site", minutes=5), "5 min", "stops all: the docs site"),
    (ask(5, stopped="one", stops="the price table", hours=1, due_in_hours=3), "1 h 0 min", "stops: the price table"),
    (ask(6, days=3), "3 days 0 h", "stops: not said"),                                   # blocking, of an older copy
    (ask(7, severity="can-wait", stopped="none", hours=2, due_in_hours=2), "2 h 0 min", "stops nothing yet"),
    (ask(8, severity="can-wait", hours=30), "1 day 6 h", "stops nothing yet"),            # can-wait, of an older copy
    (ask(9, kind="hand", stopped="one", stops="the phone tests", days=2), "2 days 0 h", "stops: the phone tests"),
    (ask(10, kind="hand", stopped="all", stops="every device test", seconds=20), "under 1 min",
     "stops all: every device test"),
]
ASKS = [p[0] for p in PLANTED]
WORD = ["A4", "A3", "A5", "A6", "A2", "A7", "A1", "A8"]     # all (urgent first), one or not said (due soon, then the
HANDS = ["A10", "A9"]                                       # longest waiting), nothing yet (due soon, then longest)
FLAT = ["A4", "A3", "A10", "A5", "A6", "A9", "A2", "A7", "A1", "A8"]


def ids_in(text):
    """The asks' IDs in the order a text names them at the start of a line, after a lane's name or a dash."""
    return [m.group(1) for ln in text.splitlines() for m in [re.match(r"(?:API Server\s+|- )?(A\d+)\b", ln)] if m]


def line_of(text, ref):
    return next((ln for ln in text.splitlines() if re.match(rf"(?:API Server\s+|- )?{ref}\b", ln)), "")


def views(monkeypatch):
    """Every view's text over the planted asks, at one moment: {the view's name: its text}."""
    monkeypatch.setattr(page, "collect", lambda cfg: ({"api": "API Server"}, list(ASKS), [], {}))
    html = page.build(now=NOW, cfg=dict(store.DEFAULTS, machine="studio-1", display_tz="America/New_York"))
    heads = re.findall(r"<h3>(.*?)</h3>", html)
    as_lines = "\n".join(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).replace("API Server · ", "").strip()
                         for h in heads)
    return {
        "the board": R.board_open(ASKS, "API Server", NY, NOW, width=140, plain=True),
        "the reminder": R.reminder_text("api", "API Server", "studio-1", ASKS, NY, NOW, cfg={"reminder_max_items": 20}),
        "the list": R.list_lines(ASKS, NY, NOW, width=140, plain=True),
        "the list of every lane": R.every_lane(ASKS, {"api": "API Server"}, NY, NOW, width=160, plain=True)[1],
        "the page": as_lines,
    }


NOT_SAID = "not said"
LEVELS = getattr(c, "LEVEL", {})                      # read so, a copy without them fails by what it shows
NONE_HERE = "(this copy has no reading of what an ask stops)"


def stopped_of(a):
    return c.stopped(a) if hasattr(c, "stopped") else NONE_HERE


def words_of(a):
    return c.stops_said(a) if hasattr(c, "stops_said") else NONE_HERE


def level_of(a):
    return LEVELS.get(stopped_of(a), NONE_HERE)


def test_G5_4_P94_inside_each_list_the_order_is_by_what_is_stopped_then_urgent_or_due_then_longest_waiting(monkeypatch):
    faults = []
    for name, text in views(monkeypatch).items():
        got = ids_in(text)
        if name in ("the board", "the reminder", "the page"):          # P92's two lists, never mixed
            want = WORD + HANDS
        else:                                                          # one flat list
            want = FLAT
        if got != want:
            faults.append(f"{name}: the asks stand in the order {got}, not {want}")
    for a, _, _ in PLANTED:                                            # a deadline keeps its flag and moves no ask
        f = flags.flag(a, NOW)
        if a["ask"] in ("A5", "A7") and f != flags.BLINK_RED:
            faults.append(f"{a['ask']} is due within hours and its flag is {f}")
    if level_of(ASKS[6]) != LEVELS.get("none") or sorted(set(LEVELS.values())) != [0, 1, 2]:
        faults.append("an ask due soon that stops nothing left its level, or there are not three levels")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G5_4_P94_every_line_in_every_view_carries_its_waiting_time_in_plain_units_and_what_it_stops(monkeypatch):
    faults = []
    for name, text in views(monkeypatch).items():
        for a, waited, stops in PLANTED:
            ln = line_of(text, a["ask"])
            if waited not in ln or stops not in ln:
                faults.append(f"{name}: the line of {a['ask']} does not carry {waited!r} and {stops!r}: {ln!r}")
            elif ln.index(waited) > ln.index(stops) or ln.index(stops) > ln.index(a["title"] if name != "the page" else stops):
                faults.append(f"{name}: the line of {a['ask']} is not waiting time, what it stops, then the title: {ln!r}")
            if SHORT.search(ln):
                faults.append(f"{name}: the line of {a['ask']} holds a short unit: {SHORT.search(ln).group()!r} in {ln!r}")
    seg = R.status_segment({"asks": ASKS}, NOW, plain=True)
    if not seg.endswith("· oldest 13 days") or SHORT.search(seg):
        faults.append(f"the status line's oldest is not in plain units: {seg!r}")
    for ago, want in ((timedelta(seconds=59), "under 1 min"), (timedelta(minutes=1), "1 min"),
                      (timedelta(minutes=59), "59 min"), (timedelta(hours=1), "1 h"), (timedelta(hours=47), "47 h"),
                      (timedelta(hours=48), "2 days"), (timedelta(days=13), "13 days"), (timedelta(days=400), "400 days"),
                      (timedelta(minutes=-5), "under 1 min")):
        if timefmt.age(c.ts_of(NOW - ago), NOW) != want:
            faults.append(f"{ago} is shown as {timefmt.age(c.ts_of(NOW - ago), NOW)!r}, not {want!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


# ---------------------------------------------------------------- how a lane says it: the commands

@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TMUX", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path / "pb"


def run(*argv, code=0):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO("")
    try:
        got = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


def state(ref, lane="api"):
    return next(a for a in store.all_asks(lane).values() if a["ask"] == ref)


def printed_command(text):
    """The one line of a command's output that is a command to type: indented, alone on its line."""
    found = [ln.strip() for ln in text.splitlines() if ln.startswith("  pitboard ")]
    assert len(found) == 1, text
    return found[0]


def typed(line, code=0):
    argv = shlex.split(line)
    assert argv[0] == "pitboard"
    return run(*argv[1:], code=code)


def test_G5_4_P94_an_ask_is_never_refused_for_what_it_does_not_say_and_add_gives_the_line_that_says_it(home):
    """The maintainer's ruling: every add with a title ends with the ask on the list."""
    out = run("add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes")           # the default: blocking
    a = state("A1")
    assert a["status"] == "open" and stopped_of(a) == NOT_SAID and words_of(a) == "stops: not said", a
    assert "A1 recorded in lane api" in out and "stops: not said" in out, out
    assert max(len(ln) for ln in before_windows_lines(out).splitlines()) <= 100, out   # the rest (P254): test_G7_7_P298_on_windows_add_ends_with_powershells_line_once
    line = printed_command(out)
    assert line == 'pitboard update A1 --lane api --stops "WORDS"', line
    said = typed(line, code=2)                           # typed as printed: the place for words is not taken as words
    assert "in place of WORDS" in said and stopped_of(state("A1")) == NOT_SAID, said
    out = typed(line.replace("WORDS", "the review of #651"))
    a = state("A1")
    assert (a["stopped"], a["stops"], a["severity"]) == ("one", "the review of #651", "blocking") and "pitboard" not in out
    out = run("add", "--lane", "api", "--title", "Urgent and bare?", "--suggested", "yes", "--severity", "urgent")
    assert stopped_of(state("A2")) == NOT_SAID and printed_command(out).startswith("pitboard update A2 --lane api")
    out = run("add", "--lane", "api", "--title", "Later?", "--suggested", "yes", "--severity", "can-wait")
    assert words_of(state("A3")) == "stops nothing yet" and "pitboard update" not in out    # it says so itself
    out = run("add", "--lane", "api", "--title", "No title of mine", code=6)                    # a real usage error
    assert "--suggested" in out and len(store.all_asks("api")) == 3
    out = run("add", "--lane", "api", "--title", "Words left out?", "--suggested", "yes", "--stops", " ")
    assert stopped_of(state("A4")) == NOT_SAID and "--stops came with no words: not read." in out.splitlines(), out
    assert printed_command(out) == 'pitboard update A4 --lane api --stops "WORDS"'


def test_G5_4_P94_the_skills_words_tell_the_lane_to_say_what_its_ask_stops():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        words = f.read()
    for part in ("Say what the ask stops, in a few words of your own: `--stops '", "`--stops-all '",
                 "what stops the most stands first", "An ask that does not say it is still recorded",
                 "`--severity can-wait`, and neither option (it stops nothing yet)"):
        assert part in words, part
    assert words.index("Say what the ask stops") < words.index("--severity can-wait")     # said before the severities


def test_G5_4_P94_what_is_said_is_recorded_as_said_and_what_does_not_agree_is_recorded_at_the_safer_reading(home):
    run("add", "--lane", "api", "--title", "One piece?", "--suggested", "yes", "--stops", "the nightly import")
    run("add", "--lane", "api", "--title", "All of it?", "--suggested", "yes", "--stops-all", "the 0.1.5 release")
    run("add", "--lane", "api", "--title", "Urgent, nothing stopped?", "--suggested", "yes", "--severity", "urgent",
        "--stops-nothing")
    got = [(state(r)["stopped"], state(r)["stops"]) for r in ("A1", "A2", "A3")]
    assert got == [("one", "the nightly import"), ("all", "the 0.1.5 release"), ("none", "")], got
    # can-wait with stopped work named: on the list at the level named, and the line that takes the name back
    out = run("add", "--lane", "api", "--title", "Can wait, names work?", "--suggested", "yes", "--severity", "can-wait",
              "--stops", "the docs build")
    a = state("A4")
    assert (a["stopped"], a["severity"]) == ("one", "can-wait") and level_of(a) == 1, a
    assert "stands with the asks that stop work" in out, out
    typed(printed_command(out))
    assert words_of(state("A4")) == "stops nothing yet" and state("A4")["stopped"] == "none"
    # two options together: the one that stops the most, and said
    out = run("add", "--lane", "api", "--title", "Both?", "--suggested", "yes", "--stops", "one thing", "--stops-all",
              "everything here")
    assert (state("A5")["stopped"], state("A5")["stops"]) == ("all", "everything here") and "came together" in out
    # words over the limit: cut, said, recorded
    out = run("add", "--lane", "api", "--title", "Long?", "--suggested", "yes", "--stops", "w" * 70 + "  x\ny")
    assert len(state("A6")["stops"]) == 60 and state("A6")["stops"].endswith(c.CUT_MARK) and "was cut" in out
    # the level is a field of its own: words that begin like a level change no rank
    run("add", "--lane", "api", "--title", "Words like a level?", "--suggested", "yes", "--stops", "all: of the import")
    a = state("A7")
    assert a["stopped"] == "one" and level_of(a) == 1 and words_of(a) == "stops: all: of the import"
    run("add", "--lane", "api", "--title", "Nothing in words?", "--suggested", "yes", "--stops", "none")
    assert state("A8")["stopped"] == "one" and level_of(state("A8")) == 1
    assert len(store.all_asks("api")) == 8                              # every add with a title is on the list


def test_G5_4_P94_an_ask_of_an_older_copy_is_read_and_a_copy_from_before_reads_what_this_one_writes(home):
    run("add", "--lane", "api", "--title", "Blocking?", "--suggested", "yes")
    run("add", "--lane", "api", "--title", "Can wait?", "--suggested", "yes", "--severity", "can-wait")
    for ev in store.read_log("api")[0]:                                 # as an older copy wrote them: neither field
        assert "stopped" not in ev["data"] and "stops" not in ev["data"], ev
    board = run("board", "--lane", "api", "--plain")
    assert "stops: not said · Blocking?" in board and "stops nothing yet · Can wait?" in board, board
    assert ids_in(board) == ["A1", "A2"]
    reminder = R.reminder_text("api", "api", "studio-1", list(store.all_asks("api").values()), NY)
    assert "1 of these does not say what work it stops" in reminder and "pitboard update <ID> --stops" in reminder
    # a change of what is stopped alone still carries a field a copy from before 0.1.5 takes as a change
    run("update", "A1", "--lane", "api", "--stops-all", "the release")
    run("update", "A2", "--lane", "api", "--stops-nothing")
    updates = [ev for ev in store.read_log("api")[0] if ev["type"] == "updated"]
    assert len(updates) == 2
    for ev in updates:
        assert any(k in ev["data"] for k in c.MUTABLE_BEFORE_P94), ev["data"]
    assert updates[0]["data"] == {"stopped": "all", "stops": "the release", "severity": "blocking"}
    assert c.MUTABLE_BEFORE_P94 == ("severity", "title", "detail", "why", "suggested", "steps", "deadline")
    data = json.loads(run("show", "A1", "--lane", "api", "--json"))["asks"][0]
    assert (data["stopped"], data["stops"], data["severity"]) == ("all", "the release", "blocking")
    assert "does not say" not in R.reminder_text("api", "api", "studio-1", list(store.all_asks("api").values()), NY)
