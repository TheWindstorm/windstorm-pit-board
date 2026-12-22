"""P180 (G18.1), and W-KILL (b) in the Windows plan: on Windows no folder command sends a signal to a process.

folder._lives asks whether a process is there with os.kill(pid, 0). On Windows that call is not a question: signal 0
is CTRL_C_EVENT there, sent to every process on the console, so from a person's Claude Code console it would
interrupt the session (the family's rule 52 (g)). In 0.1.5 setup stopped on win32 (P180) before folder.py was reached.
From 0.1.6 (W-SEGMENT) setup --folder runs on Windows and refuses there in its own words, and every os.kill in the
package returns on Windows before it is called (W-KILL); this test holds that for each folder command, setup's and
uninstall's alike.

They run on every system with sys.platform "win32" around the command; on the Windows leg they run in the job's own
console, where a call that got through would send the event for real.
"""
import io
import json
import os

import pytest

from pitboard import cli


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


@pytest.mark.parametrize("argv", [["setup", "--folder", "PROJECT"], ["setup", "--folder", "PROJECT", "--apply"],
                                  ["setup", "--folder", "PROJECT", "--undo"],
                                  ["uninstall", "--folder", "PROJECT"], ["uninstall", "--folder", "PROJECT", "--apply"]],
                         ids=["setup-plan", "setup-apply", "setup-undo", "uninstall-plan", "uninstall-apply"])
def test_G18_1_P180_on_windows_no_folder_command_reaches_a_process_check(home, monkeypatch, argv):
    argv = [str(home / "project") if a == "PROJECT" else a for a in argv]
    reached = []

    def tripwire(name):
        def f(*a, **k):
            reached.append(name)
            raise AssertionError(f"{name} reached on Windows")
        return f

    out, err = io.StringIO(), io.StringIO()
    with monkeypatch.context() as m:
        m.setattr(cli.sys, "platform", "win32")
        m.delattr(os, "getuid", raising=False)
        m.setattr(os, "kill", tripwire("os.kill"))
        try:
            cli.main(argv, stdout=out, stderr=err)
        except SystemExit:
            pass
    assert reached == [], f"{argv[:3]}: {reached}"
