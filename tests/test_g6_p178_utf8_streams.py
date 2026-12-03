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
