"""P133 (#213, G18.3): uninstall does not say it is done while a status line setting it read still names the wrapper
of a Pit Board home it did not undo.

Seen 2026-11-26 in a made home, with a stand-in for Claude Code's own command: setup was run with PITBOARD_HOME naming
a second Pit Board home, so the account's status line setting names the wrapper in that home. `pitboard uninstall
--apply`, run later in a shell where the variable is not set, uninstalled the plugin and ended exit 0; the second home
was whole, the account's setting still named its wrapper, and no line said that either stays. A second run said
"nothing of Pit Board is here", exit 0.

Two cases. Where that home's own record names the very settings file as one its setup set, the home is undone as a
home found: the plan names it, and both ways, with the variable as at setup and without it, end the same. In every
other case the home is named, the one line that takes it off is printed last, neither closing sentence is said, the
exit code is 11 and nothing is changed; the printed line, taken as printed, finishes.

This row does not make uninstall read the settings of the folder it is run in."""
import json
import os
import shlex
import subprocess
import sys

import pytest

from conftest import claude_code_shell, native, typed_in_the_shell, with_python
from pitboard import folder as F, leave as L
from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import NOTHING, ROOT, WORLDS, World, both_ways
from told import told
import winform

OFF = "off this computer"
PLUGINS = shlex.quote(os.path.join(ROOT, "bin", "pitboard"))
NO_ENTRY, NO_RECORD = "its record does not name the settings file", "it has no record"
OTHER_FILE = "its record names another settings file, not the account's"


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)


def sh(w, line, variable=False):
    """The line by the shell an agent's line runs in (Git Bash on Windows, with Python on the PATH; sh elsewhere), whose
    HOME is the made home, with no PITBOARD_HOME unless asked: (exit code, its words)."""
    env = {"HOME": str(w.home), "PATH": w.path, "LANG": "C.UTF-8"}
    if variable:
        env["PITBOARD_HOME"] = str(w.other)
    r = subprocess.run([claude_code_shell("sh"), "-c", line], env=with_python(env), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=str(w.home))
    return r.returncode, r.stdout + r.stderr


def one_line(w, tail):
    """The lines to type that name the second home, each set in: one on Linux and macOS; on Windows (P270) one for each
    shell under its name, Git Bash's last. The Python is the one that ran, by either of the names it has there."""
    if os.name != "nt":
        return [[f"  PITBOARD_HOME={shlex.quote(str(w.other))} ~/other-pb/bin/pitboard uninstall" + tail]]
    words = ["uninstall"] + tail.split()
    return [["  " + ln for ln in winform.said_for_home([winform.own_argv(w.other, *words, python=py)],
                                                       str(w.other)).split("\n")]
            for py in dict.fromkeys(os.path.join(os.path.dirname(sys.executable), n)
                                    for n in (os.path.basename(sys.executable), "python3.exe", "python.exe"))]


def settings(w):
    return (w.home / ".claude" / "settings.json").read_text()


LINES = [(WORLDS[0], "the plugin's own launcher"), (WORLDS[1], "the plugin's own launcher"),
         (WORLDS[1], "the default home's own copy")]


def line_for(w, whose, tail):
    return (PLUGINS if whose == "the plugin's own launcher" else "~/.pitboard/bin/pitboard") + " uninstall" + tail


@pytest.mark.parametrize("which,whose", LINES)
def test_G18_3_P133_a_home_whose_record_names_the_settings_file_is_undone_as_with_the_variable(
        tmp_path, monkeypatch, which, whose):
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, lambda w: line_for(w, whose, " --apply"),
                                    python=True)                       # an agent's line: its sh launcher starts Python
    assert rc == 0 and not w.other.exists() and "other-pb" not in w.end()["the account's settings"], said   # the control
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which,whose", LINES)
def test_G18_3_P133_the_plan_names_that_home_as_it_does_with_the_variable(tmp_path, monkeypatch, which, whose):
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, lambda w: line_for(w, whose, ""), compare_words=True,
                                    python=True)                       # an agent's line: its sh launcher starts Python
    # the control
    assert rc == 0 and native("would go: ~/other-pb") in said and w.other.exists(), said
    assert not faults, "\n".join(faults)


def test_G18_3_P133_after_the_undo_a_second_run_says_nothing_is_here_and_that_is_so(tmp_path, monkeypatch):
    """In the world with a second home alone. Where the default home was set up first, a second run has something
    left to do with the variable set as well (seen 2026-11-26 on the 0.1.3 tag); that is not this row's, and the test
    above holds only that both ways end the same there."""
    which = WORLDS[0]
    w = World(tmp_path / "n", monkeypatch, which)
    assert sh(w, PLUGINS + " uninstall --apply")[0] == 0
    rc, said = sh(w, PLUGINS + " uninstall --apply")
    faults = [f"{what} is still there" for what, there in [
        ("the second home's wrapper", (w.other / L.WRAPPER).exists()),
        ("the account's setting for the second home's wrapper", "other-pb" in settings(w))] if there]
    assert rc == 0 and NOTHING in said and not faults, (said, faults)


def other_case(w, case):
    """The second home with no word in its record that its setup set the account's settings file."""
    rec = w.other / L.SETUP_RECORD
    if case == NO_RECORD:
        rec.unlink()
        return
    d = json.loads(rec.read_text())
    mine = str(w.home / ".claude" / "settings.json")
    assert any(e.get("path") == mine for e in d["files"]), d["files"]
    if case == OTHER_FILE:                                    # an entry stays in the record: it names a file elsewhere
        other = w.home / "elsewhere" / "settings.json"
        other.parent.mkdir()
        other.write_text("{}\n")
        for e in d["files"]:
            e["path"] = str(other) if e.get("path") == mine else e["path"]
    else:
        d["files"] = [e for e in d["files"] if e.get("path") != mine]
    rec.write_text(json.dumps(d))


@pytest.mark.parametrize("which", WORLDS)
@pytest.mark.parametrize("case", [NO_ENTRY, NO_RECORD, OTHER_FILE])
def test_G18_3_P133_in_every_other_case_the_home_is_named_with_the_one_line_and_the_line_finishes(
        tmp_path, monkeypatch, which, case):
    w = World(tmp_path / "n", monkeypatch, which)
    other_case(w, case)
    faults = []
    for tail in ("", " --apply"):                            # the plan first, then the apply
        before = w.end()
        rc, said = sh(w, PLUGINS + " uninstall" + tail)
        lines, steps = said.rstrip().splitlines(), one_line(w, tail)
        faults += [f"uninstall{tail}: {what}" for what, wrong in [
            (f"exit {rc}, not 11", rc != 11),
            ("it does not name the home", native("  kept: Pit Board in ~/other-pb (") not in said),
            (f"it says {NOTHING!r}", NOTHING in said),
            (f"it says {OFF!r}", OFF in said),
            (f"its last lines are {lines[-len(steps[0]):]!r}, not the one line {steps[0]!r}",
             lines[-len(steps[0]):] not in steps),
            ("it does not say that nothing changed", "Nothing changed." not in lines),
            ("something changed: " + ", ".join(k for k, v in w.end().items() if v != before[k]), w.end() != before),
        ] if wrong]
    if os.name == "nt":      # P184: the agent's own step is Python on that home's launch.py, in each shell's form; the
        at = [i for i, ln in enumerate(lines) if ln.startswith("Next step: run this in place of the line you ran")]
        printed = "\n".join(ln[2:] for ln in lines[at[-1] + 1:]) if at else ""   # agent's Bash tool takes Git Bash's
        line = typed_in_the_shell(printed) if printed else ""
        faults += [] if os.path.join(str(w.other), "pitboard", "launch.py") in line.replace("'", "") \
            else [f"the step's Git Bash line does not run that home's own launch.py: {printed!r}"]
    else:
        line = steps[0][0].strip()                             # the one after --apply, the run that was last
    rc, said = sh(w, line)                                    # the one line, as printed
    faults += [f"the one line, taken as printed: {what}" for what, wrong in [
        (f"exit {rc}, not 0: {said[-300:]!r}", rc != 0),
        ("the second home's wrapper is still there", (w.other / L.WRAPPER).exists()),
        ("the account's setting still names the second home's wrapper", "other-pb" in settings(w)),
    ] if wrong]
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which", WORLDS)
def test_G18_3_P133_a_script_of_the_persons_own_with_the_wrappers_name_is_no_pit_board_home(tmp_path, monkeypatch, which):
    """Held as it is: a status line of the person's own, in a file named as the wrapper is, in a folder of theirs."""
    w = World(tmp_path / "n", monkeypatch, which)
    assert sh(w, PLUGINS + " uninstall --apply", variable=True)[0] == 0          # all of Pit Board off, as at setup
    scripts = w.home / "scripts"
    scripts.mkdir()
    (scripts / L.WRAPPER).write_text("#!/bin/sh\nprintf mine\n")
    (w.home / ".claude" / "settings.json").write_text(json.dumps(
        {"statusLine": {"type": "command", "command": str(scripts / L.WRAPPER)}}))
    was = settings(w)
    rc, said = sh(w, PLUGINS + " uninstall --apply")
    assert rc == 0 and NOTHING in said and "scripts" not in said and settings(w) == was, said
    assert (scripts / L.WRAPPER).read_text() == "#!/bin/sh\nprintf mine\n"


@pytest.mark.parametrize("which", WORLDS)
def test_G18_3_P133_where_nothing_that_runs_is_left_in_that_home_no_line_is_made_up(tmp_path, monkeypatch, which):
    """The wrapper alone is left in the second home: the home and the settings file are named, and no command."""
    import shutil
    w = World(tmp_path / "n", monkeypatch, which)
    other_case(w, NO_RECORD)
    shutil.rmtree(w.other / "bin")
    shutil.rmtree(w.other / "pitboard")
    before = w.end()
    rc, said = sh(w, PLUGINS + " uninstall --apply")
    got = told(said)                                          # P20: the person's step, in the block printed last
    last = got[0][-1] if got and got[1] is None else said
    assert rc == 11 and NOTHING not in said and OFF not in said and w.end() == before, said
    assert "nothing of Pit Board's that runs is left there" in last and native("~/other-pb") in last \
        and native("~/.claude/settings.json") in last and "PITBOARD_HOME" not in last, last
