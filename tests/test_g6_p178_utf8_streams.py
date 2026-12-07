"""P178 (G6): Pit Board's words reach a Windows console whose code page is not UTF-8.

Seen 2026-12-03 on a real Windows machine (Python 3.14): Python on Windows writes to a pipe in the console's code
page (cp1252), and the launcher runs Python with -I, so PYTHONUTF8 is not read. As soon as one ask was open, `board`,
`pb` and the status line exited 1 with a traceback ("UnicodeEncodeError: 'charmap' codec can't encode character
'\\U0001f534'"), and the session-start reminder printed nothing, because the hook says nothing when it fails.

These tests run on every Python: the process's own streams are cp1252 text over bytes, as such a pipe is, and every
line is read back as the UTF-8 bytes Pit Board writes.
"""
import io
import json
import sys

import pytest

from pitboard import cli

SID = "00000000-0000-4000-8000-000000000178"
TITLE = "Ship it → 東京 ✓ café"
RED = "\U0001f534"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "PITBOARD_SELF_UPDATE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def cp1252(monkeypatch, argv, stdin=""):
    """One run of `pitboard ARGV` whose own stdout, stderr and stdin are cp1252 pipes, as on such a Windows machine.
    Returns (exit code, what reached stdout, what reached stderr), each read as UTF-8 bytes."""
    out, err = io.BytesIO(), io.BytesIO()
    streams = {"stdout": io.TextIOWrapper(out, encoding="cp1252"), "stderr": io.TextIOWrapper(err, encoding="cp1252"),
               "stdin": io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="cp1252")}
    with monkeypatch.context() as m:
        for name, s in streams.items():
            m.setattr(sys, name, s)
        code = cli.main(list(argv))
        sys.stdout.flush()
        sys.stderr.flush()
    return code, out.getvalue().decode("utf-8"), err.getvalue().decode("utf-8")


def hook_input(name, **more):
    return json.dumps(dict({"session_id": SID, "hook_event_name": name, "cwd": "/home/user/project",
                            "source": "startup", "session_title": "API Server"}, **more), ensure_ascii=False)


def _one_open_ask(monkeypatch):
    code, out, err = cp1252(monkeypatch, ["hook", "session-start"], hook_input("session-start"))
    assert (code, err) == (0, "")
    code, out, err = cp1252(monkeypatch, ["add", "--lane", "api-server", "--title", TITLE, "--suggested", "yes"])
    assert (code, err) == (0, ""), out
    assert out.startswith("A1 recorded in lane api-server") and TITLE in out
    return out


def test_G6_P178_add_prints_its_line_through_a_cp1252_pipe(home, monkeypatch):
    _one_open_ask(monkeypatch)


def test_G6_P178_the_board_and_the_status_line_show_an_open_ask_through_a_cp1252_pipe(home, monkeypatch):
    _one_open_ask(monkeypatch)
    code, out, err = cp1252(monkeypatch, ["board", "--lane", "api-server"])
    assert (code, err) == (0, "") and RED in out and TITLE in out and "A1" in out
    code, out, err = cp1252(monkeypatch, ["status"], json.dumps({"session_id": SID, "session_name": "API Server",
                                                                    "cwd": "/home/user/project"}))
    assert (code, err) == (0, "") and RED in out


def test_G6_P178_pb_typed_in_a_session_shows_the_board_through_a_cp1252_pipe(home, monkeypatch):
    _one_open_ask(monkeypatch)
    code, out, err = cp1252(monkeypatch, ["hook", "user-prompt-submit"], hook_input("user-prompt-submit", prompt="pb"))
    assert (code, err) == (0, "")
    shown = json.loads(out)["reason"]
    assert RED in shown and TITLE in shown and "A1" in shown


def test_G6_P178_the_session_start_reminder_holds_the_open_ask_through_a_cp1252_pipe(home, monkeypatch):
    _one_open_ask(monkeypatch)
    code, out, err = cp1252(monkeypatch, ["hook", "session-start"], hook_input("session-start"))
    assert (code, err) == (0, "") and out, "the reminder printed nothing"
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "A1" in ctx and TITLE in ctx


def run_child(home, *argv):
    """`pitboard ARGV` in a process of its own, its stdout and stderr real pipes read as raw bytes. PYTHONUTF8 and
    PYTHONIOENCODING are taken out (one set in a runner hides the fault), and -I would ignore them anyway; -X utf8=0
    keeps UTF-8 mode off where it is the default (Python 3.15 and later). On a
    Windows runner the child's pipes are in the code page (cp1252), as on the laptop where the fault was seen."""
    import os
    import subprocess
    from conftest import NO_CLAUDE_PATH
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env.update(PATH=NO_CLAUDE_PATH, PYTHONDONTWRITEBYTECODE="1")
    code = "import sys; sys.path.insert(0, sys.argv.pop(1)); from pitboard import cli; sys.exit(cli.main())"
    r = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c", code, root, *argv], capture_output=True, env=env,
                       stdin=subprocess.DEVNULL, timeout=60)
    return r.returncode, r.stdout, r.stderr


def test_G6_P178_the_raw_bytes_through_a_real_pipe_hold_the_red_mark_and_a_name_outside_the_code_page(home):
    code, out, err = run_child(home, "add", "--lane", "api-server", "--title", TITLE, "--suggested", "yes")
    assert (code, err) == (0, b""), (out, err)
    assert "東京".encode("utf-8") in out                          # outside cp1252: through whole, never a "?"
    code, out, err = run_child(home, "board", "--lane", "api-server")
    assert (code, err) == (0, b""), (out, err)
    text = out.decode("utf-8")                                     # raises if the child wrote any other encoding
    assert RED in text and "東京" in text, text


def test_G6_P178_a_hook_whose_input_holds_a_byte_that_is_not_utf8_still_gives_its_reminder(home):
    """One byte that is not UTF-8 in a hook's input (here in the folder's name) once stopped the read: the hook,
    which never fails loudly, then gave no reminder at all."""
    import os
    import subprocess
    from conftest import NO_CLAUDE_PATH
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env.update(PATH=NO_CLAUDE_PATH, PYTHONDONTWRITEBYTECODE="1")
    code = "import sys; sys.path.insert(0, sys.argv.pop(1)); from pitboard import cli; sys.exit(cli.main())"
    raw = hook_input("session-start").replace("/home/user/project", "/home/user/caf\udcff").encode("utf-8", "surrogateescape")
    assert b"\xff" in raw
    r = subprocess.run([sys.executable, "-I", "-X", "utf8=0", "-c", code, root, "hook", "session-start"], input=raw,
                       capture_output=True, env=env, timeout=60)
    assert (r.returncode, r.stderr) == (0, b""), r
    assert b"Pit Board: you are lane" in r.stdout, r.stdout
