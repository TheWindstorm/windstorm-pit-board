"""P383 (G18.3): with only a folder set up and Claude Code's program not on the PATH, uninstall's plan says what
--apply does. Seen 2026-12-23 on Linux in made homes, claude at ~/.local/bin and not on the PATH: the plan said "would
go: Pit Board in DIR (claude plugin uninstall ...)" and exit 0; --apply kept the plugin and Pit Board's files and ended
11. P248 cured this for the account's own install; here the folder's road says the same.
"""
import os
import shutil

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import leave as L
from test_g18_3_p248_the_plan_says_what_apply_does_where_claude_is_off_the_path import _rows
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import (  # noqa: F401 - made is the fixture
    NAME, PLAIN, listed, made)
from test_g18_3_uninstall import run_cli


@pytest.fixture
def off_the_path(made, tmp_path, monkeypatch):
    """The folder's world after setup, its stand-in claude moved to ~/.local/bin, which no PATH names."""
    home, lane, ls = made(PLAIN)
    there = home / ".local" / "bin"
    there.mkdir(parents=True)
    for n in os.listdir(tmp_path / "bin"):
        shutil.move(str(tmp_path / "bin" / n), str(there / n))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    assert shutil.which("claude") is None
    if L.claude_place()[0] is None:
        pytest.skip("the stand-in is no program Claude Code's install places know on this system")
    return home, lane, ls


def _kept(said):
    """What a run keeps or would keep, by name, without Claude Code's cache folder and the settings' own row."""
    return [w for st, w in _rows(said) if st == "kept"]


def test_G18_3_P383_with_only_a_folder_and_claude_off_the_path_the_plan_says_what_apply_does(off_the_path):
    home, lane, ls = off_the_path
    before = ls.read_bytes()
    code_plan, plan, _ = run_cli("uninstall")
    assert ls.read_bytes() == before and listed(home) == ["local"], plan
    code, said, _ = run_cli("uninstall", "--apply")
    assert code == 11 and listed(home) == ["local"] and (home / ".pitboard").is_dir(), said
    assert code_plan == 11, plan
    assert _kept(plan) == _kept(said), (plan, said)
    assert f"plugin {NAME} in {lane}" in _kept(plan), plan
    assert "claude plugin uninstall" not in plan, plan        # no line with a bare claude: it is not on the PATH
    assert "tell the person 1 of 1: " in plan, plan
    assert plan.rstrip().splitlines()[-1] == said.rstrip().splitlines()[-1], (plan, said)       # the same one step
    assert "--claude" in plan.rstrip().splitlines()[-1], plan


def test_G18_3_P383_the_plan_for_that_one_folder_ends_as_its_apply_does(off_the_path):
    home, lane, ls = off_the_path
    code_plan, plan, _ = run_cli("uninstall", "--folder", str(lane))
    code, said, _ = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 11 and listed(home) == ["local"], said
    assert code_plan == 11, plan
    assert f"plugin {NAME} in {lane}" in _kept(plan) and _kept(plan) == _kept(said), (plan, said)
    assert "there, then its settings back" not in plan and "tell the person 1 of 1: " in plan, plan
    assert plan.rstrip().splitlines()[-1] == said.rstrip().splitlines()[-1], (plan, said)
