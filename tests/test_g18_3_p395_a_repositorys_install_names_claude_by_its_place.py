"""P395 (G18.3): the row uninstall gives an install in a repository's shared settings (project scope) names Claude Code's
program by its place where `claude` is not on the PATH, as the rows beside it do (P235, P384). Seen 2026-12-23 on Linux
in a made home: that row gave a bare `claude plugin uninstall` line, which ends "command not found" in that terminal.
"""
import os
import re
import subprocess

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import leave as L
from scratch import scratch_env
from test_g18_3_p382_the_plan_for_a_folder_names_what_apply_leaves import NAME
from test_g18_3_p384_a_row_points_at_the_block_only_where_it_holds_the_step import at_home, parts, row
from test_g18_3_uninstall import registry, run, world  # noqa: F401 - world is the fixture

BARE = re.compile(r"(?:^|&& |[;{&\"' ])claude plugin uninstall", re.M)


def with_repo(home, tmp_path):
    repo = tmp_path / "a repo"
    (repo / ".claude").mkdir(parents=True)
    registry(home, [{"scope": "project", "projectPath": str(repo), "version": "0.1.6", "installPath": "/x"}])
    return repo


@pytest.mark.parametrize("which", ["the plan", "--apply"])
def test_G18_3_P395_a_repositorys_row_names_claude_by_its_place_where_it_is_off_the_path(world, tmp_path, monkeypatch,
                                                                                         which):  # noqa: F811
    home, pb, st = world
    repo, there = with_repo(home, tmp_path), at_home(home, tmp_path, monkeypatch)
    out = run(*([] if which == "the plan" else ["--apply"]))[1]
    r = row(parts(out)[-1][0], f"plugin {NAME} in {repo} (project scope)")
    assert not BARE.search(r) and "--scope project" in r, out
    assert os.path.join(".local", "bin", os.path.splitext(there.name)[0]) in r, out
    if os.name == "nt":                                       # there the step is P216's lines, one for each shell
        return
    line = r.split("\n")[-1].strip()
    log = tmp_path / "typed.log"
    there.write_text('#!/bin/sh\nprintf \'%s\\n\' "$PWD" "$*" > "$LOG"\n')
    done = subprocess.run(["/bin/sh", "-c", line], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                          env=scratch_env({"HOME": str(home), "PATH": NO_CLAUDE_PATH, "LOG": str(log)}))
    assert done.returncode == 0, (line, done.stderr)
    assert log.read_text().split("\n")[:2] == [os.path.realpath(repo), f"plugin uninstall {NAME} --scope project"], line


def test_G18_3_P395_with_claude_on_the_path_the_line_is_as_short_as_before(world, tmp_path):  # noqa: F811
    home, pb, st = world
    repo = with_repo(home, tmp_path)
    assert L.claude_path()
    r = row(parts(run()[1])[-1][0], f"plugin {NAME} in {repo} (project scope)")
    assert BARE.search(r) and str(repo) in r, r
