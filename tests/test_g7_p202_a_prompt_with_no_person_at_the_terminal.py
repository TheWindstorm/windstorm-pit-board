"""P202 (G7.2): only the operator's own prompt is the operator's word. In a session with no person in it (P201's
facts), a prompt is never taken as an approval or a decline and never blocked or swallowed for the board; it reaches
the agent as written. The README says who the operator is, and that a person writing through a chat app is not, in
one line.

Seen 2026-12-05, in 0.1.4's prompt hook while reading a chat-gateway agent on a Linux server: the hook took "ok A1",
"yes all" or "no A1" as the operator's approve or decline, and "pb" or "/board" as the operator asking for the board,
which it blocked and answered in place of the prompt. Behind a gateway the prompt is a chat message from whoever
writes to the chat; Pit Board's operator is not there.

The lane and its open asks are made by a person's session first, so a word taken as the operator's would show in the
store. Then each of the hook's own phrases is sent the two ways a chat gateway hands Claude Code a message (P201's
ways), into that same session. Last, a person's prompt in the same lane is still the operator's word, so the store
read here is one a recorded answer would change.
"""
import json
import os

import pytest

from test_g7_p201_a_session_with_no_person_in_it import GATEWAY, SID, WAYS, Session, _cmd
from pitboard import hooks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PERSON = ({"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"}, ["--resume", SID])
OPEN = [("A1", "open", None), ("A2", "open", None)]
PHRASES = (  # every form the prompt hook reads as the operator's word: approve, decline, the board, pb and an answer
    "ok A1", "yes A1 A2", "approve A1", "approved A1, A2", "ok all", "yes all", "OK A2.",
    "no A1", "decline A2", "declined A1 A2", "no A1, A2!",
    "pb", "pb all", "/board", "/board all", " PB ",
    "pb ok A1", "pb no A2", "pb ok A1 no A2", "pb ok all",
)


def _store(tmp):
    """Every file under Pit Board's home but its log, with its bytes."""
    pb = tmp / "pb"
    out = {}
    for d, _, fs in os.walk(str(pb)):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), str(pb)).replace(os.sep, "/")
            if not rel.startswith("logs/"):
                with open(os.path.join(d, f), "rb") as h:
                    out[rel] = h.read()
    return out


def _run(s, *argv):
    import subprocess
    return subprocess.run(_cmd(*argv), env=s.env, cwd=str(s.tmp), capture_output=True, text=True, encoding="utf-8",
                          timeout=60)


def _asks(s, key):
    """Every ask of the lane, open or not, as `pitboard list --all --json` gives it: [(ID, status, answer), ...]."""
    r = _run(s, "list", "--lane", key, "--all", "--json")
    assert r.returncode == 0, r
    return sorted((a["ask"], a["status"], a["answer"]) for a in json.loads(r.stdout)["asks"])


def test_G7_P202_every_form_the_hook_reads_is_sent():
    """The phrases above hold every form of the hook's own: a new form of answer or board word is added here too."""
    assert set(hooks.BOARD_PROMPTS) <= {p.strip().lower() for p in PHRASES}
    for rx in (hooks.APPROVE, hooks.DECLINE, hooks.PB_LINE):
        assert any(rx.match(p) for p in PHRASES), rx.pattern


README = "the README says who the operator is, in one line"
CASES = [(w, p) for w in sorted(WAYS) for p in PHRASES] + [(README, None)]


def _ids(case):
    way, phrase = case
    return way if phrase is None else f"{way}: {phrase!r}"


def _readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    told = [ln for ln in lines if "**Who the operator is.**" in ln]
    assert len(told) == 1, "one line of the README says who the operator is"
    for words in ("types into Claude Code", "through a chat app", "is not the operator"):
        assert words in told[0], words


@pytest.mark.parametrize("case", CASES, ids=[_ids(c) for c in CASES])
def test_G7_2_P202_a_prompt_with_no_person_at_the_terminal_is_never_the_operators_word(tmp_path, case):
    """One case for each of the hook's forms, each of P201's two gateway ways, in a lane of its own; and one for the
    README's line."""
    way, phrase = case
    if phrase is None:
        return _readme()
    facts, argv = PERSON
    person = Session(tmp_path, argv, facts)                 # the operator's own session makes the lane and two asks
    try:
        r = person.hook("session-start", "SessionStart", source="startup")
        assert r.returncode == 0 and "Pit Board: you are lane" in r.stdout, r
        key = (tmp_path / "env-file").read_text(encoding="utf-8").split("PITBOARD_LANE=", 1)[1].split()[0].strip("'\"")
        for title in ("Ship it?", "Merge it?"):
            assert _run(person, "add", "--lane", key, "--title", title, "--suggested", "yes").returncode == 0
    finally:
        person.end()
    assert _asks(person, key) == OPEN
    before = _store(tmp_path)

    gw = Session(tmp_path, WAYS[way][0], GATEWAY)           # the same conversation, now behind a chat gateway
    try:
        said = [("session-start", gw.hook("session-start", "SessionStart", source="resume")),
                (phrase, gw.hook("user-prompt-submit", "UserPromptSubmit", prompt=phrase)),
                ("stop", gw.hook("stop", "Stop", stop_hook_active=False))]
    finally:
        gw.end()
    wrong = [(n, r.returncode, r.stdout[:200], r.stderr[:200]) for n, r in said if (r.returncode, r.stdout) != (0, "")]
    assert not wrong, wrong                                 # never blocked, nothing said: it reaches the agent as written
    assert _store(tmp_path) == before                       # nothing recorded, answered or marked
    assert _asks(gw, key) == OPEN

    person = Session(tmp_path, argv, facts)                 # the operator's own word is still the operator's word
    try:
        r = person.hook("user-prompt-submit", "UserPromptSubmit", prompt="ok A1")
    finally:
        person.end()
    assert r.returncode == 0, r
    after = _asks(person, key)
    assert after[1] == OPEN[1] and after[0][1] != "open", after  # A1 taken as the operator's word, A2 as it was
