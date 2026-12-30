"""P342 (G6.2): a tool with no Claude Code session can lean on Pit Board's door.

Asked 2026-12-20 by the makers of a tool that runs with no session and records asks through Pit Board: which words and
codes can it lean on? The JSON keys, the exit codes and the check line were held by tests of their own; the walk such a
tool makes was held by none. It is made here through the home's own copy of the command, in a child process that is
handed a home and a small PATH and nothing else: no session, no lane, no PITBOARD_HOME. On Windows the copy is Python
on the home's launch.py, and the words come on standard input with the check line. A change that turns this red is a
change for every such tool: the CHANGELOG names it.
"""
import io
import json
import os
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, as_person
from pitboard import __version__, cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ON_WINDOWS = os.name == "nt"
KEY = "sister-tool"                                             # a lane of the tool's own, named by --lane alone
CHECK = "check: \u00e9\u2713"                                   # written out: the tool holds these bytes, not our name
TITLE, ANSWER, REASON = 'Renew "the" certificate \u2014 today?', "yes, renew it", "the certificate is renewed"
# what a tool gives as words, by command: as arguments, or one `name: value` line each on standard input
ROADS = ["standard input"] if ON_WINDOWS else ["arguments", "standard input"]


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A made home as setup leaves it: Pit Board in Claude Code's plugin list, and its own copy in ~/.pitboard."""
    home = tmp_path / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "version": __version__, "installPath": ROOT}]}}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(k, raising=False)
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err)
    assert code == 0 and (home / ".pitboard" / "bin" / "pitboard").is_file(), out.getvalue() + err.getvalue()
    return home


def tool(home, road, *argv, words=()):
    """One call as the tool makes it: (exit code, what it printed on standard output). The child is handed HOME and a
    small PATH; Windows itself needs SystemRoot to start any program, and there the suite names the home as
    USERPROFILE too. Nothing of a session, and no mark of a shell."""
    env, stdin = {"HOME": str(home), "PATH": NO_CLAUDE_PATH}, None
    if ON_WINDOWS:
        env.update(SystemRoot=os.environ["SystemRoot"], PITBOARD_WORDS_WHOLE="")
    argv = list(argv) + ["--lane", KEY]
    if words and road == "arguments":
        argv += [w for name, value in words for w in ("--" + name, value)]
    elif words:
        argv += ["--words", "-"]
        stdin = ("\n".join([CHECK] + [f"{name}: {value}" for name, value in words]) + "\n").encode("utf-8")
    line, env = as_person(home / ".pitboard", argv, env)
    r = subprocess.run(line, env=env, cwd=str(home), timeout=120, capture_output=True,
                       **({"input": stdin} if stdin else {"stdin": subprocess.DEVNULL}))
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


@pytest.mark.parametrize("road", ROADS)
def test_G6_2_P342_a_tool_with_no_session_walks_an_ask_through_the_homes_own_copy(home, road):
    faults = []

    def call(what, code, *argv, words=()):
        """The call with --json: its exit code, and the one object it prints."""
        got, out, err = tool(home, road, *argv, "--json", words=words)
        try:
            obj = json.loads(out)
        except ValueError:
            obj = {}
        if set(obj) != {"ok", "exit", "message", "ids", "asks", "data"}:
            faults.append(f"{what}: the object's keys are {sorted(obj)}")
        if got != code or obj.get("exit") != code or obj.get("ok") is not (code == 0) or err:
            faults.append(f"{what}: exit {got}, not {code}; printed {out!r}, and on standard error {err!r}")
        return obj

    def holds(what, obj, *want):
        """The asks an answer holds: each by its ID, its status in the written word, and its answer."""
        rows = [(a["ask"], a["status"], a["answer"]) for a in obj.get("asks") or []]
        if rows != list(want):
            faults.append(f"{what}: holds {rows}, not {list(want)}")

    first = call("list before the first add", 3, "list")
    holds("list before the first add", first)
    if f"no asks are on record here for the lane {KEY}" not in first.get("message", ""):
        faults.append(f"list before the first add does not say why: {first}")

    made = call("add", 0, "add", words=[("title", TITLE), ("suggested", ANSWER)])
    holds("add", made, ("A1", "open", None))
    assert made.get("ids") == ["A1"] and len(made["asks"]) == 1, (made, faults)
    uid = made["asks"][0]["uid"]
    if made["asks"][0]["title"] != TITLE:
        faults.append(f"add: the title is not the one given: {made['asks'][0]['title']!r}")
    second = call("add a second", 0, "add", words=[("title", "Clear the old one?"), ("suggested", "yes")])
    holds("add a second", second, ("A2", "open", None))
    uid2 = second["asks"][0]["uid"]

    holds("list", call("list", 0, "list"), ("A1", "open", None), ("A2", "open", None))
    code, text, err = tool(home, road, "list")                   # the plain list, as a person reads it
    if code != 0 or err or "A1" not in text or "A2" not in text:
        faults.append(f"the plain list: exit {code}, {text!r}, {err!r}")
    shown = call("show by uid", 0, "show", uid)
    holds("show by uid", shown, ("A1", "open", None))
    if [a.get("uid") for a in shown.get("asks") or []] != [uid]:
        faults.append(f"show by uid shows another ask: {shown}")

    holds("answer", call("answer by uid", 0, "answer", uid, words=[("answer", ANSWER)]), ("A1", "answered", ANSWER))
    holds("list after the answer", call("list after the answer", 0, "list"), ("A2", "open", None))
    code, text, err = tool(home, road, "list")
    if code != 0 or err or "A1" in text or "A2" not in text:
        faults.append(f"the plain list after the answer does not show open asks alone: exit {code}, {text!r}, {err!r}")
    holds("list --all", call("list --all", 0, "list", "--all"), ("A1", "answered", ANSWER), ("A2", "open", None))

    gone = call("withdraw by uid", 0, "withdraw", uid, words=[("reason", REASON)])
    if gone.get("ids") != ["A1"]:
        faults.append(f"withdraw does not name the ask it took: {gone}")
    holds("show after the withdraw", call("show after the withdraw", 0, "show", uid), ("A1", "withdrawn", ANSWER))
    again = call("withdraw again", 5, "withdraw", uid, words=[("reason", REASON)])
    if "is withdrawn" not in again.get("message", ""):
        faults.append(f"withdraw again does not name the status it met: {again}")
    call("done by uid", 0, "done", uid2)                          # the fourth status, on the second ask
    holds("list at the end", call("list at the end", 0, "list"))
    holds("list --all at the end", call("list --all at the end", 0, "list", "--all"),
          ("A1", "withdrawn", ANSWER), ("A2", "done", None))
    none = call("show of one that is not there", 4, "show", "0" * 32)
    holds("show of one that is not there", none)
    call("show of an ID that is not there", 4, "show", "A9")
    if (home / ".pitboard" / "lanes.json").exists() and json.loads((home / ".pitboard" / "lanes.json").read_text()):
        faults.append("a session is in the lane map, and there was none")
    assert not faults, "\n".join(faults)
