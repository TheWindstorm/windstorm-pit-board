"""P31 (G3.3): a session that starts and ends without recording an ask leaves nothing of its own behind.

Seen 2026-11-24 with the plugin at user scope on a shared workstation: eighteen headless or harness sessions in an
hour and a half, none with an ask, each left a row in `lanes.json`, an empty `lanes/<key>.lock`, and
`state/<key>.json` and `state/<key>.activity`; nothing removed them. Seen again 2026-11-26 in made homes on the code
before this test, and on Claude Code 2.1.332 in a stock guest: a headless session (`claude -p`) fires SessionStart,
UserPromptSubmit and SessionEnd, from a plugin's hooks as from the settings', also when it is ended by a TERM
signal; Claude Code waits for the session-end hook.

What holds now: Pit Board has a hook for the session's end. A session whose lane holds no log (no ask was ever
recorded on it) has its row taken out of the lane map, and with it the lane's lock file and its two state files,
unless another session's row names the same lane. The session's kept status-line segment goes in every case. A lane
with a log keeps all it has, as before, and so does everything when the lane's log or the lane map could not be
read: only "not there" takes anything out. A session end for a session Pit Board holds no row for writes nothing at
all. The hook log, the lane map itself and the map's lock are the home's and stay.

A test that needs a file its own account cannot read is skipped for root.
"""
import hashlib
import io
import json
import os
import threading
import time

import pytest

from conftest import IS_ROOT, unreadable, make_link

import modes
from pitboard import cli, lane as L, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = "00000000-0000-4000-8000-0000000000a1"
B = "00000000-0000-4000-8000-0000000000b2"
NAME, KEY, NAMELESS = "API Server", "api-server", "session-00000000"
NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root reads a file of mode 000")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "home" / ".pitboard"
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_TZ"):
        monkeypatch.delenv(k, raising=False)
    if hasattr(s, "AGAIN_SECONDS"):
        monkeypatch.setattr(s, "AGAIN_SECONDS", 0)
    yield pb
    modes.chmod_folders(tmp_path / "home", 0o700)         # the test's own folders: pytest can clear them (P79)


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def hook(event, sid, name=None, **more):
    """One hook run as Claude Code makes it. Returns what it printed, which is asserted to be all it did wrong: exit
    0 and nothing on the error stream, always."""
    obj = dict({"session_id": sid, "hook_event_name": event, "cwd": "/home/user/project",
                "transcript_path": "/home/user/.claude/projects/p/" + sid + ".jsonl"}, **more)
    if name:
        obj["session_title"] = name
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert (code, err) == (0, ""), (event, code, err)
    return out


def live(sid, name=None):
    """A session as a headless run is: it starts, takes one prompt, stops."""
    hook("session-start", sid, name, source="startup")
    hook("user-prompt-submit", sid, name, prompt="say ok", permission_mode="default")
    hook("stop", sid, name)


def end(sid, name=None, reason="other"):
    return hook("session-end", sid, name, reason=reason)


def add(sid, title="Go?"):
    os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    try:
        code, out, err = run("add", "--title", title, "--suggested", "yes")
    finally:
        del os.environ["CLAUDE_CODE_SESSION_ID"]
    assert code == 0, (out, err)


def listing(home, logs=False):
    """Every file under the home with its bytes' sum, the hook log left out (it is the record and stays). Each path
    with "/" between its parts, on every system, as the tests write them."""
    got = {}
    for d, _, files in os.walk(home):
        for n in files:
            p = os.path.join(d, n)
            rel = os.path.relpath(p, home).replace(os.sep, "/")
            if rel.split("/")[0] == "logs" and not logs:
                continue
            try:
                with open(p, "rb") as f:
                    got[rel] = hashlib.sha256(f.read()).hexdigest()[:12]
            except OSError as e:
                got[rel] = type(e).__name__
    return got


def own(home, key, sid):
    """What is the session's own, still there: its row, its lane's lock and state files, its kept segment."""
    left = []
    try:
        if sid in json.loads((home / "lanes.json").read_text()):
            left.append("its row in the lane map")
    except OSError:
        pass
    for rel in (f"lanes/{key}.lock", f"state/{key}.json", f"state/{key}.activity", f"state/{sid}.seg"):
        if os.path.lexists(home / rel):
            left.append(rel)
    return left


def log_tail(home):
    p = home / "logs" / "pitboard.log"
    return p.read_text().splitlines()[-1].split(" ", 1)[1].rsplit(" v=", 1)[0] if p.exists() else ""   # time and version off


def segment(home, sid, first=None):
    (home / "state").mkdir(parents=True, exist_ok=True)
    (home / "state" / (sid + ".seg")).write_text((first or f"{cli.SEG_MARK} {cli.__version__} 0 0 0 0") + "\nname\nline\n")


@pytest.mark.parametrize("name,key", [(None, NAMELESS), (NAME, KEY)], ids=["nameless", "named"])
def test_G3_3_P31_a_session_that_records_nothing_leaves_nothing_of_its_own(home, name, key):
    live(A, name)
    segment(home, A)
    before = own(home, key, A)
    assert len(before) == 5, before                       # the world is whole: all five were written
    out = end(A, name)
    faults = [f"left behind: {x}" for x in own(home, key, A)]
    if out != "":
        faults.append(f"the hook printed {out!r}")
    left = sorted(listing(home))
    if [x for x in left if x not in ("lanes.json", "lanes.json.lock") and x.split("/")[0] in ("lanes", "state")]:
        faults.append(f"in lanes/ or state/ still: {left}")
    try:
        if json.loads((home / "lanes.json").read_text()) != {}:
            faults.append("the lane map is not empty")
    except (OSError, ValueError) as e:
        faults.append(f"the lane map: {type(e).__name__}")
    want = f"session-end {key} reason=other no ask recorded: row out, 3 file(s) out sid=00000000"
    if log_tail(home) != want:
        faults.append(f"the log's line: {log_tail(home)!r}, wanted {want!r}")
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:     # the README says what a session writes, and
        text = " ".join(f.read().split())                                  # when each piece goes
    for words in ("Each session with a person in it has a row in `lanes.json` in Pit Board's home; a lane with no asks also has "
                  "a lock file and two small state files.", "A session that ends in a lane with no asks takes its row with it "
                  "at its end, and those files too unless another session has the same lane.", "the row then goes the next time a new session starts, and the lane's log "
                  "and files stay.", "it shows what Pit Board kept for that session in its home's `state` folder (two "
                  "small files per session,", "a file goes at the session's end, after a week or when a new version runs"):
        if words not in text:
            faults.append(f"the README does not say: {words}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


@pytest.mark.parametrize("name,key", [(None, NAMELESS), (NAME, KEY)], ids=["nameless", "named"])
@pytest.mark.parametrize("answered", [False, True], ids=["open", "answered"])
def test_G3_3_P31_a_session_that_recorded_an_ask_keeps_its_lane_as_before(home, name, key, answered):
    live(A, name)
    add(A)
    if answered:
        assert run("answer", "A1", "--lane", key, "--by", "operator", "--answer", "yes")[0] == 0
    segment(home, A)
    before, row = listing(home), json.loads((home / "lanes.json").read_text())[A]
    out = end(A, name)
    after = listing(home)
    faults = []
    gone = sorted(k for k in before if k not in after)
    if gone != [f"state/{A}.seg"]:                        # the session's own kept segment, and nothing else
        faults.append(f"gone: {gone}")
    changed = sorted(k for k in after if before.get(k) != after[k])
    if changed != ["lanes.json"]:                         # P80: the session's row is marked ended, and only that
        faults.append(f"changed or new: {changed}")
    marked = json.loads((home / "lanes.json").read_text())[A]
    if set(marked) - set(row) != {"ended"} or {k: marked[k] for k in row} != row:
        faults.append(f"the row: {sorted(marked)}")
    if out != "":
        faults.append(f"the hook printed {out!r}")
    want = f"session-end {key} reason=other lane kept (it has a log) sid=00000000"
    if log_tail(home) != want:
        faults.append(f"the log's line: {log_tail(home)!r}, wanted {want!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G3_3_P31_two_sessions_of_one_lane_the_lanes_files_go_with_the_last(home):
    live(A, NAME)
    live(B, NAME)
    end(A, NAME)
    faults = []
    m = json.loads((home / "lanes.json").read_text())
    if sorted(m) != [B]:
        faults.append(f"after the first end the map holds {sorted(m)}")
    still = own(home, KEY, B)
    if still != ["its row in the lane map", f"lanes/{KEY}.lock", f"state/{KEY}.json", f"state/{KEY}.activity"]:
        faults.append(f"after the first end the other session has: {still}")
    want = f"session-end {KEY} reason=other no ask recorded: row out, the lane's files stay (another session's too) sid=00000000"
    if log_tail(home) != want:
        faults.append(f"the log's line: {log_tail(home)!r}, wanted {want!r}")
    end(B, NAME)
    if own(home, KEY, B):
        faults.append(f"after the last end: {own(home, KEY, B)}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G3_3_P31_another_sessions_things_are_never_taken(home):
    live(A)                                               # nameless, no ask: ends
    live(B, NAME)                                         # named, no ask: still running
    before = {k: v for k, v in listing(home).items() if KEY in k}
    end(A)
    after = {k: v for k, v in listing(home).items() if KEY in k}
    m = json.loads((home / "lanes.json").read_text())
    assert before == after and sorted(m) == [B] and m[B]["lane"] == KEY and m[B].get("reminded") is True, (before, after, m)


@NOT_ROOT
@pytest.mark.parametrize("world", ["the lanes folder cannot be read", "the lane map is not JSON", "the lane map cannot be opened"])
def test_G3_3_P31_what_could_not_be_read_takes_nothing_out(home, world):
    """The product's own words for what it could not read are the test's: a world that was not made cannot pass."""
    if world == "the lanes folder cannot be read" and os.name == "nt":
        pytest.skip("not read on Windows: there a program opens a file by its full path in a folder it may not list "
                    "(every account bypasses the traverse check), so a lanes folder that cannot be listed is no such "
                    "world for the hook")
    live(A, NAME)
    segment(home, A)
    if world == "the lane map is not JSON":
        (home / "lanes.json").write_text('{"cut sho')
        want = "session-end - nothing taken out: the lane map could not be read (not JSON)"
    before = listing(home)                                # read while everything can still be read
    give_back = lambda: None                              # noqa: E731
    if world == "the lanes folder cannot be read":
        give_back = unreadable(home / "lanes")            # mode 000
        want = f"session-end {KEY} reason=other nothing taken out: the lane's log could not be read (PermissionError) sid=00000000"
    elif world == "the lane map cannot be opened":
        give_back = unreadable(home / "lanes.json")       # mode 000; on Windows a deny entry on reading its data
        want = "session-end - nothing taken out: the lane map could not be read (PermissionError)"
    out = end(A, NAME)
    give_back()
    after = listing(home)
    faults = []
    if {k: v for k, v in before.items() if not k.endswith(".seg")} != {k: v for k, v in after.items() if not k.endswith(".seg")}:
        faults.append(f"changed: {sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))}")
    if world != "the lane map is not JSON" and A not in json.loads((home / "lanes.json").read_text()):
        faults.append("the row is out of the map")
    if out != "":
        faults.append(f"the hook printed {out!r}")
    if log_tail(home) != want:
        faults.append(f"the log's line: {log_tail(home)!r}, wanted {want!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G3_3_P31_a_lane_in_use_at_that_moment_keeps_everything(home):
    live(A, NAME)
    before = listing(home)
    with s.LaneLock(KEY, timeout=0):                      # another program holds the lane just then
        t0 = time.monotonic()
        end(A, NAME)
        assert time.monotonic() - t0 < 2                  # one try: the session's end never waits for the lane
    after = listing(home)
    want = f"session-end {KEY} reason=other nothing taken out: the lane is in use sid=00000000"
    assert before == after and log_tail(home) == want, (sorted(set(before) ^ set(after)), log_tail(home))
    end(A, NAME)                                          # and a later end (a resumed session's) takes it out
    assert own(home, KEY, A) == []


def test_G3_3_P31_an_ask_recorded_at_that_very_moment_keeps_the_lane(home, monkeypatch):
    """The lane's log is looked for once more with the lane's lock held: an `add` that came between is never lost."""
    live(A, NAME)
    answers = iter([False, True])
    monkeypatch.setattr(s, "log_there", lambda key: next(answers), raising=False)
    end(A, NAME)
    want = f"session-end {KEY} reason=other lane kept (it has a log) sid=00000000"
    assert own(home, KEY, A)[:2] == ["its row in the lane map", f"lanes/{KEY}.lock"] and log_tail(home) == want, (
        own(home, KEY, A), log_tail(home))


def test_G3_3_P31_the_log_says_how_many_files_went(home):
    hook("session-start", A, NAME, source="startup")      # it started and ended: no prompt, so no activity file
    end(A, NAME)
    want = f"session-end {KEY} reason=other no ask recorded: row out, 2 file(s) out sid=00000000"
    assert own(home, KEY, A) == [] and log_tail(home) == want, (own(home, KEY, A), log_tail(home))


def test_G3_3_P31_a_row_that_names_no_lane_is_left_as_it_is(home):
    live(B, NAME)
    m = json.loads((home / "lanes.json").read_text())
    m[A] = {"lane_name": NAME}                            # as another hand could leave it: no lane in the row
    m["not-a-session"] = "not a row"
    (home / "lanes.json").write_text(json.dumps(m))
    before = listing(home, logs=True)
    assert end(A, NAME) == "" and listing(home, logs=True) == before     # nothing taken out, no log line
    end(B, NAME)                                          # and such rows never keep another lane's files
    m = json.loads((home / "lanes.json").read_text())
    assert own(home, KEY, B) == [] and sorted(m) == [A, "not-a-session"], (own(home, KEY, B), sorted(m))


def test_G3_3_P31_an_end_for_a_session_with_no_row_writes_nothing(home, tmp_path):
    assert end(A) == "" and not os.path.lexists(home), sorted(listing(home, logs=True))    # not even the home
    live(B, NAME)
    before = listing(home, logs=True)
    assert end(A) == "" and end("", None) == ""
    assert listing(home, logs=True) == before             # no file, no log line
    code, out, err = run("hook", "session-end", stdin="not json")     # an input that is no JSON: as every hook, one
    assert (code, out, err) == (0, "", "") and listing(home) == listing(home) == {     # error line in the log, no more
        k: v for k, v in before.items() if not k.startswith("logs")}
    assert log_tail(home) == "session-end - error JSONDecodeError"


def test_G3_3_P31_only_a_segment_of_pit_boards_own_goes(home):
    live(A, NAME)
    segment(home, A, first="mine, not Pit Board's")
    end(A, NAME)
    assert (home / "state" / (A + ".seg")).exists()
    live(B, NAME)
    (home / "state" / "elsewhere").write_text(f"{cli.SEG_MARK} {cli.__version__} 0 0 0 0\nname\n")
    make_link(home / "state" / "elsewhere", home / "state" / (B + ".seg"))     # a link, though its target reads as ours
    end(B, NAME)
    assert os.path.islink(home / "state" / (B + ".seg")) and (home / "state" / "elsewhere").exists()
    bad = "../../outside"                                  # an id that is no file name is never made a path
    (home.parent / "outside.seg").write_text(f"{cli.SEG_MARK} x\n")
    hook("session-end", bad, None, reason="other")
    assert (home.parent / "outside.seg").exists()


def test_G3_3_P31_a_session_that_comes_back_gets_its_row_and_its_reminder_again(home):
    live(A, NAME)
    end(A, NAME, reason="clear")
    assert log_tail(home).startswith(f"session-end {KEY} reason=clear no ask recorded: row out")
    out = hook("session-start", A, NAME, source="resume")
    text = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    m = json.loads((home / "lanes.json").read_text())
    assert f"(key {KEY})" in text and m[A]["lane"] == KEY and m[A]["reminded"] is True


def test_G3_3_P31_a_reason_never_breaks_the_logs_line(home):
    live(A, NAME)
    end(A, NAME, reason="x y\nz" + "q" * 60)
    line = log_tail(home)
    assert line.startswith(f"session-end {KEY} reason=x_y_z" + "q" * 15 + " no ask recorded") and "\n" not in line, line
    live(B, NAME)
    hook("session-end", B, NAME)                          # no reason at all
    assert log_tail(home).startswith(f"session-end {KEY} reason=None no ask recorded"), log_tail(home)


def test_G3_3_P31_the_hook_is_wired_for_the_sessions_end(home):
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        h = json.load(f)["hooks"]
    assert "SessionEnd" in h, sorted(h)
    (entry,) = h["SessionEnd"]
    (cmd,) = entry["hooks"]
    assert "matcher" not in entry and cmd["type"] == "command" and cmd["timeout"] == 30
    assert cmd["command"] == h["Stop"][0]["hooks"][0]["command"].replace("hook stop;", "hook session-end;")
    with open(os.path.join(ROOT, "hooks", "generation.json"), encoding="utf-8") as f:
        assert json.load(f) >= 2                          # a new event: sessions that run are told to reload (G21.6)
    with open(os.path.join(ROOT, "tests", "fixtures", "hooks", "session-end", "clear.json"), encoding="utf-8") as f:
        fixture = f.read()                                # Claude Code's own bytes for the event, captured
    live("00000000-0000-4000-8000-000000000001", NAME)
    assert run("hook", "session-end", stdin=fixture) == (0, "", "")
    assert log_tail(home).startswith(f"session-end {KEY} reason=clear no ask recorded")


@pytest.mark.parametrize("again", [False, True], ids=["taken away", "taken away and made again"])
def test_G3_3_P31_a_lock_file_taken_away_never_leaves_two_holders(home, again):
    """The lane's lock file goes with the session. A program that was waiting for that lock must end up holding the
    file that is at the path, not the one that was taken away, or two programs could each believe they hold the lane.
    P223: on Windows the lock file goes only after the lock is let go, and Windows removes no file a program has open.
    There a session's end, while another program has the lane's lock file open, counts in its log only what went and
    says the lock file stays; the file stays at the path, and a program that waits then locks that same file."""
    if os.name == "nt":
        if again:
            pytest.skip("on Windows a lock file that a program has open cannot be taken away, so it is never made "
                        "again under a program that waits; the case that is left is the other one")
        live(A, NAME)                                     # a session of the lane, no ask recorded
        path = s.lock_path(KEY)
        held = open(path, "rb")                           # a program that opened the lane's lock file to wait
        try:
            assert end(A, NAME) == ""
            assert log_tail(home) == (f"session-end {KEY} reason=other no ask recorded: row out, 2 file(s) out; the lock "
                                      "file stays (PermissionError: another program may have it open) sid=00000000")
            assert os.path.exists(path) and A not in json.loads((home / "lanes.json").read_text())
            lk = s.LaneLock(KEY, timeout=5).__enter__()
            try:
                assert os.fstat(lk.fd).st_ino == os.stat(path).st_ino
            finally:
                lk.__exit__(None, None, None)
        finally:
            held.close()
        return
    os.makedirs(home / "lanes")
    path = s.lock_path(KEY)
    first = s.LaneLock(KEY, timeout=0).__enter__()
    got = {}

    def waiter():
        try:
            lk = s.LaneLock(KEY, timeout=5).__enter__()
            got["ino"] = os.fstat(lk.fd).st_ino
            got["at_path"] = os.stat(path).st_ino if os.path.exists(path) else None
            lk.__exit__(None, None, None)
        except Exception as e:  # noqa: BLE001
            got["error"] = type(e).__name__

    t = threading.Thread(target=waiter)
    t.start()
    time.sleep(0.15)                                      # the waiter has opened the file and waits
    os.unlink(path)
    if again:                                             # another program made the file again in the meantime
        with open(path, "w"):
            pass
    first.__exit__(None, None, None)
    t.join(10)
    assert not t.is_alive() and "error" not in got and got.get("ino") == got.get("at_path") is not None, got


def test_G3_3_P31_control_a_running_session_keeps_what_it_wrote(home):
    live(A, NAME)
    assert own(home, KEY, A) == ["its row in the lane map", f"lanes/{KEY}.lock", f"state/{KEY}.json", f"state/{KEY}.activity"]
    hook("stop", A, NAME)
    hook("cwd-changed", A, NAME)
    assert own(home, KEY, A) == ["its row in the lane map", f"lanes/{KEY}.lock", f"state/{KEY}.json", f"state/{KEY}.activity"]
