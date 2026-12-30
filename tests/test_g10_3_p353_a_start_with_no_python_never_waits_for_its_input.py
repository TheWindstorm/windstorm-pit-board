"""P353 (G10.3), part (c): where no Python runs, the session start's own line in hooks/hooks.json reads its input
itself, to say nothing at a compaction. That read ends within the limit too.

Seen 2026-12-23 on Linux, with the line as it was: with no Python on the PATH, an input left open with nothing in it, or
with no line feed after it, held the hook until it was stopped (12 s watched). 0.1.6 did not read there."""
import json
import os
import shutil
import subprocess
import threading
import time

import pytest

from hookline import NO_PYTHON
from test_g7_0_p238_each_hook_line_runs_in_sh_and_in_windows_powershell import LINES, SH, WINDOWS, world

LIMIT, SLACK = 3, 12                                     # a wait for ever is stopped by this test after both
WHOLE = b'{"session_id": "x", "source": "%s"}'
SHELLS = [[SH], ["powershell"]] if WINDOWS else [
    x for x in (["dash"], ["bash"], ["bash", "--posix"]) if shutil.which(x[0])]


def _start(shell, env, given, close=False):
    """(exit code or None where it still waited, what it printed, the seconds until its output was closed)."""
    line = LINES["session-start"]
    if shell == ["powershell"]:
        exe = os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        argv = [exe, "-NoProfile", "-NonInteractive", "-Command", line]
    else:
        argv = [shutil.which(shell[0]) or shell[0], *shell[1:], "-c", line]
    t = time.monotonic()
    p = subprocess.Popen(argv, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    got = {}
    readers = [threading.Thread(target=lambda n=n, f=f: got.update({n: f.read()}), daemon=True)
               for n, f in (("out", p.stdout), ("err", p.stderr))]
    for r in readers:
        r.start()
    p.stdin.write(given)
    p.stdin.flush()
    if close:
        p.stdin.close()
    try:
        code = p.wait(LIMIT + SLACK)
        for r in readers:                                # a process left behind would hold them open
            r.join(LIMIT + SLACK)
        took = time.monotonic() - t
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        code, took = None, LIMIT + SLACK
    if not close:
        p.stdin.close()
    for r in readers:
        r.join(5)
    return code, got.get("out", b"").decode("utf-8", "replace").strip(), got.get("err", b""), took


@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_3_P353_a_start_with_no_python_ends_on_an_input_that_stays_open(tmp_path, shell):
    env = world(tmp_path, {})
    for given in (b"", WHOLE % b"startup", b'{"session_id": "x", "sour'):
        code, out, err, took = _start(shell, env, given)
        assert code is not None, f"still waiting after {took} s on {given!r} left open"
        assert (code, err) == (0, b"") and json.loads(out) == json.loads(NO_PYTHON), (given, code, out, err)


@pytest.mark.skipif(WINDOWS, reason="sh alone takes a line that is whole before the input is closed")
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_3_P353_a_line_that_came_whole_is_read_at_once(tmp_path, shell):
    env = world(tmp_path, {})
    for source, says in ((b"compact", ""), (b"startup", NO_PYTHON)):
        for tail, close in ((b"\n", False), (b"", True)):
            code, out, err, took = _start(shell, env, WHOLE % source + tail, close)
            assert (code, out, err) == (0, says, b""), (source, tail, code, out, err)
            assert took < LIMIT, f"{took:.1f} s for an input that came whole"
