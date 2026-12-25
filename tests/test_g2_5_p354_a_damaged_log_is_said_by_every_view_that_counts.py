"""P354 (G2.5, G10.2, P66): every view that says how much waits says when a lane's log could not be read whole.

Seen 2026-12-22 in made homes on Linux, on the released 0.1.6 and on the tree of 0.1.7: a lane's log held one ask, its
line damaged (a time with six decimals in place of three). P127's line said it in the board and the list of that lane,
and `version` said it; but `list --all-lanes` said "no open ask in 1 lane", the page "Nothing waits on you in 1 lane.",
the alarm "Nothing has waited on you for a day.", and the status line of that lane was empty.

What holds now, for P127's two cases (lines that are not events, asks the log lost), by the maintainer's ruling:
- the list of every lane, the page and `pitboard page` say which lane, how many, and the file; the status line of that
  lane says which lane, how many, and the command that shows it; none of them says that nothing waits there, and
  `--json` carries the same under data.damaged;
- it can end: Pit Board repairs nothing in a log, so `pitboard list --lane KEY --seen`, printed where the line is shown,
  marks the lines damaged now as seen, by content and by count. The list and the page go on naming them; the status
  line and the alarm are quiet until a further line is damaged;
- the alarm tells one notice for new damage, never one a day; the lane's name is in the terminal alone (P340 (i));
- a half line at a log's end may be a write going on: it is damage only when the log is a minute old;
- a repaired log ends the words at the next read, and a sound log changes no byte of any view.
"""
import io
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import pytest

import test_g10_p54_no_python as P54
from pitboard import alarm, cli, hooks, lane as L, launch, leave, page, render as R, store
from test_g10_p299_the_status_line_names_the_lane_of_the_sessions_name import (KEY, NAME, OTHER, SID, TEMP, add,  # noqa: F401
                                                                               home, line, row, run)
from test_g10_p54_no_python import kept, until_quiet, world  # noqa: F401 (world is the fixture)
from test_g22_1_p340_the_alarm_tells_what_waits import ask, own  # noqa: F401 (own is a fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONE = "1 line of lane web-shop's log could not be read"
ON_WINDOWS = os.name == "nt"                  # there a status line and the alarm name no command (P200)
SHOW = "" if ON_WINDOWS else ": pitboard list --lane web-shop"
ASK = "Once you have looked, this keeps the status line and the alarm quiet about it:"
QUIET = "Marked as seen: the status line and the alarm are quiet about it until a further line is damaged."
NOTHING = re.compile(r"no (open )?ask in \d|nothing waits on you|Nothing has waited", re.I)


def log(key=KEY):
    with open(store.log_path(key), "rb") as f:
        return f.read()


def put(raw, key=KEY, state=False):
    """The log as another program left it. The state file goes too, or stays and still knows the asks."""
    with open(store.log_path(key), "wb") as f:
        f.write(raw)
    if not state and os.path.exists(store.state_path(key)):
        os.unlink(store.state_path(key))


def bad_ts(raw):
    out, n = re.subn(rb'("ts": ?"[^"]*\.\d{3})Z"', rb'\g<1>000Z"', raw)
    assert n == 1, raw
    return out


def told(said, key=KEY, seen=False, where="list"):
    """What the list, the page and `page` say of such a lane, `said` first: a wrap is a line's end or a space. On
    Windows the page gives the home's own step whole, and the alarm, which leads to the page, gives none (P200)."""
    step = f"pitboard list --lane {key} --seen"
    if ON_WINDOWS and where == "page":
        step = leave.home_steps(store.home(), "list", "--lane", key, "--seen")
    text = f"{said}: {L._short(store.log_path(key))}"
    if not (seen or ON_WINDOWS and where == "alarm"):
        text += f" {ASK} {step}"
    return " ".join(text.split())


def flat(text):
    return " ".join(text.split())


def every_lane(*more):
    said = flat(run("list", "--all-lanes", *more))
    note = said.find(" On Windows `pitboard` runs in Git Bash.")         # P298: the line for PowerShell, last
    return said[:note] if ON_WINDOWS and note >= 0 else said


def damaged(how, key=KEY):
    """One lane, no ask of it to be read; returns what is said of its log."""
    add(key, 3 if "cut" in how else 1)
    ln = log(key).splitlines(True)
    if how == "a time that is none":
        put(bad_ts(ln[0]), key)
    elif how == "a line that is not JSON":
        put(b"not json at all\n", key)
    elif how == "a cut line, written past":
        put(ln[0][:60] + ln[1], key)
    elif how == "an ask lost":
        put(b"", key, state=True)
        return f"1 ask is gone from lane {key}'s log"
    elif how == "both":
        put(bad_ts(ln[0]), key, state=True)
        return f"1 line of lane {key}'s log could not be read and 1 ask is gone from it"
    return f"1 line of lane {key}'s log could not be read"


HOW = ["a time that is none", "a line that is not JSON", "a cut line, written past", "an ask lost", "both"]


def the_page():
    run("page")
    with open(page.path(), encoding="utf-8") as f:
        raw = f.read()
    return raw, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw.split("</head>")[1])).split())


def data(*argv, **how):
    return json.loads(line(*argv, "--json") if how.get("status") else run(*argv, "--json"))["data"]


@pytest.mark.parametrize("how", HOW)
def test_G2_5_P354_a_damaged_log_is_said_by_every_view_that_counts(home, how):  # noqa: F811
    said = damaged(how)
    row(KEY)
    before = log()
    assert every_lane() == every_lane("--all") == told(said)
    assert line() == line("--plain") == said + SHOW
    raw, body = the_page()
    assert told(said, where="page") in body and not NOTHING.search(body), body
    assert "<title>Pit Board · 0 open asks · 1 lane not read whole</title>" in raw
    assert " · 0 open · 1 lane not read whole</h1>" in raw
    assert told(said) in flat(run("page"))
    waits = cli.alarm_waits()
    assert waits["unread"] == 0 and waits["waits"] == [] and flat(" ".join(waits["once"][0]["detail"])) == told(said, where="alarm")
    want = [{"lane": KEY, "not_events": 0 if how == "an ask lost" else 1,
             "lost": ["A1"] if how in ("an ask lost", "both") else [], "seen": False}]
    for got in (data("list", "--all-lanes"), data("page"), data("list", "--lane", KEY), data("board", "--lane", KEY),
                data(status=True)):
        assert got["damaged"] == want, got
    assert log() == before, "Pit Board writes nothing in a log"


def test_G2_5_P354_a_sound_lane_beside_a_damaged_one_is_the_only_one_with_nothing(home):  # noqa: F811
    damaged(HOW[0])
    add("quiet-lane")
    run("answer", "A1", "--lane", "quiet-lane", "--by", "operator", "--answer", "yes")
    assert every_lane() == "no open ask in the 1 lane that could be read whole " + told(ONE)
    body = the_page()[1]
    assert "Nothing waits on you in the 1 lane that could be read whole." in body and told(ONE, where="page") in body, body
    row("quiet-lane", "Quiet Lane")
    assert line(name="Quiet Lane") == "" and "damaged" not in data("list", "--lane", "quiet-lane")


def test_G2_5_P354_two_damaged_lanes_are_each_named(home):  # noqa: F811
    damaged(HOW[1])
    two = damaged("both", "api-server")
    assert every_lane() == told(two, "api-server") + " " + told(ONE)
    raw, body = the_page()
    assert told(ONE, where="page") in body and told(two, "api-server", where="page") in body and "2 lanes not read whole</title>" in raw
    assert not NOTHING.search(body), body
    assert len({w["id"] for w in cli.alarm_waits()["once"]}) == 2


def test_G2_5_P354_a_damaged_lane_with_asks_open_says_both(home, monkeypatch):  # noqa: F811
    add(KEY, 2)
    ln = log().splitlines(True)
    put(ln[0] + b"[1, 2]\nword\n" + ln[1])
    row(KEY)
    two = "2 lines of lane web-shop's log could not be read"
    assert line() == f"🔴 RED 2 asks (word) · oldest under 1 min · type pb · {two}{SHOW}"
    out = run("list", "--all-lanes", "--sort", "stopped").splitlines()
    out = [ln for ln in out if not (ON_WINDOWS and ln.startswith(("On Windows `pitboard` runs in Git Bash.", "& '")))]
    assert "Go 0?" in out[0] and "Go 1?" in out[1] and flat(" ".join(out[2:])) == told(two), out
    raw, body = the_page()
    assert "2 open asks · 1 lane not read whole</title>" in raw and told(two, where="page") in body
    monkeypatch.delenv("NO_COLOR")
    seg = line()                                         # in colour: the count's colour ends before these words
    assert re.sub(r"\x1b\]8;;[^\x07]*\x07", "", seg).endswith("\x1b[0m · " + two + SHOW), seg


def test_G2_5_P354_the_words_alone_lead_to_the_page(home, monkeypatch):  # noqa: F811
    """The page names the file and the step; the segment is its door, as the count is (P88)."""
    damaged(HOW[0])
    row(KEY)
    monkeypatch.delenv("NO_COLOR")
    assert line() == page.link(ONE + SHOW, page.url())


@pytest.mark.parametrize("mine", [0, 1])
def test_G2_5_P354_the_lane_of_the_sessions_name_too(home, mine):  # noqa: F811
    """P299: a session of an older key reads two lanes: what is damaged in the lane its name gives is said too."""
    damaged(HOW[0])
    add(TEMP["branched"], mine, SID)
    row()
    assert line() == ("🔴 RED 1 ask (word) · oldest under 1 min · type pb · " if mine else "") + ONE + SHOW
    assert data(status=True)["damaged"] == [{"lane": KEY, "not_events": 1, "lost": [], "seen": False}]


def test_G2_5_P354_a_sound_log_changes_nothing(home):  # noqa: F811
    add(KEY)
    row(KEY)
    one = run("list", "--all-lanes", "--sort", "stopped")
    assert one.count("\n") == 1 and "log" not in one and "damaged" not in data("list", "--all-lanes")
    assert line() == "🔴 RED 1 ask (word) · oldest under 1 min · type pb" and data(status=True) == {}
    raw, body = the_page()
    assert "<title>Pit Board · 1 open ask</title>" in raw and "whole" not in body and "damaged" not in data("page")
    run("answer", "A1", "--lane", KEY, "--by", "operator", "--answer", "yes")
    assert run("list", "--all-lanes") == "no open ask in 1 lane\n" and line() == ""
    assert "Nothing waits on you in 1 lane." in the_page()[1] and cli.alarm_waits()["once"] == []
    assert run("list", "--lane", KEY, "--seen") == "Nothing to mark: every line of this lane's log was read.\n"
    assert not os.path.exists(store.seen_path(KEY))


def test_G2_5_P354_a_line_of_a_newer_version_is_no_damage(home):  # noqa: F811
    add(KEY)
    one = json.loads(log())
    put(log() + json.dumps(dict(one, v=99, event_id="0" * 32)).encode() + b"\n"
        + json.dumps(dict(one, type="moved", event_id="1" * 32)).encode() + b"\n")
    row(KEY)
    assert store.read_state(KEY)["stats"]["skipped"] == 2
    assert line() == "🔴 RED 1 ask (word) · oldest under 1 min · type pb" and "log" not in run("list", "--all-lanes")
    assert cli.alarm_waits()["once"] == []


def test_G2_5_P354_the_command_is_whole_under_the_longest_key(home):  # noqa: F811
    key = "k" * 64
    damaged("both", key)
    for argv in (("list", "--all-lanes"), ("page",), ("list", "--lane", key), ("board", "--lane", key)):
        assert f"pitboard list --lane {key} --seen" in run(*argv).splitlines(), argv


def test_G2_5_P354_on_windows_the_page_names_no_command_its_terminal_does_not_have(home, monkeypatch):  # noqa: F811
    from test_g21_p200_every_line_handed_to_type_is_one_form import _nt
    with _nt(monkeypatch):
        step = page._log_said(KEY, {"not_events": 1, "lost": [], "seen": False})
        words = cli._segment_words(KEY, {"not_events": 1, "lost": [], "seen": False})
        once = cli._once(KEY, {"not_events": 1, "lost": [], "seen": False}, "the page")
    assert ONE in step and "launch.py" in step and words.startswith(ONE) and len(once["detail"]) == 1
    for said in (step, words, *once["detail"]):
        assert not re.search(r"(?<![\w./\\-])pitboard (board|list)", said), said


# ------------------------------------------------------------------ the hooks

def test_G2_5_P354_a_board_never_says_nothing_waits_for_such_a_lane(home):  # noqa: F811
    damaged(HOW[0])
    row(KEY)

    def pb():
        return json.dumps(hooks.user_prompt_submit({"session_id": SID, "prompt": "pb", "session_title": NAME},
                                                   store.config()), ensure_ascii=False)
    got = pb()
    assert "nothing waits" not in got and "no open ask in what could be read" in got, got
    assert "1 line of the lane's log is not an event:" in got and "--seen" in got, got
    said = run("board", "--lane", KEY)
    assert "nothing waits" not in said and " · no open ask in what could be read · " in said, said
    add(KEY)                                              # with an ask open the hook's board is as it was
    assert "1 open" in pb() and "not an event" not in pb()


# ------------------------------------------------------------------ a repaired log, and the kept segment

def test_G2_5_P354_a_repair_that_leaves_the_size_is_seen(home):  # noqa: F811
    """One letter damaged and put right again: the log's size never changes, and the state file goes by the size."""
    add(KEY, 1)
    row(KEY)
    whole = log()
    put(whole.replace(b'Z"', b'X"', 1))
    assert line() == ONE + SHOW and ONE in run("list", "--all-lanes")
    time.sleep(0.02)
    put(whole, state=True)
    assert "log" not in run("list", "--all-lanes")       # a read that writes nothing, before any that does
    assert line() == "🔴 RED 1 ask (word) · oldest under 1 min · type pb"


def test_G2_5_P354_an_add_right_after_such_a_repair_does_not_carry_the_words_on(home):  # noqa: F811
    add(KEY, 1)
    row(KEY)
    whole = log()
    put(whole.replace(b'Z"', b'X"', 1))
    assert line() == ONE + SHOW
    time.sleep(0.02)
    put(whole, state=True)
    add(KEY, 1)
    assert line() == "🔴 RED 2 asks (word) · oldest under 1 min · type pb"


@pytest.mark.parametrize("asks", [0, 1])
def test_G2_5_P354_the_kept_segment_ends_with_the_repair(world, asks):  # noqa: F811
    """Through the real wrapper: quiet while the log stays, and the repaired log is read at the next redraw."""
    P54.add()
    with open(store.log_path("pit-bo-ard-1") if os.path.exists(store.log_path("pit-bo-ard-1")) else
              store.log_path(next(iter(store.lane_keys()))), "rb") as f:
        key, whole = os.path.basename(f.name)[:-6], f.read()
    put((whole if asks else b"") + b"not json\n", key)
    inp = P54.fixture("name-1.json")
    kept(world, inp)
    said = f"1 line of lane {key}'s log could not be read".encode()
    out = until_quiet(world, inp)
    assert said in out and (b"1 ask" in out) == bool(asks), out
    time.sleep(0.01)
    put(whole, key, state=True)
    kept(world, inp)
    out = until_quiet(world, inp)
    assert b"log" not in out and b"1 ask" in out, out


def test_G2_5_P354_the_words_are_looked_at_again_within_a_minute(home):  # noqa: F811
    """A copy put back keeps its old time, so the wrapper's file times do not show it: the words end by the clock."""
    now = datetime(2026, 12, 22, 7, 0, 0, tzinfo=timezone.utc)
    sound = {"lane": KEY, "asks": []}
    assert R.segment_until(sound, now) == R.SEGMENT_NEVER
    assert R.segment_until(sound, now, hurt=True) == int((now + timedelta(seconds=60)).timestamp())
    torn = dict(sound, torn=now.timestamp() + 12)             # a half line, twelve seconds before it is too old
    for until in (R.segment_until(torn, now), R.segment_until(sound, now, other=(KEY, torn))):
        assert until == int(now.timestamp()) + 12


@pytest.mark.parametrize("marked", [False, True])
def test_G2_5_P354_the_kept_file_holds_that_minute(home, monkeypatch, marked):  # noqa: F811
    damaged(HOW[0])
    row(KEY)
    if marked:
        run("list", "--lane", KEY, "--seen")
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", NAME)
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))
    line()
    with open(cli.segment_path(SID), encoding="utf-8") as f:
        until = int(f.readline().split()[3])
    assert until == R.SEGMENT_NEVER if marked else 0 < until - time.time() <= 60, until


# ------------------------------------------------------------------ a line caught mid-write

def test_G2_5_P354_a_line_being_written_is_no_damage_and_one_cut_for_good_is(home):  # noqa: F811
    """The log ends in half a line: a write going on, or a crash's. Nothing is said while the log is young; the same
    half line in a log a minute old is said, though the page was written before it was old enough."""
    add(KEY, 1)
    row(KEY)
    whole = log()
    run("answer", "A1", "--lane", KEY, "--by", "operator", "--answer", "yes")
    late = log()[len(whole):]
    put(whole + late[:-20], state=True)
    the_page()
    assert line() == "🔴 RED 1 ask (word) · oldest under 1 min · type pb" and "log" not in every_lane()
    assert cli.alarm_waits()["once"] == [] and not store.damage(KEY, store.read_state(KEY))
    old = time.time() - store.TORN_SECONDS - 1
    os.utime(store.log_path(KEY), (old, old))
    assert line() == f"🔴 RED 1 ask (word) · oldest under 1 min · type pb · {ONE}{SHOW}" and told(ONE) in every_lane()
    with open(page.path(), encoding="utf-8") as f:
        assert "Nothing" not in f.read()
    assert QUIET in run("list", "--lane", KEY, "--seen") and "log" not in line()
    add(KEY, 1)                                             # the next write closes the half line: the same line, seen
    assert line() == "🔴 RED 2 asks (word) · oldest under 1 min · type pb" and told(ONE, seen=True) in every_lane()
    put(whole + late + log().splitlines(True)[-1], state=True)              # the half line made whole by hand
    run("answer", "A2", "--lane", KEY, "--by", "operator", "--answer", "yes")
    assert line() == "" and "log" not in every_lane()


def test_G2_5_P354_a_half_line_grown_old_is_put_on_the_page_the_words_lead_to(home, monkeypatch):  # noqa: F811
    add(KEY, 1)
    row(KEY)
    old = time.time() - store.TORN_SECONDS - 1
    put(log() + b'{"type": "asked", "ask": "A')
    the_page()
    os.utime(store.log_path(KEY), (old, old))
    monkeypatch.delenv("NO_COLOR")
    assert ONE in line() and page.says(ONE)


# ------------------------------------------------------------------ "seen"

@pytest.mark.parametrize("how", HOW)
def test_G2_5_P354_seen_ends_it_where_it_would_never_end(home, how):  # noqa: F811
    said = damaged(how)
    row(KEY)
    before = log()
    out = flat(run("list", "--lane", KEY, "--seen"))
    assert L._short(store.log_path(KEY)) in out and out.endswith(QUIET) and ASK not in out, out
    assert log() == before
    assert line() == "" and cli.alarm_waits()["once"] == []
    with open(page.path(), encoding="utf-8") as f:            # the page was written anew: no step on it
        raw = f.read()
    assert said.replace("'", "&#x27;") in raw and "--seen" not in raw and not NOTHING.search(raw)
    assert every_lane() == told(said, seen=True) and "--seen" not in run("board", "--lane", KEY)
    assert data(status=True)["damaged"][0]["seen"] is True
    os.unlink(store.state_path(KEY)) if how not in ("an ask lost", "both") else None
    assert line() == "", "the mark does not rest on the state file"


@pytest.mark.parametrize("further", [b"not json at all\n", b"another\n", "an ask lost"])
def test_G2_5_P354_new_damage_after_seen_is_said_again(home, further):  # noqa: F811
    """The same damaged line once more is new too: they are told apart by content and by count."""
    add(KEY, 2)
    row(KEY)
    ln = log().splitlines(True)
    put(ln[0] + ln[1] + b"not json at all\n", state=True)
    first = cli.alarm_waits()["once"][0]["id"]
    run("list", "--lane", KEY, "--seen")
    add(KEY, 1)                                               # a sound line after it is no new damage
    assert line() == "🔴 RED 3 asks (word) · oldest under 1 min · type pb"
    if further == "an ask lost":
        put(ln[0] + b"not json at all\n" + log().splitlines(True)[3], state=True)
        want = f"{ONE} and 1 ask is gone from it"
    else:
        put(log() + further, state=True)
        want = "2 lines of lane web-shop's log could not be read"
    assert line().endswith(" · " + want + SHOW), line()
    assert told(want) in every_lane() and cli.alarm_waits()["once"][0]["id"] != first
    run("list", "--lane", KEY, "--seen")
    assert "log" not in line()


def test_G2_5_P354_seen_is_for_one_lane_and_leaves_the_others(home):  # noqa: F811
    damaged(HOW[0])
    damaged(HOW[1], "api-server")
    run("list", "--lane", "api-server", "--seen")
    row(KEY)
    assert line() == ONE + SHOW
    assert every_lane() == told("1 line of lane api-server's log could not be read", "api-server", seen=True) + \
        " " + told(ONE)
    err = io.StringIO()
    assert cli.main(["list", "--all-lanes", "--seen"], stdout=io.StringIO(), stderr=err) == 2
    assert "--seen is for one lane" in err.getvalue()


def test_G2_5_P354_a_mark_that_cannot_be_read_marks_nothing(home):  # noqa: F811
    damaged(HOW[0])
    row(KEY)
    run("list", "--lane", KEY, "--seen")
    for text in ("", "[]", '{"lines": 3, "lost": null}', '{"lines": [[1]]}'):
        with open(store.seen_path(KEY), "w", encoding="utf-8") as f:
            f.write(text)
        assert line() == ONE + SHOW, text


def test_G2_5_P354_a_state_file_an_older_copy_made_can_be_marked_too(home):  # noqa: F811
    """0.1.6 counts such lines in its state file and does not hold which they are."""
    damaged(HOW[0])
    row(KEY)
    with open(store.state_path(KEY), "w", encoding="utf-8") as f:
        st = store.peek_state(KEY)
        json.dump({k: v for k, v in st.items() if k != "hurt"}, f)
    assert line() == ONE + SHOW
    run("list", "--lane", KEY, "--seen")
    assert line() == ""


def test_G2_5_P354_the_mark_is_private_and_goes_with_the_lanes_other_files(home):  # noqa: F811
    damaged(HOW[0])
    run("list", "--lane", KEY, "--seen")
    path = store.seen_path(KEY)
    if os.name != "nt":
        assert os.stat(path).st_mode & 0o777 == 0o600
    name = os.path.basename(path)
    assert leave.OWN_NAMES["state"].fullmatch(name) and launch.OWN_IN["state"].fullmatch(name), "uninstall's census"
    L._lane_files_out(KEY)
    assert not os.path.exists(path)


def test_G2_5_P354_the_kept_segment_ends_with_the_mark_and_comes_back_without_it(world):  # noqa: F811
    P54.add()
    key = next(iter(store.lane_keys()))
    put(log(key) + b"not json\n", key)
    inp = P54.fixture("name-1.json")
    kept(world, inp)
    assert b"could not be read" in until_quiet(world, inp)
    time.sleep(0.01)
    run("list", "--lane", key, "--seen")
    kept(world, inp)
    out = until_quiet(world, inp)
    assert b"log" not in out and b"1 ask" in out, out
    os.unlink(store.seen_path(key))
    kept(world, inp)
    assert b"could not be read" in until_quiet(world, inp)


# ------------------------------------------------------------------ the alarm

def join_alarm():
    alarm.join("pit-board", "9.9.9", [sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "alarm",
                                      "--waits"])


def test_G2_5_P354_the_alarm_never_says_nothing_waited(own):  # noqa: F811
    """The alarm asks Pit Board by the command setup gives it. The terminal names the count, the lane, the file and the
    step; the notice, the places that stay and the run's line hold no name."""
    add(KEY)
    put(bad_ts(log()))
    join_alarm()
    said = alarm.status()
    assert told(ONE, where="alarm") in flat(said) and "1 lane's log could not be read whole. See: " in said, said
    assert not NOTHING.search(said) and "for 0" not in said
    notice = alarm.run()
    assert len(notice) == 1 and notice[0].startswith("1 lane's log could not be read whole. See: "), notice
    assert alarm.staying()[0] == "Windstorm: 1 thing waits for you"
    for name in ("runs.log", "waiting.json", "line"):
        with open(alarm.here(name), encoding="utf-8") as f:
            assert KEY not in f.read(), name


def test_G2_5_P354_the_alarm_tells_new_damage_once_and_never_daily(own):  # noqa: F811
    add(KEY, 1, OTHER, "can-wait")
    whole = log()
    put(whole + b"not json\n")
    join_alarm()
    now, day = time.time(), 86400
    assert len(alarm.run(now)) == 1 and [alarm.run(now + d * day) for d in (1, 2, 9)] == [[], [], []]
    assert alarm.staying(now + 9 * day)[0], "it stays in the places that stay"
    put(whole + b"not json\nnor this\n")
    assert len(alarm.run(now + 10 * day)) == 1 and alarm.run(now + 11 * day) == []
    run("list", "--lane", KEY, "--seen")
    assert alarm.run(now + 12 * day) == [] and alarm.staying(now + 12 * day)[0] is None
    assert len(own.notices) == 2


def test_G2_5_P354_a_notice_no_desktop_took_is_not_the_one_notice(own, monkeypatch):  # noqa: F811
    add(KEY, 1, OTHER, "can-wait")
    put(log() + b"not json\n")
    join_alarm()
    now = time.time()
    with monkeypatch.context() as m:
        m.setattr(alarm, "desktop", lambda title, text: ["no desktop is open"])
        alarm.run(now)
    assert len(alarm.run(now + 1200)) == 1 and alarm.run(now + 2 * 86400) == [] and len(own.notices) == 1


def test_G2_5_P354_a_damaged_log_beside_an_ask_leaves_the_asks_own_words(own):  # noqa: F811
    """The ask is told each day as before, with its own age; the damaged log only in the first notice."""
    ask(hours_ago=30, lane=KEY)
    with open(store.log_path(KEY), "ab") as f:
        f.write(b"not json\n")
    join_alarm()
    now = time.time()
    first = alarm.run(now)
    assert len(first) == 2 and first[0].startswith("1 ask waits on you, for 30 hours. See: "), first
    assert alarm.staying(now)[0] == "Windstorm: 2 things wait for you, the longest for 30 hours"
    assert [x.split(",")[0] for x in alarm.run(now + 86400)] == ["1 ask waits on you"]
