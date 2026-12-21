"""P218 (G3.5): a command that still cannot take its lane after one more wait says that what it was given was NOT
recorded, and to run the same command again; the skill tells the agent what exit 7 means; commands of two sessions of
one lane, one per process as agents run them, each record their ask or say that it was not recorded.

Seen 2026-12-06 three times on CI's Windows runners: one of two programs adding asks to one lane gave up with lane
busy. The command's words said only that the next run would wait; nothing said the ask was not on the board, and the
skill did not say what exit 7 means, so an agent could go on as if the operator had been asked.

No wait here is timed by a clock. A holder process keeps the lane's lock and lets go on an event: the command's
child has ended, or the child has started its second try. That child is the real cli.main in a process of its own,
with store.append (the name cli._write calls, through the module) wrapped in that child only: the call that follows
a LaneBusy raised in that child writes a marker before it goes on. Nothing of this is in the product.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import warnings

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH = os.path.join(ROOT, "pitboard", "launch.py")
SID = "p218-session-1"
BOUND = 60                              # seconds a holder or a child may take before the test fails, saying which
AGAIN = "Run the same command again: it waits for the other command again."

HOLDER = """
import os, sys, time
sys.path.insert(0, sys.argv[1])
from pitboard import store
key, held, go, stop = sys.argv[2:6]
with store.LaneLock(key, timeout=30):
    open(held, "w").close()
    end = time.monotonic() + %d
    while not (os.path.exists(go) or os.path.exists(stop)) and time.monotonic() < end:
        time.sleep(0.01)
sys.exit(0 if os.path.exists(go) else 3)
""" % BOUND

WRAPPED = """
import sys
sys.path.insert(0, sys.argv[1])
from pitboard import cli, store
mark, argv = sys.argv[2], sys.argv[3:]
real, busy = store.append, []
def append(*a, **k):
    if busy:                                       # the call that follows a LaneBusy raised in this child
        with open(mark, "a") as f:
            f.write("retry\\n")
    try:
        return real(*a, **k)
    except store.LaneBusy:
        busy.append(1)
        raise
store.append = append
sys.exit(cli.main(argv))
"""


def _cmd(*argv):
    if os.name == "nt":
        return [sys.executable, "-I", LAUNCH] + list(argv)
    return [os.path.join(ROOT, "bin", "pitboard")] + list(argv)


@pytest.fixture
def world(tmp_path):
    """A home of its own, with a lane made by the session-start hook and one open ask in it, A1."""
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PITBOARD_HOME=str(tmp_path / "pb"), COLUMNS="100",
               CLAUDE_CODE_SESSION_ID=SID)
    w = {"env": env, "tmp": tmp_path}
    hook = json.dumps({"session_id": SID, "hook_event_name": "SessionStart", "cwd": str(tmp_path),
                       "transcript_path": str(tmp_path / "none.jsonl"), "session_title": "Shared",
                       "source": "startup"})
    r = run(w, _cmd("hook", "session-start"), stdin=hook)
    assert r.returncode == 0 and "Pit Board" in r.stdout, r
    w["key"] = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"].split("(key ", 1)[1].split(")", 1)[0]
    env["PITBOARD_LANE"] = w["key"]
    r = run(w, _cmd("add", "--title", "Which region first?", "--suggested", "eu"))
    assert r.returncode == 0 and r.stdout.startswith("A1"), r
    return w


def run(w, cmd, stdin="", env=None):
    return subprocess.run(cmd, input=stdin, env=env or w["env"], cwd=str(w["tmp"]), capture_output=True, text=True,
                          encoding="utf-8", timeout=BOUND)


def wrapped(w, mark, *argv):
    return [sys.executable, "-I", "-c", WRAPPED, ROOT, mark] + list(argv)


def log_bytes(w):
    p = os.path.join(w["env"]["PITBOARD_HOME"], "lanes", w["key"] + ".jsonl")
    with open(p, "rb") as f:
        return f.read()


def asks(w):
    """Every ask of the lane, as `pitboard list --all --json` gives it: {ask ID: ask}."""
    r = run(w, _cmd("list", "--all", "--json"))
    assert r.returncode == 0, r
    return {a["ask"]: a for a in json.loads(r.stdout)["asks"]}


class Holder:
    """A process that keeps the lane's lock until the file `go` (or `stop`) is there; `held` once it has it."""

    def __init__(self, w, go):
        d = tempfile.mkdtemp(dir=str(w["tmp"]))
        self.held, self.go, self.stop = os.path.join(d, "held"), go, os.path.join(d, "stop")
        self.p = subprocess.Popen([sys.executable, "-I", "-c", HOLDER, ROOT, w["key"], self.held, go, self.stop],
                                  env=w["env"], cwd=str(w["tmp"]))
        end = time.monotonic() + BOUND
        while not os.path.exists(self.held):
            assert self.p.poll() is None, f"the holder ended with {self.p.returncode} before it held the lock"
            assert time.monotonic() < end, f"the holder did not hold the lane's lock in {BOUND} s"
            time.sleep(0.01)

    def end(self):
        """Let go (if `go` never came) and say how it ended: 0 when it let go on `go`."""
        open(self.stop, "w").close()
        return self.p.wait(timeout=BOUND)


CASES = {
    "add": (("add", "--title", "Ship it today?", "--suggested", "yes"), "NOT recorded: your ask.",
            lambda before, after: len(after) == len(before) + 1),
    "answer": (("answer", "A1", "--answer", "eu"), "NOT recorded: your answer to A1.",
               lambda before, after: after["A1"]["status"] == "answered"),
    "done": (("done", "A1", "--note", "shipped"), "NOT marked done: A1.",
             lambda before, after: after["A1"]["status"] == "done"),
    "withdraw": (("withdraw", "A1", "--reason", "not needed"), "NOT withdrawn: A1.",
                 lambda before, after: after["A1"]["status"] == "withdrawn"),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_G3_5_P218_a_command_that_cannot_take_the_lane_says_nothing_was_recorded_and_the_same_command_records_it(
        world, name):
    argv, words, recorded = CASES[name]
    before, log = asks(world), log_bytes(world)
    holder = Holder(world, os.path.join(str(world["tmp"]), "never"))
    try:
        r = run(world, _cmd(*argv))                    # the holder keeps the lock until this child has ended
    finally:
        holder.end()
    assert (r.returncode, r.stdout) == (7, ""), r
    assert r.stderr == f"pitboard: lane busy: {world['key']}\n{words}\n{AGAIN}\n", r.stderr
    assert log_bytes(world) == log, "the lane's log changed though the command said nothing was recorded"
    again = run(world, _cmd(*argv))                    # the holder is gone: the same command records it
    assert again.returncode == 0, again
    assert recorded(before, asks(world)), (name, asks(world))


def test_G3_5_P218_a_long_list_of_ids_keeps_the_verdict_where_the_line_is_cut(world):
    """The verdict stands first. Since P339 a stop is never cut: the line is wrapped by whole words, so every ID is
    there, and the verdict still leads (before P339 the cut at the width took IDs, never the verdict)."""
    ids = [f"A{n}" for n in range(1, 41)]
    holder = Holder(world, os.path.join(str(world["tmp"]), "never"))
    try:
        r = run(world, _cmd("ok", *ids))
    finally:
        holder.end()
    lines = r.stderr.split("\n")
    assert r.returncode == 7 and len(lines) > 4 and lines[-1] == "", r
    assert lines[0] == f"pitboard: lane busy: {world['key']}" and lines[-2] == AGAIN, lines
    full = "NOT recorded: your answers to " + ", ".join(ids) + "."
    assert len(full) > 100, "the list of IDs is not longer than the width: the case reads nothing"
    verdict = lines[1:-2]
    assert verdict[0].startswith("NOT recorded: your answers to A1, A2, A3") and " ".join(verdict) == full, verdict
    assert all(len(ln) <= 100 and not ln.endswith("…") for ln in verdict), verdict                      # P339


def test_G3_5_P218_a_command_waits_once_more_before_it_stops(world):
    mark = os.path.join(str(world["tmp"]), "retry.mark")
    holder = Holder(world, mark)                       # lets go when the command has started its second try
    try:
        r = run(world, wrapped(world, mark, "add", "--title", "Ship it today?", "--suggested", "yes"))
    finally:
        how = holder.end()
    assert os.path.exists(mark), f"the command never tried again: it ended with {r.returncode}: {r.stderr!r}"
    assert how == 0, f"the holder ended with {how}"
    assert r.returncode == 0 and r.stdout.startswith("A2"), r
    assert asks(world)["A2"]["title"] == "Ship it today?"


def test_G3_5_two_live_sessions_one_lane_unique_ids(world):
    """Two sessions of one lane add asks at once, one command per process as agents run them, while another
    program keeps the lane busy until the first of them tries again. Each command records its ask, or says that it
    did not and the lane's log has no such ask; the short IDs of what was recorded are all different."""
    mark = os.path.join(str(world["tmp"]), "retry.mark")
    holder = Holder(world, mark)
    started, errs = [], []
    try:
        for s in ("1", "2"):
            env = dict(world["env"], CLAUDE_CODE_SESSION_ID=f"p218-session-{s}")
            for n in range(8):
                title = f"Question {n} of session {s}?"
                # read as test 1 reads (text, UTF-8, universal newlines): on Windows the child's lines end \r\n (D9)
                out, err = (tempfile.TemporaryFile("w+", encoding="utf-8", dir=str(world["tmp"])) for _ in "oe")
                cmd = wrapped(world, mark, "add", "--title", title, "--suggested", "yes")
                started.append((title, subprocess.Popen(cmd, env=env, cwd=str(world["tmp"]), stdout=out, stderr=err),
                                out, err))
        ended = []
        for title, p, out, err in started:
            try:
                code = p.wait(timeout=BOUND)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
                code = None
            out.seek(0)
            err.seek(0)
            ended.append((title, code, out.read(), err.read()))
    finally:
        how = holder.end()
    assert os.path.exists(mark) and how == 0, f"no command tried again while the lane was busy (holder: {how})"
    recorded = [e for e in ended if e[1] == 0]
    stopped = [e for e in ended if e[1] == 7]
    assert len(recorded) + len(stopped) == 16, [(t, c, err[-300:]) for t, c, _, err in ended if c not in (0, 7)]
    # the words of a stopped command are read only when one stopped, and how many stop is the runner's timing: the
    # log says how many, so a run read by name shows whether the check below ran (the skill's owner, 2026-12-07)
    warnings.warn("G3.5 two live sessions: {} of 16 commands stopped with lane busy (exit 7)".format(len(stopped)))
    assert recorded, "every command stopped with lane busy: none was recorded"
    lane = asks(world)
    by_title = {a["title"]: a["ask"] for a in lane.values()}
    ids = [out.split(" ", 1)[0] for _, _, out, _ in recorded]
    assert len(set(ids)) == len(ids) == len(recorded), ids
    for title, _, out, _ in recorded:
        assert by_title.get(title) == out.split(" ", 1)[0], (title, out, by_title.get(title))
    for title, _, out, err in stopped:
        assert out == "" and err == f"pitboard: lane busy: {world['key']}\nNOT recorded: your ask.\n{AGAIN}\n", err
        assert title not in by_title, f"{title!r} said NOT recorded and is in the lane's log"
    assert len(lane) == 1 + len(recorded), sorted(lane)
