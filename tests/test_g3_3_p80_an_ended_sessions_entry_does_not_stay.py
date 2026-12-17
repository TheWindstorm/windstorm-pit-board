"""P80 (#162, G3.3): an entry in the lane map for a session that has ended with no open ask on its lane does not stay.

Seen 2026-11-25 on a shared workstation with 0.1.2 at user scope: lanes.json held 373 entries, 282 of them for
sessions that had ended, all nameless session-<id> lanes; nothing removed an entry. P31 keeps a new session that
records no ask from writing one; nothing cleared the entries already written.

What holds now. Whether a session has ended has three answers: yes, no, could not be read; only yes takes anything
out. Two roads to yes. (A) Pit Board's own mark: a session's end hook marks its row "ended" when its lane has a log
(P31 already takes the row out when it has none); a hook of the same session again takes the mark off. (B) Claude
Code's own list of running sessions, the folder `sessions` in its config folder, one `<pid>.json` per running session
(contract C19, a fixture per Claude Code version and platform): yes when the folder was read whole, every file in it
is of the recorded form, and none names the session with a process that is alive and started at the time the file
says; no when one does; could not be read for anything else (no folder, a file not of the form, a platform with no
form recorded, the process table not read, a row seen under another config folder). From that list only the id, the
process number and its start time are read.

When yes, and the lane holds no open ask (an ask answered and not yet done is open; a log that could not be read
whole holds one), the entry goes, and with it the lane's lock and state files when the lane has no log and no other
entry names it; a lane with a log keeps its files. Never taken out: an entry whose lane holds an open ask, an entry
seen in the last hour, an entry that holds lines owed to its agent (untold), the session the write is made for. No
lane log is touched. It is done when the map gains a new entry (a session's first sight), so a hook of a session
already in the map reads nothing more.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

from conftest import IS_ROOT, make_link

import modes
from pitboard import cli, contract, lane as L, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, "tests", "fixtures", "claude_sessions", "2.1.332-linux.json")
LINUX = sys.platform.startswith("linux")
ON_LINUX = pytest.mark.skipif(not LINUX, reason="the only form recorded (C19) is Linux's; elsewhere B reads nothing")
NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root reads a file of mode 000")
NEW = "00000000-0000-4000-8000-0000000000ff"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "home" / ".pitboard"
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_TZ",
              "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    if hasattr(s, "AGAIN_SECONDS"):
        monkeypatch.setattr(s, "AGAIN_SECONDS", 0)
    (tmp_path / "home" / ".claude").mkdir(parents=True)
    yield pb
    modes.chmod_folders(tmp_path / "home", 0o700)


def sessions_dir():
    return os.path.join(os.environ["HOME"], ".claude", "sessions")


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def hook(event, sid, **more):
    obj = dict({"session_id": sid, "hook_event_name": event, "cwd": "/home/user/project",
                "transcript_path": "/home/user/.claude/projects/p/" + sid + ".jsonl"}, **more)
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert (code, err) == (0, ""), (event, code, err)
    return out


def ago(**kw):
    return contract.ts_of(datetime.now(timezone.utc) - timedelta(**kw))


def sid_of(n):
    return "00000000-0000-4000-8000-%012x" % n


def plant(rows):
    """Rows of the map as an older session left them: {sid: lane key or (key, more fields)}; seen two hours ago."""
    s.ensure_home()
    m = {}
    for sid, v in rows.items():
        key, more = (v, {}) if isinstance(v, str) else v
        m[sid] = dict({"lane": key, "lane_name": None, "first_seen": ago(hours=2), "last_seen": ago(hours=2),
                       "reminded": True}, **more)
    s.write_json_atomic(L.map_path(), m)


def files_of(key):
    """The lane's lock and two state files, as an older session left them."""
    out = []
    for p in (s.lock_path(key), s.state_path(key), s.activity_path(key)):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write("{}" if p.endswith(".json") else "")
        out.append(p)
    return out


def ask(key, close=False):
    code, out, err = run("add", "--lane", key, "--title", "Pick the release day", "--suggested", "Monday")
    assert code == 0, (out, err)
    if close:
        code, out, err = run("withdraw", "A1", "--lane", key, "--reason", "not needed")
        assert code == 0, (out, err)


def start_of(pid):
    with open(f"/proc/{pid}/stat") as f:
        return f.read().rsplit(")", 1)[1].split()[19]


def session_file(sid, pid, start, name=None, form=None, key=True):
    """A running session's files as Claude Code 2.1.332 writes them on Linux: `<pid>.json` (the fixture's keys and
    value types) and beside it `<pid>.<64 hex>.key`, a key, here of mode 000 so that a read of it fails (C19)."""
    with open(FIXTURE) as f:
        obj = json.load(f)
    obj.update({"pid": pid, "sessionId": sid, "procStart": start})
    if form:
        form(obj)
    os.makedirs(sessions_dir(), exist_ok=True)
    with open(os.path.join(sessions_dir(), name or f"{pid}.json"), "w") as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))
    if key:
        k = os.path.join(sessions_dir(), f"{pid}.{hashlib.sha256(sid.encode()).hexdigest()}.key")
        with open(k, "w") as f:
            f.write("made up")
        os.chmod(k, 0)


def another_process():
    """The number of a living process that is not the session's, for the case where a session's number now names
    another process: (its number, the process to stop afterwards, or None). P245: a child this test starts, never
    pid 1: a /proc that hides other users' processes (hidepid) does not show this account pid 1."""
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"], stdin=subprocess.DEVNULL)
    return p.pid, p


def a_pid_that_is_gone():
    p = subprocess.Popen([sys.executable, "-c", ""])
    p.wait()
    return p.pid


def keys():
    with open(L.map_path()) as f:
        return set(json.load(f))


def logs():
    folder = os.path.join(s.home(), "lanes")
    out = {}
    for n in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if n.endswith(".jsonl"):
            with open(os.path.join(folder, n), "rb") as f:
                out[n] = hashlib.sha256(f.read()).hexdigest()
    return out


def first_sight():
    """The write that judges the others: a new session's first hook."""
    hook("session-start", NEW, source="startup")


# ---------------------------------------------------------------- B: Claude Code's own list

@ON_LINUX
def test_G3_3_P80_ended_sessions_entries_go_running_ones_stay_and_open_asks_keep_theirs():
    gone_file, killed, reused, ended_open, run_none, run_open, answered = (sid_of(i) for i in range(1, 8))
    plant({gone_file: "session-e1", killed: "session-e2", reused: "session-e3", ended_open: "session-e4",
           run_none: "session-r1", run_open: "session-r2", answered: "session-e5"})
    e1, e2 = files_of("session-e1"), files_of("session-e2")
    ask("session-e3", close=True)                     # a log, every ask closed
    e3 = files_of("session-e3")
    ask("session-e4")
    ask("session-e5")
    code, out, err = run("answer", "A1", "--lane", "session-e5", "--by", "operator", "--answer", "Monday")
    assert code == 0, (out, err)                      # answered, not yet marked done: still open
    ask("session-r2")
    me, dead = os.getpid(), a_pid_that_is_gone()
    session_file(killed, dead, "12345")               # killed: its file stayed, its process is gone
    other, child = another_process()
    try:
        session_file(reused, other, str(int(start_of(other)) + 1))  # its number now names another process
        session_file(run_none, me, start_of(me))
        session_file(run_open, os.getppid(), start_of(os.getppid()))
        before = logs()
        first_sight()
    finally:
        if child is not None:
            child.kill()
            child.wait()
    assert keys() == {ended_open, answered, run_none, run_open, NEW}
    assert not any(os.path.exists(p) for p in e1 + e2), "a lane with no log: its files go with its entry"
    assert all(os.path.exists(p) for p in e3[1:]), "a lane with a log keeps its state files"
    assert logs() == before, "no lane log is touched"


@ON_LINUX
def test_G3_3_P245_where_proc_hides_other_users_processes_the_reused_number_case_still_runs(monkeypatch):
    """P245: on a Linux machine whose /proc hides other users' processes (hidepid=invisible), an account sees only its
    own: pid 1's entry and every other account's are absent. P80's case of a number that now names another process is
    built from a process this account can see, so it runs there as everywhere. Planted: a /proc with pid 1 and every
    process of another account absent; the test above runs through it."""
    def seen(pid):
        if int(pid) == 1:
            return False
        try:
            with open(f"/proc/{pid}/status") as f:
                uid = next(int(line.split()[1]) for line in f if line.startswith("Uid:"))
        except FileNotFoundError:
            return False
        return uid == os.getuid()
    real = start_of

    def hidden(pid):
        if not seen(pid):
            raise FileNotFoundError(2, "No such file or directory", f"/proc/{pid}/stat")
        return real(pid)
    monkeypatch.setitem(globals(), "start_of", hidden)
    test_G3_3_P80_ended_sessions_entries_go_running_ones_stay_and_open_asks_keep_theirs()


@ON_LINUX
def test_G3_3_P80_a_lane_another_sessions_row_names_keeps_its_files():
    ended, running = sid_of(1), sid_of(3)
    plant({ended: "session-e1", running: "session-e1"})
    shared = files_of("session-e1")
    session_file(running, os.getpid(), start_of(os.getpid()))
    first_sight()
    assert keys() == {running, NEW}
    assert all(os.path.exists(p) for p in shared), "the running session's lane lost its files"


@ON_LINUX
@NOT_ROOT
def test_G3_3_P80_the_key_beside_each_session_file_is_passed_over_by_its_name_and_never_opened():
    ended, run_none = sid_of(1), sid_of(3)
    plant({ended: "session-e1", run_none: "session-r1"})
    me = os.getpid()
    session_file(run_none, me, start_of(me))
    os.makedirs(sessions_dir(), exist_ok=True)
    with open(os.path.join(sessions_dir(), f"{a_pid_that_is_gone()}.{'0' * 64}.key"), "w") as f:
        f.write("a key whose session file is already gone")
    first_sight()
    assert keys() == {run_none, NEW}


def key_alone(pid):
    """A key of the recorded shape with no session's file beside it, that nobody may open."""
    os.makedirs(sessions_dir(), exist_ok=True)
    p = os.path.join(sessions_dir(), f"{pid}.{'0' * 64}.key")
    with open(p, "w") as f:
        f.write("a key")
    os.chmod(p, 0)


@ON_LINUX
@NOT_ROOT
def test_G3_3_P80_a_key_of_a_living_process_with_no_session_file_beside_it_takes_nothing_out():
    ended, run_none = sid_of(1), sid_of(3)
    plant({ended: "session-e1", run_none: "session-r1"})
    key_alone(os.getpid())                              # a session Claude Code runs and lists by its key alone
    first_sight()
    assert keys() == {ended, run_none, NEW}


@ON_LINUX
@NOT_ROOT
def test_G3_3_P80_a_living_process_with_its_key_and_its_file_is_judged_as_before_beside_a_gone_ones_key():
    ended, run_none = sid_of(1), sid_of(3)
    plant({ended: "session-e1", run_none: "session-r1"})
    session_file(run_none, os.getpid(), start_of(os.getpid()))
    key_alone(a_pid_that_is_gone())
    first_sight()
    assert keys() == {run_none, NEW}


@ON_LINUX
def test_G3_3_P80_a_lone_key_whose_process_could_not_be_looked_up_takes_nothing_out(monkeypatch):
    ended, run_none = sid_of(1), sid_of(3)
    plant({ended: "session-e1", run_none: "session-r1"})
    me, other = os.getpid(), a_pid_that_is_gone()
    session_file(run_none, me, start_of(me))
    key_alone(other)
    real = L._proc_start

    def unread(pid):
        if int(pid) == other:
            raise PermissionError(13, "Permission denied")
        return real(pid)
    monkeypatch.setattr(L, "_proc_start", unread)
    first_sight()
    assert keys() == {ended, run_none, NEW}


@ON_LINUX
@pytest.mark.parametrize("fault", ["no folder", "not JSON", "no procStart", "procStart not digits",
                                   "pid not a number", "no sessionId", "name not its pid", "another file there",
                                   "a key of another shape", "a link"])
def test_G3_3_P80_a_list_that_could_not_be_read_whole_takes_nothing_out(fault):
    ended, ended_open, run_none = sid_of(1), sid_of(2), sid_of(3)
    plant({ended: "session-e1", ended_open: "session-e4", run_none: "session-r1"})
    ask("session-e4")
    me = os.getpid()
    if fault != "no folder":
        session_file(run_none, me, start_of(me))
        bad = {"not JSON": lambda o: None, "no procStart": lambda o: o.pop("procStart"),
               "procStart not digits": lambda o: o.update(procStart="soon"),
               "pid not a number": lambda o: o.update(pid="4242"), "no sessionId": lambda o: o.pop("sessionId"),
               "name not its pid": lambda o: None, "another file there": lambda o: None,
               "a key of another shape": lambda o: None, "a link": lambda o: None}[fault]
        if fault == "not JSON":
            with open(os.path.join(sessions_dir(), "4242.json"), "w") as f:
                f.write('{"pid": 42')
        elif fault == "a link":                        # to a file of the recorded form, outside the list
            session_file(sid_of(9), 4242, "1", key=False)
            at = os.path.join(sessions_dir(), "4242.json")
            os.rename(at, os.path.join(os.environ["HOME"], "4242.json"))
            make_link(os.path.join(os.environ["HOME"], "4242.json"), at)
        elif fault == "name not its pid":
            session_file(sid_of(9), 4242, "1", name="4243.json")
        elif fault == "another file there":
            with open(os.path.join(sessions_dir(), "notes.txt"), "w") as f:
                f.write("x")
        elif fault == "a key of another shape":
            with open(os.path.join(sessions_dir(), f"{me}.{'A' * 64}.key"), "w") as f:
                f.write("x")
        else:
            session_file(sid_of(9), 4242, "1", form=bad)
    first_sight()
    assert keys() == {ended, ended_open, run_none, NEW}


@ON_LINUX
def test_G3_3_P80_a_process_table_that_could_not_be_read_takes_nothing_out(monkeypatch):
    ended, run_none = sid_of(1), sid_of(3)
    plant({ended: "session-e1", run_none: "session-r1"})
    me = os.getpid()
    session_file(run_none, me, start_of(me))

    def unread(pid):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(L, "_proc_start", unread)
    first_sight()
    assert keys() == {ended, run_none, NEW}


@ON_LINUX
def test_G3_3_P80_an_entry_seen_under_another_config_folder_is_not_judged_by_this_one(monkeypatch, tmp_path):
    here, there = sid_of(1), sid_of(2)
    plant({here: "session-e1", there: ("session-e2", {"claude_config": str(tmp_path / "other-config")})})
    os.makedirs(sessions_dir())
    first_sight()
    assert keys() == {there, NEW}


@ON_LINUX
def test_G3_3_P80_a_session_under_its_own_config_folder_records_it_and_is_judged_by_that_folder(monkeypatch,
                                                                                                tmp_path):
    other = tmp_path / "other-config"
    (other / "sessions").mkdir(parents=True)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    hook("session-start", sid_of(5), source="startup")
    with open(L.map_path()) as f:
        assert json.load(f)[sid_of(5)]["claude_config"] == os.path.abspath(str(other))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    hook("session-start", sid_of(6), source="startup")
    assert sid_of(5) in keys(), "seen a moment ago: the hour's floor"


@ON_LINUX
def test_G3_3_P80_the_hours_floor_the_untold_lines_and_the_session_itself_keep_their_entries():
    young, old, owed = sid_of(1), sid_of(2), sid_of(3)
    plant({old: "session-e2", owed: ("session-e3", {"untold": ["A1 was answered: Monday"]})})
    with open(L.map_path()) as f:
        m = json.load(f)
    m[young] = {"lane": "session-e1", "lane_name": None, "first_seen": ago(minutes=59), "last_seen": ago(minutes=59),
                "reminded": True}
    s.write_json_atomic(L.map_path(), m)
    os.makedirs(sessions_dir())
    first_sight()
    assert keys() == {young, owed, NEW}, "the new session has no file either, and stays"


@ON_LINUX
def test_G3_3_P80_a_hook_of_a_session_already_in_the_map_judges_nothing():
    ended, mine = sid_of(1), sid_of(2)
    plant({ended: "session-e1", mine: "session-m1"})
    session_file(mine, os.getpid(), start_of(os.getpid()))
    hook("user-prompt-submit", mine, prompt="go on", permission_mode="default")
    assert keys() == {ended, mine}
    hook("session-start", mine, source="resume")          # this one writes its own row in the map
    assert keys() == {ended, mine}
    first_sight()
    assert keys() == {mine, NEW}


@pytest.mark.skipif(LINUX, reason="on Linux the recorded form is read")
def test_G3_3_P80_where_no_form_is_recorded_the_list_is_not_read_and_nothing_goes():
    ended = sid_of(1)
    plant({ended: "session-e1"})
    os.makedirs(sessions_dir())
    first_sight()
    assert keys() == {ended, NEW}


# ---------------------------------------------------------------- A: Pit Board's own mark

def test_G3_3_P80_a_session_that_ended_with_a_log_is_marked_and_goes_once_its_asks_are_closed():
    a = sid_of(7)
    hook("session-start", a, source="startup", session_title="Release Desk")
    ask("release-desk")
    hook("session-end", a, reason="other")
    with open(L.map_path()) as f:
        assert "ended" in json.load(f)[a], "the end is written into the row"
    first_sight()
    assert a in keys(), "an open ask keeps the entry"
    code, out, err = run("withdraw", "A1", "--lane", "release-desk", "--reason", "not needed")
    assert code == 0, (out, err)
    before = logs()
    hook("session-start", sid_of(8), source="startup")
    assert a not in keys()
    assert logs() == before and os.path.exists(s.log_path("release-desk")), "the lane keeps its log"


def test_G3_3_P80_a_session_that_comes_back_loses_its_mark():
    a = sid_of(7)
    hook("session-start", a, source="startup", session_title="Release Desk")
    ask("release-desk", close=True)
    hook("session-end", a, reason="other")
    hook("session-start", a, source="resume", session_title="Release Desk")
    with open(L.map_path()) as f:
        assert "ended" not in json.load(f)[a]
    first_sight()
    assert a in keys()


@pytest.mark.parametrize("how", ["no permission", "a folder in its place"])
def test_G3_3_P80_a_lane_log_that_could_not_be_read_keeps_the_entry(how, win):
    """No permission: mode 000 on Linux and macOS; on Windows, which gives a file no mode, a deny of reading its data
    (conftest WinWorld.shut_file: the log is opened). A folder in its place: on every system."""
    if how == "no permission" and IS_ROOT:
        pytest.skip("root reads a file of mode 000")
    a = sid_of(7)
    hook("session-start", a, source="startup", session_title="Release Desk")
    ask("release-desk", close=True)
    hook("session-end", a, reason="other")
    log = s.log_path("release-desk")
    if how == "a folder in its place":
        os.remove(log)
        os.mkdir(log)
    elif win is not None:
        win.shut_file(log)
    else:
        os.chmod(log, 0)
    try:
        first_sight()
    finally:
        if win is not None:
            win.reopen()
        elif how == "no permission":
            os.chmod(log, 0o600)
    assert a in keys()


def test_G3_3_P80_a_log_with_a_line_that_could_not_be_read_keeps_the_entry():
    a = sid_of(7)
    hook("session-start", a, source="startup", session_title="Release Desk")
    ask("release-desk", close=True)
    hook("session-end", a, reason="other")
    with open(s.log_path("release-desk"), "a") as f:
        f.write("not an event\n")
    first_sight()
    assert a in keys()


# ---------------------------------------------------------------- the README

def test_G3_3_P80_the_readme_says_when_an_entry_goes():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = " ".join(f.read().split())
    for words in ("A session that ends without recording an ask takes its row and those files with it at its end.",
                  "A session whose lane has asks keeps its row until it has ended and no ask on its lane is open (an "
                  "answered ask not yet marked done is still open); the row then goes the next time a new session "
                  "starts, and the lane's log and files stay.",
                  "A row whose session's end cannot be read stays."):
        assert words in text, f"the README does not say: {words}"
