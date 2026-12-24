"""P426 (G11.4): an answer counts for the session it is typed in. The board of a lane named by --lane ended "Answer: ok A1
· no A1 · or just reply" all the same: typed in the session that read it, `ok A1` approved that session's own A1, another
question. Seen 2026-12-23 in 0.1.6, 0.1.7 and 0.1.8. Since 0.1.7 Pit Board also sends a person there, with asks of their
own open: a renamed session's board names the board of the lane its name now gives (P299).

The test goes the person's way, by the hooks themselves: two lanes with an open A1 each, `pb` in a renamed session, the
command it prints, and then whatever that board offers to type, typed in that session.
"""
import io
import json
import re

import pytest

from pitboard import cli, hooks, store

ONE, TWO = "00000000-0000-4000-8000-0000000000a1", "00000000-0000-4000-8000-0000000000a2"
MINE, THEIRS = "Delete the old backups of lane one?", "Pick red for the logo?"
LINE = "Answer in lane two's own session, not in another one."
OFFER = re.compile(r"\b(ok|no) ((?:A\d+ ?)+)")


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    for k in ("PITBOARD_LANE", "TMUX_PANE", "CLAUDE_ENV_FILE", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)

    def run(*argv, sid=ONE):
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", sid)
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(list(argv), stdout=out, stderr=err)
        assert code == 0, (argv, code, err.getvalue())
        return out.getvalue()

    def typed(text, sid=ONE, name="two"):
        out = hooks.user_prompt_submit({"session_id": sid, "session_title": name, "cwd": str(tmp_path), "prompt": text},
                                       store.config())
        return json.dumps(out, ensure_ascii=False).replace("\\n", "\n")

    for sid, name, title in ((ONE, "one", MINE), (TWO, "two", THEIRS)):
        typed("hello", sid, name)
        run("add", "--title", title, "--step", "Say yes or no", "--kind", "decision", "--suggested", "yes",
            "--stops-nothing", sid=sid)
    return run, typed


def _asks():
    return {k: [(a["title"], a["status"], a.get("answer")) for a in store.all_asks(k).values()] for k in ("one", "two")}


OPEN = {"one": [(MINE, "open", None)], "two": [(THEIRS, "open", None)]}


def test_G11_4_P426_what_another_lanes_board_offers_never_answers_this_sessions_ask(world):
    run, typed = world
    said = typed("pb")                                        # the session of lane one, renamed to lane two's name
    way = re.search(r"Its board: pitboard (board --lane two)", said)
    assert way and _asks() == OPEN, said
    board = run(*way[1].split(), "--plain")
    assert THEIRS in board and MINE not in board, board
    for word, ids in OFFER.findall(board):                    # the person types what the board says
        typed(f"{word} {ids.strip()}")
    assert _asks() == OPEN, board
    assert LINE in board.split("\n"), board


@pytest.mark.parametrize("width", ["40", "100"])
@pytest.mark.parametrize("asks", ["a suggested answer", "only a step by hand", "one ID twice"])
def test_G11_4_P426_the_line_is_whole_and_offers_nothing_to_type(world, asks, width):
    run, typed = world
    if asks != "a suggested answer":
        run("withdraw", "A1", "--reason", "x", sid=TWO)
        run("add", "--title", "Plug in the phone", "--step", "Plug it in", "--kind", "hand", "--yours", "device",
            "--stops-nothing", sid=TWO)
    if asks == "one ID twice":                                # as an older copy could leave it (P75, P76)
        log = store.log_path("two")
        with open(log, encoding="utf-8") as f:
            ev = next(e for e in map(json.loads, f) if e["type"] == "asked" and e["ask"] == "A2")
        ev = dict(ev, uid="0" * 32, event_id="0" * 32) if "event_id" in ev else dict(ev, uid="0" * 32)
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    board = run("board", "--lane", "two", "--plain", "--width", width)
    assert not OFFER.search(board) and "just reply" not in board, board
    assert LINE in " ".join(board.split()), board
    assert ("A2 names 2 asks" in board) == (asks == "one ID twice"), board


def test_G11_4_P426_the_board_of_ones_own_session_still_says_how_to_answer(world):
    run, typed = world
    last = "Answer: ok A1 · no A1 · or just reply · pb all = history"
    for board in (run("board", "--plain", sid=TWO), typed("pb", TWO)):
        assert last in board, board
    typed("ok A1", TWO)
    assert _asks() == {"one": OPEN["one"], "two": [(THEIRS, "answered", "yes")]}
