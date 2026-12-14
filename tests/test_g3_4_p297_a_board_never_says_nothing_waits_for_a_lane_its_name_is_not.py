"""P297 (G3.4), the floor: a session keyed at first sight from a temporary name (a session branched, or moved to
another login, came back as "Branched session (Branch)") keeps that key after a /rename (G3.4: first sight wins the
key). Seen 2026-12-14: its board said "nothing waits on you" while the lane its name gives held open asks, and an
agent relayed that line to the person.

A board, the command's and the one the prompt hook answers pb with, for a key under which nothing is recorded, where
the lane's name gives another key whose log is there, never says nothing waits: it names that lane, its open count (or
that its asks could not be read) and the command that shows them. Where that lane has no log, or the key has a log of
its own, the board is as it was.
"""
import io
import os

import pytest

from pitboard import cli, hooks, lane, store

TEMP = "branched-session-branch"
SID = "00000000-0000-4000-8000-0000000000b7"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    return tmp_path / "pb"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def mapped(key, name):
    store.ensure_home()
    store.write_json_atomic(lane.map_path(), {SID: {"lane": key, "lane_name": name, "first_seen": "2026-12-14T11:21:48Z",
                                                    "last_seen": "2026-12-14T11:21:48Z", "reminded": True}})


def add(key, title="Go?"):
    code, out, err = run("add", "--lane", key, "--title", title, "--suggested", "yes")
    assert code == 0, err


def boards(name):
    code, out, err = run("board", "--plain")
    assert code == 0, err
    return out, hooks._board(TEMP, name, False, store.config())


def test_G3_4_P297_a_board_for_a_temporary_key_names_the_lane_its_name_gives_and_its_open_asks(home):
    add("windstorm-pitboard", "One?")
    add("windstorm-pitboard", "Two?")
    mapped(TEMP, "Windstorm Pitboard")
    for text in boards("Windstorm Pitboard"):
        assert "nothing waits" not in text, text
        first = " ".join(text.split("\n")[:2])
        assert "windstorm-pitboard, has 2 open" in first and "not this name's lane" in first, text
        assert "pitboard board --lane windstorm-pitboard" in text, text


def test_G3_4_P297_where_the_names_lane_cannot_be_read_it_says_so_never_nothing(home, monkeypatch):
    add("windstorm-pitboard")
    mapped(TEMP, "Windstorm Pitboard")
    real = store.read_state

    def refuse(key, *a, **kw):
        if key == "windstorm-pitboard":
            raise store.Unread("log", store.log_path(key), "planted")
        return real(key, *a, **kw)

    monkeypatch.setattr(store, "read_state", refuse)
    assert lane.elsewhere(TEMP, "Windstorm Pitboard") == ("windstorm-pitboard", None)
    monkeypatch.setattr(store, "read_state", real)
    with monkeypatch.context() as m:
        m.setattr(lane, "elsewhere", lambda *a, **kw: ("windstorm-pitboard", None))
        for text in boards("Windstorm Pitboard"):
            assert "nothing waits" not in text and "its open asks could not be read" in text, text


@pytest.mark.parametrize("world", ["the name's lane has no log", "the key has a log of its own",
                                   "the name gives the same key"])
def test_G3_4_P297_elsewhere_the_board_is_as_it_was(home, world):
    if world == "the name's lane has no log":
        mapped(TEMP, "Windstorm Machine Dashboard")
        name = "Windstorm Machine Dashboard"
    elif world == "the key has a log of its own":
        add("windstorm-pitboard")
        add(TEMP)
        run("withdraw", "A1", "--lane", TEMP, "--reason", "planted")
        mapped(TEMP, "Windstorm Pitboard")
        name = "Windstorm Pitboard"
    else:
        add(TEMP)
        run("withdraw", "A1", "--lane", TEMP, "--reason", "planted")
        mapped(TEMP, "Branched session (Branch)")
        name = "Branched session (Branch)"
    assert lane.elsewhere(TEMP, name) is None
    cli_text, _ = boards(name)
    assert "nothing waits on you" in cli_text.split("\n")[0], cli_text
