"""P396 (G10.7): where the installed version's folder misses a file of Pit Board's code, `pitboard version`, and every
command that needs that file, name it and give the one step that puts it back; never a traceback. A hook ends 0 and
says nothing to the session.

Seen 2026-12-23 in made homes on Linux, each file taken away in turn. Without pitboard/leave.py every command ended in
Python's traceback. Without setup.py, winacl.py, winline.py, newer.py or oldwrapper.py `version` said "unexpected
error" with no step. Without hooks.py `version` said all was well while each hook did nothing and wrote no log line.

The step is P232's, tried 2026-12-23 with Claude Code 2.1.356 in a made home: with the folder there, `claude plugin
list`, `plugin update` and `plugin install` each left it as it was, and the last two said that all was up to date or
installed; with the folder taken away, the next `claude plugin list` fetched it whole.
"""
import json
import os
import subprocess
import sys

import pytest

from scratch import scratch_env
from test_g6_2_p64_version_says_what_is_there import ROOT, V, by_copy, world  # noqa: F401  (the fixture)

FILES = sorted(n for n in os.listdir(os.path.join(ROOT, "pitboard")) if n.endswith(".py"))
STEP = "claude plugin list"
ADD = ("add", "--lane", "t", "--title", "second", "--suggested", "yes")
START = json.dumps({"session_id": "s1", "source": "startup", "hook_event_name": "SessionStart"})


def own(home, ver, *argv, **kw):
    """The same command by the version folder's own launcher, as a hook runs it."""
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})
    return subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), *argv], env=env, cwd=str(home),
                          input=kw.get("input", ""), capture_output=True, text=True, encoding="utf-8", timeout=60)


def faults_of(r, ver, name):
    """What is wrong with one run that was to name the file and give the step ([]: nothing)."""
    said = r.stdout + r.stderr
    return [f"{name}: {why}\n   exit {r.returncode}: {said.strip()[-400:]}" for bad, why in (
        (r.returncode == 0, "it ended 0"), ("Traceback" in said, "a traceback"),
        (name not in said.replace("\\", "/"), "the file is not named"),
        (STEP not in said or f"take away the folder {ver} (that folder only)" not in said, "no step")) if bad]


def test_G10_7_P396_version_names_each_missing_file_of_the_code_with_its_step(world):
    home, pb, ver, reg = world
    faults = []
    for n in FILES:
        os.rename(ver / "pitboard" / n, home / "aside")
        faults += faults_of(by_copy(home, "version"), ver, "pitboard/" + n)
        os.rename(home / "aside", ver / "pitboard" / n)
    r = by_copy(home, "version")
    assert r.returncode == 0 and "not whole" not in r.stdout, (r.returncode, r.stdout, r.stderr)     # whole: as before
    assert not faults, "\n".join(faults)


def test_G10_7_P396_without_leave_py_no_command_ends_in_a_traceback_and_nothing_is_recorded(world):
    home, pb, ver, reg = world
    first = by_copy(home, "add", "--lane", "t", "--title", "first", "--suggested", "yes")
    assert first.returncode == 0, first.stderr
    os.rename(ver / "pitboard" / "leave.py", home / "aside")
    faults = []
    for argv in (("list", "--lane", "t"), ADD, ("answer", "A1", "--lane", "t", "--by", "operator", "--answer", "ok"),
                 ("page",), ("alarm",), ("setup", "--minimal")):
        for r in (by_copy(home, *argv), own(home, ver, *argv)):
            faults += [f"{argv[0]}: {f}" for f in faults_of(r, ver, "pitboard/leave.py")]
            if "nothing run" not in r.stderr:
                faults.append(f"{argv[0]}: it does not say that nothing was run")
    for r in (by_copy(home, "status"), own(home, ver, "status")):           # the status line: a cause, or its mark
        if "Traceback" in r.stdout + r.stderr or not (r.stdout or r.returncode):
            faults.append(f"status: exit {r.returncode}, {r.stdout!r}, {r.stderr[-300:]!r}")
    os.rename(home / "aside", ver / "pitboard" / "leave.py")
    r = by_copy(home, "list", "--lane", "t")
    if "first" not in r.stdout or "second" in r.stdout:
        faults.append(f"after it was put back: {r.stdout!r} {r.stderr!r}")
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("name", ["hooks.py", "leave.py"])
def test_G10_7_P396_a_hook_lets_the_session_go_on_and_its_log_names_the_file(world, name):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / name)
    r = own(home, ver, "hook", "session-start", input=START)
    log = pb / "logs" / "pitboard.log"
    lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (r.returncode, r.stdout, r.stderr)
    assert len(lines) == 1 and name in lines[0] and " session-start - " in lines[0], lines


@pytest.mark.parametrize("name,argv", [("page.py", ("page",)), ("alarm.py", ("page",)), ("alarm.py", ("alarm",)),
                                       ("setup.py", ("setup", "--minimal")), ("folder.py", ("setup", "--folder", "."))],
                         ids=["page", "page-alarm", "alarm", "setup", "setup-folder"])
def test_G10_7_P396_a_command_that_needs_the_file_names_it_and_one_that_does_not_runs(world, name, argv):
    home, pb, ver, reg = world
    os.remove(ver / "pitboard" / name)
    r, other = by_copy(home, *argv), by_copy(home, *ADD)
    faults = faults_of(r, ver, "pitboard/" + name)
    assert not faults, "\n".join(faults)
    assert other.returncode == 0 and "recorded" in other.stdout, (other.returncode, other.stdout, other.stderr)


@pytest.mark.parametrize("name", ["leave.py", "winline.py", "render.py"])
def test_G10_7_P396_a_folder_claude_codes_list_does_not_name_is_never_told_to_be_taken_away(world, name):
    """A checkout run by hand may hold a person's own work: the file and the folder are named, and no line takes it."""
    home, pb, ver, reg = world
    reg.write_text(json.dumps({"version": 2, "plugins": {}}))
    aside = home / "checkout"
    os.rename(ver, aside)
    os.remove(aside / "pitboard" / name)
    r = own(home, aside, "version")
    said = r.stdout + r.stderr
    assert r.returncode == 1 and "Traceback" not in said and name in said and str(aside) in said, said
    assert "take away" not in said and "install it again" in said, said


def test_G10_7_P396_the_list_version_goes_by_is_the_folders_own():
    from pitboard import cli
    assert sorted(n + ".py" for n in cli.CODE) == FILES, "cli.CODE and pitboard/*.py are not the same files"
