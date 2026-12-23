"""P108 (G21.4): the launcher says "no installed version found" only when it read the plugin's folder in Claude Code's
plugin cache and found no version there. A folder that is there and cannot be read is said as that, in words and never
by the path of a version folder (P68); the status line shows the launcher's short could-not-read segment for it."""
import os
import shutil

import pytest

from conftest import IS_ROOT, shut

import winform as W
from test_g21_launch import LAUNCH, _run, world  # noqa: F401  (the fixture)

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root reads a file with mode 000")
SAID = "could not read Claude Code's plugin cache (PermissionError); nothing run\n"


@NOT_ROOT
@pytest.mark.parametrize("which", ["the plugin's folder", "the version folder the list names"])
def test_G21_4_P108_a_cache_folder_that_cannot_be_read_is_said_never_no_installed_version(world, which):
    """The plugin list names 0.1.3 and its folder is there. The read is failed each way (the plugin's folder in the
    cache, then the one version folder the list names): the stable copy's commands say that Claude Code's plugin cache
    could not be read, the status line says its short segment, a hook logs the same and ends 0. With the folder read
    and no version in it, the line is the old one."""
    stable = world.pb / "pitboard"
    stable.mkdir()
    launch = str(stable / "launch.py")
    shutil.copy(LAUNCH, launch)
    shutil.copy(os.path.join(os.path.dirname(LAUNCH), "leave.py"), str(stable / "leave.py"))   # as setup leaves it (P232)
    (world.pb / "bin").mkdir()
    (world.pb / "bin" / "pitboard").write_text("#!/bin/sh\n")
    (world.pb / "logs").mkdir()
    v = world.version("0.1.3")
    world.install(v, "0.1.3")
    world.lines("good-versions", "0.1.3")
    r = _run(world, launch, "board")
    assert r.returncode == 0 and r.stdout.startswith("ran 0.1.3"), r.stderr      # the control: it runs when read

    opened = shut(v if which.startswith("the version") else os.path.dirname(v))
    try:
        for cmd in ("version", "board"):
            r = _run(world, launch, cmd)
            assert (r.returncode, r.stdout, r.stderr) == (1, "", "pitboard: " + SAID), (cmd, r)
        r = _run(world, launch, "status")
        assert (r.returncode, r.stderr) == (0, ""), r
        head = "Pit Board cannot read its files"
        assert r.stdout == (W.status_line(head, world.pb, "version") if os.name == "nt"        # P200: PowerShell's line
                            else head + " · run {} version".format(world.pb / "bin" / "pitboard"))
        r = _run(world, launch, "hook", "stop")
        assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), r
        log = (world.pb / "logs" / "pitboard.log").read_text()
        assert log.endswith("stop - launcher " + SAID) and v not in log, log
    finally:
        opened()

    shutil.rmtree(v)                                   # read, and the folder the list names is gone: P64's line
    r = _run(world, launch, "board")
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "pitboard: Claude Code's plugin list names 0.1.3 and its "
                                                  "folder is gone; nothing run\n  to put it back, run:\n    claude plugin list\n"), r
    os.remove(world.claude / "plugins" / "installed_plugins.json")   # no list, no version: the old line, only then
    r = _run(world, launch, "board")
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "pitboard: no installed version found\n"), r
