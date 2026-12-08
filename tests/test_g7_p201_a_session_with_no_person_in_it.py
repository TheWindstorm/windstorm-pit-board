"""P201 (G7.7): in a session with no person in it, no hook of Pit Board's adds anything to the agent's context or
blocks a prompt, and none leaves a lane row, a lock, an activity mark or an env line behind; the hook's log line
stays. A session with a person in it is as before.

Such a session is told by facts of the process, never by the name of the program that started it: Claude Code's
entrypoint begins "sdk-" (it is "sdk-cli" under -p and with stream-json), CLAUDE_CODE_SESSION_ATTENDED is 0, or the
session's own process (CLAUDE_PID) was started with -p or --print. A fact that cannot be read leaves the session a
person's.

Seen 2026-12-05: a chat-gateway agent on a Linux server hands the machine's own Claude Code each message with -p,
--setting-sources user and --resume, or keeps one stream-json process for many. User-scope plugins load there, so
Pit Board's hooks ran with no person at a terminal: the reminder went into the agent's context and named an operator,
and each turn wrote a lane row, an activity mark and an env line.

The hooks run here as Claude Code runs them, one process per event, with the facts a gateway's Claude Code gives. The
session's own process is a stand-in that sleeps, started with the arguments a gateway passes; it is ended here.
"""
import json
import os
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH = os.path.join(ROOT, "pitboard", "launch.py")
BOUND = 60
SID = "a1b2c3d4-p201-0000-0000-000000000001"
PROC_ARGS = os.path.isdir("/proc/self") and os.path.exists("/proc/self/cmdline")   # where a process's arguments read


def _cmd(*argv):
    if os.name == "nt":
        return [sys.executable, "-I", LAUNCH] + list(argv)
    return [os.path.join(ROOT, "bin", "pitboard")] + list(argv)


class Session:
    """A stand-in for the session's own process (CLAUDE_PID), started with the arguments given, and the hooks run
    with that session's facts."""

    def __init__(self, tmp, argv, facts):
        self.tmp = tmp
        self.p = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(%d)" % BOUND] + list(argv))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
        env.update(HOME=str(tmp / "home"), USERPROFILE=str(tmp / "home"), PITBOARD_HOME=str(tmp / "pb"),
                   CLAUDE_ENV_FILE=str(tmp / "env-file"), CLAUDE_PID=str(self.p.pid), COLUMNS="100", **facts)
        (tmp / "home").mkdir(exist_ok=True)
        self.env = env

    def hook(self, name, event, **fields):
        inp = dict({"session_id": SID, "hook_event_name": event, "cwd": str(self.tmp),
                    "transcript_path": str(self.tmp / "none.jsonl")}, **fields)
        return subprocess.run(_cmd("hook", name), input=json.dumps(inp), env=self.env, cwd=str(self.tmp),
                              capture_output=True, text=True, encoding="utf-8", timeout=BOUND)

    def end(self):
        self.p.kill()
        self.p.wait(timeout=BOUND)


def _kept(tmp):
    """Every file the hooks left, but the log: (path under Pit Board's home or the env file, ...)."""
    pb = tmp / "pb"
    found = sorted(os.path.relpath(os.path.join(d, f), str(pb)).replace(os.sep, "/")
                   for d, _, fs in os.walk(str(pb)) for f in fs)
    kept = [p for p in found if not p.startswith("logs/pitboard.log")]
    if (tmp / "env-file").exists() and (tmp / "env-file").read_text(encoding="utf-8"):
        kept.append("the env file: " + (tmp / "env-file").read_text(encoding="utf-8").strip())
    return kept


GATEWAY = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli", "CLAUDE_CODE_SESSION_ATTENDED": "0"}
PROMPTS = ("hello there", "ok A1", "no A1", "yes all", "pb", "/board", "pb all")
WAYS = {  # how a chat gateway hands Claude Code its messages: the arguments of the session's process, and its turns
    "a fresh -p run per message, with --resume": (
        ["-p", "--setting-sources", "user", "--resume", SID], [("resume", [p]) for p in PROMPTS]),
    "one stream-json process kept for many messages": (
        ["--print", "--input-format", "stream-json", "--output-format", "stream-json", "--setting-sources", "user"],
        [("startup", list(PROMPTS))]),
}


@pytest.mark.parametrize("way", sorted(WAYS))
def test_G7_7_P201_a_session_with_no_person_in_it_gets_no_reminder_and_keeps_nothing(tmp_path, way):
    argv, runs = WAYS[way]
    s = Session(tmp_path, argv, GATEWAY)
    said = []
    try:
        for source, prompts in runs:
            said.append(("session-start", s.hook("session-start", "SessionStart", source=source)))
            for p in prompts:
                said.append(("user-prompt-submit " + p, s.hook("user-prompt-submit", "UserPromptSubmit", prompt=p)))
                said.append(("stop", s.hook("stop", "Stop", stop_hook_active=False)))
            said.append(("cwd-changed", s.hook("cwd-changed", "CwdChanged", old_cwd=str(tmp_path),
                                                new_cwd=str(tmp_path / "home"))))
        said.append(("session-end", s.hook("session-end", "SessionEnd", reason="other")))
    finally:
        s.end()
    wrong = [(n, r.returncode, r.stdout[:200], r.stderr[:200]) for n, r in said if (r.returncode, r.stdout) != (0, "")]
    assert not wrong, wrong                              # nothing into the context, no prompt blocked or answered
    assert _kept(tmp_path) == [], _kept(tmp_path)        # no lane row, no lock, no activity mark, no env line
    with open(str(tmp_path / "pb" / "logs" / "pitboard.log"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    assert len(lines) == len(said), (len(said), lines)  # the hook's log line stays: one per hook run


FACTS = {  # each fact alone tells a session with no person in it
    "an entrypoint of an SDK": ({"CLAUDE_CODE_ENTRYPOINT": "sdk-ts"}, []),
    "Claude Code says no one attends it": ({"CLAUDE_CODE_SESSION_ATTENDED": "0"}, []),
    "-p among the session's arguments": ({}, ["-p", "what is on the board?"]),
    "--print= among the session's arguments": ({}, ["--print=true"]),
}


@pytest.mark.parametrize("fact", sorted(FACTS))
def test_G7_P201_each_fact_alone_tells_a_session_with_no_person_in_it(tmp_path, fact):
    facts, argv = FACTS[fact]
    if argv and not PROC_ARGS:
        pytest.skip("another process's arguments are read where the system shows them as a file (Linux); elsewhere "
                    "this fact is not read and the other facts tell it")
    s = Session(tmp_path, argv, facts)
    try:
        r = s.hook("session-start", "SessionStart", source="startup")
        p = s.hook("user-prompt-submit", "UserPromptSubmit", prompt="ok A1")
    finally:
        s.end()
    assert (r.returncode, r.stdout, p.returncode, p.stdout) == (0, "", 0, ""), (r, p)
    assert _kept(tmp_path) == [], _kept(tmp_path)


PERSONS = {  # a session with a person in it, or one whose facts could not be read, is as before
    "a terminal session": ({"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"}, ["--resume", SID]),
    "a desktop or editor host": ({"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}, []),
    "no fact given": ({}, []),
}


@pytest.mark.parametrize("who", sorted(PERSONS))
def test_G7_P201_a_session_with_a_person_in_it_gets_the_reminder_as_before(tmp_path, who):
    facts, argv = PERSONS[who]
    s = Session(tmp_path, argv, facts)
    try:
        r = s.hook("session-start", "SessionStart", source="startup")
    finally:
        s.end()
    assert r.returncode == 0, r
    context = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "Pit Board: you are lane" in context and "pitboard add" in context, context
    kept = _kept(tmp_path)
    assert "lanes.json" in kept and any(k.startswith("the env file: export PITBOARD_LANE=") for k in kept), kept


def test_G7_P201_a_session_whose_process_is_gone_is_a_persons(tmp_path):
    """The session's own process cannot be read (it has ended, or the number is not a process): a person's."""
    s = Session(tmp_path, ["-p"], {})
    s.end()
    deadline = time.monotonic() + BOUND
    while os.path.exists(f"/proc/{s.p.pid}") and time.monotonic() < deadline:
        time.sleep(0.01)
    r = s.hook("session-start", "SessionStart", source="startup")
    assert r.returncode == 0 and "Pit Board: you are lane" in r.stdout, r
