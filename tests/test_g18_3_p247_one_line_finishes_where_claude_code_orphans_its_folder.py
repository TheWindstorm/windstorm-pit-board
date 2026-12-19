"""P247 (G18.3): the line uninstall hands when claude is not on the PATH finishes, where Claude Code's own uninstall
marks Pit Board's cache folder orphaned; and the launcher never says Pit Board was removed while its folder is there.

Seen 2026-12-09 in a stock machine (Claude Code from its own installer, not on the PATH of a plain terminal): a setup
stopped at its first step left config.json. Its line, `<cache>/bin/pitboard uninstall --apply`, ran and handed
`<claude> plugin uninstall ... && <cache>/bin/pitboard uninstall --apply`. Typed as printed, Claude Code took the
plugin off and marked the cache folder orphaned; the second half then ran nothing ("no installed version found",
"Pit Board was removed by Claude Code") and ended 1, with Pit Board's files still in its home. The suite's stand-in
claude had taken the plugin off the list and left the folder unmarked, so the tests passed.

Here the stand-in does what that Claude Code did: it takes the entry off and marks the folder .orphaned_at. The line
is now one command, Pit Board's own, told which claude to run (--claude): its own step first, then that claude.

Linux and macOS run the chain in bash here; the Windows forms are typed in each shell on the test laptop before the
tag (W1). On Windows this file reads the words, and runs one world's delete line in each shell (P266)."""
import json
import os
import re
import shutil
import stat
import subprocess
import sys

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH, claude_code_shell, stand_in_claude, with_python
from pitboard import launch, leave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "windstorm-pit-board@thewindstorm"
ON_WINDOWS = os.name == "nt"
REMOVED = "Pit Board was removed by Claude Code"

# What Claude Code 2.1.340 did on `claude plugin uninstall NAME --scope user` (seen 2026-12-09): the entry taken off
# its plugin list, and the version folder in its cache kept, marked .orphaned_at.
ORPHANING = r'''import json, os, sys
a = sys.argv[1:]
if a[:2] != ["plugin", "uninstall"]:
    sys.exit(2)
reg = os.path.join(os.path.expanduser("~"), ".claude", "plugins", "installed_plugins.json")
d = json.load(open(reg, encoding="utf-8"))
rows = d["plugins"].pop(a[2], [])
json.dump(d, open(reg, "w", encoding="utf-8"))
for r in rows:
    with open(os.path.join(r["installPath"], ".orphaned_at"), "w") as f:
        f.write("1765245000000")
print("\u2714 Successfully uninstalled plugin: windstorm-pit-board (scope: user)")
'''


def _cache(home):
    """Pit Board's version folder in Claude Code's plugin cache: this checkout's code, as Claude Code puts it there."""
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.6"
    for part in ("pitboard", "bin", "hooks", ".claude-plugin"):
        shutil.copytree(os.path.join(ROOT, part), str(v / part), ignore=shutil.ignore_patterns("__pycache__"))
    return v


def _world(tmp_path, listed=True):
    home = tmp_path / "home"
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    v = _cache(home)
    rows = [{"scope": "user", "version": "0.1.6", "installPath": str(v)}] if listed else []
    (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {NAME: rows} if rows else {}}))
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    pb = home / ".pitboard"
    pb.mkdir()
    (pb / "config.json").write_text("{}\n")                    # what a setup stopped at its first step leaves
    if not listed:
        (v / ".orphaned_at").write_text("1765245000000")
    claude = stand_in_claude(home / ".local" / "bin", ("#!" + sys.executable + "\n" if not ON_WINDOWS else "") + ORPHANING)
    env = {"HOME": str(home), "USERPROFILE": str(home), "PATH": NO_CLAUDE_PATH}   # a plain terminal: no claude
    return home, v, pb, claude, with_python(env)


def _bash(line, env):
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=env, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    return r.returncode, r.stdout + r.stderr


def _listed(home):
    return NAME in json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())["plugins"]


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_the_handed_line_typed_as_printed_finishes_where_claude_code_orphans_the_folder(tmp_path):
    """The stock machine's road, whole: the stop's line, then the line it hands, each typed as printed in the same
    plain terminal. The second ends 0: the plugin off Claude Code's list, Pit Board's home gone, settings as before."""
    home, v, pb, claude, env = _world(tmp_path)
    settings = (home / ".claude" / "settings.json").read_text()
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == leave.INCOMPLETE and "the claude command is not on the PATH" in said, said
    assert pb.is_dir() and _listed(home), said                    # nothing taken while the plugin cannot go
    handed = [ln.strip() for ln in said.splitlines() if "until the step in the numbered block below is run" in ln]
    step = said.rstrip().splitlines()[-1].strip()           # P251: the block's one step, its last line (P236)
    code, said2 = _bash(step, env)                                          # typed as printed, whatever it is
    assert REMOVED not in said2 or not pb.exists(), (step, said2)           # never "removed" while it is there
    assert code == 0, (step, said2)
    assert not _listed(home) and (v / ".orphaned_at").exists(), said2          # Claude Code's own step ran
    assert not pb.exists(), said2                                           # Pit Board's own files are gone
    assert (home / ".claude" / "settings.json").read_text() == settings, said2
    assert handed and "&&" not in step and step.split()[1:] == ["uninstall", "--apply", "--claude", "~/.local/bin/claude"], step


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_its_own_step_goes_first_and_a_claude_that_fails_is_said_with_the_one_step(tmp_path):
    """With --claude: Pit Board's own step first, then that claude. Where that claude fails, Pit Board's files are
    said gone, the entry still listed, and the one step that finishes is that claude's own line: never "removed"."""
    home, v, pb, claude, env = _world(tmp_path)
    failing = stand_in_claude(home / ".local" / "failing", ("#!" + sys.executable + "\n") +
                              "import sys\nsys.stderr.write('network is down\\n')\nsys.exit(1)\n")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply --claude {failing}", env)
    assert code == leave.INCOMPLETE and not pb.exists() and _listed(home), said
    assert "Pit Board's own files are gone from this account's home, and Claude Code's own entry for the plugin is " \
           "still listed" in said, said
    shown = "~/.local/failing/claude"                            # as Pit Board shows a path under the home
    lines = [ln.strip() for ln in said.splitlines()]
    assert f"{shown} plugin uninstall {NAME} --scope user" in lines, said          # the one step, on a line alone
    assert f"claude plugin uninstall {NAME} --scope user" not in lines, said       # never a bare claude it cannot run
    assert REMOVED not in said, said


@pytest.mark.skipif(ON_WINDOWS or IS_ROOT, reason="POSIX modes (root reads every folder); Windows: W1")
def test_G18_3_P247_where_its_own_step_fails_the_named_claude_is_never_run(tmp_path):
    """Pit Board's own step does not finish (its home cannot be read): the named claude is not run, and the entry
    stays listed, said as that."""
    home, v, pb, claude, env = _world(tmp_path)
    log = tmp_path / "ran.txt"
    watched = stand_in_claude(home / ".local" / "watched", ("#!" + sys.executable + "\n") +
                              f"open({str(log)!r}, 'a').write('ran\\n')\n")
    (pb / "state").mkdir()
    os.chmod(pb / "state", 0)
    try:
        code, said = _bash(f"{v}/bin/pitboard uninstall --apply --claude {watched}", env)
    finally:
        os.chmod(pb / "state", stat.S_IRWXU)
    assert code == leave.INCOMPLETE and not log.exists() and _listed(home), said
    assert "Pit Board's own step above did not finish, so ~/.local/watched/claude was not run" in said, said
    assert REMOVED not in said, said


def test_G18_3_P247_a_claude_named_by_no_full_path_changes_nothing(tmp_path, monkeypatch):
    import io
    out, err = io.StringIO(), io.StringIO()
    code = leave.main(["--apply", "--claude", "claude"], stdin=io.StringIO(""), stdout=out, stderr=err)
    assert code == leave.USAGE and "Nothing changed." in err.getvalue() and not leave._NAMED, err.getvalue()


# ------------------------------------------------------------------ the launcher's words, where no copy can run
def _orphaned_world(tmp_path):
    home, v, pb, claude, env = _world(tmp_path, listed=False)
    return home, v, pb, env


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_no_copy_can_run_and_the_folder_is_pit_boards_alone_the_persons_line_deletes_it(tmp_path):
    """The plugin off Claude Code's list, its folder orphaned, and no copy in the home (setup stopped before it):
    never "removed"; the folder named by its absolute path, and the person's own line to delete it, which Pit Board
    never runs. Typed as printed, it takes the folder."""
    home, v, pb, env = _orphaned_world(tmp_path)
    (pb / "state").mkdir()
    (pb / "state" / "l1-lane.json").write_text("{}")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and pb.is_dir(), said
    assert f"Pit Board's files are still in {pb}" in said and "Pit Board does not delete them itself" in said, said
    line = said.rstrip("\n").splitlines()[-1]
    assert line == f"    rm -r -- '{pb}'", said
    code, _ = _bash(line.strip(), env)
    assert code == 0 and not pb.exists()


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("locks", [(), ("l1-lane.lock",)], ids=["as setup makes it", "lanes holding only its locks"])
def test_G18_3_P247_a_home_as_setup_makes_it_is_pit_boards_alone_and_the_persons_line_deletes_it(tmp_path, monkeypatch,
                                                                                                 locks):
    """Seen 2026-12-09 on the stock machine: setup's own home has an empty lanes/ and logs/ (store.ensure_home makes
    them), which the full uninstall takes as Pit Board's (P43, P46; a lanes/ of lock files only, P110). The launcher
    named them the person's, so no real home was handed the line. The home here is made by setup's own code."""
    from pitboard import store
    home, v, pb, env = _orphaned_world(tmp_path)
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    store.ensure_home()
    assert sorted(os.listdir(pb)) == ["config.json", "lanes", "logs", "state"]
    for n in locks:
        (pb / "lanes" / n).write_text("")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and "not Pit Board's own" not in said, said
    line = said.rstrip("\n").splitlines()[-1]
    assert line == f"    rm -r -- '{pb}'", said
    code, _ = _bash(line.strip(), env)
    assert code == 0 and not pb.exists()


def _with_record(tmp_path, monkeypatch, changed):
    """A home as setup makes it, with setup's record written by setup's own code: a settings change noted, or not."""
    from pitboard import setup, store
    home, v, pb, env = _orphaned_world(tmp_path)
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    store.ensure_home()
    settings = home / ".claude" / "settings.json"
    before = settings.read_bytes()
    setup.note(str(pb), made=["config.json"])
    if changed:
        after = json.dumps({"statusLine": {"type": "command", "command": f"{pb}/statusline.sh"}}).encode()
        settings.write_bytes(after)
        setup.note(str(pb), settings=(str(settings), before, 0o644, after))
    return home, v, pb, env, settings, before


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_a_record_that_notes_a_change_is_named_with_the_step_that_puts_it_back(tmp_path, monkeypatch):
    """Setup's record is Pit Board's own (P48), and the only note of the settings as they were: never called the
    person's, never a delete line; the change named, and its step: Pit Board installed again, then the same command.
    Typed: the settings file is as before setup."""
    home, v, pb, env, settings, before = _with_record(tmp_path, monkeypatch, changed=True)
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and "rm -r" not in said and pb.is_dir(), said
    assert "not Pit Board's own" not in said and "yours" not in said, said
    assert f"Setup's record there (setup-record.json) notes what Pit Board changed: {settings}." in said, said
    assert said.rstrip().endswith(" To have it put back, install Pit Board again in Claude Code, then run the same "
                                  "uninstall command again."), said
    assert "plugin install" not in said, said                    # no line here names a claude it has not found
    reg = home / ".claude" / "plugins" / "installed_plugins.json"            # Claude Code's install, as it writes it
    reg.write_text(json.dumps({"version": 2, "plugins": {NAME: [{"scope": "user", "version": "0.1.6",
                                                                 "installPath": str(v)}]}}))
    (v / ".orphaned_at").unlink()
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert settings.read_bytes() == before and REMOVED not in said, said


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_a_record_that_notes_no_change_is_said_and_the_line_deletes_the_folder(tmp_path, monkeypatch):
    home, v, pb, env, settings, before = _with_record(tmp_path, monkeypatch, changed=False)
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and "not Pit Board's own" not in said, said
    assert "Setup's record there notes no setting Pit Board changed." in said, said
    line = said.rstrip("\n").splitlines()[-1]
    assert line == f"    rm -r -- '{pb}'", said
    code, _ = _bash(line.strip(), env)
    assert code == 0 and not pb.exists() and settings.read_bytes() == before


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("raw", [b"", b"not json", b"[]", b'{"files": [7]}'], ids=["empty", "not json", "not an object",
                                                                                 "an entry not read"])
def test_G18_3_P247_a_record_that_cannot_be_read_is_said_and_no_line_is_handed(tmp_path, monkeypatch, raw):
    home, v, pb, env, settings, before = _with_record(tmp_path, monkeypatch, changed=False)
    (pb / "setup-record.json").write_bytes(raw)
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and "rm -r" not in said and pb.is_dir(), said
    assert "Setup's record there (setup-record.json) could not be read" in said, said
    assert "notes no setting" not in said and "nothing to put back" not in said, said


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_an_ask_beside_a_lock_in_lanes_is_the_persons_and_no_line_is_handed(tmp_path, monkeypatch):
    from pitboard import store
    home, v, pb, env = _orphaned_world(tmp_path)
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    store.ensure_home()
    (pb / "lanes" / "l1-lane.lock").write_text("")
    (pb / "lanes" / "l1-lane.jsonl").write_text("{}\n")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    assert code == 1 and REMOVED not in said and "rm -r" not in said and pb.is_dir(), said
    assert "with what is not Pit Board's own: lanes." in said, said


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("theirs", ["lanes/l1-lane.jsonl", "logs/pitboard.log", "lanes.json", "notes.txt",
                                    "state/notes.txt"])
def test_G18_3_P247_where_anything_there_is_the_persons_or_not_known_no_delete_line_is_handed(tmp_path, theirs):
    home, v, pb, env = _orphaned_world(tmp_path)
    (pb / theirs).parent.mkdir(parents=True, exist_ok=True)
    (pb / theirs).write_text("{}")
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    top = theirs.split("/")[0]
    assert code == 1 and REMOVED not in said and "rm -r" not in said, said
    assert f"with what is not Pit Board's own: {top}" in said, said


@pytest.mark.skipif(ON_WINDOWS or IS_ROOT, reason="POSIX modes (root reads every folder)")
def test_G18_3_P247_where_the_folder_cannot_be_read_it_is_said_and_no_line_is_handed(tmp_path):
    home, v, pb, env = _orphaned_world(tmp_path)
    os.chmod(pb, 0)
    try:
        code, said = _bash(f"{v}/bin/pitboard uninstall --apply", env)
    finally:
        os.chmod(pb, stat.S_IRWXU)
    assert code == 1 and REMOVED not in said and "rm -r" not in said, said
    assert f"still in {pb}, which could not be read (PermissionError)" in said, said
    assert "empty" not in said and "gone" not in said, said


def test_G18_3_P247_the_delete_line_has_each_shells_form_and_the_absolute_path_quoted(monkeypatch):
    monkeypatch.setattr(os, "name", "nt")
    said = launch._delete_lines("C:\\Users\\you\\a b'c\\.pitboard")
    assert said.split("\n") == [
        "In PowerShell:", "    Remove-Item -LiteralPath 'C:\\Users\\you\\a b''c\\.pitboard' -Recurse -Force",
        "In Command Prompt:", "    rmdir /s /q \"C:\\Users\\you\\a b'c\\.pitboard\"",
        "In Git Bash:", "    rm -r -- 'C:/Users/you/a b'\\''c/.pitboard'"], said
    said = launch._delete_lines("C:\\Users\\50%off\\.pitboard")
    assert "rmdir" not in said and "no Command Prompt line" in said, said
    monkeypatch.setattr(os, "name", "posix")
    assert launch._delete_lines("/home/you/.pitboard") == "    rm -r -- '/home/you/.pitboard'"


def test_G18_3_P247_the_launchers_own_names_are_leaves():
    """launch.py holds its own copy of what Pit Board writes in a home (no leave.py runs on that road): the same."""
    assert launch._S == leave._S and launch.PAGE_MARK == leave.PAGE_MARK
    for k, rx in launch.OWN_IN.items():
        assert rx.pattern == leave.OWN_NAMES[k].pattern, k
    assert all(launch.OWN_TOP.fullmatch(t) for t in leave.TOOL)
    assert not any(launch.OWN_TOP.fullmatch(n) for n in leave.PERSON)
    assert leave.OWN_NAMES[""].fullmatch("lanes.json.lock") and not launch.OWN_TOP.fullmatch("lanes.json.lock")
    for n in ("l1-lane.lock", "a.lock", "l1-lane.jsonl", "l1-lane.lock.tmp", "L1.lock", ".lock", "x.lock.prev"):
        assert bool(launch.LOCK.fullmatch(n)) == bool(leave.OWN_NAMES["lanes"].fullmatch(n) and n.endswith(".lock")), n


def test_G18_3_P247_the_handed_step_is_one_command_in_each_shell(tmp_path, monkeypatch):
    """No && and no pushd: the uninstall itself runs the claude, in the folder each install is for."""
    home = tmp_path / "home"
    (home / ".pitboard" / "bin").mkdir(parents=True)
    (home / ".pitboard" / "bin" / "pitboard").write_text("#!/bin/sh\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    place = str(home / ".local" / "bin" / "claude")
    monkeypatch.setattr(leave, "claude_place", lambda: (place, None))
    monkeypatch.setattr(leave, "_path_folders", lambda: [])
    for where in (None, str(tmp_path / "work")):
        text, code = leave.no_claude(leave.Census(), [str(home / ".pitboard")],
                                     f"claude plugin uninstall {NAME} --scope user", where)
        step = text.split("stays until this is run:\n", 1)[1]
        assert code == leave.INCOMPLETE and "&&" not in step and "pushd" not in step and "cd " not in step, text
        if not ON_WINDOWS:
            assert step == "~/.pitboard/bin/pitboard uninstall --apply --claude ~/.local/bin/claude", step


def test_G18_3_P247_the_status_lines_road_never_runs_the_new_words(tmp_path, monkeypatch, capsys):
    """The words are compiled with the launcher (the cost the line holds) and run only where no version runs, no
    leave.py loads and a command was typed: the status line's road, in the same world, says what it said before and
    never calls them."""
    home, v, pb, env = _orphaned_world(tmp_path)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setattr(launch, "__file__", str(v / "pitboard" / "launch.py"))

    def never(*a, **kw):
        raise AssertionError("the status line's road ran the uninstall words")
    monkeypatch.setattr(launch, "left_words", never)
    monkeypatch.setattr(launch, "_not_own", never)
    assert launch._nowhere(["status"], "", False) == 0
    assert capsys.readouterr().out == launch.REMOVED                   # as before P247: that road is not changed here


# P247, its second test (ruled 2026-12-13): a named claude that ends without an error and leaves the entry on Claude
# Code's list, and the uninstall of a folder set up by itself, were said with a bare `claude ...` line: a program the
# person's terminal does not have, since the run was named with --claude because claude is not on the PATH.
LEAVES_IT = ("import sys\nprint('\\u2714 Successfully uninstalled plugin: windstorm-pit-board')\n", 0)
FAILS = ("import sys\nsys.stderr.write('network is down\\n')\nsys.exit(1)\n", 1)


def _bare(text):
    """Lines that start a bare claude: the line itself, or after the folder step of one."""
    return [ln for ln in text.splitlines() if re.match(r"\s*(cd \S+ && |pushd \S+ && )?claude plugin ", ln)]


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
def test_G18_3_P247_a_named_claude_that_ends_without_taking_it_off_is_said_with_the_one_step(tmp_path):
    """Pit Board's own step first, then the named claude, which ends 0 and leaves the entry listed: Pit Board's files
    are said gone, the entry still listed, and the one step is that claude's line by its path, never "removed"."""
    home, v, pb, claude, env = _world(tmp_path)
    named = stand_in_claude(home / ".local" / "leaves", "#!" + sys.executable + "\n" + LEAVES_IT[0])
    code, said = _bash(f"{v}/bin/pitboard uninstall --apply --claude {named}", env)
    assert code == leave.INCOMPLETE and not pb.exists() and _listed(home), said
    assert "Pit Board's own files are gone from this account's home, and Claude Code's own entry for the plugin is " \
           "still listed" in said, said
    lines = [ln.strip() for ln in said.splitlines()]
    assert f"~/.local/leaves/claude plugin uninstall {NAME} --scope user" in lines, said
    assert not _bare(said) and REMOVED not in said, said


@pytest.mark.skipif(ON_WINDOWS, reason="Windows: each shell's form is typed on the test laptop (W1); here the words")
@pytest.mark.parametrize("named_does", [LEAVES_IT, FAILS], ids=["ends 0, entry still listed", "ends with an error"])
def test_G18_3_P247_a_folder_set_up_by_itself_is_handed_the_named_claudes_line(tmp_path, monkeypatch, named_does):
    """A folder set up by setup --folder, then its uninstall with --claude where claude is not on the PATH: the named
    claude does not take the folder's entry off. The line handed for that folder runs that claude by its path, in
    that folder; never a bare claude."""
    import io
    from claude_list import LIST
    from pitboard import folder as F
    home, lane, bindir = tmp_path / "home", tmp_path / "work" / "lane", tmp_path / "bin"
    (home / ".claude").mkdir(parents=True)
    lane.mkdir(parents=True)
    installs = ("import json, os, sys\n" + LIST + "as_claude_code_does()\n"
                "if sys.argv[1:3] == ['plugin', 'install']:\n"
                "    ls = os.path.join(os.getcwd(), '.claude', 'settings.local.json')\n"
                "    d = json.load(open(ls)) if os.path.exists(ls) else {}\n"
                "    d.setdefault('enabledPlugins', {})[sys.argv[3]] = True\n"
                "    os.makedirs(os.path.dirname(ls), exist_ok=True)\n"
                "    json.dump(d, open(ls, 'w'))\n")
    stand_in_claude(bindir, "#!" + sys.executable + "\n" + installs)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    F.apply(str(lane), root=ROOT)                              # the folder set up by itself, by the claude on the PATH
    assert (lane / ".claude" / F.RECORD).exists()
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)                 # then a terminal without claude
    named = stand_in_claude(tmp_path / "named", "#!" + sys.executable + "\n" + named_does[0])
    out, err = io.StringIO(), io.StringIO()
    code = leave.main(["--folder", str(lane), "--apply", "--claude", named], stdout=out, stderr=err)
    said = out.getvalue() + err.getvalue()
    assert code == leave.INCOMPLETE, said
    assert f"{leave._shell(named)} plugin uninstall {NAME} --scope local" in said, said
    assert f"cd {leave._shell(str(lane))} && " in said, said
    assert not _bare(said), said


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the delete line's "
                    "forms are read on every system above")
@pytest.mark.parametrize("shell", ["powershell", "cmd", "bash"])
def test_G18_3_P247_on_windows_the_delete_line_typed_in_each_shell_takes_the_home_and_keeps_the_persons_file(tmp_path,
                                                                                                            shell):
    """P266: this row's Windows claim is asked of a run on Windows, never of a test that sets the system's name by
    hand. The launcher's own words where no copy can run and the folder is Pit Board's alone, for a home whose path
    holds a space and an apostrophe; the delete line handed for this shell, typed as printed in it, on a world of its
    own. The home is gone, and the person's file beside it is still there. The other worlds of this file are the test
    laptop's proof (the row's proven) until they are Windows tests of their own."""
    from test_g18_p216_every_line_runs_in_each_windows_shell import _run_in, _shells
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    home, v, pb, _ = _orphaned_world(tmp_path / "it's a home")
    mine = home / "mine.txt"
    mine.write_text("the person's\n")
    env = {k: x for k, x in os.environ.items()
           if k not in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID")}
    env.update(HOME=str(home), USERPROFILE=str(home))
    r = subprocess.run([sys.executable, "-I", str(v / "pitboard" / "launch.py"), "uninstall", "--apply"], env=env,
                       cwd=str(tmp_path), capture_output=True, timeout=120)
    said = (r.stdout + r.stderr).decode("utf-8", "replace").replace("\r\n", "\n")
    assert r.returncode == 1 and REMOVED not in said and pb.is_dir(), said
    assert f"Pit Board's files are still in {pb}" in said, said
    lines = said.split("\n")
    label = {"powershell": "In PowerShell:", "cmd": "In Command Prompt:", "bash": "In Git Bash:"}[shell]
    assert label in lines, said
    line = lines[lines.index(label) + 1]
    assert line.startswith("    "), said                          # a line handed to type, not words about it
    got = _run_in(shell, exe, [line.strip()], env, str(tmp_path))
    assert not pb.exists(), got                                       # the home the line names is gone
    assert mine.read_text() == "the person's\n", got                 # and the person's file beside it stays
