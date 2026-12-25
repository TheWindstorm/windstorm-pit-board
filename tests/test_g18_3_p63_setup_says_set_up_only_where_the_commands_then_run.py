"""P63 (G18.3), its third part: setup's last act is the check the commands themselves make, and it says "set up" and
answers 0 only when that passes.

Seen 2026-11-26 with the 0.1.3 release head and 0.1.2, and again 2026-12-20 on the released 0.1.5 and on 0.1.6's
release head, in made homes on Linux, off the README's road: a clone, no plugin installed, and setup run from the
clone. Setup said "Done: 7 change(s)" and ended 0; then `list`, by the launcher copy in Pit Board's home (the one the
status line setting calls), ended 1 with "pitboard: no installed version found", and the status line showed nothing.

The check is the launcher's own choice of a version to run, as the home's copy makes it, so setup never calls the
commands runnable where that copy finds none, nor the reverse. It has three answers: found, not found, and could not
be read; only the first is "Done". For one folder too: there Claude Code's list can name an install whose folder is
not there.
"""
import os
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, stand_in_claude
from claude_list import LIST
from pitboard import cli
from test_g18_3_p63_the_way_back_in import ROOT, child, home, install_lines, plugin_list  # noqa: F401 - the fixture

CLONE = os.path.join(ROOT, "pitboard", "launch.py")      # setup run from a clone: its own launcher runs its own code
APPLIED = "The steps above were applied."
NOT_YET = "Setup made its changes, but Pit Board's commands will not run yet:"
NO_COPY = "Claude Code has no installed copy of Pit Board."
AGAIN = "Then run setup again."
UNREAD = "Setup made its changes, but whether Pit Board's commands will run could not be read:"
KEY = "windstorm-pit-board@thewindstorm"
# the folder's install as Claude Code records it, at a folder that is not there (its own, whatever the shared one names)
STAND_IN = ("#!/usr/bin/env python3\nimport sys\n" + LIST.replace(repr(ROOT), repr("/not-a-folder-of-pit-board"))
            + "as_claude_code_does()\n")


def home_launcher(home):
    return home / ".pitboard" / "pitboard" / "launch.py"


def runnable(home):
    plugin_list(home, {KEY: [{"scope": "user", "installPath": ROOT, "version": cli.__version__}]})


def in_order(said, *parts):
    got = [w.strip() for w in said.split("\n")]
    return all(p in got for p in parts) and [got.index(p) for p in parts] == sorted(got.index(p) for p in parts)


@pytest.mark.parametrize("world", ["a plugin list with no Pit Board", "no plugin list"])
def test_G18_3_P63_setup_where_the_commands_will_not_run_never_says_done(home, world):
    if world == "a plugin list with no Pit Board":
        plugin_list(home, {})
    r = child(home, CLONE, "setup", "--minimal", "--apply")
    said = r.stdout + r.stderr
    after = child(home, home_launcher(home), "list")
    assert after.returncode == 1 and "no installed version found" in after.stderr, after     # the world: they do not run
    assert r.returncode == 6 and "Done:" not in said, said                    # as P99 (b): the steps were applied
    first, second = install_lines()
    assert in_order(said, APPLIED, NOT_YET, NO_COPY, first, second, AGAIN), said


def test_G18_3_P63_a_plugin_list_that_cannot_be_read_is_said_as_that_never_done(home):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    p.parent.mkdir(parents=True)
    p.write_text("{not json")
    r = child(home, CLONE, "setup", "--minimal", "--apply")
    said = r.stdout + r.stderr
    assert r.returncode == 6 and "Done:" not in said and NOT_YET not in said, said
    assert UNREAD in said and "installed_plugins.json" in said and "JSONDecodeError" in said, said
    assert in_order(said, APPLIED, AGAIN), said


def test_G18_3_P63_setup_where_the_commands_run_says_done_and_ends_0(home):
    runnable(home)
    r = child(home, CLONE, "setup", "--minimal", "--apply")
    assert r.returncode == 0 and "Done:" in r.stdout and NOT_YET not in r.stdout + r.stderr, (r.stdout, r.stderr)
    after = child(home, home_launcher(home), "version")
    assert after.returncode == 0 and "no installed version found" not in after.stderr, after


@pytest.mark.skipif(os.name == "nt", reason="on Windows setup --folder refuses: this version does not count the sessions there")
@pytest.mark.parametrize("listed", [True, False], ids=["a copy that runs", "only a row whose folder is not there"])
def test_G18_3_P63_for_one_folder_too(home, tmp_path, listed):
    """Claude Code's list names the folder's install by the stand-in at a folder that is not there; with a copy that
    runs listed for the account as well, the commands run."""
    stand_in_claude(tmp_path / "bin", STAND_IN)
    if listed:
        runnable(home)
    folder = home / "work" / "a"
    folder.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PITBOARD_")}
    env.update(HOME=str(home), PATH=f"{tmp_path / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}", PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-I", CLONE, "setup", "--folder", str(folder), "--apply"], capture_output=True,
                       text=True, env=env, stdin=subprocess.DEVNULL, timeout=60, cwd=str(folder))
    said = r.stdout + r.stderr
    if listed:
        assert r.returncode == 0 and NOT_YET not in said, said
    else:
        assert r.returncode == 6 and in_order(said, APPLIED, NOT_YET, NO_COPY, AGAIN), said


def test_G18_3_P63_the_install_lines_setup_prints_are_the_readmes_own():
    """One text in every place: the two lines setup prints where the commands will not run are the README's two
    install lines for every project, word for word, so the two can never drift apart."""
    from pitboard import setup as S
    assert list(S.INSTALL_LINES) == install_lines(), (S.INSTALL_LINES, install_lines())
