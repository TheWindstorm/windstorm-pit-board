"""P39 (G6): a command whose result a setting changed says so.

`pitboard add` always names the lane it wrote to (an ask filed in the wrong lane by a `PITBOARD_LANE` left in a shell
is otherwise the one mistake a person cannot see); `pitboard board` and the reminder name the home when it is not
`~/.pitboard`; `pitboard version` says self-update is off whenever it is off.
"""
import io
import json
import os
import shutil
import tempfile

import pytest

from conftest import SHORT_TMP, before_windows_lines, display_zone

from pitboard import cli, render

SID = "00000000-0000-4000-8000-000000000039"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A home folder of the test's own, and NO PITBOARD_HOME: Pit Board's home is the default one."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    display_zone(monkeypatch)                                # P185: named only where it is read
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "PITBOARD_SELF_UPDATE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE",
              "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def hook(name, **more):
    obj = dict({"session_id": SID, "hook_event_name": name, "cwd": "/home/user/project", "source": "startup",
                "session_title": "API Server"}, **more)
    text = run("hook", name, stdin=json.dumps(obj))
    return json.loads(text) if text else {}


def test_G6_P39_add_always_names_the_lane_it_wrote_to(home, monkeypatch):
    out = run("add", "--lane", "api-server", "--title", "Merge now?", "--suggested", "yes", "--stops", "the merge")
    assert out == 'A1 recorded in lane api-server (RED). Ask it in chat as: "A1: Merge now?"\n'
    monkeypatch.setenv("PITBOARD_LANE", "web-shop")           # left in a shell by an earlier job
    out = run("add", "--title", "Ship it?", "--suggested", "yes")      # P94: the lines after name the lane too
    assert out.splitlines()[0] == 'A1 recorded in lane web-shop (RED). Ask it in chat as: "A1: Ship it?"'
    assert before_windows_lines(out).splitlines()[-1] == '  pitboard update A1 --lane web-shop --stops "WORDS"'   # test_G7_7_P298_on_windows_add_ends_with_powershells_line_once


def test_G6_P39_the_board_and_the_reminder_name_a_home_that_is_not_the_default(home, monkeypatch):
    faults = []
    short = tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP)         # a short path: its line fits the board's 100 columns
    try:
        _another_home(home, monkeypatch, os.path.join(short, "pb"), faults)
    finally:
        shutil.rmtree(short)
    assert not faults, "\n".join(faults)


def _another_home(home, monkeypatch, other, faults):
    said = f"Pit Board's home here: {other} (set by PITBOARD_HOME)"

    def whole_again(text):
        """The board with the home's line, cut at the board's 100 columns, put together again: every line from its
        first one on, each at most 100 columns wide."""
        lines = text.splitlines()
        at = [i for i, ln in enumerate(lines) if ln.startswith("Pit Board's home here")]
        assert at and max(render.cols(ln) for ln in lines) <= 100, lines
        return "\n".join(lines[:at[0]] + ["".join(lines[at[0]:])])

    def views():
        run("add", "--lane", "api-server", "--title", "Merge now?", "--suggested", "yes")
        ctx = hook("session-start")["hookSpecificOutput"]["additionalContext"]
        return {"board": run("board", "--lane", "api-server", "--plain"),
                "board --all": run("board", "--lane", "api-server", "--all", "--plain"),
                "the board a prompt shows": hook("user-prompt-submit", prompt="pb")["reason"],
                "the reminder": ctx}

    for name, text in views().items():                         # the default home: nothing more is said
        if "home here" in text or "PITBOARD_HOME" in text:
            faults.append(f"the default home, {name}: a home is named: {text!r}")
    monkeypatch.setenv("PITBOARD_HOME", os.path.join(str(home / "home"), ".pitboard"))
    for name, text in views().items():                         # the setting names the default home itself
        if "home here" in text:
            faults.append(f"PITBOARD_HOME set to the default home, {name}: a home is named")
    monkeypatch.setenv("PITBOARD_HOME", other)
    for name, text in views().items():
        if name.startswith("board"):                           # on Windows PowerShell's lines follow (P298's tests)
            text = before_windows_lines(text)
        if name != "the reminder" and render.cols(said) > 100:      # a longer path than the board is wide (Windows'
            text = whole_again(text)                                # temp folder): on lines of its own, and whole
        if text.count(said) != 1:
            faults.append(f"another home, {name}: it is not named once: {text!r}")
        elif name != "the reminder" and text.splitlines()[-1] != said:
            faults.append(f"another home, {name}: the line is not the last one: {text.splitlines()[-2:]}")
        elif name == "the reminder" and text.splitlines()[1] != said:
            faults.append(f"another home, the reminder: the line is not under the first one: {text.splitlines()[:2]}")
    narrow = before_windows_lines(run("board", "--lane", "api-server", "--plain", "--width", "30")).splitlines()
    tail = narrow[next(i for i, ln in enumerate(narrow) if ln.startswith("Pit Board's home")):]
    if max(render.cols(ln) for ln in narrow) > 30 or "".join(tail) != said:      # within the width, and whole
        faults.append(f"another home, a board 30 columns wide: {narrow}")


def test_G6_P39_version_says_self_update_is_off_whenever_it_is_off(home, monkeypatch):
    faults = []

    def lines():
        v = before_windows_lines(run("version")).splitlines()       # on Windows PowerShell's lines follow (P298)
        if not v[-1].startswith("status line runs"):
            faults.append(f"the status line's line is not the last one: {v}")
        return [ln for ln in v if "self-update" in ln or "self_update" in ln]

    if lines() != []:
        faults.append(f"self-update on: {lines()}")
    monkeypatch.setenv("PITBOARD_SELF_UPDATE", "0")
    if lines() != ["self-update: off (set by PITBOARD_SELF_UPDATE)"]:
        faults.append(f"off by the environment: {lines()}")
    monkeypatch.delenv("PITBOARD_SELF_UPDATE")
    pb = home / "home" / ".pitboard"
    pb.mkdir(mode=0o700, exist_ok=True)
    (pb / "config.json").write_text(json.dumps({"self_update": False}))
    if lines() != ["self-update: off (set in config.json)"]:
        faults.append(f"off in the config file: {lines()}")
    monkeypatch.setenv("PITBOARD_SELF_UPDATE", "1")           # the environment wins: on
    if lines() != []:
        faults.append(f"on by the environment over the config file: {lines()}")
    assert not faults, "\n".join(faults)
