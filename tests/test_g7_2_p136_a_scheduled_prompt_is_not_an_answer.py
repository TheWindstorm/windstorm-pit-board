"""P136 (#216, G7.2): a prompt that would be read as the operator's answer to an ask is not scheduled.

The prompt hook reads a message that is an approval, a decline or a whole `pb` answer as the operator's own words and
records it. Claude Code hands a scheduled prompt to that hook as plain text, the same as typing. So the plugin has a
hook on the two tools that schedule a prompt in a session: where the prompt would be read as an answer, the call is
refused before anything is scheduled. The refusal says what was refused and the step to take, and never repeats the
prompt's text.

What that hook is handed was recorded on Claude Code 2.1.332 (2026-11-26, a throwaway session with a hook that wrote
its input to a file; tests/fixtures/hooks/pre-tool-use/CronCreate.json and ScheduleWakeup.json, ids and paths
replaced; the prompt in both is the probe's own harmless text). Every answer-shaped text here is made up for the test.
"""
import io
import json
import os
import subprocess

import pytest

from conftest import claude_code_shell, with_python
from pitboard import cli, hooks, store

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SID = "00000000-0000-4000-8000-000000000136"
KEY, NAME = "api-server", "API Server"
TOOLS = ["CronCreate", "ScheduleWakeup"]
ANSWERS = ["ok A1", "OK a1.", "yes A1, A2", "approve A2 A3", "ok all", "no A2", "decline A1!", "pb ok A1",
           "pb ok A1 no A2", "pb ok all", "  ok A3  "]
NOT_ANSWERS = ["probe says hello", "Run pitboard board --plain and act on what the operator answered.",
               "If the operator answered A1 (ok A1 or no A1), act on it.", "pb", "pb all", "pb A1", "pb ok",
               "ok", "ok A1 and then deploy", "okay A1", ""]


def fixture(tool, prompt=None):
    with open(os.path.join(HERE, "fixtures", "hooks", "pre-tool-use", tool + ".json"), encoding="utf-8") as f:
        obj = json.load(f)
    obj["session_id"] = SID
    if prompt is not None:
        obj["tool_input"]["prompt"] = prompt
    return obj


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == "", (argv, code, err.getvalue())
    return out.getvalue()


def made_lane(root, monkeypatch):
    """A Pit Board home of its own with one lane and three open asks, A1 to A3, each with a suggested answer."""
    monkeypatch.setenv("PITBOARD_HOME", str(root / "pb"))
    monkeypatch.setenv("HOME", str(root / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(root / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    run("hook", "session-start", stdin=json.dumps({"session_id": SID, "hook_event_name": "SessionStart",
                                                   "cwd": "/home/user/project", "session_title": NAME, "source": "startup"}))
    for title in ("Merge now?", "Second?", "Third?"):
        run("add", "--lane", KEY, "--title", title, "--suggested", "yes")


@pytest.fixture
def home(tmp_path, monkeypatch):
    made_lane(tmp_path, monkeypatch)
    return tmp_path


def lane_log():
    with open(store.log_path(KEY), "rb") as f:
        return f.read()


def by_the_operator(before):
    """The events the lane's log gained that are the operator's."""
    return [e for e in (json.loads(ln) for ln in lane_log()[len(before):].decode().splitlines() if ln.strip())
            if "operator" in json.dumps(e)]


def refusal(out, tool, text):
    """The faults of a refusal: its form, its words, and that the prompt's text is not in it."""
    try:
        got = json.loads(out)["hookSpecificOutput"]
    except (ValueError, KeyError, TypeError):
        return [f"{tool}, {text!r}: no refusal was printed: {out!r}"]
    reason = got.get("permissionDecisionReason", "")
    return [f"{tool}, {text!r}: {what}" for what, wrong in [
        (f"the form is {sorted(got)}", sorted(got) != ["hookEventName", "permissionDecision", "permissionDecisionReason"]),
        ("it is not a refusal of a PreToolUse call", (got.get("hookEventName"), got.get("permissionDecision")) != ("PreToolUse", "deny")),
        (f"the words are not the refusal's: {reason!r}", reason != hooks.NOT_SCHEDULED.format(tool=tool)),
        ("the prompt's text is repeated", text.strip() in out),
    ] if wrong]


def test_G7_2_P136_the_two_recorded_inputs_hold_the_tools_name_and_the_prompt():
    for tool in TOOLS:
        obj = fixture(tool)
        assert obj["hook_event_name"] == "PreToolUse" and obj["tool_name"] == tool
        assert isinstance(obj["tool_input"]["prompt"], str) and obj["tool_input"]["prompt"].startswith("probe says hello")
        assert not hooks.reads_as_an_answer(obj["tool_input"]["prompt"])          # the recorded prompt is no answer


def test_G7_2_P136_a_prompt_that_reads_as_an_answer_is_not_scheduled_and_its_text_is_not_repeated(home):
    faults, before = [], lane_log()
    for tool in TOOLS:
        for text in ANSWERS:
            faults += refusal(run("hook", "pre-tool-use", stdin=json.dumps(fixture(tool, text))), tool, text)
            line = (home / "pb" / "logs" / "pitboard.log").read_text().splitlines()[-1]
            if f" pre-tool-use {KEY} refused {tool}: its prompt reads as an answer v=" not in line or text.strip() in line:
                faults.append(f"{tool}, {text!r}: the log line is {line!r}")
    assert not faults, "\n".join(faults)
    assert lane_log() == before                                                   # and nothing is recorded for it


def test_G7_2_P136_any_other_prompt_is_scheduled_as_before(home):
    n = len((home / "pb" / "logs" / "pitboard.log").read_text().splitlines())
    for tool in TOOLS:
        for text in NOT_ANSWERS:
            assert run("hook", "pre-tool-use", stdin=json.dumps(fixture(tool, text))) == "", (tool, text)
    assert len((home / "pb" / "logs" / "pitboard.log").read_text().splitlines()) == n     # and no log line for it


def test_G7_2_P136_what_is_refused_is_what_the_prompt_hook_would_record_as_the_operators(tmp_path, monkeypatch):
    """The two readers are held together: a text is refused where, typed, it records something as the operator's, and
    only there. Each text meets a lane of its own with A1 to A3 open."""
    faults = []
    for i, text in enumerate(ANSWERS + NOT_ANSWERS):
        made_lane(tmp_path / str(i), monkeypatch)
        before = lane_log()
        refused = run("hook", "pre-tool-use", stdin=json.dumps(fixture("CronCreate", text))) != ""
        assert lane_log() == before
        run("hook", "user-prompt-submit", stdin=json.dumps({"session_id": SID, "hook_event_name": "UserPromptSubmit",
                                                            "cwd": "/home/user/project", "session_title": NAME,
                                                            "prompt": text}))
        recorded = bool(by_the_operator(before))
        if refused != recorded:
            faults.append(f"{text!r}: refused where scheduled: {refused}; recorded as the operator's where typed: {recorded}")
        if (text in ANSWERS) != refused:
            faults.append(f"{text!r}: refused: {refused}")
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("change", [
    lambda o: o.update(tool_name="Bash"),
    lambda o: o.update(tool_input="ok A1"),
    lambda o: o.update(tool_input={"prompt": ["ok A1"]}),
    lambda o: o.update(tool_input={"cron": "* * * * *"}),
    lambda o: o.pop("tool_input"),
    lambda o: o.pop("tool_name"),
    lambda o: o.pop("session_id"),
], ids=["another tool", "an input that is no object", "a prompt that is no text", "no prompt", "no input", "no tool name",
        "no session id"])
def test_G7_2_P136_an_input_the_hook_cannot_read_stops_no_tool(home, change):
    obj = fixture("CronCreate", "ok A1")
    change(obj)
    out = run("hook", "pre-tool-use", stdin=json.dumps(obj))
    if "session_id" in obj or obj.get("tool_name") != "CronCreate" or not isinstance(obj.get("tool_input"), dict):
        assert out == "", out
    else:                                    # the prompt is read without a lane: refused all the same, logged without one
        assert not refusal(out, "CronCreate", "ok A1"), out


def test_G7_2_P136_the_plugins_own_hook_list_runs_it_for_the_two_tools_and_no_other():
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        listed = json.load(f)["hooks"]
    assert [e.get("matcher") for e in listed["PreToolUse"]] == ["CronCreate|ScheduleWakeup"]
    (entry,) = listed["PreToolUse"][0]["hooks"]
    other = listed["UserPromptSubmit"][0]["hooks"][0]         # the same line and the same time limit as the prompt hook's
    assert entry == dict(other, command=other["command"].replace("hook user-prompt-submit", "hook pre-tool-use"),
                         onFailure="continue")          # P278: a failing hook before a tool call lets the call go ahead
    assert entry["command"] != other["command"]


def test_G7_2_P136_the_hooks_own_command_line_refuses_as_claude_code_runs_it(tmp_path):
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        cmd = json.load(f)["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=ROOT, HOME=str(tmp_path / "h"), PITBOARD_HOME=str(tmp_path / "pb"))
    for text, refused in (("no A2", True), ("probe says hello", False)):
        r = subprocess.run([claude_code_shell("sh"), "-c", cmd], input=json.dumps(fixture("ScheduleWakeup", text)),
                           capture_output=True, text=True, env=with_python(env), timeout=60)
        assert r.returncode == 0 and r.stderr == "", (r.returncode, r.stderr)
        assert (not refusal(r.stdout, "ScheduleWakeup", text)) if refused else r.stdout == "", r.stdout
    assert not (tmp_path / "pb" / "lanes.json").exists() and not (tmp_path / "pb" / "lanes").exists()   # no lane is made by it


def test_G7_2_P136_the_refusals_words_name_what_was_refused_and_the_step():
    said = hooks.NOT_SCHEDULED.format(tool="CronCreate")
    assert "CronCreate" in said and "Nothing was scheduled" in said and "pitboard board --plain" in said
    assert "Pit Board refused this CronCreate call: its prompt reads as the operator's answer to an ask" in said
    assert "typed" in said and len(said) < 420 and "\n" not in said
