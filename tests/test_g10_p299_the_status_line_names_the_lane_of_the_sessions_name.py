"""P299 (G10.2, G10.5): the status line of a session whose name now gives another lane says what waits there.

Seen 2026-12-22 on one shared Linux machine: 32 of 93 running sessions stood under a key made from a name they no longer
have (a branched session's, or an automated first prompt's), and 56 open asks in 11 lanes were on no screen of the
session whose name they carry. The status line read only the key in the map's row.

What holds now:
- After the session's own count, "N more in lane KEY"; with none of its own, "N asks wait in lane KEY". The colour of
  those words is the worst flag of the asks in that lane, never the colour of the session's own count.
- A lane that could not be read is said as not read. The session's own count, and the person's line, stand.
- It writes no file and moves no session. No name, a name of the same key, a lane with no log or with nothing open:
  the segment is byte for byte what it was.
- The segment kept for the wrapper (P54) ends when that lane's log changes, or is made, or a flag there changes.
"""
import io
import json
import os
import time
from datetime import datetime, timedelta, timezone

import pytest

from conftest import IS_ROOT

import modes
import test_g10_p54_no_python as P54
from pitboard import cli, contract as c, flags, hooks, lane as L, render as R, store
from test_g10_p54_no_python import kept, segfile, until_quiet, world  # noqa: F401 (world is the fixture)

SID, OTHER = "00000000-0000-4000-8000-000000000299", "00000000-0000-4000-8000-000000000300"
NAME, KEY = "Web Shop", "web-shop"
FIRST = {"branched": "Branched session (Branch)",
         "automated": "[AUTOMATED board-asks, not a person] 1 new BOARD line(s) name Web Shop: read them, then answer"}
TEMP = {"branched": "branched-session-branch",
        "automated": "automated-board-asks-not-a-person-1-new-board-line-s-name-web-sh"}
WAS = "2026-12-14T11:21:48Z"
OWN = "🔴 RED {} (word) · oldest under 1 min · type pb"
NOW = datetime(2026, 12, 22, 7, 0, 0, tzinfo=timezone.utc)
both = pytest.mark.parametrize("first", list(FIRST))


@pytest.fixture
def home(tmp_path, monkeypatch):
    pb = tmp_path / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR", "TMUX_PANE", "COLUMNS",
              "PITBOARD_LAUNCH_NS", "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME", "PITBOARD_HUB_URL",
              "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_PID"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    store.ensure_home()
    yield pb
    modes.chmod_folders(tmp_path / "pb", 0o700)


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert (code, err.getvalue()) == (0, ""), (code, err.getvalue())
    return out.getvalue()


def add(key, n=1, sid=OTHER, severity="blocking", *more):
    old = os.environ.get("CLAUDE_CODE_SESSION_ID")
    os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    try:
        for i in range(n):
            run("add", "--lane", key, "--title", f"Go {i}?", "--suggested", "yes", "--severity", severity, *more)
    finally:
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        if old is not None:
            os.environ["CLAUDE_CODE_SESSION_ID"] = old


def row(key=TEMP["branched"], name=NAME, sid=SID):
    m = L.read_map()
    m[sid] = {"lane": key, "lane_name": name, "first_seen": WAS, "last_seen": WAS, "reminded": True}
    store.write_json_atomic(L.map_path(), m)


def line(*argv, name=NAME, sid=SID):
    return run("status", *argv, stdin=json.dumps(dict({"session_id": sid}, **({} if name is None else
                                                                              {"session_name": name}))))


def asks(n):
    return f"{n} ask{'' if n == 1 else 's'}"


def files(root):
    got = {}
    for folder, _, names in os.walk(root):
        for n in names:
            p = os.path.join(folder, n)
            with open(p, "rb") as f:
                got[p] = (os.stat(p).st_mtime_ns, f.read())
    return got


# ------------------------------------------------------------------ the words

@pytest.mark.parametrize("mine, there, tail", [
    (2, 9, " · RED 9 more in lane web-shop"), (1, 1, " · RED 1 more in lane web-shop"), (2, 0, ""), (0, 0, None),
    (0, 9, "🔴 RED 9 asks wait in lane web-shop"), (0, 1, "🔴 RED 1 ask waits in lane web-shop")])
def test_G10_2_P299_the_status_line_says_what_waits_in_the_lane_of_the_sessions_name(home, mine, there, tail):
    add(TEMP["branched"], mine, SID)
    add(KEY, there)
    row()
    assert line() == ((OWN.format(asks(mine)) if mine else "") + (tail or ""))


@both
@pytest.mark.parametrize("wrote", [False, True], ids=["recorded nothing", "recorded there"])
def test_G10_2_P299_until_its_next_hook_moves_it_or_for_good_where_it_recorded(home, first, wrote):
    """From the first sight on, as Claude Code makes it: the first name's key, the person's name, then the hook."""
    hooks.session_start({"session_id": SID, "source": "startup", "session_title": FIRST[first]}, store.config())
    assert L.read_map()[SID]["lane"] == TEMP[first]
    add(KEY, 3)
    if wrote:
        add(TEMP[first], 1, SID)
    before = line()
    assert "in lane web-shop" in before and before.startswith("🔴 RED 1 ask (word)" if wrote else "🔴 RED 3 asks wait")
    assert L.read_map()[SID]["lane"] == TEMP[first], "the status line moves no session"
    hooks.user_prompt_submit({"session_id": SID, "prompt": "hello", "session_title": NAME}, store.config())
    if wrote:
        assert L.read_map()[SID]["lane"] == TEMP[first] and line() == before
    else:
        assert L.read_map()[SID]["lane"] == KEY and line() == OWN.format("3 asks")


def test_G10_2_P299_the_name_is_the_inputs_else_the_rows(home):
    add(KEY)
    add("api-server", 2)
    row(name="API Server")
    assert line(name=None) == line(name="") == line(name="  ") == "🔴 RED 2 asks wait in lane api-server"
    assert line(name=NAME) == "🔴 RED 1 ask waits in lane web-shop"


# ------------------------------------------------------------------ the colour

@pytest.mark.parametrize("mine", [0, 2])
def test_G10_2_P299_the_words_have_the_colour_of_the_worst_ask_in_that_lane(home, monkeypatch, mine):
    """The maintainer's ruling: one urgent ask hidden there shows as urgent, never in the blue of the own count."""
    add(TEMP["branched"], mine, SID, "blocking", "--kind", "hand", "--step", "Sign in")
    add(KEY, 1, OTHER, "can-wait")
    add(KEY, 1, OTHER, "urgent")
    row()
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr("pitboard.page.door", lambda write=True: (None, None))
    blue, urgent = flags.ANSI[flags.BLUE], flags.ANSI[flags.BLINK_RED]
    if mine:
        assert line() == (f"{blue}🔵 2 asks (hands) · oldest under 1 min · type pb{flags.RESET} · "
                          f"{urgent}2 more in lane web-shop{flags.RESET}")
        assert line("--plain") == "🔵 BLUE 2 asks (hands) · oldest under 1 min · BLINK-RED 2 more in lane web-shop"
    else:
        assert line() == f"{urgent}🔴 2 asks wait in lane web-shop{flags.RESET}"
        assert line("--plain") == "🔴 BLINK-RED 2 asks wait in lane web-shop"


def test_G10_2_P299_a_worse_own_ask_does_not_colour_the_other_lanes_words():
    own = {"asks": [P54._ask(1, NOW - timedelta(hours=3), severity="urgent")]}
    there = {"asks": [P54._ask(1, NOW - timedelta(hours=1))]}
    assert R.status_segment(own, NOW, other=(KEY, there)) == (
        f"{flags.ANSI[flags.BLINK_RED]}🔴 1 ask (word) · oldest 3 h{flags.RESET} · "
        f"{flags.ANSI[flags.YELLOW]}1 more in lane web-shop{flags.RESET}")


# ------------------------------------------------------------------ as it was, and no read more than needed

@pytest.mark.parametrize("world_", ["no name", "the same key", "no log", "nothing open"])
@pytest.mark.parametrize("mine", [0, 1])
def test_G10_2_P299_with_no_other_lane_or_nothing_open_there_the_segment_is_as_it_was(home, monkeypatch, world_, mine):
    add(TEMP["branched"], mine, SID)
    name = {"no name": None, "the same key": "BRANCHED session: branch!"}.get(world_, NAME)
    row(name=name)
    if world_ == "nothing open":
        add(KEY)
        run("done", "A1", "--lane", KEY)
    looked, read = [], []
    there, peek = store.log_there, store.peek_state
    monkeypatch.setattr(store, "log_there", lambda k: looked.append(k) or there(k))
    monkeypatch.setattr(store, "peek_state", lambda k, *a: read.append(k) or peek(k, *a))
    assert line(name=name) == (OWN.format("1 ask") if mine else "")
    assert looked == ([KEY] if name == NAME else []) and read == ([KEY] if world_ == "nothing open" else [])


@both
@pytest.mark.parametrize("mine", [0, 1])
def test_G10_2_P299_the_status_line_writes_nothing_and_moves_no_session(home, first, mine):
    """Also where that lane's state file is gone and must be made from its log: it is that lane's to write."""
    add(TEMP[first], mine, SID)
    add(KEY, 2)
    row(TEMP[first])
    os.unlink(store.state_path(KEY))
    store.read_state(TEMP[first])                         # the state file of its own lane is made as before
    before = files(home)
    assert "in lane web-shop" in line()
    assert files(home) == before


def test_G10_2_P299_the_flag_the_variable_and_a_session_not_recorded_yet_are_as_before(home, monkeypatch):
    add(KEY, 2)
    add("api-server")
    row("api-server")
    one = OWN.format("1 ask")
    assert line() == one + " · RED 2 more in lane web-shop"
    assert line("--lane", "api-server") == one
    assert line("--lane", "web-shopp") == "Pit Board: no lane web-shopp on this computer"
    assert line(sid="00000000-0000-4000-8000-0000000003ff", name="Nobody Yet") == (
        "Pit Board: this session is not recorded yet")
    monkeypatch.setenv("PITBOARD_LANE", "api-server")
    assert line(sid="00000000-0000-4000-8000-0000000003ff") == one
    assert run("status") == one


# ------------------------------------------------------------------ a lane that cannot be read

def _unread(how, monkeypatch):
    if how == "its log's place":
        real = store.log_there
        monkeypatch.setattr(store, "log_there", lambda k: real(k) if k != KEY else (_ for _ in ()).throw(
            store.Unread("lane's log", store.log_path(k), "planted")))
    elif how == "its state has no asks":
        real_state = store.peek_state
        monkeypatch.setattr(store, "peek_state", lambda k, *a: {} if k == KEY else real_state(k, *a))
    else:
        if IS_ROOT or os.name == "nt":
            pytest.skip("a file of mode 000 is read here")
        os.unlink(store.state_path(KEY))
        os.chmod(store.log_path(KEY), 0)


@pytest.mark.parametrize("how", ["its log's place", "its state has no asks", "its log"])
@pytest.mark.parametrize("mine", [0, 2])
def test_G10_2_P299_a_lane_that_cannot_be_read_is_said_as_that(home, monkeypatch, how, mine):
    """Never nothing (P66), never in place of the session's own count, and never kept for the wrapper."""
    add(TEMP["branched"], mine, SID)
    add(KEY)
    row()
    _unread(how, monkeypatch)
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", NAME)
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))
    assert line() == (OWN.format("2 asks") + " · lane web-shop could not be read" if mine else
                      "Pit Board could not read lane web-shop")
    assert not os.path.exists(cli.segment_path(SID))
    got = json.loads(line("--json"))
    assert got["ok"] is True and len(got["ids"]) == mine and got["data"]["other_lane"] == {"lane": KEY, "open": None}


def test_G10_2_P299_the_json_form_names_the_lane_and_keeps_the_ids_its_own(home):
    add(TEMP["branched"], 1, SID)
    add(KEY, 3)
    row()
    got = json.loads(line("--json"))
    assert got["ids"] == ["A1"] and got["data"]["other_lane"] == {"lane": KEY, "open": 3}, got
    assert "other_lane" not in json.loads(line("--json", name=FIRST["branched"]))["data"]


# ------------------------------------------------------------------ the kept segment (P54)

HERE = "pit-bo-ard-1"                                      # the key the captured session's name gives
CAPTURED = 'Pit "Bo\\ard" é·1'
DAY = 24 * 60


@pytest.mark.parametrize("change", ["its first ask", "ask added", "ask answered", "log gone"])
@pytest.mark.parametrize("mine", [0, 1])
def test_G10_5_P299_a_change_in_the_lane_of_the_name_is_seen_at_the_next_redraw(world, change, mine):  # noqa: F811
    """Through the real wrapper, as P54's own tests: quiet (cat and date only) until that lane's log changes."""
    assert L.name_key(CAPTURED) == HERE
    if mine:
        P54.add()
    if change != "its first ask":
        add(HERE)
    data = P54.fixture("name-1.json")
    kept(world, data)                                     # its text is read from the quiet road: a run the cap cut
    first = until_quiet(world, data)                      # right after it kept the segment prints the mark (P231)
    assert (f"in lane {HERE}".encode() in first) == (change != "its first ask")
    time.sleep(0.01)
    if change == "ask answered":
        run("answer", "A1", "--lane", HERE, "--by", "operator", "--answer", "yes")
    elif change == "log gone":
        os.unlink(store.log_path(HERE))
    else:
        add(HERE)
    kept(world, data)
    out = until_quiet(world, data)
    n = {"its first ask": 1, "ask added": 2}.get(change, 0)
    said = f"{n} more in lane {HERE}" if mine else f"{n} ask{'s wait' if n > 1 else ' waits'} in lane {HERE}"
    assert (said.encode() in out) if n else (b"in lane" not in out and (b"1 ask" in out) == bool(mine)), out


def test_G10_5_P299_the_kept_file_holds_the_time_a_flag_in_that_lane_changes(home, monkeypatch):
    """An ask there whose deadline comes within a day in half an hour: its colour changes then, with no file changed."""
    due = datetime.now(timezone.utc) + timedelta(hours=24, minutes=30)
    add(KEY, 1, OTHER, "can-wait", "--deadline", c.ts_of(due))
    row()
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", NAME)
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))
    assert line() == "🟡 YELLOW 1 ask waits in lane web-shop"
    with open(cli.segment_path(SID), encoding="utf-8") as f:
        until = int(f.readline().split()[3])
    assert abs(until - (due - timedelta(hours=24)).timestamp()) <= 60, until


def test_G10_5_P299_a_lane_that_cannot_be_read_is_asked_again_and_the_persons_line_stands(world):  # noqa: F811
    if IS_ROOT:
        pytest.skip("root reads a file of mode 000")
    s = world["home"] / ".claude" / "settings.json"
    d = json.loads(s.read_text())
    d["statusLine"]["command"] = "printf MINE"
    s.write_text(json.dumps(d))
    run("setup", "--minimal", "--apply")
    P54.add()
    add(HERE)
    os.unlink(store.state_path(HERE))
    os.chmod(store.log_path(HERE), 0)
    data = P54.fixture("name-1.json")
    words = f"lane {HERE} could not be read".encode()
    for _ in range(2):
        out = kept(world, data, shown=words)[0]
        assert b"1 ask" in out and out.endswith(" · MINE".encode()) and not segfile(world).exists(), out
    os.chmod(store.log_path(HERE), 0o600)
    kept(world, data)
    out = until_quiet(world, data)
    assert f"1 more in lane {HERE}".encode() in out and out.endswith(" · MINE".encode()), out


@pytest.mark.parametrize("mine", [None, 3, 47 * 60 + 59.9])
@pytest.mark.parametrize("there", [
    [(5, {})], [(5, {}), (DAY - 2, {})],                               # a can-wait ask about to turn red
    [(5, {"deadline": DAY + 3})],                                      # a deadline about to come within a day
    [(5, {"severity": "blocking"})], [(50 * 60, {}), (5, {"kind": "hand"})]])
def test_G10_5_P299_the_kept_time_ends_before_a_flag_in_that_lane_changes(mine, there):
    def state(rows):
        return {"asks": [P54._ask(i, NOW - timedelta(minutes=m), **({"deadline": c.ts_of(NOW + timedelta(
            minutes=kw["deadline"]))} if "deadline" in kw else kw)) for i, (m, kw) in enumerate(rows, 1)]}
    own, other = state([] if mine is None else [(mine, {"severity": "blocking"})]), (KEY, state(there))
    until, seg = R.segment_until(own, NOW, other=other), R.status_segment(own, NOW, other=other)
    end = min(until, NOW.timestamp() + 3 * 86400)
    for i in range(400):
        t = datetime.fromtimestamp(NOW.timestamp() + (end - NOW.timestamp()) * i / 400, timezone.utc)
        assert R.status_segment(own, t, other=other) == seg, t
    if until != R.SEGMENT_NEVER:                                        # and not too early: something changes then
        later = datetime.fromtimestamp(until + 1, timezone.utc)
        assert R.status_segment(own, later, other=other) != seg or R.segment_until(own, later, other=other) > until
    if mine is None and there == [(5, {"severity": "blocking"})]:
        assert until == R.SEGMENT_NEVER, "with no age in the words, an ask whose flag stands costs no Pit Board run"
