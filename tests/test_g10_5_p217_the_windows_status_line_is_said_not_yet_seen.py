"""P217 (G10.5, issue 295): until the status line has been seen in Claude Code on Windows, both the README and setup
say so, and neither says it works there.

A person on Windows reads setup, not the README, so setup's own words carry it: one line in setup --minimal's plan and
in --apply, on Windows only, and never on Linux or on a Mac. The README's list of what is known says it in one
sentence. Seen red first: on the code and README before this change, setup printed no such line on Windows, and the
README said it in two sentences, one of them out of date.
"""
import io
import json
import os
import re
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from pitboard import cli, setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINE = ["On Windows, Pit Board's status line has not yet been seen in Claude Code;",   # two lines: printed whole
        "tell us what it shows (issue #295)."]                                          # at the width, never cut
README_SAYS = ("The `statusline.cmd` line was run in Git Bash, Windows PowerShell, PowerShell 7 and Command Prompt on a "
               "Windows 11 laptop on 2026-12-06; the status line has not yet been seen in Claude Code on Windows.")
SAYS_IT_WORKS = re.compile(r"status line (works|is seen|was seen|has been seen)[^.]*(in Claude Code )?on Windows", re.I)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """Windows, stood in for on every system as P188's tests do (on the Windows leg it is Windows itself)."""
    home, pb = tmp_path / "home", tmp_path / "home" / ".pitboard"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        monkeypatch.delattr(os, name, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setitem(sys.modules, "grp", None)
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    yield home, pb
    os.chmod(home, 0o755)


def test_G10_5_P217_setup_on_windows_says_the_status_line_is_not_yet_seen_in_claude_code(windows):
    rc, plan, err = run("setup", "--minimal")
    assert rc == 0, err
    rc, done, err = run("setup", "--minimal", "--apply")
    assert rc == 0, err
    for said in (plan, done):
        lines = said.splitlines()
        assert [lines.count(x) for x in LINE] == [1, 1], said
        end = [i for i, ln in enumerate(lines) if ln.startswith(("Nothing changed. Run again", "Done: "))]
        assert len(end) == 1 and lines[end[0] - 2:end[0]] == LINE, said   # just before the plan's or apply's last line
        assert not SAYS_IT_WORKS.search(said), said


@pytest.mark.parametrize("system", ["linux", "darwin"])
def test_G10_5_P217_setup_on_linux_and_on_a_mac_never_says_it(monkeypatch, system):
    """The words, as setup puts them together, on each system: the line is Windows' alone."""
    monkeypatch.setattr(sys, "platform", system)
    for applied in (None, [], ["x"]):
        assert not set(LINE) & set(S.describe([], applied).splitlines())
    monkeypatch.setattr(sys, "platform", "win32")
    for applied in (None, [], ["x"]):
        assert S.describe([], applied).splitlines()[-3:-1] == LINE


@pytest.mark.skipif(sys.platform == "win32", reason="setup run for real on Linux or a Mac: the Windows leg runs the test above")
def test_G10_5_P217_setup_run_for_real_here_does_not_say_it(tmp_path, monkeypatch):
    home, pb = tmp_path / "home", tmp_path / "pb"
    (home / ".claude").mkdir(parents=True)
    os.chmod(home / ".claude", 0o755)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    rc, plan, err = run("setup", "--minimal")
    assert rc == 0, err
    assert not set(LINE) & set(plan.splitlines()) and "issue #295" not in plan


def test_G10_5_P217_the_readme_says_once_that_it_is_not_yet_seen_and_never_that_it_works():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert text.count(README_SAYS) == 1, "the README's sentence is not there once"
    assert text.count("has not yet been seen in Claude Code on Windows") == 1
    assert not SAYS_IT_WORKS.search(text), SAYS_IT_WORKS.search(text)
