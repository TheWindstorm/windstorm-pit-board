"""P337 (G3.4): a lane key given by --lane or PITBOARD_LANE that this computer does not know is never read as a lane
with no asks. Seen 2026-12-20: one letter too many made `pitboard board` say "nothing waits on you" and `list` and
`export` print nothing, each with exit 0, beside a lane with an open ask; the ask's commands said that the ask was not
found (exit 4), and most of them left a lock file named after the wrong key.

Known means a log, or a session in the lane map that has the key. What could not be looked up is said as that, never as
no such lane. `add` with a new key still makes the lane.
"""
import argparse
import io
import json
import os

import pytest

from pitboard import cli, lane, store

KEY, WRONG = "web-shop", "web-shopp"
SID = "00000000-0000-4000-8000-000000000337"
# Every command that takes a lane, add apart, in a form that works on the lane that is there.
TAKES_A_LANE = {
    "board": ["board"], "board --all": ["board", "--all"], "list": ["list"], "list --all": ["list", "--all"],
    "export": ["export"], "export csv": ["export", "--format", "csv"], "lane": ["lane"], "show": ["show", "A1"],
    "ok": ["ok", "A1"], "ok all": ["ok", "all"], "no": ["no", "A1"],
    "answer": ["answer", "A1", "--answer", "yes"],
    "update": ["update", "A1", "--title", "New?"], "done": ["done", "A1"], "reopen": ["reopen", "A1", "--reason", "planted"],
    "withdraw": ["withdraw", "A1", "--reason", "planted"], "note": ["note", "planted"], "notes": ["notes"],
}
# These are about the whole computer, or about the session their input names: --lane is read past there.
NO_LANE_OF_ITS_OWN = {"setup", "uninstall", "hook", "lanes", "page", "version", "self-update", "alarm",
                      "shortcut"}
ASKS = ("show", "ok", "no", "answer", "update", "done", "withdraw", "reopen")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    code, _, err = run("add", "--lane", KEY, "--title", "Go?", "--suggested", "yes")
    assert code == 0, err
    return tmp_path / "pb"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def files(root):
    got = {}
    for folder, _, names in os.walk(root):
        got[folder] = None
        for n in names:
            with open(os.path.join(folder, n), "rb") as f:
                got[os.path.join(folder, n)] = f.read()
    return got


def given(way, key, argv, monkeypatch):
    if way == "--lane":
        return run(*argv, "--lane", key)
    monkeypatch.setenv("PITBOARD_LANE", key)
    return run(*argv)


def mapped(key):
    store.write_json_atomic(lane.map_path(), {SID: {"lane": key, "lane_name": key, "first_seen": "2026-12-20T11:21:48Z",
                                                    "last_seen": "2026-12-20T11:21:48Z", "reminded": True}})


@pytest.mark.parametrize("way", ["--lane", "PITBOARD_LANE"])
@pytest.mark.parametrize("command", sorted(TAKES_A_LANE))
def test_G3_4_P337_a_lane_key_this_computer_does_not_know_is_never_read_as_a_lane_with_no_asks(
        home, monkeypatch, command, way):
    before = files(home)
    code, out, err = given(way, WRONG, TAKES_A_LANE[command], monkeypatch)
    said = out + err
    assert code == 3, (code, said)
    assert f"no asks are on record here for the lane {WRONG}," in said and "first `pitboard add`" in said and "`pitboard lanes`" in said, said
    assert "nothing waits" not in said and "not found" not in said and KEY not in said.replace(WRONG, ""), said
    assert files(home) == before


@pytest.mark.parametrize("way", ["--lane", "PITBOARD_LANE"])
def test_G3_4_P337_the_status_line_says_it_in_the_counts_place(home, monkeypatch, way):
    """The status line never fails (G10.4): Claude Code shows nothing of one that ends in an error. So it says it."""
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    before = files(home)
    code, out, err = given(way, WRONG, ["status", "--plain"], monkeypatch)
    assert code == 0 and f"no lane {WRONG} on this computer" in out, (code, out + err)
    assert files(home) == before
    mapped("new-session")
    code, out, err = given(way, "new-session", ["status", "--plain"], monkeypatch)
    assert (code, out) == (0, ""), (code, out + err)            # nothing open, and it was read: as it was


def test_G3_4_P337_every_command_that_takes_a_lane_is_in_this_files_table():
    subs = next(a for a in cli.parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
    assert set(subs) - {"add", "status"} - NO_LANE_OF_ITS_OWN == {argv[0] for argv in TAKES_A_LANE.values()}


@pytest.mark.parametrize("argv", [[a if a != "A1" else "B7" for a in TAKES_A_LANE[c]] for c in ASKS]
                         + [["board", "--limit", "-1"]], ids=" ".join)
def test_G3_4_P337_bad_usage_is_still_exit_2_whatever_the_lane(home, argv):
    assert run(*argv, "--lane", WRONG)[0] == 2


def test_G3_4_P337_the_json_form_says_it_too(home):
    code, out, err = run("list", "--json", "--lane", WRONG)
    got = json.loads(out or err)
    assert code == 3 and got["ok"] is False and WRONG in got["message"], got


@pytest.mark.parametrize("command", ["board", "list", "export", "show", "ok"])
@pytest.mark.parametrize("what", ["map", "log"])
def test_G3_4_P337_a_lane_that_could_not_be_looked_up_is_said_as_that(home, monkeypatch, command, what):
    if what == "map":
        with open(lane.map_path(), "w", encoding="utf-8") as f:
            f.write('{"cut')
    else:
        real = os.lstat

        def refuse(path, *a, **kw):
            if str(path) == store.log_path(WRONG):
                raise PermissionError(13, "planted")
            return real(path, *a, **kw)
        monkeypatch.setattr(store.os, "lstat", refuse)
    before = files(home)
    code, out, err = run(*TAKES_A_LANE[command], "--lane", WRONG)
    said = out + err
    # P126 (the maintainer's ruling, 2026-12-20): the lane's log that could not be read ends 14; the map stays 1
    assert code == (14 if what == "log" else 1) and "could not be read" in said, (code, said)
    assert "no lane" not in said and "on record" not in said and "nothing waits" not in said, said
    assert files(home) == before


def test_G3_4_P337_a_lane_with_a_log_needs_no_map(home):
    with open(lane.map_path(), "w", encoding="utf-8") as f:
        f.write('{"cut')
    code, out, err = run("list", "--lane", KEY)
    assert code == 0 and "A1" in out, (code, out + err)


@pytest.mark.parametrize("way", ["--lane", "PITBOARD_LANE"])
def test_G3_4_P337_a_known_lane_with_nothing_open_keeps_its_words(home, monkeypatch, way):
    assert run("withdraw", "A1", "--lane", KEY, "--reason", "planted")[0] == 0
    mapped("new-session")                     # a new session's own lane: in the map, no log yet
    for key in (KEY, "new-session"):
        code, out, err = given(way, key, ["board", "--plain"], monkeypatch)
        assert code == 0 and "nothing waits on you" in out, (key, code, out + err)
        assert given(way, key, ["list"], monkeypatch)[0] == 0


@pytest.mark.parametrize("command", ["board", "list"])
def test_G3_4_P337_a_session_whose_row_could_not_be_saved_is_told_only_what_was_read(
        home, monkeypatch, tmp_path, command):
    """P287's world: the map could not be saved at the session's start, and the start handed the lane's key on as
    PITBOARD_LANE. There is no log and no row, so the words must be true of this session's own lane too."""
    env = tmp_path / "env.sh"
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env))
    real = os.replace

    def refuse(a, b, *more, **kw):
        if str(b) == lane.map_path():
            raise PermissionError(13, "Access is denied", str(b))
        return real(a, b, *more, **kw)
    with monkeypatch.context() as m:
        m.setattr(store.os, "replace", refuse)
        m.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": SID, "hook_event_name": "session-start",
                                                       "source": "startup", "cwd": "/home/user/project",
                                                       "session_title": "Map Not Saved"})))
        code, out, err = run("hook", "session-start")
    assert code == 0 and "map-not-saved" in out, (code, out, err)
    assert SID not in lane.read_map() and not store.log_there("map-not-saved")      # the world: no row, no log
    assert env.read_text(encoding="utf-8") == "export PITBOARD_LANE=map-not-saved\n"
    monkeypatch.setenv("PITBOARD_LANE", "map-not-saved")
    code, out, err = run(command)
    said = out + err
    assert code == 3 and "no asks are on record here for the lane map-not-saved," in said, (code, said)
    assert "has no lane" not in said and "A lane begins with its first `pitboard add`." in said, said
    assert run("add", "--title", "Go?", "--suggested", "yes")[0] == 0           # the next step it names works
    code, out, err = run(command)
    assert code == 0 and "A1" in out, (code, out + err)


@pytest.mark.parametrize("command", ASKS)
def test_G3_4_P337_an_ask_a_known_lane_does_not_have_is_still_exit_4(home, command):
    argv = ["A9" if a == "A1" else a for a in TAKES_A_LANE[command]]
    code, out, err = run(*argv, "--lane", KEY)
    assert code == 4 and "A9 not found" in out + err, (code, out + err)


@pytest.mark.parametrize("way", ["--lane", "PITBOARD_LANE"])
def test_G3_4_P337_add_with_a_new_key_still_makes_the_lane(home, monkeypatch, way):
    code, out, err = given(way, "brand-new", ["add", "--title", "Go?", "--suggested", "yes"], monkeypatch)
    assert code == 0, err
    assert store.log_there("brand-new")
