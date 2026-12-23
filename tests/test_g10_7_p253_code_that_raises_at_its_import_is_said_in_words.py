"""P253 (G10.7): where the code of the version the launcher picks can be read and raises at its import, every command
that is not a hook says so in one line, names the error's class, and gives the one next step; never a traceback.

Seen 2026-12-09 on Linux, macOS and Windows with the import error PLANTED: `pitboard board` ended 1 with Python's
traceback, 12 or 13 lines, and no word of Pit Board's. The mark on the status line sends the person to that command.

The step is P232's for a folder that is not whole, seen to work on Claude Code 2.1.339: the version folder taken away,
the next `claude plugin list` fetches it again. It is given only for the folder Claude Code's plugin list names: any
other folder (a checkout, a cached version that a pin holds) is never told to be taken away.
"""
import json
import os
import subprocess
import sys

import pytest

from scratch import scratch_env
from test_g6_2_p64_version_says_what_is_there import by_copy, world  # noqa: F401  (the fixture)

from pitboard import cli

V = cli.__version__
SEEN = "Claude Code fetches it again at its next plugin list (seen on Claude Code 2.1.339)"
COMMANDS = [("board",), ("list",), ("version",), ("add", "--title", "x"), ("page",), ("alarm",), ("setup", "--minimal")]
FAULTS = [("raise ImportError('planted at the import')", "ImportError"), ("def broken(:", "SyntaxError"),
          ("1 / 0", "ZeroDivisionError")]


def plant(ver, line="raise ImportError('planted at the import')"):
    with open(ver / "pitboard" / "render.py", "a", encoding="utf-8") as f:
        f.write("\n" + line + "\n")


def said(ver, error):
    why = "is not whole: its pitboard/render.py is damaged" if error == "SyntaxError" else \
        f"stops at its import ({error})"                                               # P417: it does not compile
    return (f"pitboard: the code of {V} {why}; nothing run\n"
            f"  to put it back, take away the folder {ver} (that folder only), then run:\n"
            f"    claude plugin list\n  {SEEN}\n")


@pytest.mark.parametrize("argv", COMMANDS, ids=[a[0] for a in COMMANDS])
def test_G10_7_P253_code_that_raises_at_its_import_is_one_line_and_one_step_never_a_traceback(world, argv):
    home, pb, ver, reg = world
    plant(ver)
    r = by_copy(home, *argv)
    assert (r.returncode, r.stdout, r.stderr) == (1, "", said(ver, "ImportError")), (r.returncode, r.stdout, r.stderr)


@pytest.mark.parametrize("line,error", FAULTS, ids=[e for _, e in FAULTS])
def test_G10_7_P253_the_line_names_the_errors_class_and_a_hook_and_the_status_line_stay_as_they_were(world, line, error):
    """The same through the plugin folder's own launcher. A hook ends 0 and says nothing (INV6); the status line's run
    ends 1 with nothing on stdout, which its wrapper shows as the mark (P231)."""
    home, pb, ver, reg = world
    plant(ver, line)
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})
    own = subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), "board"], env=env,
                         stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
    faults = []
    for name, r in (("the home's copy", by_copy(home, "board")), ("the plugin folder's own", own)):
        if (r.returncode, r.stdout, r.stderr) != (1, "", said(ver, error)):
            faults.append(f"{name}: exit {r.returncode}, {r.stdout!r}\n{r.stderr}")
    hook, status = by_copy(home, "hook", "stop"), by_copy(home, "status")
    if (hook.returncode, hook.stdout, hook.stderr) != (0, "", ""):
        faults.append(f"the hook: exit {hook.returncode}, {hook.stdout!r}, {hook.stderr!r}")
    if status.returncode == 0 or status.stdout != "" or "Traceback" in status.stderr:
        faults.append(f"the status line's run: exit {status.returncode}, {status.stdout!r}\n{status.stderr}")
    assert not faults, "\n".join(faults)


def test_G10_7_P253_a_folder_claude_codes_list_does_not_name_is_never_told_to_be_taken_away(world):
    """The plugin list names no version here, and the launcher that runs is a folder's own (a checkout run by hand):
    the line says where the code is, and never that the folder is to be taken away."""
    home, pb, ver, reg = world
    plant(ver)
    reg.write_text(json.dumps({"version": 2, "plugins": {}}))
    aside = home / "checkout"
    os.rename(ver, aside)
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})
    r = subprocess.run([sys.executable, "-I", str(aside / "pitboard" / "launch.py"), "board"], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert (r.returncode, r.stdout, r.stderr) == (1, "", (
        f"pitboard: the code in {aside} stops at its import (ImportError); nothing run\n"
        "  to put it right, update Pit Board or install it again\n")), (r.returncode, r.stdout, r.stderr)


def test_G10_7_P253_the_step_taken_as_printed_gives_the_command_back(world, tmp_path):
    """The folder the line names taken away and put back whole (what Claude Code's next plugin list does): the same
    command runs again."""
    import shutil
    home, pb, ver, reg = world
    shutil.copytree(ver, tmp_path / "whole")
    plant(ver)
    r = by_copy(home, "list", "--all-lanes")
    named = r.stderr.split("take away the folder ", 1)[-1].split(" (that folder only)", 1)[0]
    assert named == str(ver), r.stderr
    shutil.rmtree(named)
    shutil.copytree(tmp_path / "whole", ver)
    r = by_copy(home, "list", "--all-lanes")
    assert r.returncode == 0 and "Traceback" not in r.stderr and r.stdout, (r.returncode, r.stdout, r.stderr)
