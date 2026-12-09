"""P232 (G10.4, G6.2): where the launcher finds no version to run, every command and the status line say which cause,
with the one next step, never the bare "no installed version found" while a version is installed, and never the mark.

Seen 2026-12-07 in a scratch home with the launcher of d4728e5: (c) a plugin list naming a version whose folder is
there but does not hold Pit Board's code, and (d) a listed version whose folder is whole and that update/bad-versions
holds, each printed only "pitboard: no installed version found", exit 1. With no plugin list, or no key for Pit Board,
that line is true and stays (the maintainer's ruling: those two roads unchanged).

The steps, as seen on Claude Code 2.1.339 in a throwaway home (2026-12-08): `claude plugin list`, `update` and
`install` do not mend a version folder that lost a file; the folder taken away, the next `claude plugin list`
fetches it again. update/bad-versions: nothing of Pit Board writes it, so the step is to take the version off it;
never to switch self-update off.

The words live in leave.py, loaded by the launcher only on this road (P232's room). Where leave.py cannot be
loaded, the launcher says one fixed line with the true step for its place: the session-start test below takes the
steps that line prints, one by one in their order, from the world it describes.

Each test here was seen red on d4728e5 before the change (the bare line).
"""
import json
import os
import re
import shutil
import subprocess

import pytest

from conftest import claude_code_shell
from scratch import scratch_env
from test_g6_2_p64_version_says_what_is_there import by_copy, world  # noqa: F401  (the fixture)

import winform as W
from pitboard import cli

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = cli.__version__
NOT_WHOLE = "Pit Board's installed folder is not whole"
HELD = "Pit Board's installed version is held back"
SEEN = "Claude Code fetches it again at its next plugin list (seen on Claude Code 2.1.339)"


def status_of(home, head):
    """The status line for a cause the launcher names, by P231's form: head and the step to the home's own copy."""
    if os.name == "nt":
        return W.status_line(head, home / ".pitboard", "version", cols=100)
    return head + " · run ~/.pitboard/bin/pitboard version"


def check(faults):
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---------------------------------------------------------------- (c) the listed folder is there and not whole

def test_G10_4_P232_a_listed_folder_that_is_not_whole_is_said_with_its_step_and_the_path_is_the_version_folder(world):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / "cli.py")                    # the folder stays; the code it needs is not there
    want = (f"pitboard: Claude Code's plugin list names {V} and its folder is not whole: {ver} has no "
            f"pitboard{os.sep}cli.py; nothing run\n  to put it back, take away the folder {ver} (that folder only), "
            f"then run:\n    claude plugin list\n  {SEEN}\n")
    faults = []
    for argv in (["version"], ["board"]):
        r = by_copy(home, *argv)
        if (r.returncode, r.stdout, r.stderr) != (1, "", want):
            faults.append(f"{argv}: exit {r.returncode}, out {r.stdout!r}, err {r.stderr!r}; wanted {want!r}")
    r = by_copy(home, "version")
    taken = re.findall(r"take away the folder (.+?) \(that folder only\)", r.stderr)
    if taken != [str(ver)]:                                   # the version folder whole, and nothing above it
        faults.append(f"the folder to take away is {taken!r}, wanted [{str(ver)!r}]")
    if str(ver.parent) in r.stderr.replace(str(ver), ""):   # no folder above it is named, alone or as a step
        faults.append(f"a folder above the version folder is named: {r.stderr!r}")
    r = by_copy(home, "status")
    if (r.returncode, r.stdout, r.stderr) != (0, status_of(home, NOT_WHOLE), ""):
        faults.append(f"status: exit {r.returncode}, out {r.stdout!r}, err {r.stderr!r}")
    check(faults)


# ---------------------------------------------------------------- (d) the listed folder is whole and held back

def test_G10_4_P232_a_listed_version_in_bad_versions_is_said_as_held_back_with_the_file_to_take_it_off(world):
    home, pb, ver, reg = world
    (pb / "update").mkdir(exist_ok=True)
    bad = pb / "update" / "bad-versions"
    bad.write_text(V + "\n")
    want = (f"pitboard: Claude Code's plugin list names {V}, and {bad} marks it bad, so it is held back; nothing run\n"
            f"  nothing of Pit Board writes that file: whoever put {V} there can take it off, and with the line {V} "
            f"taken off {bad}, {V} runs again\n")
    faults = []
    for argv in (["version"], ["board"]):
        r = by_copy(home, *argv)
        if (r.returncode, r.stdout, r.stderr) != (1, "", want):
            faults.append(f"{argv}: exit {r.returncode}, out {r.stdout!r}, err {r.stderr!r}; wanted {want!r}")
        if re.search(r"self[-_ ]update|PITBOARD_SELF_UPDATE", r.stderr, re.I):
            faults.append(f"{argv}: the step names self-update: {r.stderr!r}")
    r = by_copy(home, "status")
    if (r.returncode, r.stdout, r.stderr) != (0, status_of(home, HELD), ""):
        faults.append(f"status: exit {r.returncode}, out {r.stdout!r}, err {r.stderr!r}")
    bad.write_text("")                                        # the step taken: the version runs again
    r = by_copy(home, "version")
    if r.returncode != 0 or not r.stdout.startswith(f"{V} (installed {V}, "):
        faults.append(f"with {V} taken off the file it does not run: exit {r.returncode}, {r.stdout!r} {r.stderr!r}")
    check(faults)


# ---------------------------------------------------------------- the fixed line, and its steps taken as printed

def hook_entry(home, ver):
    """A session start as Claude Code runs it: hooks.json's own SessionStart command, by the shell Claude Code takes,
    with the plugin's folder as CLAUDE_PLUGIN_ROOT."""
    with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as f:
        cmd = json.load(f)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "CLAUDE_PLUGIN_ROOT": str(ver)})
    obj = {"session_id": "s-p232", "hook_event_name": "SessionStart", "cwd": str(home), "source": "startup"}
    return subprocess.run([claude_code_shell("sh"), "-c", cmd], input=json.dumps(obj), capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60)


BYTES = {"not-python": (b"this is not python (\n", "SyntaxError"), "no-words": (b"x = 1\n", "KeyError")}


@pytest.mark.parametrize("how", ["missing", "unloadable", "not-python", "no-words"])
def test_G10_4_P232_where_the_homes_leave_py_cannot_be_loaded_the_fixed_line_s_steps_taken_in_order_mend_it(world, how):
    """The world the fixed line describes: no version runs (the listed folder is gone, P64) and the home's leave.py
    is not there, or is there and cannot be loaded (a folder in its place), or is a file that can be read and holds
    the wrong bytes (not Python, or Python without the words): the refresh compares the home's bytes with the
    version's own, so those are written again with no take-away. The line's steps, one by one in their
    printed order: take it away (where it is there), `claude plugin list` (here its stand-in puts the listed folder
    back, as Claude Code was seen to), then a session start through the real hook entry; the status line is then the
    one of a home with nothing wrong. Each step is shown needed: without it the copy is not mended."""
    home, pb, ver, reg = world
    normal = by_copy(home, "status")
    assert normal.returncode == 0 and "not whole" not in normal.stdout, normal          # the control
    aside = home / "the-version-folder-moved-away"
    os.rename(ver, aside)                                     # no version runs
    leave = pb / "pitboard" / "leave.py"
    os.remove(leave)
    if how == "unloadable":
        leave.mkdir()                                         # there, and not a file that can be read
    if how in BYTES:
        leave.write_bytes(BYTES[how][0])                      # there, read, and not this version's
    r = by_copy(home, "status")
    err = ("FileNotFoundError" if how == "missing" else BYTES[how][1] if how in BYTES
           else "PermissionError" if os.name == "nt" else "IsADirectoryError")
    first = f"take away {leave}, then " if how == "unloadable" else ""
    want = (f"Pit Board's copy in {pb} is not whole ({leave} could not be loaded: {err}); nothing run · to put it "
            f"back, {first}run: claude plugin list, then start a new Claude Code session: its hooks write the copy again")
    faults = []
    if (r.returncode, r.stdout, r.stderr) != (0, want, ""):
        faults.append(f"the status line is {r.stdout!r} (exit {r.returncode}, err {r.stderr!r}), wanted {want!r}")
    r = by_copy(home, "version")
    if (r.returncode, r.stdout, r.stderr) != (1, "", "pitboard: " + want + "\n"):
        faults.append(f"version: exit {r.returncode}, out {r.stdout!r}, err {r.stderr!r}")
    h = hook_entry(home, ver)                                 # a session start before the plugin list: nothing runs
    written = leave.read_bytes() != BYTES[how][0] if how in BYTES else os.path.isfile(leave)
    if h.returncode != 0 or written:
        faults.append(f"a session start with no version folder: exit {h.returncode}; leave.py written: {written}")
    if how == "unloadable":                                   # the take-away is needed: without it nothing mends it
        os.rename(aside, ver)
        hook_entry(home, ver)
        if not os.path.isdir(leave):
            faults.append("the refresh replaced a leave.py it could not read: the take-away step is not needed")
        os.rename(ver, aside)
        os.rmdir(leave)                                       # the first step: take it away
    os.rename(aside, ver)                                     # the next: `claude plugin list` puts the folder back
    h = hook_entry(home, ver)                                 # the last: a session start, by the real hook entry
    if h.returncode != 0:
        faults.append(f"the session start: exit {h.returncode}, err {h.stderr!r}")
    if not os.path.isfile(leave) or leave.read_bytes() != (ver / "pitboard" / "leave.py").read_bytes():
        faults.append("the session start did not write the home's leave.py again")
    r = by_copy(home, "status")
    if (r.returncode, r.stdout, r.stderr) != (normal.returncode, normal.stdout, normal.stderr):
        faults.append(f"after the steps the status line is {r.stdout!r}, wanted the normal {normal.stdout!r}")
    check(faults)
