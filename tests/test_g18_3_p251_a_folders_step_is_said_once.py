"""P251 (G18.3), the folder's roads: where `uninstall --apply` could not take the plugin off a folder that setup set up,
the step is said once, in the numbered block. Seen 2026-12-23 on Linux in made homes, on three roads: `claude` off the
PATH, Claude Code's own uninstall failing, and ending well with its list still naming the install. A census row said the
same line that the block below it said, and on the last road two rows did.
"""
import os

import pytest

from conftest import NO_CLAUDE_PATH, stand_in_claude
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import NAME, PLAIN, made  # noqa: F401 - a fixture
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import (
    BLOCK, FAILS, OWN, POINTS, at_home, parts, row)
from test_g18_3_uninstall import run_cli, world  # noqa: F401 - a fixture

SAYS_DONE = "#!/usr/bin/env python3\nprint('Done.')\n"          # and Claude Code's list stays as it was
STEP = "--scope local"


@pytest.mark.parametrize("alone", [False, True], ids=["the account's uninstall", "the folder's"])
@pytest.mark.parametrize("road", ["claude off the PATH", "it ends with an error", "its list still names it"])
def test_G18_3_P251_a_folders_step_is_said_once_in_the_block(made, tmp_path, monkeypatch, road, alone):  # noqa: F811
    home, lane, ls = made(PLAIN)
    if road == "claude off the PATH":
        at_home(home, tmp_path, monkeypatch)
    else:
        stand_in_claude(tmp_path / "bin", FAILS if road == "it ends with an error" else SAYS_DONE)
    code, out, err = run_cli("uninstall", *(["--folder", str(lane)] if alone else []), "--apply")
    rows, block = parts(out)[-1]
    step = "--claude" if road == "claude off the PATH" and not alone else STEP
    assert code == 11 and "tell the person 1 of 1: " in block and step in block, (code, out, err)
    assert not any("--claude" in r or STEP in r for r in rows), out
    mine = row(rows, f"plugin {NAME} in {lane}")
    assert POINTS in mine or road == "it ends with an error", out        # there the row points up, at Claude Code's words
    if not alone:
        assert POINTS in row(rows, "~" + L._short(str(home / ".claude"))[1:]), out        # its code in the cache
    assert not [ln for ln in out[out.index(block):].split("\n")[1:] if BLOCK.match(ln)], out     # one block


def test_G18_3_P251_on_windows_a_step_that_goes_on_in_the_block_is_the_same_step():
    """There the block's lines are the row's with Pit Board's uninstall added, in each shell's own form."""
    step = L.Steps([["pushd", r"C:\Users\you\my work"], ["claude", "plugin", "uninstall", NAME, "--scope", "local"]])
    for block, points in ((f"To take it off:\n{step.then(['pitboard', 'uninstall', '--apply'])}", True),
                          ("Put right what the census above names.", False)):
        census = L.Census()
        census.kept("plugin", "it stays; its step is below")
        census.points.append(("plugin", "it stays; its step is below", f"it stays; run it yourself:\n{step}", [step]))
        census.settle([block])
        assert ("its step is below" in census.rows[0][2]) is points and (STEP in census.rows[0][2]) is not points


def test_G18_3_P251_the_accounts_own_step_is_in_the_block_where_the_list_still_names_the_install(
        world, tmp_path, monkeypatch):  # noqa: F811
    """The account's road beside it: the row gave the line, and the block said only to put right what the row names."""
    (tmp_path / "says-done").mkdir()
    stand_in_claude(tmp_path / "says-done", SAYS_DONE)
    monkeypatch.setenv("PATH", str(tmp_path / "says-done") + os.pathsep + NO_CLAUDE_PATH)
    code, out, err = run_cli("uninstall", "--apply")
    rows, block = parts(out)[-1]
    assert code == 11 and "tell the person 2 of 2: " in block, (code, out, err)
    assert block.count(OWN) == 1 and not any(OWN in r for r in rows), out
    assert POINTS in row(rows, f"plugin {NAME} (user scope)"), out
