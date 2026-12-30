"""P442 (G3.4): a session stands under the name a person gave it, and its own waiting asks come along.

Seen 2026-12-24 on one computer with 93 running sessions: 30 stood under a key made from a first prompt or a branch's
name, because a session that had recorded there kept that key. 45 of the open asks were in lanes their own sessions did
not see, and an answer typed there did not reach them.

Worlds: an ask under the first key at a start and at a prompt; an answer typed in the very prompt that moves; an answered
ask; a number that is free and one that is taken; two running sessions of one name; a name given, changed and given
back; another session's ask; a name Claude Code made up; the old log that cannot be closed after the new one was written.
"""
import io

import pytest

from pitboard import cli, follow, hooks, lane, store

TEMP, KEY, NAME = "branched-session-branch", "web-shop", "Web Shop"
SID, OTHER = "00000000-0000-4000-8000-0000000000d1", "00000000-0000-4000-8000-0000000000d2"
WAS = "2026-12-14T11:21:48Z"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
    store.ensure_home()
    store.write_json_atomic(lane.map_path(), {SID: row(TEMP, "Branched session (Branch)")})


def row(key, name):
    return {"lane": key, "lane_name": name, "first_seen": WAS, "last_seen": WAS, "reminded": True}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def add(key, title, sid=SID, monkeypatch=None, suggested="yes"):
    if monkeypatch:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
    run("add", "--lane", key, "--title", title, "--suggested", suggested)
    if monkeypatch:
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)


def prompt(text="hello", name=NAME, sid=SID):
    out = hooks.user_prompt_submit({"session_id": sid, "prompt": text, "session_title": name}, store.config())
    return ((out or {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""


def start(name=NAME, sid=SID):
    out = hooks.session_start({"session_id": sid, "source": "resume", "session_title": name}, store.config())
    return out["hookSpecificOutput"]["additionalContext"]


def waiting(key):
    return {a["title"]: a["ask"] for a in store.all_asks(key).values() if a["status"] in ("open", "answered")}


def mapped(sid=SID):
    return lane.read_map()[sid]["lane"]


@pytest.mark.parametrize("road", ["start", "prompt"])
def test_G3_4_P442_the_session_takes_its_names_lane_and_its_asks_come_along(road):
    add(TEMP, "Deploy now?")
    first = list(store.all_asks(TEMP).values())[0]
    said = start() if road == "start" else prompt()
    assert mapped() == KEY and waiting(TEMP) == {} and waiting(KEY) == {"Deploy now?": "A1"}, said
    new = store.all_asks(KEY)[first["uid"]]
    assert new["asked_at"] == first["asked_at"]                                     # how long it waits is kept
    assert {k: new[k] for k in ("title", "suggested", "kind", "severity", "where")} == \
        {k: first[k] for k in ("title", "suggested", "kind", "severity", "where")}
    old = store.all_asks(TEMP)[first["uid"]]
    assert (old["status"], old["withdrawn_reason"]) == ("withdrawn", f"moved to lane {KEY} as A1")
    assert KEY in said and "A1" in said, said                                       # the agent is told where it is now


def test_G3_4_P442_a_number_that_is_taken_there_is_a_new_one_and_the_old_one_is_said(monkeypatch):
    add(KEY, "Raise the price?", OTHER, monkeypatch)                                # A1 of the lane it comes to
    add(TEMP, "Deploy now?")                                                        # A1 here
    said = prompt()
    assert waiting(KEY) == {"Raise the price?": "A1", "Deploy now?": "A2"}
    assert "A1 is now A2" in said, said
    prompt()                                                                        # the reminder is out of the way
    again = prompt("ok A1")                                                         # this lane's own A1 wins ...
    got = {a["title"]: a["status"] for a in store.all_asks(KEY).values()}
    assert got == {"Raise the price?": "answered", "Deploy now?": "open"}
    assert "Raise the price?" in again and "Deploy now?" in again and "pitboard answer A2 " in again, again   # ... the other named


def test_G3_4_P442_an_old_number_that_fits_no_ask_here_is_said_with_its_new_one(monkeypatch):
    add(KEY, "Raise the price?", OTHER, monkeypatch)
    for t in ("One?", "Two?", "Three?"):
        add(TEMP, t)
    for i in ("A1", "A2"):
        run("withdraw", i, "--lane", TEMP, "--reason", "over")
    add(KEY, "Second?", OTHER, monkeypatch), add(KEY, "Third?", OTHER, monkeypatch)
    prompt()                                                                        # "Three?" was A3, is A4
    assert waiting(KEY)["Three?"] == "A4"
    run("withdraw", "A3", "--lane", KEY, "--reason", "over")
    prompt()
    before = store.read_log(KEY)
    said = prompt("ok A3")
    assert store.read_log(KEY) == before                                            # nothing recorded by itself
    assert "Three?" in said and "pitboard answer A4 " in said, said                  # and the line that does it


def test_G3_4_P442_an_answer_typed_in_the_prompt_that_moves_counts_for_the_number_as_read():
    add(TEMP, "Deploy now?")
    said = prompt("ok A1")
    a = list(store.all_asks(KEY).values())[0]
    assert (a["title"], a["status"], a["answer"], a["answered_by"]) == ("Deploy now?", "answered", "yes", "operator"), said
    assert waiting(TEMP) == {}


def test_G3_4_P442_two_running_sessions_of_one_name_both_see_the_asks_and_nothing_moves(monkeypatch):
    m = {SID: row(KEY, NAME), OTHER: row(KEY, NAME)}
    store.write_json_atomic(lane.map_path(), m)
    add(KEY, "Mine?"), add(KEY, "Theirs?", OTHER, monkeypatch)
    before = store.read_log(KEY)
    for sid in (SID, OTHER, SID):
        prompt(sid=sid), start(sid=sid)
    assert store.read_log(KEY) == before and mapped() == mapped(OTHER) == KEY
    assert waiting(KEY) == {"Mine?": "A1", "Theirs?": "A2"}


def test_G3_4_P442_a_name_given_changed_and_given_back_makes_no_copy_and_loses_nothing():
    add(TEMP, "Deploy now?")
    prompt(name=NAME)
    for _ in range(3):
        prompt(name="Night Batch"), prompt(name=NAME)
    assert mapped() == KEY and waiting(KEY) == {"Deploy now?": "A1"}
    assert waiting(TEMP) == waiting("night-batch") == {}
    for key in (TEMP, KEY, "night-batch"):
        assert len(store.all_asks(key)) == 1, key                                   # one ask in each, never a copy


def test_G3_4_P442_another_sessions_ask_stays_where_it_is(monkeypatch):
    add(TEMP, "Not mine?", OTHER, monkeypatch)
    add(TEMP, "Mine?")
    prompt()
    assert waiting(TEMP) == {"Not mine?": "A1"} and waiting(KEY) == {"Mine?": "A2"}


def test_G3_4_P442_a_name_claude_code_made_up_moves_nothing():
    add(TEMP, "Deploy now?")
    lane.resolve(SID, "Fix the shop", given=False)
    hooks.user_prompt_submit({"session_id": SID, "prompt": "hello"}, store.config())
    assert mapped() == TEMP and waiting(TEMP) == {"Deploy now?": "A1"}


def test_G3_4_P442_cut_off_between_the_two_logs_the_ask_shows_twice_and_the_next_prompt_ends_it(monkeypatch):
    add(TEMP, "Deploy now?")
    real, calls = store.append, []

    def cut(key, build, **k):
        calls.append(key)
        if key == TEMP:
            raise store.LaneBusy("busy")
        return real(key, build, **k)

    monkeypatch.setattr(follow.store, "append", cut)
    prompt()
    assert calls[-2:] == [KEY, TEMP] and waiting(TEMP) and waiting(KEY) and mapped() == TEMP      # twice, never lost
    monkeypatch.setattr(follow.store, "append", real)
    prompt()
    assert waiting(TEMP) == {} and waiting(KEY) == {"Deploy now?": "A1"} and mapped() == KEY


def test_G3_4_P442_a_choice_keeps_its_options_and_the_one_that_was_taken():
    for title in ("Which hall?", "Which day?"):
        run("add", "--lane", TEMP, "--title", title, "--option", "the first", "--option", "the second")
    prompt("A2 2", name="Branched session (Branch)")
    prompt()
    got = {a["title"]: (a["options"], a["status"], a["option"]) for a in store.all_asks(KEY).values()}
    both = ["the first", "the second"]
    assert got == {"Which hall?": (both, "open", None), "Which day?": (both, "answered", 2)}, got
