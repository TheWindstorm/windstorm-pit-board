"""P182 (G18.3): uninstall's lines name only a copy of Pit Board that is there.

Seen 2026-12-03 on a real Windows machine: the claude command was not on the PATH, and setup had never run, so there was
no stable copy in Pit Board's home. `pitboard uninstall --apply` said "kept: Pit Board's files in ~\\.pitboard (a step
above was not finished; they stay so that ~\\.pitboard\\bin\\pitboard uninstall can run again)": that file was not
there. The kept line now names the copy P58's own line names: one that is there, else the plain `pitboard` command.
"""
import io
import json
import os
import sys
import re
import shlex

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli
from pitboard import leave as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "windstorm-pit-board@thewindstorm"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """An account where the plugin is installed and an ask was recorded, and setup never ran: no ~/.pitboard/bin."""
    h = tmp_path / "home"
    (h / ".claude" / "plugins").mkdir(parents=True)
    (h / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        KEY: [{"scope": "user", "version": "0.1.5", "installPath": ROOT}]}}))
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes"], stdout=out, stderr=err) == 0
    assert not (h / ".pitboard" / "bin").exists()
    return h


@pytest.mark.parametrize("place", [(None, "this command runs inside a Claude Code session"),
                                   ("/opt/claude-code/bin/claude", None)],
                         ids=["not-looked-at", "off-the-path"])
def test_G18_3_P182_with_no_stable_copy_uninstall_names_no_copy_that_is_not_there(home, monkeypatch, place):
    monkeypatch.setattr(L, "claude_place", lambda: place)
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["uninstall", "--apply"], stdout=out, stderr=err)
    text = out.getvalue() + err.getvalue()
    assert code == L.INCOMPLETE, text
    copy = L._running_copy()                         # the copy running this uninstall, by its full path, never the PATH's
    line = copy.splitlines()[-1]                     # Windows says a quoted path twice; the last is Command Prompt's
    paths = [p.strip("'\"") for p in shlex.split(line, posix=os.name != "nt") if not p.startswith("-")]
    assert copy != "pitboard" and paths and all(os.path.isfile(p) for p in paths), copy   # each program and file there
    said = copy if "\n" not in copy else f"Python ({sys.executable}) on {paths[-1]}, with"
    assert (f"  kept: Pit Board's files in {os.path.join('~', '.pitboard')} (a step above was not finished; they stay "
            f"so that {said} uninstall can run again)") in text.splitlines()
    if place[0] is None:
        assert f"run {said} uninstall --apply again" in text
    elif os.name != "nt":                            # P247: one command, told which claude (the census sets it in)
        assert f"{copy} uninstall --apply --claude {place[0]}" in {ln.strip() for ln in text.splitlines()}, text
        assert "&&" not in text, text
    else:                                            # P184, P247: one command, told which claude
        assert f"{line} uninstall --apply --claude {place[0]}" in {ln.strip() for ln in text.splitlines()}, text
        assert "&&" not in text, text
    assert " pitboard uninstall" not in text, text   # a bare name leans on a PATH that may not hold it (Windows: never)
    named = re.findall(r"(\S*bin[/\\]pitboard)\b", text)
    assert [p for p in named if not os.path.isfile(os.path.expanduser(p))] == [], text


def test_G18_3_P182_on_windows_the_running_copy_is_python_on_its_launch_py_by_full_path(monkeypatch):
    with monkeypatch.context() as m:                 # Windows stood in around the call only: a red's report is built
        m.setattr(L.os, "name", "nt")                # after the test, and Python 3.9/3.10 refuse a WindowsPath on POSIX
        line = L._running_copy()                     # a sh launcher is not run by a Windows shell
    # P216: one command, said in each Windows shell's own form; the words are kept as an argument list
    launch = os.path.join(ROOT, "pitboard", "launch.py")
    assert line.cmds == [[sys.executable, "-I", launch]], line.cmds
    said = [s.strip() for s in str(line).splitlines() if not s.endswith(":")]
    assert said and all(sys.executable in s and launch in s and " -I " in s for s in said), line
