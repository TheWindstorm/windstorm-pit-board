"""P427 (G7.2): an answer names the question it answered. A person who has just read lane two's list types `ok A1` in the
session of lane one: it approves lane ONE's A1. Until 0.1.7 the agent was told `the operator approved A1: "yes". Carry
them out now`, and `pb ok A1` showed "A1 approved": neither the agent nor the person saw that it was another question.

By the hooks and the commands themselves: two lanes with an open A1 each, the other lane's list read first, then every
way an answer is typed. What is said must hold the question that was answered, whole, and never the other lane's.
"""
import io

import pytest

from pitboard import cli, hooks, store

ONE, TWO = "00000000-0000-4000-8000-0000000000a1", "00000000-0000-4000-8000-0000000000a2"
MINE, THEIRS = "Delete the old backups of lane one?", "Pick red for the logo?"
SECOND = 'Send the "blue" letter to every reader?'
SAY = "Say in your reply which question was answered."


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)

    def run(*argv, sid=ONE, code=0):
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid) if sid else monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
        out, err = io.StringIO(), io.StringIO()
        got = cli.main(list(argv), stdout=out, stderr=err)
        assert got == code, (argv, got, err.getvalue())
        return out.getvalue() + err.getvalue()

    def typed(text, sid=ONE, name="one"):
        out = hooks.user_prompt_submit({"session_id": sid, "session_title": name, "cwd": str(tmp_path), "prompt": text},
                                       store.config()) or {}
        return out.get("reason") or (out.get("hookSpecificOutput") or {}).get("additionalContext") or ""

    for sid, name, title in ((ONE, "one", MINE), (TWO, "two", THEIRS)):
        typed("hello", sid, name)
        run("add", "--title", title, "--suggested", "yes", "--stops-nothing", sid=sid)
    return run, typed


def flat(text):
    return " ".join(text.split())


def _status(key):
    return {a["ask"]: a["status"] for a in store.all_asks(key).values()}


READ = [("board", "--lane", "two", "--plain"), ("list", "--lane", "two"), ("list", "--all-lanes"),
        ("show", "A1", "--lane", "two")]


@pytest.mark.parametrize("read", READ, ids=[" ".join(r) for r in READ])
@pytest.mark.parametrize("line", ["ok A1", "no A1", "ok all", "pb ok A1", "pb no A1"])
def test_G7_2_P427_a_typed_answer_names_the_question_it_answered(world, read, line):
    run, typed = world
    assert THEIRS in flat(run(*read))                         # what the person has just read
    said = typed(line)
    assert _status("one") == {"A1": "answered"} and _status("two") == {"A1": "open"}
    if line.startswith("pb "):                                # the person sees it at once; the agent with the next turn
        foot = flat(said[said.index("Recorded in lane one"):])
        assert f"A1: {MINE}" in foot and THEIRS not in foot, foot
        said = typed("go on")
    assert f'(asked: "{MINE}")' in said and THEIRS not in said and SAY in said, said


def test_G7_2_P427_several_answers_in_one_line_each_name_their_own_question(world):
    run, typed = world
    run("add", "--title", SECOND, "--suggested", "go", "--stops-nothing")
    said = typed("ok A1 A2")
    assert f'A1: "yes" (asked: "{MINE}"); A2: "go" (asked: "{SECOND}"). Carry them out now. ' in said, said
    run("add", "--title", "A third one?", "--suggested", "yes", "--stops-nothing")
    run("add", "--title", "A fourth one?", "--suggested", "yes", "--stops-nothing")
    foot = typed("pb ok A3 no A4")
    assert "A3: A third one?" in foot.split("\n") and "A4: A fourth one?" in foot.split("\n"), foot
    later = typed("go on")
    assert 'A3: "yes" (asked: "A third one?")' in later and 'declined A4 (asked: "A fourth one?")' in later, later


def test_G7_2_P427_the_commands_ok_and_no_print_the_question(world):
    run, _ = world
    run("add", "--title", SECOND, "--suggested", "go", "--stops-nothing")
    assert run("ok", "A1").split("\n")[:2] == ["Approved in lane one: A1.", f"  A1: {MINE}"]
    assert run("no", "A2").split("\n")[:2] == ["Declined in lane one: A2.", f"  A2: {SECOND}"]


@pytest.mark.parametrize("own", ["never had an A1", "an A1 answered before"])
def test_G7_2_P427_where_the_own_lane_has_no_open_A1_nothing_is_recorded_and_the_agent_is_told(world, own):
    run, typed = world
    if own == "never had an A1":
        sid, name = "00000000-0000-4000-8000-0000000000a3", "three"
        typed("hello", sid, name)
    else:
        sid, name = ONE, "one"
        typed("ok A1")
    run("list", "--lane", "two", sid=sid)
    before = {k: open(store.log_path(k), "rb").read() for k in ("one", "two")}
    for line in ("ok A1", "no A1", "pb ok A1"):
        said = typed(line, sid, name)
        assert "nothing was recorded" in said.lower() and "Carry them out" not in said, (line, said)
    assert before == {k: open(store.log_path(k), "rb").read() for k in ("one", "two")}


def test_G7_2_P427_a_title_with_signs_a_terminal_obeys_and_quotes_stays_one_piece(world):
    run, typed = world                                        # a line break in a title the log's contract refuses itself
    run("add", "--title", 'Go? "yes"; A9: \x1b[31m x', "--suggested", "yes", "--stops-nothing")
    said = typed("ok A2")
    mine = [ln for ln in said.split("\n") if "approved A2" in ln]
    assert len(mine) == 1 and '(asked: "Go? "yes"; A9: ' in mine[0] and "\x1b" not in said, said


def test_G7_2_P427_an_ask_added_to_another_lane_is_not_said_to_be_answered_here(world):
    run, _ = world
    here = run("add", "--title", "Mine too?", "--suggested", "yes", "--stops-nothing")
    assert 'Ask it in chat as: "A2: Mine too?"' in here, here
    there = flat(run("add", "--lane", "two", "--title", "Theirs too?", "--suggested", "yes", "--stops-nothing"))
    assert "Ask it in chat as" not in there and '"A2: Theirs too?"' in there, there
    assert "in lane two's own session" in there and "counts for lane one" in there, there
    bare = run("add", "--lane", "two", "--title", "From no session?", "--suggested", "yes", "--stops-nothing", sid=None)
    assert 'Ask it in chat as: "A3: From no session?"' in bare, bare
