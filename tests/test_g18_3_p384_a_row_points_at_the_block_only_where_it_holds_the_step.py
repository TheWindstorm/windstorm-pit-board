"""P384 (G18.3): a census row says "the step in the numbered block below" only where the block printed with it holds the
step for that install or that file; elsewhere the row gives the line itself. Seen 2026-12-23 on Linux in made homes,
three roads: at a terminal, the census shown before the Enter; a folder's and the account's own uninstall both ended
with an error; the account's did, while a repository has an install of its own.
"""
import os
import re

import pytest

from claude_list import CLAUDE, found_only
from conftest import NO_CLAUDE_PATH, given_back, shut, stand_in_claude
from pitboard import leave as L
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import (  # noqa: F401 - made is the fixture
    NAME, PLAIN, listed, made)
from test_g18_3_uninstall import NOT_ROOT, Tty, registry, run, run_cli, world  # noqa: F401 - world is the fixture

POINTS = "numbered block below"
OWN = f"claude plugin uninstall {NAME} --scope user"
FAILS = "#!/usr/bin/env python3\nimport sys\nsys.stderr.write('failed on purpose\\n')\nsys.exit(1)\n"
BLOCK = re.compile(r"^(?:Read|Give the person) (?:the (?:\d+ )?numbered lines?|everything) below")


def parts(out):
    """[(census rows, block)] in the order printed: each row with the lines under it, each block one text."""
    got, rows, block, where = [], [], [], None
    for ln in out.splitlines():
        if ln == "census:":
            if block:
                got.append((rows, "\n".join(block)))
            rows, block, where = [], [], "rows"
        elif BLOCK.match(ln):
            where = "block"
        elif where == "block":
            block.append(ln)
        elif where == "rows" and re.match(r"  (kept|gone|would go): ", ln):
            rows.append(ln)
        elif where == "rows" and ln.startswith("      ") and rows:
            rows[-1] += "\n" + ln
        elif where == "rows":
            where = "after"
    return got + [(rows, "\n".join(block))]


def row(rows, start):
    got = [r for r in rows if r.startswith(f"  kept: {start}")]
    assert len(got) == 1, (start, rows)
    return got[0]


def at_home(home, tmp_path, monkeypatch):
    """The stand-in claude at ~/.local/bin, which no PATH names."""
    there = home / ".local" / "bin"
    there.mkdir(parents=True)
    os.replace(os.path.join(found_only(tmp_path), CLAUDE), there / CLAUDE)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    assert L.claude_path() is None
    return there / CLAUDE


def test_G18_3_P384_a_row_points_at_the_numbered_block_only_where_that_block_holds_its_step(
        world, tmp_path, monkeypatch):
    """At a terminal, claude off the PATH: the census shown before the Enter stands above a block with no step."""
    home, pb, st = world
    at_home(home, tmp_path, monkeypatch)
    code, out, _ = run("--apply", stdin=Tty("\n"), stdout=Tty())
    assert code == 11, out
    (first, said), (then, last) = parts(out)
    assert "Press Enter alone" in said and "--claude" not in said, out                # what is heard first: no step
    for r in first:
        assert POINTS not in r, out
    assert "--claude" in row(first, f"plugin {NAME} (user scope)"), out               # so the row gives the line
    assert POINTS in row(then, f"plugin {NAME} (user scope)") and "--claude" in last, out  # P251: in the block


def test_G18_3_P384_before_the_enter_a_read_only_files_row_gives_its_line(world, monkeypatch):
    """The mark is Windows' own; here it is steered for the one file, so every system reads the words."""
    home, pb, st = world
    monkeypatch.setattr(L, "file_marks", lambda p: 1 if os.path.realpath(p) == os.path.realpath(st) else 0)
    code, out, _ = run("--apply", stdin=Tty("no\n"), stdout=Tty())
    (first, said), = parts(out)
    r = row(first, "status line setting in ")
    assert code == 0 and "attrib" not in said and POINTS not in r and "attrib" in r, out


@pytest.mark.parametrize("which", ["the plan", "--apply"])
def test_G18_3_P384_a_folders_and_the_accounts_uninstall_both_fail_and_the_block_holds_both_steps(
        made, tmp_path, which):
    home, lane, ls = made(PLAIN, account=True)
    stand_in_claude(tmp_path / "bin", FAILS)
    if which == "the plan":                                   # nothing has failed yet: no row points anywhere
        assert POINTS not in run_cli("uninstall")[1]
        return
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 11 and sorted(listed(home)) == ["local", "user"], out
    rows, block = parts(out)[-1]
    assert POINTS in row(rows, f"plugin {NAME} (user scope)"), out
    assert OWN in block and f"claude plugin uninstall {NAME} --scope local" in block, out
    assert block.index(OWN) < block.index("--scope local"), out  # that line ends with the uninstall
    assert "tell the person 2 of 2: " in block and "uninstall --apply" in block.splitlines()[-1], out


def test_G18_3_P384_a_repositorys_own_install_has_its_own_line_where_the_accounts_uninstall_failed(world, tmp_path):
    home, pb, st = world
    repo, cache = tmp_path / "repo", home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board"
    repo.mkdir()
    for v in ("0.1.5", "0.1.6"):
        (cache / v).mkdir(parents=True)
    registry(home, [{"scope": "user", "version": "0.1.6", "installPath": str(cache / "0.1.6")},
                    {"scope": "project", "projectPath": str(repo), "version": "0.1.5",
                     "installPath": str(cache / "0.1.5")}])
    code, out, _ = run("--apply", fail=True)
    assert code == 11, out
    rows, block = parts(out)[-1]
    old, new = (row(rows, L._short(str(cache / v))) for v in ("0.1.5", "0.1.6"))
    assert "--scope project" not in block and OWN in block, out
    assert POINTS not in old and f"claude plugin uninstall {NAME} --scope project" in old and str(repo) in old, out
    assert POINTS in new, out                                 # the account's own: its step is there


def test_G18_3_P384_the_step_for_an_install_in_a_folder_setup_did_not_make_names_the_folder(world, tmp_path):
    """Installed by hand for one folder: Claude Code's line takes it off only when it is run in that folder."""
    home, pb, st = world
    mine = tmp_path / "mine"
    mine.mkdir()
    registry(home, [{"scope": "local", "projectPath": str(mine), "version": "0.1.6", "installPath": "/x"}])
    code, out, _ = run("--apply", fail=True)
    rows, block = parts(out)[-1]
    assert code == 11 and POINTS in row(rows, f"plugin {NAME} (local scope)"), out
    assert "--scope local" in block and str(mine) in block, out


@NOT_ROOT
@pytest.mark.parametrize("which", ["claude ends with an error", "claude off the PATH"])
def test_G18_3_P384_where_a_read_failed_too_the_accounts_step_is_in_the_block(made, tmp_path, monkeypatch, which):
    """A folder set up whose .claude is closed: that read failed, and the account's own step is still said."""
    home, lane, ls = made(PLAIN, account=True)
    given_back(lane / ".claude")
    shut(lane / ".claude")
    if which == "claude off the PATH":
        at_home(home, tmp_path, monkeypatch)
        step = "--claude"
    else:
        stand_in_claude(tmp_path / "bin", FAILS)
        step = OWN
    for argv in ([], ["--apply"]) if which == "claude off the PATH" else (["--apply"],):
        code, out, _ = run_cli("uninstall", *argv)
        rows, block = parts(out)[-1]
        assert code == 11 and POINTS in row(rows, f"plugin {NAME} (user scope)"), out
        assert step in block and "Put that right, then run" in " ".join(block.split()), out
        assert POINTS not in block, out                       # no step sends the reader to the block it stands in
