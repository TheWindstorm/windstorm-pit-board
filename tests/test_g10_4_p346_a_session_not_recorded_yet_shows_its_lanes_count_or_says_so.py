"""P346 (G10.4): the status line of a session the lane map does not hold yet shows its lane's count, or a word, never
an empty line.

Seen 2026-12-22: Claude Code starts a new session's status line and its session-start hook together. Where the status
line read the lane map first, it printed nothing with exit 0, and nothing drew it again until the first turn.

What holds now:
- It takes the lane from the session's name by the function the hook itself uses (lane.lane_of), in either order.
- It writes nothing for such a session: no row, no lane file, no page, no kept segment.
- A name that fits no lane, or more than one, and a session with no name, get one sentence; never another lane's count.
"""
import io
import json
import os
import re
import subprocess
import sys

import pytest

from pitboard import cli, hooks, lane as L, page, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID, OTHER = "00000000-0000-4000-8000-000000000346", "00000000-0000-4000-8000-000000000347"
NAME, KEY = "Web Shop", "web-shop"
WORDS = "Pit Board: this session is not recorded yet"
COUNT = "🔴 RED 2 asks (word) · oldest "


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR", "TMUX_PANE", "COLUMNS",
              "PITBOARD_LAUNCH_NS", "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME", "PITBOARD_HUB_URL",
              "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_PID"):      # P201: a person's session
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    add(KEY, "Merge now?", "Ship it?")
    add("api-server", "Another lane's?")
    return pb


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert err.getvalue() == "", err.getvalue()
    return code, out.getvalue()


def add(key, *titles):
    for t in titles:
        assert run("add", "--lane", key, "--title", t, "--suggested", "yes", "--severity", "blocking")[0] == 0


def given(name=NAME, sid=SID):
    return json.dumps(dict({"session_id": sid, "cwd": "/home/user/project"}, **({} if name is None else
                                                                               {"session_name": name})))


def line(name=NAME, *argv, sid=SID):
    return run("status", *argv, stdin=given(name, sid))


def start(name=NAME, sid=SID):
    inp = {"session_id": sid, "hook_event_name": "SessionStart", "source": "startup", "cwd": "/home/user/project"}
    return json.dumps(dict(inp, **({} if name is None else {"session_title": name})))


def rows(**by_sid):
    store.write_json_atomic(L.map_path(), {
        sid: {"lane": key, "lane_name": name, "first_seen": "2026-12-20T11:21:48Z", "last_seen": "2026-12-20T11:21:48Z",
              "reminded": True} for sid, (key, name) in by_sid.items()})


def files(root):
    got = {}
    for folder, _, names in os.walk(root):
        got[folder] = None
        for n in names:
            p = os.path.join(folder, n)
            with open(p, "rb") as f:
                got[p] = (os.stat(p).st_mtime_ns, f.read())
    return got


def begin(what, stdin):
    """One command as Claude Code starts it, in a process of its own; its input is given and closed at once."""
    p = subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), *what],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    p.stdin.write(stdin.encode("utf-8"))
    p.stdin.close()
    p.stdin = None
    return p


def end(p):
    out, err = p.communicate(timeout=60)
    assert p.returncode == 0, (p.returncode, out, err)
    return out.decode("utf-8")


# ------------------------------------------------------------------ the two together

@pytest.mark.parametrize("first", ["the status line", "the hook"])
@pytest.mark.parametrize("together", [True, False], ids=["at once", "one after the other"])
def test_G10_4_P346_a_new_sessions_status_line_shows_its_lanes_count_whichever_comes_first(first, together):
    """Two processes, as Claude Code starts them. At once: whoever wins, the count is the same. One after the other:
    each order for certain."""
    what = {"the status line": (["status"], given()), "the hook": (["hook", "session-start"], start())}
    order = [first] + [w for w in what if w != first]
    if together:
        began = {w: begin(*what[w]) for w in order}
        said = {w: end(p) for w, p in began.items()}
    else:
        said = {w: end(begin(*what[w])) for w in order}
    assert said["the status line"].find(COUNT) != -1, said["the status line"]
    assert f"(key {KEY})" in said["the hook"], said["the hook"]
    assert L.read_map()[SID]["lane"] == KEY


def test_G10_4_P346_while_the_hook_holds_the_maps_lock_the_status_line_shows_the_count(monkeypatch):
    """Inside the hook's own write of the map, before the row is there."""
    real, said = store.write_json_atomic, []

    def write(path, obj):
        if path == L.map_path() and not said:
            assert SID in obj and SID not in L.read_map()
            said.append(line())
        return real(path, obj)
    monkeypatch.setattr(store, "write_json_atomic", write)
    assert hooks.session_start(json.loads(start()), store.config())
    assert len(said) == 1 and said[0][0] == 0 and COUNT in said[0][1], said


NAMES = [NAME, "  Web Shop ", "WEB--shop!", "Nobody Yet", "é", "", "x" * 90, None]


@pytest.mark.parametrize("name", NAMES)
def test_G10_4_P346_the_status_line_never_names_another_lane_than_the_hook_then_records(home, name):
    before = line(name)[1]
    hooks.session_start(json.loads(start(name)), store.config())
    key = L.read_map()[SID]["lane"]
    assert before == WORDS if key != KEY else COUNT in before, (key, before)


def test_G10_4_P346_the_hook_and_the_status_line_ask_one_function(monkeypatch):
    """Not two copies: with that one function answering another key, both follow it."""
    monkeypatch.setattr(L, "lane_of", lambda m, sid, name=None: (None, "api-server"))
    assert "1 ask" in line()[1]
    hooks.session_start(json.loads(start()), store.config())
    assert L.read_map()[SID]["lane"] == "api-server"


# ------------------------------------------------------------------ it writes nothing

@pytest.mark.parametrize("name", [NAME, "Nobody Yet", None])
def test_G10_4_P346_it_writes_nothing_for_such_a_session(home, monkeypatch, name):
    """With all a kept segment needs from the wrapper, a lane whose state file is gone, and a page that is behind."""
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", name or "")
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", "1")
    monkeypatch.delenv("NO_COLOR")
    os.unlink(store.state_path(KEY))
    os.unlink(store.lock_path(KEY))
    assert page.written() is not None
    os.utime(page.path(), (1, 1))
    before = files(home)
    code, out = line(name)
    shown = re.sub("\x1b(\\]8;;[^\x07]*\x07|\\[[0-9;]*m)", "", out)
    assert code == 0 and (shown.startswith("🔴 2 asks") if name == NAME else out == WORDS), out
    assert "\x1b]8;;" not in out                         # no link to a page known to be behind
    assert files(home) == before


def test_G10_4_P346_the_count_is_a_link_where_the_page_is_up_to_date(monkeypatch):
    monkeypatch.delenv("NO_COLOR")
    assert not page.behind()
    assert page.url() in line()[1]


def test_G10_4_P346_with_no_home_at_all_it_says_so_and_makes_none(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "none"))
    assert line() == (0, WORDS)
    assert not (tmp_path / "none").exists()


# ------------------------------------------------------------------ no lane, or more than one

def test_G10_4_P346_a_name_that_fits_two_lanes_gets_the_words(home):
    """A session renamed after it recorded keeps its first lane (P299): the name then stands at two lanes."""
    rows(**{OTHER: ("api-server", NAME)})
    assert line() == (0, WORDS)
    rows(**{OTHER: (KEY, NAME)})                         # the same lane twice is one lane
    assert COUNT in line()[1]


def test_G10_4_P346_a_lane_only_its_old_sessions_name_gives_is_never_shown(home):
    rows(**{OTHER: ("api-server", "Renamed Since")})
    assert line("Renamed Since") == (0, WORDS)


def test_G10_4_P346_another_sessions_id_in_the_environment_never_lends_its_lane(monkeypatch):
    rows(**{OTHER: ("api-server", "API Server")})
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", OTHER)
    assert COUNT in line()[1]
    assert line("Nobody Yet") == (0, WORDS)
    monkeypatch.setenv("PITBOARD_LANE", KEY)             # nor does it come before the variable
    assert COUNT in line("Nobody Yet")[1]


def test_G10_4_P346_the_json_form_says_it_too():
    code, out = line("Nobody Yet", "--json")
    got = json.loads(out)
    assert code == 0 and got["ok"] is False and got["asks"] is None and got["ids"] is None, got
    assert got["message"] == WORDS, got
    got = json.loads(line(NAME, "--json")[1])
    assert got["ok"] is True and got["ids"] == ["A1", "A2"], got


def test_G10_4_P346_a_lane_found_with_nothing_open_prints_what_a_recorded_session_prints():
    for a in ("A1", "A2"):
        assert run("done", a, "--lane", KEY)[0] == 0
    before = line()
    hooks.session_start(json.loads(start()), store.config())
    assert before == line() == (0, "")


# ------------------------------------------------------------------ what stays

def test_G10_4_P346_the_flag_and_the_variable_still_name_the_lane(monkeypatch):
    assert "1 ask" in line(NAME, "--lane", "api-server")[1]
    assert line(NAME, "--lane", "web-shopp") == (0, "Pit Board: no lane web-shopp on this computer")
    monkeypatch.setenv("PITBOARD_LANE", "api-server")
    assert "1 ask" in line()[1]
    monkeypatch.setenv("PITBOARD_LANE", "web-shopp")
    assert line() == (0, "Pit Board: no lane web-shopp on this computer")
    monkeypatch.setenv("PITBOARD_LANE", "Not A Key")     # a value that is no key names no lane
    assert line() == (0, WORDS)


@pytest.mark.parametrize("stdin", ["", "{}", "[1]", '{"session_id": 7}', '{"session_id": ""}'])
def test_G10_4_P346_with_no_session_in_the_input_it_prints_nothing_as_before(stdin):
    assert run("status", stdin=stdin) == (0, "")


def test_G10_4_P346_a_map_or_a_log_that_could_not_be_read_is_said_as_that(monkeypatch):
    with open(L.map_path(), "w", encoding="utf-8") as f:
        f.write('{"cut')
    assert line()[1].startswith("Pit Board could not read its asks (lane map: not JSON)")
    os.unlink(L.map_path())

    def refuse(key):
        raise store.Unread("lane's log", store.log_path(key), "planted")
    monkeypatch.setattr(store, "log_there", refuse)
    assert line()[1].startswith("Pit Board could not read its asks (lane's log: planted)")


def test_G10_4_P346_a_recorded_session_goes_by_its_row_whatever_its_name():
    rows(**{SID: ("api-server", NAME)})
    assert "1 ask" in line()[1]
