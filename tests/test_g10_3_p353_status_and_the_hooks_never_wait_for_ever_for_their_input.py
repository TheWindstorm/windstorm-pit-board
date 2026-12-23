"""P353 (G10.3, issue 513): `pitboard status` and the hooks never wait for ever for a standard input that stays open.

Seen 2026-12-22 on Linux and on a Mac: `pitboard status`, started by a program that gives it a standard input and
neither writes to it nor closes it, waited for ever. Claude Code writes the session's JSON and closes it; a person's own
script, a scheduled task or a remote shell may not.

Each case is a real process with a real pipe, on every system. Windows cannot wait on a pipe with a limit, so there the
pipe is asked how much is in it: that road runs here too, with the question stood in for, and for real on the Windows
leg.
"""
import json
import os
import re
import subprocess
import sys
import time

import pytest

from pitboard import cli, hooks
from test_g10_5_p191_the_status_line_on_windows import SID, installed, run, sample, world  # noqa: F401

LIMIT = 3
SLACK = 40                                             # a busy computer's start; a wait for ever is far past it
EVENTS = ["session-start", "user-prompt-submit", "stop", "cwd-changed", "session-end", "pre-tool-use"]
NL = os.linesep.encode()


@pytest.fixture
def home(installed, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PITBOARD_HOME", str(installed["pb"]))
    monkeypatch.setenv("NO_COLOR", "1")
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    return installed


class Call:
    """One `pitboard` command by the home's launcher, with a pipe on its input that this test holds open."""

    def __init__(self, home, *argv):
        self.t = time.monotonic()
        self.p = subprocess.Popen([sys.executable, "-I", str(home["pb"] / "pitboard" / "launch.py"), *argv],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)

    def say(self, data):
        self.p.stdin.write(data)
        return self

    def end(self):
        """(exit code, stdout, stderr), with the input still open; None when it still waits."""
        try:
            code = self.p.wait(max(1, self.t + LIMIT + SLACK - time.monotonic()))
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
            code = None
        out, err = self.p.stdout.read(), self.p.stderr.read()
        self.took = time.monotonic() - self.t
        for f in (self.p.stdin, self.p.stdout, self.p.stderr):
            f.close()
        return code if code is None else (code, out, err)


def one_line(err):
    """One line that says what happened and names a call that works."""
    call = (rb"In PowerShell run: \$null \| .*launch\.py.* status" if os.name == "nt"
            else rb"Run: \S*pitboard status </dev/null")
    return re.fullmatch(rb"pitboard: status got no whole input in 3 s and its input was left open, so it shows no count\. "
                        + call + NL, err)


@pytest.mark.parametrize("came", [b"", sample()[:40]], ids=["nothing", "cut in the middle"])
def test_G10_3_P353_status_and_every_hook_end_on_an_input_that_stays_open(home, came):
    """An input never closed, and one cut in the middle and left open: `status` says so on standard error and shows no
    count, and each hook lets the session go on: the two with a line to the agent say it there (P302), the others
    nothing."""
    assert sorted(EVENTS) == sorted(hooks.HANDLERS)
    calls = {"status": Call(home, "status"), "status --json": Call(home, "status", "--json")}
    calls.update({e: Call(home, "hook", e) for e in EVENTS})
    for c in calls.values():
        c.say(came) if came else None
    ends = {name: c.end() for name, c in calls.items()}
    assert [n for n, e in ends.items() if e is None] == [], "waited for ever"
    code, out, err = ends.pop("status")
    assert (code, out) == (2, b"") and one_line(err), (code, out, err)
    code, out, err = ends.pop("status --json")
    assert code == 2 and json.loads(out or err)["ok"] is False and b"1 ask" not in out + err, (code, out, err)
    for e in ("session-start", "user-prompt-submit"):
        code, out, err = ends.pop(e)
        assert (code, err) == (0, b"") and "it did not come whole in 3 s" in json.dumps(json.loads(out)), (e, out, err)
    assert ends == {e: (0, b"", b"") for e in EVENTS if e not in ("session-start", "user-prompt-submit")}
    log = (home["pb"] / "logs" / "pitboard.log").read_text(encoding="utf-8")
    assert [e for e in EVENTS if f"{e} - its input did not come whole in 3 s: nothing done" not in log] == []


def test_G10_3_P353_the_call_the_line_names_works(home):
    err = Call(home, "status").end()[2].decode()
    line = err.strip().split("un: ", 1)[1]
    if os.name == "nt":
        ps = os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        argv = [ps, "-NoProfile", "-NonInteractive", "-Command", line]         # whole: the tests' PATH may not hold it
    else:
        argv = ["sh", "-c", line.replace("~/", os.environ["HOME"] + "/")]
    r = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
                       env=dict(os.environ, PITBOARD_LANE="api-server"))
    assert r.returncode == 0 and b"1 ask" in r.stdout and r.stderr == b"", (line, r)


def test_G10_3_P353_an_input_whole_within_the_limit_is_read_as_now(home):
    """In two parts and then closed; in two parts and left open, which is taken once it is whole and not only at the
    limit; and a hook's own, in two parts."""
    closed, left, hook = Call(home, "status"), Call(home, "status"), Call(home, "hook", "user-prompt-submit")
    prompt = sample()[:-1] + b',"hook_event_name":"UserPromptSubmit","prompt":"pb"}'
    for c, data in ((closed, sample()), (left, sample()), (hook, prompt)):
        c.say(data[:40])
    time.sleep(0.7)
    for c, data in ((closed, sample()), (left, sample()), (hook, prompt)):
        c.say(data[40:])
    closed.p.stdin.close()
    for c in (closed, left):
        code, out, err = c.end()
        assert code == 0 and b"1 ask" in out and err == b"", (code, out, err)
    code, out, err = hook.end()
    assert code == 0 and "Pick the venue" in json.dumps(json.loads(out)), (code, out, err)


def test_G10_3_P353_a_large_input_and_an_empty_one_are_read_whole(home):
    big = sample()[:-1] + b',"o":{"t":"' + b"x}" * 300000 + b'"}}'
    p = Call(home, "status").p
    out, err = p.communicate(big, timeout=60)
    assert p.returncode == 0 and b"1 ask" in out, (out, err)
    p = Call(home, "status", "--lane", "api-server").p
    out, err = p.communicate(b"", timeout=60)
    assert p.returncode == 0 and b"1 ask" in out, (out, err)


# ------------------------------------------------------------------ each road of the read, on this system's own pipe
class Peek:
    """Windows' question to a pipe, answered from this system's: how much is there, and errors by Windows' number."""

    def __init__(self, fd, refuse=None):
        self.fd, self.refuse = fd, refuse

    def PeekNamedPipe(self, handle, size):
        import select
        if self.refuse:
            raise self.error(self.refuse)
        if not select.select([self.fd], [], [], 0)[0]:
            return 0, 0
        import array
        import fcntl
        import termios
        n = array.array("i", [0])
        fcntl.ioctl(self.fd, termios.FIONREAD, n)
        if n[0]:
            return n[0], 0
        raise self.error(109)

    @staticmethod
    def error(n):
        e = OSError(22, "stood in")
        e.winerror = n
        return e


@pytest.fixture(params=["select", "peek", "thread"])
def road(request, monkeypatch):
    if os.name == "nt":
        pytest.skip("this system's own pipe stands in for Windows' here; the tests above are the real one there")
    import types
    r, w = os.pipe()
    if request.param != "select":
        monkeypatch.setattr(cli.sys, "platform", "win32")
        monkeypatch.setitem(sys.modules, "msvcrt", types.SimpleNamespace(get_osfhandle=lambda fd: fd))
        monkeypatch.setitem(sys.modules, "_winapi", Peek(r, refuse=1 if request.param == "thread" else None))
    f = os.fdopen(r, encoding="utf-8")
    ends = {"w": w}
    yield f, ends
    if ends["w"] is not None:
        os.close(ends["w"])
    monkeypatch.undo()
    time.sleep(0.05)                                                 # a thread's read sees the end before it is closed
    f.close()


def test_G10_3_P353_each_systems_read_knows_open_cut_whole_and_closed(road):
    f, ends = road
    more = cli._parts(f.fileno())
    assert more(0.05) is None                                        # open, and nothing came
    os.write(ends["w"], b'{"a": "\xc3')
    assert more(5) == b'{"a": "\xc3' and more(0) is None
    os.write(ends["w"], b'\xa9"}')
    assert more(5) == b'\xa9"}'
    os.close(ends["w"])
    ends["w"] = None
    assert more(5) == b""


def test_G10_3_P353_each_systems_read_takes_a_whole_object_left_open(road):
    f, ends = road
    os.write(ends["w"], b'{"a": {"b": 1}}\n')
    t = time.monotonic()
    assert cli.read_input(f, 30) == '{"a": {"b": 1}}\n' and time.monotonic() - t < 15


def test_G10_3_P353_each_systems_read_takes_no_part_of_an_object_for_the_whole(road):
    f, ends = road
    os.write(ends["w"], b'{"a": {"b": 1}')                           # it ends in a brace and is not whole
    t = time.monotonic()
    assert cli.read_input(f, 0.3) is None and time.monotonic() - t >= 0.3


def test_G10_3_P353_on_windows_the_line_names_powershells_call(monkeypatch, tmp_path):
    from pitboard import leave
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path))
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: "& 'C:\\My Python\\python.exe' -I C:\\pb\\pitboard\\launch.py")
    monkeypatch.setattr(cli.os, "name", "nt")
    text = cli._left_open()
    monkeypatch.undo()
    assert text.endswith("In PowerShell run: $null | & 'C:\\My Python\\python.exe' -I C:\\pb\\pitboard\\launch.py status")
    assert "\n" not in text and cli.by_words(text) == text            # one line, whole
