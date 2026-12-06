"""P35 (G7.2): in a session whose session-start hook never ran, the first prompt hook gives the model the same
reminder session-start gives (the rules and the open asks), once in that session, and the log says it came by the
prompt hook. A session that did run session-start gets nothing more from it.

Seen 2026-11-24: `/reload-plugins` loads a plugin installed since the session started; its other hooks run from the
next turn and its session-start hook never runs, so the model was never given the rules or the open asks.
"""
import io
import json
import os

import pytest

from pitboard import cli, lane as L, store as s

SID = "00000000-0000-4000-8000-000000000035"
NAME, KEY = "API Server", "api-server"
FIRST = f'Pit Board: you are lane "{NAME}" (key {KEY}) on studio-1.'
RULES = "Rules: record every new ask with `pitboard add` before you ask it"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def hook(name, sid=SID, **more):
    obj = dict({"session_id": sid, "hook_event_name": name, "cwd": "/home/user/project", "session_title": NAME,
                "source": "startup"}, **more)
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(json.dumps(obj))
    try:
        code = cli.main(["hook", name], stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == ""
    obj = json.loads(out.getvalue()) if out.getvalue() else {}
    return obj, (obj.get("hookSpecificOutput") or {}).get("additionalContext") or ""


def prompt(text, sid=SID):
    return hook("user-prompt-submit", sid, prompt=text)


def add(title):
    assert cli.main(["add", "--lane", KEY, "--title", title, "--suggested", "yes"], stdout=io.StringIO(),
                    stderr=io.StringIO()) == 0


def log_lines(home):
    p = home / "pb" / "logs" / "pitboard.log"
    return p.read_text().splitlines() if p.exists() else []


def test_G7_2_P35_a_session_that_never_ran_session_start_gets_the_reminder_from_its_first_prompt_once(home):
    add("Merge #651 now?")                                   # an ask already waits in this lane
    faults = []
    _, said = prompt("go on")                                # the session's first hook ever: a prompt
    if not (said.startswith(FIRST + " 1 ask waits on the operator:") and "- A1 [" in said and RULES in said):
        faults.append(f"the first prompt gives no reminder with the rules and the open ask: {said!r}")
    by_prompt = [ln for ln in log_lines(home) if " user-prompt-submit " in ln and "reminder=1 open" in ln
                 and "by the prompt hook (the start hook never ran in this session)" in ln]
    if len(by_prompt) != 1:
        faults.append(f"the log does not say the reminder came by the prompt hook: {log_lines(home)}")
    if any(" session-start " in ln for ln in log_lines(home)):
        faults.append("the log names a session-start that never ran")
    for text in ("and now?", "ok A1", "one more"):           # once in that session
        _, said = prompt(text)
        if FIRST in said or RULES in said:
            faults.append(f"the reminder is given again at {text!r}")
    assert not faults, "\n".join(faults)


def test_G7_2_P35_the_prompt_hooks_reminder_is_the_one_session_start_gives(home):
    add("Merge #651 now?")
    _, by_start = hook("session-start", "00000000-0000-4000-8000-0000000000aa")
    _, by_prompt = prompt("go on")
    assert by_prompt == by_start and by_start.startswith(FIRST)


def test_G7_2_P35_a_session_that_ran_session_start_gets_nothing_more(home):
    add("Merge #651 now?")
    _, said = hook("session-start")
    assert said.startswith(FIRST)
    for text in ("go on", "and now?"):
        _, said = prompt(text)
        assert FIRST not in said and RULES not in said, said
    assert not [ln for ln in log_lines(home) if "by the prompt hook (the start hook never ran in this session)" in ln]


def test_G7_2_P35_a_row_an_older_version_wrote_gets_nothing_more(home):
    """A session that started under an older version has a row with no mark: its session-start did run."""
    hook("session-start")
    m = L.read_map()
    m[SID].pop("reminded", None)
    s.write_json_atomic(L.map_path(), m)
    _, said = prompt("go on")
    assert FIRST not in said and RULES not in said, said


@pytest.mark.parametrize("first", ("stop", "cwd-changed"))
def test_G7_2_P35_another_hook_first_and_then_a_prompt(home, first):
    """The row is made by another hook's first sight (a reload between two turns): the first prompt still reminds."""
    assert hook(first)[1] == ""
    _, said = prompt("go on")
    assert said.startswith(FIRST) and RULES in said, said
    assert FIRST not in prompt("and now?")[1]


def test_G7_2_P35_a_board_word_first_shows_the_board_and_the_next_prompt_reminds(home):
    add("Merge #651 now?")
    obj, said = prompt("pb")
    assert obj.get("decision") == "block" and "PIT BOARD" in obj.get("reason", "") and said == ""
    _, said = prompt("go on")
    assert said.startswith(FIRST), said
    assert FIRST not in prompt("and now?")[1]


def test_G7_2_P35_a_later_session_start_reminds_as_always(home):
    """A session-start that comes later in such a session (after a compaction) gives its reminder as it always does."""
    assert prompt("go on")[1].startswith(FIRST)
    assert hook("session-start", source="compact")[1].startswith(FIRST)
    assert FIRST not in prompt("and now?")[1]
