"""P81 (G7.7), part (a): the first reminder a lane ever gets, while it has no lane log of its own, says to record
what already waits on the operator, not only new asks.

Seen 2026-11-24 and 2026-11-25 on a shared workstation where every lane ran 0.1.2: lanes named to a coordinator
things that had waited on the operator since before Pit Board arrived, and recorded no ask. One cause, read before
any cure: the reminder says "every new ask", and one that was open before the tool arrived is not new.

This test reads the words the program gives. Whether a model then records its backlog is the row's own proof (a
fresh sample), not this test's.
"""
import io
import json
import os

import pytest

from pitboard import cli, render, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

A = ("00000000-0000-4000-8000-000000000081", "API Server", "api-server")
B = ("00000000-0000-4000-8000-000000000082", "Web Shop", "web-shop")
FIRST = ("This lane has recorded nothing yet. If something already waits on the operator from before now (a question, "
         "a decision, an approval, or a step only they can take, asked and not yet answered), record each with "
         "`pitboard add` too: the rule is not only for new asks.")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def said(name, who, **more):
    obj = dict({"session_id": who[0], "hook_event_name": name, "cwd": "/home/user/project", "session_title": who[1],
                "source": "startup"}, **more)
    text = run("hook", name, stdin=json.dumps(obj))
    return ((json.loads(text) if text else {}).get("hookSpecificOutput") or {}).get("additionalContext") or ""


def test_G7_7_P81_the_first_reminder_of_a_lane_with_no_log_says_to_record_what_already_waits_on_the_operator(home):
    faults = []
    first = said("session-start", A)
    if first.count(FIRST) != 1 or len(first) >= render.REMINDER_MAX_CHARS:
        faults.append(f"a lane with no log: the reminder does not say it once: {first!r}")
    if not first.startswith('Pit Board: you are lane "API Server" (key api-server) on studio-1.') \
            or "Rules: record every new ask with `pitboard add`" not in first:
        faults.append(f"a lane with no log: the reminder's own lines are not as they were: {first!r}")
    if FIRST not in said("session-start", A, source="compact"):          # still no log: said until there is one
        faults.append("a lane with no log, a later session start: not said")
    if os.path.exists(s.log_path(A[2])):
        faults.append("the reminder made a lane log")
    run("add", "--lane", A[2], "--title", "Merge now?", "--suggested", "yes")           # the lane's first ask
    for source in ("startup", "resume", "compact"):
        if "recorded nothing yet" in said("session-start", A, source=source):
            faults.append(f"a lane with a log ({source}): still said")
    run("done", "--lane", A[2], "A1")                                    # a log with nothing open is a log
    if "recorded nothing yet" in said("session-start", A):
        faults.append("a lane whose log holds nothing open: said")
    if FIRST not in said("session-start", B):                            # another lane's log is not this lane's
        faults.append("a second lane with no log of its own: not said")
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:   # (b): what was seen, said plainly there
        text = " ".join(f.read().split())
    for words in ("where a team keeps another list for you", "sending your steps to that list over a shared board",
                  "recording no ask"):
        if words not in text:
            faults.append(f"the README does not say: {words}")
    assert not faults, "\n".join(faults)


def test_G7_7_P81_the_reminder_a_prompt_gives_a_session_that_never_started_says_it_too(home):
    """P35's road: the plugin was loaded into a running session, so the first prompt hook gives the reminder."""
    assert FIRST in said("user-prompt-submit", A, prompt="go on")
    assert "recorded nothing yet" not in said("user-prompt-submit", A, prompt="and now?")     # once, as P35 says


def test_G7_7_P81_the_sentence_names_the_operator_as_the_config_does(home):
    (home / "pb").mkdir(mode=0o700, exist_ok=True)
    (home / "pb" / "config.json").write_text(json.dumps({"operator_name": "Dana"}))
    text = said("session-start", A)
    assert "If something already waits on Dana from before now" in text and "waits on the operator" not in text
