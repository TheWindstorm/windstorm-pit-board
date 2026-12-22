"""P299 (G3.4, G3.7): a session keyed from a name it no longer has, that recorded nothing under that key, takes its
present name's key at its next hook. Seen 2026-12-14: sessions branched, or moved to another login, were keyed
"branched-session-branch" at first sight and stayed there after a /rename, away from their lane's open asks.

The name that may move a session is only the one a person gave (/rename, --name): the hook's session_title or the
transcript's custom-title record. The status line's session_name may be a title Claude Code made up (G3.2): two
sessions can share one, so it never moves a key.

Worlds: both ways the name is learnt; a first name made from an automated first prompt; both keys with no log; a
recorded first key; a first key another session recorded under; a made-up title; a name held by another live session that recorded; a locked map; an unreadable map;
a stale PITBOARD_LANE beside a mended row.
"""
import io
import json
import os

import pytest

from pitboard import cli, hooks, lane, store

TEMP, KEY, NAME = "branched-session-branch", "windstorm-pitboard", "Windstorm Pitboard"
SID = "00000000-0000-4000-8000-0000000000b9"
OTHER = "00000000-0000-4000-8000-0000000000c1"
WAS = "2026-12-14T11:21:48Z"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    return tmp_path / "pb"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def rows(**more):
    store.ensure_home()
    m = {SID: {"lane": TEMP, "lane_name": "Branched session (Branch)", "first_seen": WAS, "last_seen": WAS,
               "reminded": True}}
    m.update(more.pop("others", {}))
    m[SID].update(more)
    store.write_json_atomic(lane.map_path(), m)


def add(key, sid, monkeypatch, title="Go?"):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    code, out, err = run("add", "--lane", key, "--title", title, "--suggested", "yes")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    assert code == 0, err


def transcript(tmp_path, title=NAME):
    p = tmp_path / "t.jsonl"
    recs = [{"type": "user", "message": "x"}] + ([{"type": "custom-title", "customTitle": title, "sessionId": SID}]
                                                 if title else []) + [{"type": "user", "message": "y"}]
    p.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in recs), encoding="utf-8")
    return str(p)


def prompt(text="hello", **more):
    return hooks.user_prompt_submit(dict({"session_id": SID, "prompt": text}, **more), store.config())


def mapped():
    return lane.read_map()[SID]


@pytest.mark.parametrize("road", ["the prompt hook's title", "the transcript", "the session start"])
def test_G3_4_P299_a_renamed_session_that_recorded_nothing_takes_its_names_lane(home, tmp_path, monkeypatch, road):
    """The name reaches the hook by its input, or, after a /rename in a running session, by the transcript alone (the
    input's title follows at the next resume: contract C3); the status line has then noted the new name in the row."""
    add(KEY, OTHER, monkeypatch, "One?")
    if road == "the transcript":
        rows(lane_name=NAME)
        out = prompt("pb", transcript_path=transcript(tmp_path))
    elif road == "the prompt hook's title":
        rows()
        out = prompt("pb", session_title=NAME)
    else:
        rows()
        hooks.session_start({"session_id": SID, "source": "resume", "session_title": NAME}, store.config())
        out = prompt("pb")
    assert mapped()["lane"] == KEY
    assert "One?" in out["reason"] and "nothing waits" not in out["reason"], out["reason"]
    code, text, err = run("board", "--plain")
    assert code == 0 and "One?" in text, text + err


@pytest.mark.parametrize("road", ["the prompt hook's title", "the transcript", "the session start"])
@pytest.mark.parametrize("asks", [1, 0], ids=["the name's lane has an ask", "neither has a log"])
def test_G3_4_P299_a_key_made_from_an_automated_first_prompt_is_left_on_every_road(home, tmp_path, monkeypatch, road,
                                                                                  asks):
    """Seen 2026-12-22: a session whose first name was its first prompt, sent by a program, then renamed by a person.
    The key is that text cut at a key's greatest length, inside a word: made here by the first sight itself."""
    first = "[AUTOMATED board-asks, not a person] 1 new BOARD line(s) name Windstorm Pitboard: read them, then answer"
    assert lane.resolve(SID, first)["lane"] == "automated-board-asks-not-a-person-1-new-board-line-s-name-windst"
    if asks:
        add(KEY, OTHER, monkeypatch, "One?")
    if road == "the transcript":
        lane.resolve(SID, NAME, given=False)              # the status line has noted the name; it moves nothing
        assert mapped()["lane"] != KEY
        out = prompt("pb", transcript_path=transcript(tmp_path))
    elif road == "the prompt hook's title":
        out = prompt("pb", session_title=NAME)
    else:
        hooks.session_start({"session_id": SID, "source": "resume", "session_title": NAME}, store.config())
        out = prompt("pb")
    assert mapped()["lane"] == KEY
    assert ("One?" in out["reason"]) == bool(asks) and ("nothing waits" in out["reason"]) != bool(asks), out["reason"]
    assert run("add", "--title", "Two?", "--suggested", "yes")[0] == 0
    code, text, err = run("board", "--plain")
    assert code == 0 and "Two?" in text and ("One?" in text) == bool(asks), text + err


def test_G3_4_P299_where_neither_key_has_a_log_its_first_ask_lands_where_its_name_says(home, monkeypatch):
    rows()
    prompt(session_title=NAME)
    code, out, err = run("add", "--title", "First?", "--suggested", "yes")
    assert code == 0, err
    assert mapped()["lane"] == KEY and store.log_there(KEY) and not store.log_there(TEMP)


def test_G3_4_P299_a_session_that_recorded_under_its_key_keeps_it_and_its_board_names_the_other_lane(home, monkeypatch):
    add(KEY, OTHER, monkeypatch, "One?")
    add(TEMP, SID, monkeypatch, "Mine?")
    rows()
    out = prompt("pb", session_title=NAME)
    assert mapped()["lane"] == TEMP
    assert "Mine?" in out["reason"] and KEY in out["reason"] and "1 open" in out["reason"], out["reason"]
    code, text, err = run("board", "--plain")
    assert code == 0 and "Mine?" in text and f"pitboard board --lane {KEY}" in text, text + err


def test_G3_4_P299_a_key_only_another_session_recorded_under_does_not_hold_this_one(home, monkeypatch):
    add(TEMP, OTHER, monkeypatch, "Theirs?")
    rows()
    out = prompt("pb", session_title=NAME)
    assert mapped()["lane"] == KEY and "Theirs?" not in out["reason"], out["reason"]
    assert store.log_there(TEMP), "the other session's asks stay where they are"


def test_G3_4_P299_a_title_claude_code_made_up_never_moves_a_session(home, tmp_path, monkeypatch):
    """The status line notes session_name in the row; the transcript holds no custom-title record: not a person's."""
    add("fixing-the-build", OTHER, monkeypatch)
    rows(lane="session-00000000", lane_name="Fixing the build")
    calls, real = [], lane.title_from_transcript
    monkeypatch.setattr(lane, "title_from_transcript", lambda p: calls.append(p) or real(p))
    path = transcript(tmp_path, None)
    for _ in range(3):
        prompt(transcript_path=path)
    assert mapped()["lane"] == "session-00000000"
    assert len(calls) <= 1, "a transcript with no name in it is read once for one name, not at every prompt"


def test_G3_4_P299_a_name_another_live_session_recorded_under_is_shared_and_said_once(home, monkeypatch):
    add(KEY, OTHER, monkeypatch, "One?")
    rows(others={OTHER: {"lane": KEY, "lane_name": NAME, "first_seen": WAS, "last_seen": WAS, "reminded": True}})
    monkeypatch.setattr(lane, "running", lambda folder, wanted: set(wanted) & {OTHER})
    first = prompt("pb", session_title=NAME)["reason"]
    assert mapped()["lane"] == KEY and "One?" in first
    assert "1 other running session" in first, first
    assert "other running session" not in prompt("pb", session_title=NAME)["reason"]


@pytest.mark.parametrize("world", ["locked", "unreadable"])
def test_G3_4_P299_where_the_map_cannot_be_read_the_board_cannot_tell_the_lane_never_nothing_waits(home, monkeypatch,
                                                                                                   world):
    """With the start hook's PITBOARD_LANE still in the environment, which names the first key."""
    rows()
    monkeypatch.setenv("PITBOARD_LANE", TEMP)
    held = None
    if world == "unreadable":
        with open(lane.map_path(), "w", encoding="utf-8") as f:
            f.write("{half")
        code, text, err = run("board", "--plain")
        assert code != 0 and "nothing waits" not in text + err and "lane map" in text + err, text + err
    else:
        monkeypatch.setattr(store, "LOCK_WAIT_HOOK", 0.05)
        held = store.LaneLock(None, timeout=1, path=lane.map_lock_path())
        held.__enter__()
    try:
        out = json.dumps(prompt("pb", session_title=NAME), ensure_ascii=False)
    finally:
        if held is not None:
            held.__exit__(None, None, None)
    assert "nothing waits" not in out and "Pit Board" in out, out


def test_G3_7_P299_a_lane_left_in_the_environment_never_wins_over_the_maps_row(home, monkeypatch):
    add(KEY, OTHER, monkeypatch, "One?")
    rows(lane=KEY, lane_name=NAME)
    monkeypatch.setenv("PITBOARD_LANE", TEMP)
    assert lane.find() == KEY
    assert lane.find(flag=TEMP) == TEMP, "--lane still names any lane"
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "00000000-0000-4000-8000-0000000000ff")
    assert lane.find() == TEMP, "a session the map has no row for goes by the variable"
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    assert lane.find() == TEMP, "so does a shell outside any session"


def test_G3_4_P299_a_log_that_cannot_be_read_keeps_the_key(home, monkeypatch):
    """Whether the session recorded there is then not known: never moved away from asks that may be its own."""
    add(TEMP, SID, monkeypatch)
    rows()
    real = store.read_log
    monkeypatch.setattr(store, "read_log", lambda k, *a, **kw: (_ for _ in ()).throw(
        store.Unread("log", store.log_path(k), "planted")) if k == TEMP else real(k, *a, **kw))
    assert lane.resolve(SID, NAME)["lane"] == TEMP
    assert os.path.isfile(store.log_path(TEMP))
