"""P129 (#210, G21.4): a damaged copy of Pit Board's own code in its home is said, never run as if whole.

Seen 2026-11-25 and 2026-11-26 with the 0.1.3 release head, and again 2026-12-20 on the released 0.1.5 and on 0.1.6's
release head, in made homes on Linux: with an empty launch.py in the home, `add` and `list` by the home's launcher
printed nothing and ended 0; with an empty leave.py, uninstall ended in a traceback (KeyError), exit 1.

The maintainer's rulings, 2026-12-20: the home's launcher runs its launch.py only when the file ends with its own
end mark and compiles; else it ends 12 (G6.3: Pit Board's own code in its home is damaged, nothing ran) with one line that names the file and one step that does not pass through the
damaged copy (a new Claude Code session where the session's start writes the copy anew; with self-update off, the
installed copy's own setup by its full path, or, where Claude Code's plugin list cannot be read, that, never a guessed
path). Each step is taken as printed. A hook and the status line stay quiet. Uninstall with a damaged leave.py that
fails before it begins runs the installed version's own uninstall, as when the copy is not there; one that fails
after it began ends 13 (G6.3: uninstall stopped part way; a second run is safe) with one line and, as its step, the
installed version's own uninstall by its full path, or, where Claude Code's plugin list cannot be read, that. Setup names a file of
its own that it cannot read, never "unexpected error".
"""
import json
import os
import shlex
import shutil
import subprocess
import sys

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH
from pitboard import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAMAGED = "pitboard: Pit Board's own launcher in its home is damaged: ~/.pitboard/pitboard/launch.py"
NEW_SESSION = ("Start a new Claude Code session: its start writes Pit Board's copy anew. "
               "Then run the same command again.")
DAMAGED_CODE, STOPPED_PART_WAY = 12, 13     # G6.3, the maintainer's rulings of 2026-12-20
LAUNCHER_WAYS = ["0 bytes", "cut short", "Python that does nothing", "one byte changed in the middle"]
LEAVE_WAYS = ["0 bytes", "cut short", "not Python", "one byte changed in the middle"]
OWN_FILES = {"the launcher": "pitboard/launch.py", "the file that names the copies' version": "pitboard/copied-from",
             "the status line wrapper": "statusline.sh", "the copy of leave.py": "pitboard/leave.py"}


def env_for(home, **more):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PITBOARD_", "CLAUDE"))}
    env.update(HOME=str(home), PATH=NO_CLAUDE_PATH, PYTHONDONTWRITEBYTECODE="1", PITBOARD_LANE="alpha", COLUMNS="200")
    env.update(more)
    return env


def run(home, argv, launcher=None, stdin="", **more):
    """A command run by a launcher (the home's bin/pitboard unless named), as a person types it."""
    launcher = launcher or str(home / ".pitboard" / "bin" / "pitboard")
    return subprocess.run(["sh", launcher, *argv], capture_output=True, text=True, env=env_for(home, **more),
                          input=stdin, timeout=120)


def typed(home, line):
    return subprocess.run(["sh", "-c", line], capture_output=True, text=True, env=env_for(home), stdin=subprocess.DEVNULL,
                          timeout=120)


def installed(home):
    """This tree's version as Claude Code installs it: its folder in the plugin cache, named in the plugin list."""
    return home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__


@pytest.fixture
def home(tmp_path):
    """A home set up on the README's road: Pit Board installed in Claude Code's plugin cache (this tree), the
    installed version's setup applied, one ask added."""
    if sys.platform == "win32":
        pytest.skip("the home's sh launcher; on Windows pitboard.ps1 runs no Python (P300)")
    h = tmp_path / "home"
    v = installed(h)
    for part in (".claude-plugin", "bin", "hooks", "pitboard", "skills"):
        shutil.copytree(os.path.join(ROOT, part), v / part, ignore=shutil.ignore_patterns("__pycache__"))
    (h / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}))
    r = subprocess.run([sys.executable, "-I", str(v / "pitboard" / "launch.py"), "setup", "--minimal", "--apply"],
                       capture_output=True, text=True, env=env_for(h), stdin=subprocess.DEVNULL, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    r = run(h, ["add", "--title", "first", "--suggested", "yes"])
    assert r.returncode == 0, r.stdout + r.stderr
    return h


def damage(path, how):
    raw = path.read_bytes()
    if how == "0 bytes":
        path.write_bytes(b"")
    elif how == "cut short":
        path.write_bytes(raw[:len(raw) // 2])
    elif how == "Python that does nothing":
        path.write_bytes(b"pass\n")
    elif how == "not Python":
        path.write_bytes(b"this is not Python at all\n")
    else:                                                     # one byte: the first letter of the middle "def " line
        assert how == "one byte changed in the middle", how
        lines = raw.split(b"\n")
        defs = [i for i, ln in enumerate(lines) if ln.startswith(b"def ")]
        i = defs[len(defs) // 2]
        lines[i] = b"!" + lines[i][1:]
        path.write_bytes(b"\n".join(lines))


def log_of(home):
    p = home / ".pitboard" / "lanes" / "alpha.jsonl"
    return p.read_bytes() if p.exists() else b""


COMMANDS = {"add": ["add", "--title", "second", "--suggested", "yes"], "list": ["list"]}


def a_damaged_launcher_is_said_and_its_step_works_typed_as_printed(home, how, command):
    launch = home / ".pitboard" / "pitboard" / "launch.py"
    damage(launch, how)
    before = log_of(home)
    r = run(home, command)
    said = r.stdout + r.stderr
    faults = [] if r.returncode == DAMAGED_CODE else [f"exit {r.returncode}, not {DAMAGED_CODE}"]
    faults += [] if DAMAGED in said.split("\n") else ["it does not name the damaged file in its line"]
    faults += [] if NEW_SESSION in said.split("\n") else ["it does not give the step"]
    faults += ["a traceback"] if "Traceback" in said else []
    faults += ["the log changed"] if log_of(home) != before else []
    assert not faults, "\n".join(faults) + "\n" + said
    # the step, as printed: a new session's start (the installed version's own hook), then the same command again
    hook = subprocess.run([sys.executable, "-I", str(installed(home) / "pitboard" / "launch.py"), "hook", "session-start"],
                          capture_output=True, text=True, env=env_for(home), timeout=120,
                          input=json.dumps({"session_id": "s-p129", "hook_event_name": "SessionStart"}))
    assert hook.returncode == 0, hook.stdout + hook.stderr
    again = run(home, command)
    assert again.returncode == 0 and DAMAGED not in again.stdout + again.stderr, again.stdout + again.stderr


def with_self_update_off_the_step_is_the_installed_copys_own_setup_by_its_path(home):
    (home / ".pitboard" / "config.json").write_text(json.dumps({"self_update": False}))
    damage(home / ".pitboard" / "pitboard" / "launch.py", "0 bytes")
    r = run(home, ["list"])
    said = r.stdout + r.stderr
    line = f"{shlex.quote(str(installed(home) / 'bin' / 'pitboard'))} setup --minimal --apply"
    assert r.returncode == DAMAGED_CODE and DAMAGED in said.split("\n") and line in said and NEW_SESSION not in said, said
    step = typed(home, line)                                  # the step, typed as printed
    assert step.returncode == 0, step.stdout + step.stderr
    again = run(home, ["list"])
    assert again.returncode == 0 and "first" in again.stdout, again.stdout + again.stderr


def with_self_update_off_and_the_plugin_list_unread_the_step_says_so_never_a_guessed_path(home):
    (home / ".pitboard" / "config.json").write_text(json.dumps({"self_update": False}))
    damage(home / ".pitboard" / "pitboard" / "launch.py", "0 bytes")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text("{not json")
    r = run(home, ["list"])
    said = r.stdout + r.stderr
    assert r.returncode == DAMAGED_CODE and DAMAGED in said.split("\n"), said
    assert "~/.claude/plugins/installed_plugins.json" in said and "could not be read" in said, said
    assert "setup --minimal --apply" not in said and NEW_SESSION not in said, said


def the_status_lines_part_fails_with_its_one_line_so_the_wrapper_marks_it(home, how):
    damage(home / ".pitboard" / "pitboard" / "launch.py", how)
    r = run(home, ["status"], stdin=json.dumps({"session_id": "s-p129"}))
    assert r.returncode == DAMAGED_CODE and r.stdout == "" and "Traceback" not in r.stderr, r.stdout + r.stderr    # P360
    assert DAMAGED in r.stderr.split("\n"), r.stderr


def uninstall_with_a_damaged_leave_copy_runs_the_installed_versions_own(home, how):
    copy = home / ".pitboard" / "pitboard" / "leave.py"
    kept = copy.read_bytes()
    os.remove(copy)
    control = run(home, ["uninstall"])                        # as when the copy is not there
    copy.write_bytes(kept)
    damage(copy, how)
    r = run(home, ["uninstall"])
    said = r.stdout + r.stderr
    assert "Traceback" not in said and r.returncode == control.returncode, (control.returncode, said)
    assert said.split("\n", 1)[0] == (control.stdout + control.stderr).split("\n", 1)[0], said


FAILS_AS_IT_RUNS = "def main(argv):\n    raise RuntimeError(argv)\n"
STOPPED = ("pitboard: uninstall stopped part way: Pit Board's copy of its uninstall failed as it ran: "
           "~/.pitboard/pitboard/leave.py (RuntimeError)")


def uninstall_whose_leave_copy_fails_as_it_runs_says_one_line_and_the_step_never_a_second_leave(home):
    (home / ".pitboard" / "pitboard" / "leave.py").write_text(FAILS_AS_IT_RUNS)
    r = run(home, ["uninstall"])
    said = r.stdout + r.stderr
    own = shlex.quote(str(installed(home) / "bin" / "pitboard"))
    assert r.returncode == STOPPED_PART_WAY and "Traceback" not in said and said.rstrip("\n").split("\n") == [
        STOPPED, "A second run is safe: run the installed version's own uninstall:", f"  {own} uninstall"], said
    step = typed(home, f"{own} uninstall")                    # the step, typed as printed: the installed version's own
    # its exit is that uninstall's own (11 where Claude Code's entry stays and this computer has a claude command)
    assert step.returncode != STOPPED_PART_WAY and "Traceback" not in step.stdout + step.stderr, step.stderr
    assert "census:" in step.stdout and STOPPED not in step.stdout + step.stderr, step.stdout + step.stderr


def uninstall_stopped_part_way_with_the_plugin_list_unread_says_so_never_a_guessed_path(home):
    (home / ".pitboard" / "pitboard" / "leave.py").write_text(FAILS_AS_IT_RUNS)
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text("{not json")
    r = run(home, ["uninstall"])
    said = r.stdout + r.stderr
    assert r.returncode == STOPPED_PART_WAY and "Traceback" not in said and said.split("\n")[0] == STOPPED, said
    assert "~/.claude/plugins/installed_plugins.json" in said and "could not be read" in said, said
    assert str(installed(home)) not in said and "run the installed version's own uninstall:" not in said, said


def setup_names_a_file_of_its_own_it_cannot_read(home, name):
    if IS_ROOT:
        pytest.skip("root reads whatever the mode")
    path = home / ".pitboard" / OWN_FILES[name]
    os.chmod(path, 0)
    try:
        faults = []
        for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
            r = subprocess.run([sys.executable, "-I", str(installed(home) / "pitboard" / "launch.py"), *argv],
                               capture_output=True, text=True, env=env_for(home), stdin=subprocess.DEVNULL, timeout=120)
            said = r.stdout + r.stderr
            if r.returncode == 0 or "unexpected error" in said or os.path.basename(path) not in said:
                faults.append(f"{' '.join(argv)}: exit {r.returncode}, or the file is not named:\n{said}")
        assert not faults, "\n".join(faults)
    finally:
        os.chmod(path, 0o644)



def planted_boot(home):
    """A PITBOARD_BOOT already in the person's environment, stale or planted: code that leaves a mark if it runs."""
    mark = home / "planted-ran"
    return mark, f"open({str(mark)!r}, 'w').write('ran'); raise SystemExit(77)"


def an_inherited_boot_never_runs(home):
    mark, code = planted_boot(home)
    r = run(home, ["list"], PITBOARD_BOOT=code)
    assert r.returncode == 0 and "first" in r.stdout and not mark.exists(), r.stdout + r.stderr


def no_child_of_pit_board_inherits_the_boot(home):
    """add with a tmux pane asks tmux the pane's names: a stand-in tmux writes the names it was handed. By the home's
    pitboard (which sets its own and takes it out) and by the installed launch.py as a hook starts it (no sh at all)."""
    mark, code = planted_boot(home)
    fake, seen = home / "fake", home / "tmux-seen"
    fake.mkdir()
    (fake / "tmux").write_text(f'#!/bin/sh\nenv | cut -d= -f1 >> "{seen}"\necho made\n')
    (fake / "tmux").chmod(0o755)
    more = {"PITBOARD_BOOT": code, "TMUX_PANE": "%1", "TMUX": "/tmp/made,1,0", "PATH": f"{fake}{os.pathsep}{NO_CLAUDE_PATH}"}
    r = run(home, ["add", "--title", "by the home", "--suggested", "yes"], **more)
    assert r.returncode == 0 and seen.exists(), r.stdout + r.stderr
    direct = subprocess.run([sys.executable, "-I", str(installed(home) / "pitboard" / "launch.py"), "add", "--title",
                             "by the hook's road", "--suggested", "yes"], capture_output=True, text=True,
                            env=env_for(home, **more), stdin=subprocess.DEVNULL, timeout=120)
    assert direct.returncode == 0, direct.stdout + direct.stderr
    names = seen.read_text().split()
    assert names.count("TMUX_PANE") == 4 and "PITBOARD_BOOT" not in names and not mark.exists(), names


CASES = (
    [pytest.param(a_damaged_launcher_is_said_and_its_step_works_typed_as_printed, {"how": how, "command": argv},
                  id=f"launcher, {how}, {name}") for how in LAUNCHER_WAYS for name, argv in COMMANDS.items()]
    + [pytest.param(with_self_update_off_the_step_is_the_installed_copys_own_setup_by_its_path, {},
                    id="launcher, self-update off"),
       pytest.param(with_self_update_off_and_the_plugin_list_unread_the_step_says_so_never_a_guessed_path, {},
                    id="launcher, self-update off, plugin list unread")]
    + [pytest.param(the_status_lines_part_fails_with_its_one_line_so_the_wrapper_marks_it, {"how": how}, id=f"status line, {how}")
       for how in LAUNCHER_WAYS]
    + [pytest.param(uninstall_with_a_damaged_leave_copy_runs_the_installed_versions_own, {"how": how},
                    id=f"leave.py, {how}") for how in LEAVE_WAYS]
    + [pytest.param(uninstall_whose_leave_copy_fails_as_it_runs_says_one_line_and_the_step_never_a_second_leave, {},
                    id="leave.py, fails as it runs"),
       pytest.param(uninstall_stopped_part_way_with_the_plugin_list_unread_says_so_never_a_guessed_path, {},
                    id="leave.py, fails as it runs, plugin list unread")]
    + [pytest.param(an_inherited_boot_never_runs, {}, id="an inherited PITBOARD_BOOT never runs"),
       pytest.param(no_child_of_pit_board_inherits_the_boot, {}, id="no child inherits PITBOARD_BOOT")]
    + [pytest.param(setup_names_a_file_of_its_own_it_cannot_read, {"name": name}, id=f"setup, {name} unreadable") for name in sorted(OWN_FILES)])


@pytest.mark.parametrize("case, given", CASES)
def test_G21_4_P129_a_damaged_copy_of_pit_boards_code_in_its_home_is_said(home, case, given):
    """P129's row: each copy damaged each way, read for its exit, its line and its step, the step taken as printed."""
    case(home, **given)
