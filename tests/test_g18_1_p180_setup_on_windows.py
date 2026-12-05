"""P180 (G18.1): setup on Windows says it is not built there yet, and changes nothing.

Seen 2026-12-03 on a real Windows machine: `pitboard setup --minimal`, the plan and --apply alike, printed
"pitboard: unexpected error: AttributeError: module 'os' has no attribute 'getuid'" and exited 1 (setup's read of who
owns each file it walks). Setup's status line segment is not built for Windows yet; until it is, setup in every form
says so in its own words before it reads anything, exits 6 and changes nothing.

These tests run on every system: sys.platform is "win32" and os.getuid is gone, around the command only.
"""
import io
import json
import os

import pytest

from pitboard import cli

WORDS = ("pitboard: setup (the status line segment) is not built for Windows yet;\n"
         "pitboard add, board and answer work without it; the hooks are not yet\n"
         "seen in a Claude Code session on Windows. Nothing changed.\n")


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    (h / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    (h / "project").mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    return h


def tree(top):
    out = {}
    for d, dirs, files in os.walk(top):
        for n in dirs:
            out[os.path.relpath(os.path.join(d, n), top)] = "dir"
        for n in files:
            with open(os.path.join(d, n), "rb") as f:
                out[os.path.relpath(os.path.join(d, n), top)] = f.read()
    return out


@pytest.mark.parametrize("argv", [["setup", "--minimal"], ["setup", "--minimal", "--apply"], ["setup"],
                                  ["setup", "--folder", "PROJECT"], ["setup", "--folder", "PROJECT", "--apply"]],
                         ids=["plan", "apply", "bare", "folder-plan", "folder-apply"])
def test_G18_1_P180_setup_on_windows_says_it_is_not_built_there_and_changes_nothing(home, monkeypatch, argv):
    argv = [str(home / "project") if a == "PROJECT" else a for a in argv]
    before = tree(home)
    out, err = io.StringIO(), io.StringIO()
    with monkeypatch.context() as m:
        m.setattr(cli.sys, "platform", "win32")
        m.delattr(os, "getuid", raising=False)
        code = cli.main(argv, stdout=out, stderr=err)
    assert (code, out.getvalue(), err.getvalue()) == (6, "", WORDS)
    assert tree(home) == before
