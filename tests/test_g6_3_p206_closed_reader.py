"""G6.3, P206 (the family's rule 55): a line printed to a program that has already stopped reading still ends with the
exit code that line promises, with no traceback and no "Exception ignored" text, and every hook still exits 0.

Seen 2026-12-05 at the 0.1.5 head and at 0.1.4: `pitboard board --plain | head -c 0` ended with exit 120 and Python's
own BrokenPipeError text, because the words wait in Python's buffer and the write fails at the interpreter's last
flush, after main returned, outside every handler. On Windows the same write fails with OSError errno 22.

Each case runs Pit Board as a person runs it (bin/pitboard; on Windows, Python on launch.py, the line P184 hands) with
its stdout, or its stdout and stderr, given to a pipe whose reading end is already closed: no reader, no race."""
import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH = os.path.join(ROOT, "pitboard", "launch.py")
SID = "p206-session"
NOISE = ("Traceback", "Exception ignored", "BrokenPipeError", "OSError")


def _cmd(*argv, floor=False):
    if floor:                       # a Python below the floor, stood in by its version: the launcher reads no other
        return [sys.executable, "-I", "-c", "import runpy, sys; sys.version_info = (3, 8, 20, 'final', 0); "
                "runpy.run_path(sys.argv.pop(1), run_name='__main__')", LAUNCH] + list(argv)
    if os.name == "nt":
        return [sys.executable, "-I", LAUNCH] + list(argv)
    return [os.path.join(ROOT, "bin", "pitboard")] + list(argv)


@pytest.fixture
def world(tmp_path):
    """A home of its own, with a lane made by the session-start hook and one open ask in it."""
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
    env.update(HOME=str(home), USERPROFILE=str(home), PITBOARD_HOME=str(tmp_path / "pb"), COLUMNS="100")
    w = {"env": env, "tmp": tmp_path}
    r = _run(w, ("hook", "session-start"), stdin=_hook_input("SessionStart", source="startup"))
    assert r.returncode == 0 and "Pit Board" in r.stdout, r
    lane = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"].split('(key ', 1)[1].split(')', 1)[0]
    env["PITBOARD_LANE"] = lane
    r = _run(w, ("add", "--title", "Is this a test ask?", "--suggested", "yes"))
    assert r.returncode == 0 and r.stdout.startswith("A1"), r
    return w


def _hook_input(event, **more):
    return json.dumps(dict({"session_id": SID, "hook_event_name": event, "cwd": os.getcwd(),
                            "transcript_path": os.path.join(os.getcwd(), "none.jsonl")}, **more))


def _run(w, argv, stdin="", floor=False):
    return subprocess.run(_cmd(*argv, floor=floor), input=stdin, env=w["env"], cwd=str(w["tmp"]),
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def _closed(w, argv, stdin="", floor=False, both=False):
    """(exit code, stderr) with stdout (and, with both, stderr) a pipe nobody reads any more."""
    r, wr = os.pipe()
    os.close(r)
    err = w["tmp"] / "err.txt"
    try:
        with open(err, "wb") as e:
            p = subprocess.run(_cmd(*argv, floor=floor), input=stdin.encode("utf-8"), env=w["env"],
                               cwd=str(w["tmp"]), stdout=wr, stderr=wr if both else e, timeout=60)
    finally:
        os.close(wr)
    with open(err, encoding="utf-8", errors="replace") as f:
        return p.returncode, ("" if both else f.read())


def _no_stream(w, argv, stdin="", floor=False, both=False):
    """(exit code, stderr) with stdout (and, with both, stderr) closed before the program starts, as with
    `pitboard board --plain >&-`: Python finds no stream there at all and sys.stdout is None."""
    return _no_stream_cmd(w, _cmd(*argv, floor=floor), stdin=stdin, both=both)


def _no_stream_cmd(w, cmd, stdin="", both=False):
    err, inp = w["tmp"] / "err.txt", w["tmp"] / "in.txt"
    inp.write_bytes(stdin.encode("utf-8"))
    with open(inp, "rb") as i, open(err, "wb") as e:
        if os.name == "nt":                         # no handle at all in the child's place for it
            import msvcrt
            hin, herr = msvcrt.get_osfhandle(i.fileno()), msvcrt.get_osfhandle(e.fileno())
            os.set_handle_inheritable(hin, True)
            os.set_handle_inheritable(herr, True)
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESTDHANDLES
            si.hStdInput, si.hStdOutput, si.hStdError = hin, herr, herr  # MUTANT: a handle given in each stream's place
            p = subprocess.run(cmd, env=w["env"], cwd=str(w["tmp"]), startupinfo=si,
                               close_fds=False, timeout=60)
        else:
            def shut(fds=(1, 2) if both else (1,)):
                for fd in fds:
                    os.close(fd)
            p = subprocess.run(cmd, stdin=i, stderr=e, env=w["env"], cwd=str(w["tmp"]),
                               preexec_fn=shut, timeout=60)
    with open(err, encoding="utf-8", errors="replace") as f:
        return p.returncode, ("" if both else f.read())


# (case id, argv, stdin, floor, the code the line promises, its words go to stdout when the reader is open)
LINES = [
    ("stop", ("show", "A99"), "", False, 4, False),
    ("need-you", ("add", "--title", "Is this a second test ask?", "--suggested", "yes"), "", False, 0, True),
    ("success", ("board", "--plain"), "", False, 0, True),
    ("floor", ("board", "--plain"), "", True, 10, False),
    ("floor-status", ("status",), "", True, 0, True),
    ("floor-hook", ("hook", "session-start"), "", True, 0, False),
]
HOOKS = [   # (event, its input, writes): stop, cwd-changed and session-end write nothing in this version
    ("session-start", _hook_input("SessionStart", source="startup"), True),
    ("user-prompt-submit", _hook_input("UserPromptSubmit", prompt="pb"), True),
    ("pre-tool-use", _hook_input("PreToolUse", tool_name="CronCreate", tool_input={"prompt": "ok A1"}), True),
    ("stop", _hook_input("Stop", stop_hook_active=False), False),
    ("cwd-changed", _hook_input("CwdChanged"), False),
    ("session-end", _hook_input("SessionEnd", reason="other"), False),
]


@pytest.mark.parametrize("both", [False, True], ids=["stdout-closed", "both-closed"])
@pytest.mark.parametrize("case", LINES, ids=[c[0] for c in LINES])
def test_G6_3_P206_a_line_into_a_reader_that_already_stopped_exits_as_the_line_promises(world, case, both):
    name, argv, stdin, floor, code, to_stdout = case
    open_run = _run(world, argv, stdin=stdin, floor=floor)
    assert open_run.returncode == code, open_run                      # the line, with its reader there
    assert bool(open_run.stdout) == to_stdout, open_run               # it writes where the case says it does
    got, err = _closed(world, argv, stdin=stdin, floor=floor, both=both)
    assert got == code, (name, err)
    assert not any(n in err for n in NOISE), err
    assert len(err.splitlines()) <= max(1, len(open_run.stderr.splitlines())), err   # its own words, nothing added


@pytest.mark.parametrize("both", [False, True], ids=["stdout-closed", "both-closed"])
@pytest.mark.parametrize("hook", HOOKS, ids=[h[0] for h in HOOKS])
def test_G6_3_P206_a_hook_whose_stdout_closed_early_still_exits_0_and_says_nothing_of_it(world, hook, both):
    event, stdin, writes = hook
    open_run = _run(world, ("hook", event), stdin=stdin)
    assert open_run.returncode == 0 and open_run.stderr == "", open_run
    assert bool(open_run.stdout) == writes, open_run                  # a hook that writes nothing proves nothing:
    got, err = _closed(world, ("hook", event), stdin=stdin, both=both)    # each that can write is made to
    assert (got, err) == (0, ""), (event, err)


@pytest.mark.parametrize("both", [False, True], ids=["stdout-closed-fd", "both-closed-fd"])
@pytest.mark.parametrize("case", LINES, ids=[c[0] for c in LINES])
def test_G6_3_P206_a_line_whose_stdout_was_closed_before_it_started_exits_as_the_line_promises(world, case, both):
    """Seen 2026-12-05 at e0c6acc: `pitboard board --plain >&-` ended 1 with AttributeError's traceback, because
    Python leaves sys.stdout None for a stream closed before the start and the first wrapping skipped it."""
    name, argv, stdin, floor, code, to_stdout = case
    open_run = _run(world, argv, stdin=stdin, floor=floor)
    assert open_run.returncode == code, open_run
    got, err = _no_stream(world, argv, stdin=stdin, floor=floor, both=both)
    assert got == code, (name, err)
    assert not any(n in err for n in NOISE + ("AttributeError",)), err
    assert len(err.splitlines()) <= max(1, len(open_run.stderr.splitlines())), err


@pytest.mark.parametrize("both", [False, True], ids=["stdout-closed-fd", "both-closed-fd"])
@pytest.mark.parametrize("hook", HOOKS, ids=[h[0] for h in HOOKS])
def test_G6_3_P206_a_hook_whose_stdout_was_closed_before_it_started_still_exits_0_and_says_nothing(world, hook, both):
    event, stdin, writes = hook
    got, err = _no_stream(world, ("hook", event), stdin=stdin, both=both)
    assert (got, err) == (0, ""), (event, err)


PROBE = ("import sys; out, err = sys.stdout is None, sys.stderr is None; "
         "err or sys.stderr.write('stdout None at its start: %s\\n' % out); sys.exit((not out) + 2 * (not err))")


@pytest.mark.parametrize("both", [False, True], ids=["stdout-closed-fd", "both-closed-fd"])
def test_G6_3_P206_a_child_started_by_the_closed_before_road_finds_no_stream_there(tmp_path, both):
    """The probe under the cases above: a Python child started by _no_stream's own road (on Windows, STARTUPINFO
    with no handle in its place) finds sys.stdout None at its start, and with both sys.stderr None too, so those
    cases test a stream closed before the run and not a stream Windows gave anyway. Its exit code says which was
    None (1 = stdout had a stream, 2 = stderr had one); with stderr there it also says so in words."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
    got, err = _no_stream_cmd({"env": env, "tmp": tmp_path}, [sys.executable, "-I", "-c", PROBE], both=both)
    if both:
        assert got == 0, "the child's start: stdout None %s, stderr None %s" % (not got & 1, not got & 2)
    else:
        assert (got, err.strip()) == (2, "stdout None at its start: True"), (got, err)


def _source(path, names=("QuietStream", "quiet_streams", "end_with")):
    import ast
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    return [ast.dump(n) for n in tree.body if getattr(n, "name", None) in names]


def test_G6_3_P206_the_two_programs_carry_the_same_quiet_stream():
    """launch.py and leave.py each run as a program, and leave.py imports nothing of Pit Board: one class, twice."""
    got = _source(LAUNCH)
    assert len(got) == 3 and got == _source(os.path.join(ROOT, "pitboard", "leave.py"))


class _Stream:
    def __init__(self, error, closed=False):
        self.error, self.closed = error, closed

    def write(self, text):
        raise self.error

    def flush(self):
        raise self.error

    def fileno(self):
        raise OSError("no file")


@pytest.mark.parametrize("module", ["launch", "leave"])
def test_G6_3_P206_only_a_reader_that_stopped_is_taken_and_any_other_write_error_goes_up(module):
    """The family's rule 55 (a): the catch takes only a reader that stopped (a broken pipe, errno 32 or 22). A full
    disk (ENOSPC) is raised as before, so a line sent to a file that could not be written never ends 0 in silence;
    a ValueError is taken only from a stream that is closed, any other is a fault of ours."""
    import errno
    from pitboard import launch, leave
    quiet = {"launch": launch, "leave": leave}[module].QuietStream
    assert (errno.EPIPE, errno.EINVAL) == (32, 22)                                # the numbers the class names
    for call in ("write", "flush"):
        s = quiet(_Stream(OSError(errno.ENOSPC, "No space left on device")))
        with pytest.raises(OSError) as e:
            getattr(s, call)(*(["x"] if call == "write" else []))
        assert e.value.errno == errno.ENOSPC
        s = quiet(_Stream(OSError(errno.EIO, "Input/output error")))
        with pytest.raises(OSError):
            getattr(s, call)(*(["x"] if call == "write" else []))
        s = quiet(_Stream(ValueError("a fault of ours")))
        with pytest.raises(ValueError, match="a fault of ours"):
            getattr(s, call)(*(["x"] if call == "write" else []))
        s = quiet(_Stream(ValueError("I/O operation on closed file."), closed=True))
        assert getattr(s, call)(*(["x"] if call == "write" else [])) in (1, None)
        s = quiet(_Stream(BrokenPipeError(32, "Broken pipe")))
        assert getattr(s, call)(*(["x"] if call == "write" else [])) in (1, None)
        s = quiet(_Stream(OSError(22, "Invalid argument")))                       # Windows' errno for the same
        assert getattr(s, call)(*(["x"] if call == "write" else [])) in (1, None)
