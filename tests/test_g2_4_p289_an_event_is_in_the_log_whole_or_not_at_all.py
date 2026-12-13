"""P289 (G2.4): an event is in the lane's log whole or not at all, and what could not be written whole is said not
recorded; a half line that is there already never takes the next one with it.

Seen 2026-12-13 on Linux, on a real full disk (a small private tmpfs, a throwaway home, the hook run as Claude Code
runs it), on 0.1.5 and on the release head: the operator typed "ok A1"; the disk filled inside the line, the write put
down a part of it and said no error, and the hook said "the operator approved A1". The log held 149 bytes with no line
feed and A1 stayed open. When the disk had room again, `add` said "A38 recorded": its line was joined to the half one,
and A38 was in no list and on no board.

A write to a file may put down less than it was given and say so only by the number it returns; a disk that is full
says so at the next write. Each world here has the lane's log written by a stand-in for that write (a short write, no
room at the first byte, room for one line of two), or its fsync refused, or the cutting back refused; one has a log
that already ends in half a line. For each: what the hook says, what the log holds byte for byte, and the next add.
The last test has the kernel itself make the short write: a child process with a limit on the size of the files it
writes (Linux and macOS; on Windows there is no such limit, and the stand-in is the test).
"""
import errno
import io
import json
import os
import subprocess
import sys

import pytest

from pitboard import cli, lane as L, store

SID = "00000000-0000-4000-8000-000000000289"
NAME = "Whole Or Not"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS", "PITBOARD_HUB_URL"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def run(*argv, stdin=None):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin or "")
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def hook(event, **more):
    obj = dict({"session_id": SID, "hook_event_name": event, "source": "startup", "cwd": "/home/user/project",
                "session_title": NAME}, **more)
    code, out, err = run("hook", event, stdin=json.dumps(obj))
    assert code == 0 and err == "", (code, err)
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def a_lane_with_open_asks(n):
    hook("session-start")
    key = L.read_map()[SID]["lane"]
    for i in range(n):
        assert run("add", "--lane", key, "--title", f"Merge {i + 1} now?", "--suggested", "yes")[0] == 0
    hook("user-prompt-submit", prompt="What is next?")       # the reminder is given here, not with the answer below
    return key


def status(key):
    return {a["ask"]: a["status"] for a in store.read_state(key)["asks"]}


def log_bytes(key):
    """The log's bytes. On Windows a descriptor opened without O_BINARY may write a line feed as CR LF: read as one
    line feed there, so each check below means the same on every system."""
    with open(store.log_path(key), "rb") as f:
        raw = f.read()
    return raw.replace(b"\r\n", b"\n") if os.name == "nt" else raw


def ask_of(line):
    """The ask a log line holds, or None where the bytes are not one whole event."""
    try:
        return json.loads(line.decode("utf-8"))["ask"]
    except (ValueError, KeyError, TypeError):
        return None


class Disk:
    """A stand-in for the writes to one lane's log, and only to it: its file numbers are taken where os.open opens
    that path. `room` is how many more bytes the disk takes (None: no limit); past it a write puts down what fits,
    returns that number and says no error, and the next one says the disk is full, as a real full disk does.
    `upto_line_feed` gives room up to and with the first line feed of the next write (one line of two)."""

    def __init__(self, monkeypatch, path, room=None, upto_line_feed=False, fsync_error=None, cut_error=None):
        self.path, self.room, self.upto, self.fds = os.path.abspath(path), room, upto_line_feed, set()
        real_open, real_write, real_fsync, real_cut, real_close = (os.open, os.write, os.fsync, os.ftruncate,
                                                                   os.close)

        def opened(p, flags, *a, **k):
            fd = real_open(p, flags, *a, **k)
            if os.path.abspath(os.fspath(p)) == self.path:
                self.fds.add(fd)
            return fd

        def write(fd, data):
            if fd not in self.fds:
                return real_write(fd, data)
            data = bytes(data)
            if self.upto:
                self.upto, self.room = False, data.index(b"\n") + 1
            if self.room is None:
                return real_write(fd, data)
            if self.room == 0:
                raise OSError(errno.ENOSPC, "No space left on device")
            n = real_write(fd, data[:self.room])
            self.room -= n
            return n

        def fsync(fd):
            if fd in self.fds and fsync_error:
                raise fsync_error()
            return real_fsync(fd)

        def ftruncate(fd, length):
            if fd in self.fds and cut_error:
                raise cut_error()
            return real_cut(fd, length)

        def close(fd):
            self.fds.discard(fd)
            return real_close(fd)
        for name, f in (("open", opened), ("write", write), ("fsync", fsync), ("ftruncate", ftruncate),
                        ("close", close)):
            monkeypatch.setattr(os, name, f)


WORLDS = {
    "a short write, then a full disk": dict(room=60),
    "no room at the first byte": dict(room=0),
    "room for the first of two lines": dict(upto_line_feed=True),
    "the fsync refused": dict(fsync_error=lambda: OSError(errno.EIO, "Input/output error")),
}


@pytest.mark.parametrize("world", sorted(WORLDS))
def test_G2_4_P289_an_answer_that_could_not_be_written_whole_is_said_not_recorded_and_is_not_there(home, monkeypatch,
                                                                                                   world):
    key = a_lane_with_open_asks(2)
    before = log_bytes(key)
    typed = "ok A1 A2" if world == "room for the first of two lines" else "ok A1"
    faults = []
    with monkeypatch.context() as m:
        Disk(m, store.log_path(key), **WORLDS[world])
        said = hook("user-prompt-submit", prompt=typed)
    if "approved" in said or "not recorded" not in said or "typed again once" not in said:
        faults.append(f"{typed!r}, {world}: not said not recorded with its next step: {said!r}")
    if L._short(store.log_path(key)) not in said:
        faults.append(f"{typed!r}, {world}: the lane's log is not named as Pit Board prints a path: {said!r}")
    after = log_bytes(key)
    if after != before:
        faults.append(f"{typed!r}, {world}: the log is not as it was: {len(before)} bytes before, {len(after)} after, "
                      f"ending {after[-60:]!r}")
    if status(key) != {"A1": "open", "A2": "open"}:
        faults.append(f"{typed!r}, {world}: the asks are not both open: {status(key)}")
    code, out, _ = run("add", "--lane", key, "--title", "The next one?", "--suggested", "yes")
    if code != 0 or "A3" not in out or status(key).get("A3") != "open":
        faults.append(f"{world}: the next add is not in the list: exit {code}, {out!r}, {status(key)}")
    rest = log_bytes(key)[len(before):]
    if not rest.endswith(b"\n") or rest.count(b"\n") != 1 or ask_of(rest) != "A3":
        faults.append(f"{world}: the log after the next add is not the log before and one whole line: {rest!r}")
    assert not faults, "\n".join(faults)


def test_G2_4_P289_a_log_whose_cutting_back_was_refused_is_said_not_known_never_not_recorded(home, monkeypatch):
    """A short write and a full disk, and the log cannot be cut back to the length it had: a part of the line may be
    in it. The answer is said not known, never "not recorded" and never "approved"; the next add is whole and in the
    list all the same."""
    key = a_lane_with_open_asks(1)
    before = log_bytes(key)
    faults = []
    with monkeypatch.context() as m:
        Disk(m, store.log_path(key), room=60, cut_error=lambda: OSError(errno.EIO, "Input/output error"))
        said = hook("user-prompt-submit", prompt="ok A1")
    if "approved" in said or "not recorded" in said or "not known whether" not in said:
        faults.append(f"'ok A1', the cutting back refused: not said not known: {said!r}")
    if "pitboard board" not in said:
        faults.append(f"'ok A1', the cutting back refused: no step to see whether it waits: {said!r}")
    half = log_bytes(key)[len(before):]
    if len(half) != 60 or b"\n" in half:
        faults.append(f"the stand-in did not leave the 60 bytes it took: {half!r}")
    if status(key) != {"A1": "open"}:
        faults.append(f"'ok A1', the cutting back refused: {status(key)}")
    code, out, _ = run("add", "--lane", key, "--title", "The next one?", "--suggested", "yes")
    if code != 0 or "A2" not in out or status(key).get("A2") != "open":
        faults.append(f"after a half line was left: the next add is not in the list: exit {code}, {out!r}, "
                      f"{status(key)}")
    rest = log_bytes(key)[len(before) + len(half):]
    if not rest.startswith(b"\n") or ask_of(rest[1:]) != "A2" or not rest.endswith(b"\n"):
        faults.append(f"the next add after a half line: not a line feed and then one whole line: {rest!r}")
    assert not faults, "\n".join(faults)


def test_G2_4_P289_a_log_that_already_ends_in_half_a_line_never_takes_the_next_add_with_it(home):
    """A home that has a half line today (written by an earlier version on a disk that filled): the next add gets a
    line feed first, so its own line is whole, in the list and on the board."""
    key = a_lane_with_open_asks(1)
    with open(store.log_path(key), "ab") as f:
        f.write(log_bytes(key).splitlines(keepends=True)[-1][:149])
    before = log_bytes(key)
    code, out, _ = run("add", "--lane", key, "--title", "Lost before?", "--suggested", "yes")
    rest = log_bytes(key)[len(before):]
    faults = []
    if code != 0 or "A2" not in out or status(key).get("A2") != "open":
        faults.append(f"the add after a half line is not in the list: exit {code}, {out!r}, {status(key)}")
    if not rest.startswith(b"\n") or ask_of(rest[1:]) != "A2" or not rest.endswith(b"\n"):
        faults.append(f"the add after a half line: not a line feed and then one whole line: {rest!r}")
    code, out, _ = run("board", "--plain", "--lane", key)
    if "A2" not in out:
        faults.append(f"the add after a half line is not on the board: {out!r}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(os.name == "nt",
                    reason="Windows has no limit on the size of a file a process writes: the stand-in tests above")
def test_G2_4_P289_the_kernel_s_own_short_write_is_said_not_recorded(home, tmp_path):
    """The hook as Claude Code runs it, in a child whose files may grow to 40 bytes past the log's length: the kernel
    itself puts down a part of the line, says no error, and refuses the next write (EFBIG). The limit is the child's
    alone, so it also stops its state file and its own log; the answer is said not recorded and the log is as it was."""
    import resource
    key = a_lane_with_open_asks(1)
    before = log_bytes(key)
    limit = len(before) + 40

    def small_files():
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
    inp = json.dumps({"session_id": SID, "hook_event_name": "UserPromptSubmit", "prompt": "ok A1",
                      "cwd": "/home/user/project", "session_title": NAME})
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), "hook",
                        "user-prompt-submit"], input=inp, capture_output=True, text=True, timeout=60,
                       preexec_fn=small_files, env=dict(os.environ))
    said = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout else ""
    faults = []
    if r.returncode != 0 or "approved" in said or "not recorded" not in said:
        faults.append(f"'ok A1', the kernel's short write: exit {r.returncode}, not said not recorded: {said!r}, "
                      f"{r.stderr[-300:]!r}")
    if log_bytes(key) != before:
        faults.append(f"the log is not as it was: {log_bytes(key)[len(before):]!r} after it")
    if status(key) != {"A1": "open"}:
        faults.append(f"'ok A1', the kernel's short write: {status(key)}")
    assert not faults, "\n".join(faults)
