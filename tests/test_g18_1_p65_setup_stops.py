"""P65 (G18.1): setup asks before its first write whether the settings file and its folder can be read and written,
and every stop says what happened and the one next step, never a bare system error.

Seen 2026-11-24 in scratch homes: a settings file that could not be read stopped the plan with a bare system error
and no next step; one that could not be written (the file 444 in a 555 folder) was found only at the last step, after
the config file, the launcher copies, the wrapper and setup's record were written, and setup said "unexpected error".
Each case here takes the permission away and reads the words and the home.
"""
import errno
import io
import json
import re
import os
import shlex
import stat
import subprocess
import sys

import pytest

from conftest import (IS_ROOT, NO_CLAUDE_PATH, claude_code_shell, given_back, native, refused_look, shut, unreadable,
                      with_python)

import modes
import winform as W
from pitboard import cli, leave
from pitboard import setup as S
from claude_list import listed_for_the_account
from told import WITH_THE_LINE, told as block_of

NEXT = "then run setup once more."
WRITE_ATOMIC = leave.write_atomic
STEP = "pitboard: setup: stopped before any write: the settings file cannot be written.\n"
# a folder closed before setup asks (P65 on the Windows leg, 2026-12-05; ruled for 0.1.8, 2026-12-23)
NO_MODE_REFUSAL = ("a mode closes no folder on Windows, an access list does, and there setup cannot know that before "
                   "it writes: setup._can_write asks os.access, which reads no access list; the "
                   "cure is ruled for 0.1.8")
ON_WINDOWS = sys.platform == "win32"
# setup's steps: on Windows one more, "who else can write, on Windows" (setup.py, NOT_READ_ON_WINDOWS)
STEPS = (10 if S.CMD_RUNS else 9) if ON_WINDOWS else 8   # P217: the .cmd is a step where cmd.exe runs


def steps_here(monkeypatch):
    """The plan's count on this computer. On Windows, P210's hooks item is one more where no Python 3.9 or newer
    answers as python on the PATH: a lab seat with none has it, a runner given a python on its PATH does not. The
    answer is read once and setup is given that same answer, so the count and the plan read one thing.
    Where this machine could not tell (a python that did not answer with a version), setup stops before its plan:
    that stop is P273's test. Here setup is given "no" in its place, so P65's plan is counted on every machine."""
    if not ON_WINDOWS:
        return STEPS
    said = S.python_on_path()
    if said[0] == "could not tell":
        said = ("no", f"stood in: this machine could not tell ({said[1]}); P273 tests that stop")
    monkeypatch.setattr(S, "python_on_path", lambda: said)
    monkeypatch.setattr(S, "py_runs", lambda: False)
    return STEPS + (said[0] == "no")


def for_the_shells(lines):
    """On Windows, the lines a block ends with that say its one step in each shell's own form (P184, P216, in
    winform's words): a shell's label, then that shell's one line, each four spaces in. [] where the block ends in any
    other way, and on Linux and macOS always."""
    at = len(lines)
    while (ON_WINDOWS and at >= 2 and lines[at - 2][:4] == lines[at - 1][:4] == "    "
           and lines[at - 2][4:] in W.LABELS and lines[at - 1][4:] not in W.LABELS):
        at -= 2
    labels = [ln[4:] for ln in lines[at::2]]
    return lines[at:] if labels in ([W.PS_LABEL, W.BOTH_LABEL], [W.PS_LABEL, W.CMD_LABEL, W.BASH_LABEL]) else []


def held_to_the_width(lines):
    """The lines that must fit the CLI's width: every one, but on Windows not a shell's own line under its label at the
    end of the block. That line is typed whole, with whole paths in it, and is the one exception (G6.8)."""
    step = for_the_shells(lines)
    return lines[:len(lines) - len(step)] + step[::2]


def mark_cleared_as_printed(err, path):
    """On Windows, the step of a stop at a read-only file: PowerShell's line of the block, as printed, typed there. The
    faults, [] when the mark is off after it."""
    got = block_of(err)
    if not got or not got[1] or not got[1].startswith(W.PS_LABEL + "\n"):
        return [f"the block holds no line for PowerShell: {got}"]
    line = got[1].split("\n")[1]
    system = os.path.join(os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows", "System32")
    env = dict(os.environ, PATH=system + os.pathsep + os.environ["PATH"])      # a person's PATH holds Windows' own
    r = subprocess.run([os.path.join(system, "WindowsPowerShell", "v1.0", "powershell.exe"), "-NoProfile",
                        "-NonInteractive", "-Command", line], env=env, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, errors="replace", timeout=120)
    if r.returncode == 0 and os.stat(path).st_mode & stat.S_IWRITE:
        return []
    return [f"the line, typed as printed ({line}), left the file read-only: exit {r.returncode}\n{r.stdout}{r.stderr}"]


def told(said):
    """P20: the step is the person's, so it is the numbered block, printed last (wrapped by P28's own helper)."""
    return "Nothing changed.\n" + "".join(ln + "\n" for ln in leave.tell_block([said]))


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, pb = tmp_path / "home", tmp_path / "pb"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    os.chmod(home / ".claude", 0o755)
    old = os.umask(0)
    os.umask(old | 0o022)
    yield home, pb
    os.umask(old)
    modes.chmod_folders(home, 0o755)                   # the test's own folders: pytest can clear them


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def tree(top):
    """Every name under a folder with its mode, size and time of change and, for a file that can be read, its bytes.
    No mode is changed for the read."""
    found = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            body = None
            if stat.S_ISREG(st.st_mode):
                try:
                    with open(p, "rb") as f:
                        body = f.read()
                except PermissionError:
                    body = ("not read", st.st_size, st.st_mtime_ns)
            found[os.path.relpath(p, top)] = (stat.S_IMODE(st.st_mode), body)
    return found


def unread(home):
    unreadable(home / ".claude" / "settings.json")
    return ("pitboard: setup: the settings file could not be read.\n"
            "  file: ~/.claude/settings.json\n"
            "  why: Permission denied\n"
            + told("Pit Board's setup changed nothing: it could not read your settings file, ~/.claude/settings.json. "
                   + leave.or_held("Give yourself read permission on that file") + ", then run setup once more."))


def not_json(home):
    (home / ".claude" / "settings.json").write_text('{"statusLine": {\n  "type" "command"}}\n')
    return ("pitboard: setup: the settings file could not be read as JSON (line 2, column 10).\n"
            "  file: ~/.claude/settings.json\n"
            + told("Pit Board's setup changed nothing: your settings file, ~/.claude/settings.json, could not be read as JSON (line 2, "
                   "column 10). Correct that file (Claude Code reads it too), then run setup once more."))


def not_an_object(home):
    (home / ".claude" / "settings.json").write_text('["a", "list"]\n')
    return ("pitboard: setup: the settings file is not a JSON object.\n"
            "  file: ~/.claude/settings.json\n"
            + told("Pit Board's setup changed nothing: your settings file, ~/.claude/settings.json, is not a JSON object. "
                   "Correct that file (Claude Code reads it too), then run setup once more."))


def file_no_write(home):
    sp = home / ".claude" / "settings.json"
    os.chmod(sp, 0o444)
    if ON_WINDOWS:                                     # there 444 is the read-only mark, said as that (P370)
        return (STEP + "  the file is read-only: ~/.claude/settings.json\n"
                + told("Pit Board's setup changed nothing: ~/.claude/settings.json is read-only. Clear its "
                       f"read-only mark {WITH_THE_LINE}, then run setup once more.\n"
                       + W.said([["attrib", "-r", str(sp)]])))
    return (STEP + "  no write permission on the file: ~/.claude/settings.json (mode 444)\n"
            + told("Pit Board's setup changed nothing: it cannot write to ~/.claude/settings.json. Give yourself write permission there, then run setup once more."))


def folder_no_write(home):
    os.chmod(home / ".claude", 0o555)
    return (STEP + "  no write permission in its folder: ~/.claude (mode 555)\n"
            + told("Pit Board's setup changed nothing: it cannot write to ~/.claude. Give yourself write permission there, then run setup once more."))


def both_no_write(home):                               # as seen 2026-11-24: the file 444 in a 555 folder
    os.chmod(home / ".claude" / "settings.json", 0o444)
    os.chmod(home / ".claude", 0o555)
    return (STEP + "  no write permission on the file: ~/.claude/settings.json (mode 444)\n"
            "  no write permission in its folder: ~/.claude (mode 555)\n"
            + told("Pit Board's setup changed nothing: it cannot write to ~/.claude/settings.json and ~/.claude. "
                   "Give yourself write permission there, then run setup once more."))


def no_file_folder_no_write(home):
    os.unlink(home / ".claude" / "settings.json")
    os.chmod(home / ".claude", 0o555)
    return (STEP + "  no write permission in its folder: ~/.claude (mode 555)\n"
            + told("Pit Board's setup changed nothing: it cannot write to ~/.claude. Give yourself write permission there, then run setup once more."))


def no_folder_and_none_can_be_made(home):
    os.unlink(home / ".claude" / "settings.json")
    os.rmdir(home / ".claude")
    os.chmod(home, 0o555)
    return (STEP + "  ~/.claude is not there, and it cannot be made: no write permission in ~ (mode 555)\n"
            + told("Pit Board's setup changed nothing: it cannot write to ~. Give yourself write permission there, then run setup once more."))


CASES = [unread, not_json, not_an_object, file_no_write, folder_no_write, both_no_write, no_file_folder_no_write,
         no_folder_and_none_can_be_made]
FOLDER_MODE = {folder_no_write, both_no_write, no_file_folder_no_write, no_folder_and_none_can_be_made}


@pytest.mark.parametrize("case", CASES, ids=[c.__name__ for c in CASES])
def test_G18_1_P65_setup_asks_before_its_first_write_and_every_stop_says_the_next_step(world, case):
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    if ON_WINDOWS and case in FOLDER_MODE:
        pytest.skip(NO_MODE_REFUSAL)
    home, pb = world
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command",
                                                                                "command": "echo mine"}}))
    os.chmod(home / ".claude" / "settings.json", 0o644)
    want = native(case(home))                                  # P193: the form Pit Board shows on this system
    before = tree(home)
    faults = []
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):       # the plan says it too
        code, out, err = run(*argv)
        if (code, out, err) != (6, "", want):
            faults.append(f"{' '.join(argv)}: exit {code}, {out!r}\n{err}")
        if pb.exists() or tree(home) != before:                                    # stopped having made nothing
            faults.append(f"{' '.join(argv)}: something was made or changed: {sorted(tree(home))}, {pb.exists()}")
    if max(len(ln) for ln in held_to_the_width(want.splitlines())) > 100:
        faults.append("a line is over the CLI's 100 columns")
    if ON_WINDOWS and case is file_no_write:
        faults += mark_cleared_as_printed(err, home / ".claude" / "settings.json")
    assert not faults, "\n".join(faults)


def test_G18_1_P65_a_settings_file_setup_does_not_write_is_not_asked(world):
    """Asked only for what will be written: with the setting already at the wrapper, a read-only settings file in a
    read-only folder stops nothing."""
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    home, pb = world
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    os.chmod(home / ".claude" / "settings.json", 0o444)
    os.chmod(home / ".claude", 0o555)
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
        code, out, err = run(*argv)
        assert code == 0 and "keep (already points at the wrapper)" in out and err == "", (argv, code, out, err)


def tmp_is_a_folder(home, sp, monkeypatch):
    """The name setup writes its new file under is taken by a folder: the system refuses the write."""
    tmp = f"{sp}.{os.getpid()}.tmp"
    os.mkdir(tmp)
    with pytest.raises(OSError) as e:                      # what setup does first to that name; the system's own word
        os.unlink(tmp)                                     # for it is not the same on every system
    known = (errno.EISDIR, errno.EPERM) + ((errno.EACCES,) if ON_WINDOWS else ())    # Windows: Access is denied
    assert e.value.errno in known, e.value                 # no other error becomes the expected text
    return e.value.strerror, False


def permission_goes_at_the_write(home, sp, monkeypatch):
    """The folder is made read-only as the settings file is about to be written, after its backup was made: the
    backup cannot be taken away, so it is named, and not under uninstall's name."""
    real = leave.write_atomic

    def write_atomic(path, *a, **kw):
        if str(path) == str(sp):
            shut(home / ".claude", 0o555)              # the test opens it again: given_back, before the run
        return real(path, *a, **kw)

    monkeypatch.setattr(leave, "write_atomic", write_atomic)
    return "Permission denied", True


@pytest.mark.parametrize("fault", (tmp_is_a_folder, permission_goes_at_the_write), ids=lambda f: f.__name__)
def test_G18_1_P65_a_setup_that_stops_after_a_write_names_what_it_left_and_the_next_step(world, monkeypatch, fault):
    """Setup's question was answered yes and its last write is refused: the stop names the step, what was written
    before it, and the one next step; the settings file is as it was, with no half-written file beside it; uninstall
    takes back what the stop says it does."""
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    home, _ = world
    pb = home / "pb"                                           # a short path: no line is cut at 100 columns
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    sp = home / ".claude" / "settings.json"
    sp.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    expected = steps_here(monkeypatch)
    plan = run("setup", "--minimal")[1]                        # the step's place, counted from the plan's own items
    steps = re.findall(r"(?m)^(\d+)\. ([^:\n]+): ", plan)
    at, of = next(int(n) for n, name in steps if name == "status line setting"), len(steps)
    assert [int(n) for n, _ in steps] == list(range(1, of + 1)) and of == expected, plan
    why, backup_stays = fault(home, sp, monkeypatch)
    before = tree(home / ".claude")
    opened = given_back(home / ".claude", 0o755)
    code, out, err = run("setup", "--minimal", "--apply")
    monkeypatch.setattr(leave, "write_atomic", WRITE_ATOMIC)        # the real one, for uninstall
    opened()
    lines = err.splitlines()
    faults = []
    if code != 6 or out != "":
        faults.append(f"exit {code}, stdout {out!r}")
    if lines[:4] != [f"pitboard: setup: stopped at step {at} of {of} (status line setting): the system refused the write.",
                     native("  where: ~/.claude/settings.json"), f"  why: {why}",
                     "Written before the stop, and left on disk:"]:
        faults.append(f"the first lines: {lines[:4]}")
    baks = sorted(n for n in os.listdir(home / ".claude") if ".bak-" in n)
    # the line the person pastes, literal on each system: ~/ on Linux and macOS; on Windows (P184, P216) Python by its
    # full path on the home's own launch.py, in each shell's own form (the rule written on its own in winform.py)
    command = (W.said([[sys.executable, "-I", str(pb / "pitboard" / "launch.py"), "uninstall", "--apply"]])
               if ON_WINDOWS else "~/pb/bin/pitboard uninstall --apply")
    cl = command.split("\n")                                  # the command's lines: one, or a shell's form each
    if backup_stays:
        tail = [f"From step {at} on, only this was written; uninstall does not know it (yours to delete):",
                native(f"  ~/.claude/{baks[0] if baks else '?'}"),
                native("Your settings file is as it was: ~/.claude/settings.json")] + leave.tell_block([
                native(f"Pit Board's setup stopped at step {at} of {of}: the system refused its write to "
                       "~/.claude/settings.json, and the steps before it are left on disk. Put that right and run "
                       "setup once more. To take the rest back, run:") + "\n" + command])
    else:
        tail = [f"Nothing from step {at} on was written.",
                native("Your settings file is as it was: ~/.claude/settings.json")] + leave.tell_block([
                native(f"Pit Board's setup stopped at step {at} of {of}: the system refused its write to "
                       "~/.claude/settings.json, and the steps before it are left on disk. Put that right and run "
                       "setup once more. To take these back, run:") + "\n" + command])
    if lines[-len(tail):] != tail or len(baks) != int(backup_stays):
        faults.append(f"the last lines: {lines[-len(tail):]}, backups {baks}")
    named = sorted(ln.split(": ", 1)[-1].replace("~", str(home), 1) for ln in lines[4:-len(tail)])   # a line
    # with no ": " is named whole, so it shows as a fault below and the checks after it still run
    on_disk = sorted(os.path.join(d, n) for d, _, names in os.walk(pb) for n in names)
    if named != on_disk or not all(ln.startswith("  ") for ln in lines[4:-len(tail)]):
        faults.append(f"named: {named}\non disk: {on_disk}")
    for word in ("unexpected error", "Errno", "Error:", "Traceback"):
        if word in err:
            faults.append(f"a bare system error: {word}")
    # G6.8: the command stands whole on the block's last line, four spaces in under its sentence, however long it
    # is; every other line keeps to the CLI's 100 columns. Known by its place, never by its length.
    if lines[-len(cl):] != ["    " + c for c in cl] or lines[-len(cl) - 1].startswith("    "):
        faults.append(f"the block's last lines are not the command alone under its sentence: {lines[-len(cl) - 1:]}")
    if max(len(ln) for ln in lines[:-len(cl)]) > 100:
        faults.append("a line other than the command is over the CLI's 100 columns")
    now = tree(home / ".claude")
    was_mode, was = before["settings.json"]
    for n in baks:                                             # the one thing more, byte for byte the file, at 600 (P347)
        if now.pop(n) != (was_mode if ON_WINDOWS else 0o600, was):
            faults.append("the backup is not the settings file as it was")
    if now != before:                                          # the file as it was, no temporary file of setup's
        faults.append(f"the settings folder is not as it was: {sorted(now)}")
    code, out, err = run("uninstall", "--apply")               # the next step it names does what it says
    if code != 0 or pb.exists() or {k: v for k, v in tree(home / ".claude").items() if k not in baks} != before:
        faults.append(f"uninstall after the stop: exit {code}, home there: {pb.exists()}\n{out}{err}")
    assert not faults, "\n".join(faults) + "\n" + "\n".join(lines)


def test_G18_1_P65_a_home_that_cannot_be_made_is_a_stop_with_its_next_step(world, monkeypatch, tmp_path):
    """The folder Pit Board's home goes in is made read-only after setup's question was answered yes (P87 asks it of
    the home too, and its test holds those refusals): the first write is refused, and nothing is left."""
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    from pitboard import store
    home, pb = world
    closed = home / "shut"
    closed.mkdir()
    monkeypatch.setenv("PITBOARD_HOME", str(closed / "pb"))
    before = tree(home)
    real = store.ensure_home

    def ensure_home():
        shut(closed, 0o555)
        return real()

    monkeypatch.setattr(store, "ensure_home", ensure_home)
    opened = given_back(closed, 0o755)
    code, out, err = run("setup", "--minimal", "--apply")
    opened()
    assert (code, out) == (6, "") and err == (
        native("pitboard: setup: stopped at its first write: Pit Board's home could not be made ready.\n"
        "  home: ~/shut/pb\n"
        f"  why: {refused_look()}\n"
        "Nothing changed.\n") + "".join(ln + "\n" for ln in leave.tell_block([
            native("Pit Board's setup could not make its home ready, ~/shut/pb " f"({refused_look()}), and it changed "
            "nothing. Put that right, then run setup once more.")]))), err
    assert os.listdir(closed) == [] and tree(home) == before


def test_G18_1_P162_a_setup_stopped_before_the_launcher_copy_names_a_line_a_plain_terminal_runs(world, monkeypatch):
    """P162 (issue 236): setup stops at its first launcher copy write, so the home has no copy of its own. The line
    printed to take back what was written is never the bare word `pitboard`, which a plain terminal does not know: it
    is the running copy by its full path, with the home named before it (this home is not the default). Run exactly
    as printed, in a shell with no PITBOARD_HOME and no `pitboard` on its PATH, it takes back what the stop said. On
    Windows the line is the builder's (P216): Python by its full path on the running copy's launch.py."""
    home, pb = world
    sp = home / ".claude" / "settings.json"
    sp.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    copy = str(pb / "bin" / "pitboard")

    def write_atomic(path, *a, **kw):
        if str(path) == copy:
            raise PermissionError(errno.EACCES, "Permission denied")
        return WRITE_ATOMIC(path, *a, **kw)

    monkeypatch.setattr(leave, "write_atomic", write_atomic)
    code, out, err = run("setup", "--minimal", "--apply")
    monkeypatch.setattr(leave, "write_atomic", WRITE_ATOMIC)
    lines = err.splitlines()
    assert code == 6 and "stopped at step 2 of" in lines[0] and not os.path.exists(copy), err
    assert (pb / "config.json").exists(), err                    # step 1 was written before the stop
    if ON_WINDOWS:                  # P184, P216: Python by its full path on the running copy's launch.py, each shell's form
        cl = str(leave.home_steps(str(pb), "uninstall", "--apply")).split("\n")
        assert lines[-len(cl):] == ["    " + c for c in cl], err
        assert any("launch.py" in c for c in cl) and not any(c.strip().startswith("pitboard ") for c in cl), cl
        return
    line = lines[-1]
    assert line.startswith("    ") and not lines[-2].startswith("    "), err          # G6.8: the command, alone
    line = line[4:]
    assert line.split()[0] != "pitboard" and line.endswith(" uninstall --apply"), line
    assert line.startswith(f"PITBOARD_HOME={shlex.quote(str(pb))} "), line
    env = {"HOME": str(home), "PATH": NO_CLAUDE_PATH}                 # no PITBOARD_HOME, no `pitboard`, no claude
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(env), capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0 and not pb.exists(), (line, r.returncode, r.stdout, r.stderr)
    assert json.loads(sp.read_text()) == {"statusLine": {"type": "command", "command": "echo mine"}}
