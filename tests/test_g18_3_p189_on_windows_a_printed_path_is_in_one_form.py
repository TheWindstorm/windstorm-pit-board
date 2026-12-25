"""P189 (G18.3, issue 256): on Windows every path Pit Board prints is in one form, from ~ when under the home folder.

Seen 2026-12-04 on the person's own Windows laptop: Git Bash exports PITBOARD_HOME with forward slashes, a path joined
under it held both separators (C:/Users/<name>/pb015-home\\logs), and it was not shown from ~, because the home folder
is read with backslashes and the prefix compare missed. Windows opens both forms, so the line named the right folder:
a MISS.

The first two run on every system with sys.platform "win32" (the census test with the rest of a Windows world as P188's
tests make it); the last runs only on the Windows leg, with a home given in forward slashes for real.
"""
import io
import json
import os
import re
import sys

import pytest

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import NO_CLAUDE_PATH
from pitboard import cli, leave, setup as S


def test_G18_3_P189_a_path_given_with_both_separators_is_shown_in_one_form_from_home(monkeypatch):
    monkeypatch.setattr(leave, "_home_dir", lambda: "C:\\Users\\you")
    monkeypatch.setattr(sys, "platform", "win32")
    assert leave._short("C:/Users/you/pb015-home\\logs") == "~\\pb015-home\\logs"
    assert leave._short("C:/Users/you") == "~"
    assert leave._short("C:/Users/you-too/x") == "C:\\Users\\you-too\\x"    # not under the home: whole, one form
    assert leave._short("D:/work/pb") == "D:\\work\\pb"
    monkeypatch.setattr(leave, "_home_dir", lambda: "C:/Users/you")         # the home folder given with / too
    assert leave._short("C:\\Users\\you\\.pitboard") == "~\\.pitboard"
    monkeypatch.setattr(sys, "platform", "linux")                                # elsewhere a path is as it was
    assert leave._short("C:\\Users\\you\\x") == "C:\\Users\\you\\x"


@pytest.fixture
def windows(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_HOME", str(home / "pb015-home"))
    monkeypatch.setenv("PITBOARD_LANE", "studio")
    for k in ("CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        monkeypatch.delattr(os, name, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setitem(sys.modules, "grp", None)
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))   # W-SEGMENT: no Windows API here
    monkeypatch.setattr(S, "py_runs", lambda: False)
    return home


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue() + err.getvalue()


def test_G18_3_P189_issue_256_on_windows_the_census_names_the_home_in_one_form_from_home(windows):
    listed_for_the_account(windows / ".claude")       # P63 (c): Pit Board installed, as on the README's road
    rc, said = run("setup", "--minimal", "--apply")
    assert rc == 0, said
    taken_off_by_claude_code(windows / ".claude")     # P63 (c): then Claude Code's own uninstall took the plugin off
    rc, said = run("uninstall")
    assert rc == 0, said
    named = [ln for ln in said.splitlines() if "pb015-home" in ln]
    assert named, said
    assert [ln for ln in named if "/" in ln] == [], said
    assert all("~\\pb015-home" in ln for ln in named), named
    assert run("add", "--title", "Go?", "--suggested", "yes")[0] == 0      # P337: a board is of a lane that is there
    rc, said = run("board", "--plain")
    assert "Pit Board's home here: ~\\pb015-home (set by PITBOARD_HOME)" in said, said


def test_G18_3_P189_a_name_inside_one_of_pit_boards_folders_is_said_in_the_one_form(windows):
    """Read 2026-12-13 in the code, beside GitHub's Windows runners' P121 test: the kept line names its folder
    ~\\...\\state and the person's entry in it as state/persons-own. The names the home's read gives keep "/" (other code compares them); the
    separator is turned where the line is said."""
    listed_for_the_account(windows / ".claude")       # P63 (c): Pit Board installed, as on the README's road
    rc, said = run("setup", "--minimal", "--apply")
    assert rc == 0, said
    taken_off_by_claude_code(windows / ".claude")     # P63 (c): then Claude Code's own uninstall took the plugin off
    pb = windows / "pb015-home"
    (pb / "state").mkdir(exist_ok=True)
    (pb / "state" / "persons-own").write_text("mine\n")
    assert leave.foreign(str(pb)) == ["state/persons-own"]
    assert leave.foreign_text(leave.foreign(str(pb))) == "state\\persons-own"
    rc, said = run("uninstall")
    named = [ln for ln in said.splitlines() if "persons-own" in ln]
    assert named and [ln for ln in named if "/" in ln] == [], said
    assert any("state\\persons-own" in ln for ln in named), named


@pytest.mark.skipif(sys.platform != "win32", reason="a home given with forward slashes on Windows itself: the Windows leg")
def test_G18_3_P189_on_windows_itself_a_home_given_with_forward_slashes_is_shown_in_one_form(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_HOME", str(home).replace("\\", "/") + "/pb015-home")   # as Git Bash exports it
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))   # W-SEGMENT: no Windows API here
    monkeypatch.setattr(S, "py_runs", lambda: False)
    rc, said = run("setup", "--minimal")
    assert rc == 0, said
    named = [ln for ln in said.splitlines() if "pb015-home" in ln]
    typed = [ln for ln in named if re.search("launch[.]py['\"] (page|shortcut)$", ln)]          # each in two shells' forms
    assert len(typed) == 4 and all(str(home / "pb015-home" / "pitboard" / "launch.py") in ln for ln in typed), named
    assert all("/" not in ln for ln in named), named           # P378: the four lines to type hold the whole path, since
    shown = [ln for ln in named if ln not in typed]            # no shell opens a quoted "~"; every other line is from ~
    assert shown and all("~\\pb015-home" in ln for ln in shown), named
