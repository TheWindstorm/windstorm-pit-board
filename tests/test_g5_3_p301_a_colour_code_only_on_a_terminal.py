"""P301 (G5.3, issue 455): Pit Board writes a colour code only to a terminal; `pitboard status` is the one exception.

Seen 2026-12-14 on Windows, and the same day on Linux: `pitboard list` into a pipe carried ESC[31m ... ESC[0m, so an
agent, whose shell tool captures the output, read the codes as text. `status` writes into a pipe always: Claude Code
reads it there and draws the status line with its colour (G10.2).

Each command is a real process: into a pipe on every system, on a pseudo-terminal on Linux and macOS. Windows'
terminal is stood in for by a stream that says it is one.
"""
import io
import os
import re
import subprocess
import sys

import pytest

from pitboard import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "api"
COLOUR = re.compile("\x1b\\[[0-9;]*m")
VIEWS = {"list": ("list", "--lane", KEY), "list --all": ("list", "--all", "--lane", KEY),
         "list --all-lanes": ("list", "--all-lanes", "--sort", "stopped"), "board": ("board", "--lane", KEY),
         "board --all": ("board", "--all", "--lane", KEY)}
NO_FLAG = {"show": ("show", "A1", "--lane", KEY), "lanes": ("lanes",), "page": ("page",), "version": ("version",),
           "add": ("add", "--lane", KEY, "--title", "One more?", "--suggested", "yes")}
STATUS = ("status", "--lane", KEY)


class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def home(tmp_path, monkeypatch):
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "UTC")
    (tmp_path / "home").mkdir()
    assert run("add", "--lane", KEY, "--title", "Merge now?", "--suggested", "yes")[0] == 0
    return tmp_path


def run(*argv, stdout=None):
    out = stdout or io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=io.StringIO()), out.getvalue()


def argv_of(words):
    return [sys.executable, "-I", os.path.join(ROOT, "pitboard", "launch.py"), *words]


def piped(words, **env):
    r = subprocess.run(argv_of(words), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=60, env=dict(os.environ, **env))
    assert r.returncode == 0, (words, r)
    return r.stdout.decode("utf-8")


def on_a_terminal(words, **env):
    """What the command writes where its standard output is a pseudo-terminal."""
    import pty
    ours, its = pty.openpty()
    try:
        p = subprocess.Popen(argv_of(words), stdin=subprocess.DEVNULL, stdout=its, stderr=subprocess.PIPE,
                             env=dict(os.environ, **env))
        os.close(its)
        its, got = None, b""
        while True:
            try:
                part = os.read(ours, 65536)
            except OSError:                                       # Linux's word for: the other end is closed
                break
            if not part:
                break
            got += part
        err = p.communicate(timeout=60)[1]
    finally:
        os.close(ours)
        if its is not None:
            os.close(its)
    assert p.returncode == 0, (words, got, err)
    return got.decode("utf-8")


def test_G5_3_P301_into_a_pipe_no_command_but_status_writes_a_colour_code(home):
    """The flag's word stands in the pipe in the colour's place; the status line keeps its colour there."""
    for name, words in dict(VIEWS, **NO_FLAG).items():
        out = piped(words)
        assert "\x1b" not in out, (name, out)
        assert name in NO_FLAG or "RED" in out, (name, out)
    assert COLOUR.search(piped(STATUS))
    for out in (piped(STATUS, NO_COLOR="1"), piped(STATUS + ("--plain",)), piped(STATUS, NO_COLOR="")):
        assert not COLOUR.search(out) and "RED 2 asks" in out, out


@pytest.mark.skipif(os.name == "nt", reason="a pseudo-terminal: Linux and macOS")
def test_G5_3_P301_on_a_terminal_the_colour_is_there_and_never_under_no_color_or_plain(home):
    for name, words in dict(VIEWS, status=STATUS).items():
        assert COLOUR.search(on_a_terminal(words)), name
        assert not COLOUR.search(on_a_terminal(words, NO_COLOR="")), name
    for words in (VIEWS["board"], VIEWS["board --all"], STATUS):                      # the commands that have the flag
        assert not COLOUR.search(on_a_terminal(words + ("--plain",))), words


def test_G5_3_P301_the_stream_the_command_writes_to_is_the_one_asked(home, monkeypatch):
    """Not this process's own: a stream that says it is a terminal gets the colour, one that does not, or that is
    closed to the question, gets none. The words are the same."""
    class Odd(io.StringIO):
        def isatty(self):
            raise ValueError("I/O operation on closed file")
    monkeypatch.setattr(sys, "stdout", Terminal())
    for name, words in VIEWS.items():
        shown, plain, odd = (run(*words, stdout=s)[1] for s in (Terminal(), io.StringIO(), Odd()))
        assert COLOUR.search(shown) and "\x1b" not in plain + odd, (name, shown, plain)
        assert [ln.split()[:3] for ln in COLOUR.sub("", shown).splitlines()] == [
            ln.split()[:3] for ln in plain.splitlines()], (name, shown, plain)
