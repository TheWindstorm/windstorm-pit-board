"""W-KILL (the Windows plan, 0.1.6): no Windows road calls os.kill or os.killpg.

On Windows os.kill(pid, 0) is no question: signal 0 is CTRL_C_EVENT there, sent to every process on the console, so
from a person's Claude Code console it interrupts the session (the family's rule 52 (g)); os.killpg is not there at all,
so the status line's cap stopped with AttributeError. Until W-SEGMENT, setup stopped on win32 first (P180), so no road
reached either. W-SEGMENT lifts that stop, and these hold in its place:

- every call of os.kill or os.killpg in pitboard/ sits in a function that returns on win32 before it (read by ast);
- the status line wrapper setup writes on win32 holds neither, nor a new session or a signal of any kind;
- on the Windows leg, in the job's own console, the cap stops a child that runs past it, with os.kill and os.killpg
  made tripwires.
"""
import ast
import pathlib
import sys

import pytest

from pitboard import setup as S
for _n in ("python_on_path", "python_word", "windows_line", "PY_FIX", "capped"):   # RED-FIRST COPY ONLY: the old
    if not hasattr(S, _n):                                                              # tree lacks these; a test
        setattr(S, _n, None)                                                            # fails on what it does

PKG = pathlib.Path(S.__file__).resolve().parent
SENDS = ("kill", "killpg")


def _returns_on_windows_first(fn, line):
    """Does function `fn` hold, before `line`, an `if sys.platform == "win32":` whose body ends in a return?"""
    for st in fn.body:
        if st.lineno >= line:
            return False
        if isinstance(st, ast.If) and ast.unparse(st.test).replace("'", '"') == 'sys.platform == "win32"' \
                and isinstance(st.body[-1], ast.Return):
            return True
    return False


def _sends():
    """(file, function, line) of every os.kill or os.killpg call in the package."""
    out = []
    for p in sorted(PKG.glob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for c in ast.walk(fn):
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr in SENDS \
                        and getattr(c.func.value, "id", None) == "os":
                    out.append((p.name, fn, c.lineno))
    return out


def test_W_KILL_every_os_kill_in_the_package_returns_on_windows_before_it():
    found = _sends()
    assert found, "the read found no os.kill at all: the test reads nothing"
    bad = [(f, fn.name, line) for f, fn, line in found if not _returns_on_windows_first(fn, line)]
    assert bad == [], bad


def test_W_KILL_the_wrapper_setup_writes_on_windows_sends_no_signal(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    for original in ("echo mine", ""):
        text = S.wrapper_text(original, str(tmp_path / ".pitboard"))
        hits = [w for w in ("killpg", "os.kill", "start_new_session", "signal", "#!/bin/sh", "/bin/sh") if w in text]
        assert hits == [], (original, hits)


@pytest.mark.skipif(sys.platform != "win32", reason="a Windows job object in the job's own console: the Windows leg")
def test_W_KILL_on_windows_the_cap_stops_a_child_past_it_with_no_signal(monkeypatch):
    import os
    import time

    def tripwire(*a, **k):
        raise AssertionError("a signal was sent on Windows")
    monkeypatch.setattr(os, "kill", tripwire)
    monkeypatch.setattr(os, "killpg", tripwire, raising=False)
    t0 = time.monotonic()
    code, out = S.capped([sys.executable, "-c", "import subprocess,sys,time;"
                          "subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']);time.sleep(30)"],
                         b"", seconds=1)
    assert code == 124 and out == b"" and time.monotonic() - t0 < 10
