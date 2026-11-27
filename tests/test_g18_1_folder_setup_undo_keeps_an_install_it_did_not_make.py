"""G18.1, the folder road: setup's own undo, after a step that stopped, takes back only what that setup did. Where the
plugin was already installed for the folder before setup began, the undo leaves that install as it was and never runs
Claude Code's uninstall; the record says which it was.

Read in the code of the build for 0.1.5: setup kept an install it found ("already installed for X; kept"), and when a
later step stopped, its undo uninstalled it. Each test makes a home of its own; the stand-in for `claude` keeps Claude
Code's plugin list as the real one does and writes down each call."""
import io
import json
import os

import pytest

from claude_list import LIST
from conftest import NO_CLAUDE_PATH
from pitboard import cli
from pitboard import folder as F
from pitboard import leave as L
from pitboard import setup as S

STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''with open(os.environ["PB_TEST_CALLS"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
as_claude_code_does()
'''


@pytest.fixture
def lane(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "claude").write_text(STAND_IN)
    (bindir / "claude").chmod(0o755)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("COLUMNS", "300")
    monkeypatch.setenv("PB_TEST_CALLS", str(tmp_path / "calls.jsonl"))
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(L, "_FOUND", {}).clear()
    d = home / "work" / "lane"
    (d / ".claude").mkdir(parents=True)
    return d


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def calls(tmp_path):
    p = tmp_path / "calls.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def installed(lane):
    p = lane.parent.parent / ".claude" / "plugins" / "installed_plugins.json"
    d = json.loads(p.read_text()) if p.exists() else {"plugins": {}}
    return [e for e in d["plugins"].get(F.PLUGIN, []) if e.get("scope") == "local"
            and os.path.realpath(e.get("projectPath", "")) == os.path.realpath(str(lane))]


def installed_before(lane, tmp_path):
    cwd = os.getcwd()
    os.chdir(str(lane))
    try:
        assert os.system(f"claude plugin install {F.PLUGIN} --scope local") == 0
    finally:
        os.chdir(cwd)
    assert installed(lane)
    (tmp_path / "calls.jsonl").unlink()


def a_later_step_stops(monkeypatch):
    def stops(path, want):                                   # a short first line, so the error line is not cut
        raise RuntimeError("a later step stopped")
    monkeypatch.setattr(S, "read_back", stops)


def test_G18_1_setup_that_stops_after_keeping_an_install_leaves_that_install_as_it_was(lane, tmp_path, monkeypatch):
    installed_before(lane, tmp_path)
    a_later_step_stops(monkeypatch)
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code != 0 and "undone" in said and "NOT undone" not in said, said
    assert not [c for c in calls(tmp_path) if c[1:2] == ["uninstall"]], (calls(tmp_path), said)
    assert installed(lane), "setup's undo took away an install that was there before setup began\n" + said
    assert not os.path.lexists(str(lane / ".claude" / F.RECORD)), "the undo leaves no record behind"


def test_G18_1_setup_that_stops_after_its_own_install_takes_that_install_back(lane, tmp_path, monkeypatch):
    a_later_step_stops(monkeypatch)
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code != 0 and "undone" in said and "NOT undone" not in said, said
    assert [c for c in calls(tmp_path) if c[1:2] == ["uninstall"]], (calls(tmp_path), said)
    assert not installed(lane), said


@pytest.mark.parametrize("before", [True, False])
def test_G18_1_the_folders_record_says_whether_the_install_was_there_before_setup(lane, tmp_path, before):
    if before:
        installed_before(lane, tmp_path)
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code == 0, said
    rec = json.loads((lane / ".claude" / F.RECORD).read_text())
    assert rec["installed_before"] is before, rec


def test_G18_1_uninstall_for_the_folder_takes_the_install_back_either_way(lane, tmp_path):
    """The person's own uninstall is not setup's undo: it takes Pit Board off the folder, the install too, as before."""
    installed_before(lane, tmp_path)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert not installed(lane), said
