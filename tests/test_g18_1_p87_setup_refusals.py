"""P87 (G18.1): the plan reads, before any write, whether everything the apply will write can be written, Pit Board's
home as well as Claude Code's settings; and a write that still fails says what was done and how to take it back.

Seen 2026-11-25 in made homes: with Claude Code's settings folder read-only the plan read clean and promised its
steps, the apply made Pit Board's home and five more things, then stopped with "unexpected error", saying neither
that six steps were done, nor that the settings file was unchanged, nor how to take the steps back. P65's test holds
the settings file's cases; this one holds Pit Board's home, and the words of a stop after a write.
"""
import errno
import io
import json
import os
import re
import stat
import sys

import pytest

from conftest import IS_ROOT, native, shut

import modes
from told import WITH_THE_LINE
from pitboard import cli, leave, setup



def told(where):
    """P20: the step is the person's, so it is the numbered block, printed last (wrapped by P28's own helper)."""
    return "Nothing changed.\n" + "".join(ln + "\n" for ln in leave.tell_block([
        f"Pit Board's setup changed nothing: it cannot write to {where}. Give yourself write permission there, then "
        "run setup once more."]))
HEAD = "pitboard: setup: stopped before any write: "


def back_step(home):
    """The command that takes the steps back, as a person types it: on Windows by Python and its launcher, in each
    shell's own form."""
    if os.name != "nt":
        return "~/pb/bin/pitboard uninstall --apply"
    py, copy = sys.executable, home / "pb" / "pitboard" / "launch.py"
    return (f"In PowerShell:\n& '{py}' -I '{copy}' uninstall --apply\n"
            f"In Command Prompt or Git Bash:\n\"{py}\" -I \"{copy}\" uninstall --apply")


def plan_of():
    """The plan's own lines, "N. item: path", and the number of the step that writes the settings file."""
    plan = [f"{n}. {it['item']}: {it['path']}" for n, it in enumerate(
        json.loads(run("setup", "--minimal", "--json")[1])["data"]["items"], 1)]
    return plan, next(n for n, ln in enumerate(plan, 1) if ln.startswith(f"{n}. status line setting: "))


def wide(text):
    """The longest line, but for a command to type, which stands whole: on Windows it holds two whole paths."""
    return max(len(ln) for ln in text.splitlines() if os.name != "nt" or not ln.endswith(" uninstall --apply"))


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(home / "pb"))      # a short path: no line is cut at 100 columns
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    os.chmod(home / ".claude", 0o755)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command",
                                                                                "command": "echo mine"}}))
    old = os.umask(0)
    os.umask(old | 0o022)
    yield home
    os.umask(old)
    modes.chmod_folders(home, 0o755)                           # the test's own folders: pytest can clear them


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def listing(top):
    """The home before and after: every name under it with its mode and, for a file, its bytes."""
    found = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            body = None
            if stat.S_ISREG(st.st_mode):
                with open(p, "rb") as f:
                    body = f.read()
            found[os.path.relpath(p, top)] = (stat.S_IMODE(st.st_mode), body)
    return found


def shut_to_writing(path, mode):
    """Shut one folder to writing (conftest.shut: on Windows by an access list) and return the mode the lines show for
    it: that one, or on Windows, where an access list is no part of a mode, the one the system gives."""
    shut(path, mode)
    return f"{mode if os.name != 'nt' else stat.S_IMODE(os.stat(path).st_mode):o}"


def no_home_and_none_can_be_made(home, monkeypatch):
    (home / "shut").mkdir()
    m = shut_to_writing(home / "shut", 0o555)
    monkeypatch.setenv("PITBOARD_HOME", str(home / "shut" / "pb"))
    return (HEAD + "Pit Board's home cannot be written.\n"
            "  ~/shut/pb is not there, and it cannot be made: no write permission in ~/shut " + f"(mode {m})\n"
            + told("~/shut"))


def home_shut(home, monkeypatch):
    (home / "pb").mkdir(mode=0o700)
    m = shut_to_writing(home / "pb", 0o500)
    return HEAD + f"Pit Board's home cannot be written.\n  no write permission in ~/pb (mode {m})\n" + told("~/pb")


def a_folder_in_the_home_shut(home, monkeypatch):
    (home / "pb" / "pitboard").mkdir(parents=True, mode=0o700)
    os.chmod(home / "pb", 0o700)
    m = shut_to_writing(home / "pb" / "pitboard", 0o555)
    return (HEAD + f"Pit Board's home cannot be written.\n  no write permission in ~/pb/pitboard (mode {m})\n"
            + told("~/pb/pitboard"))


def the_settings_folder_and_the_home_shut(home, monkeypatch):
    (home / "pb").mkdir(mode=0o700)
    m = shut_to_writing(home / "pb", 0o500)
    c = shut_to_writing(home / ".claude", 0o555)
    return (HEAD + "the settings file and Pit Board's home cannot be written.\n"
            f"  no write permission in its folder: ~/.claude (mode {c})\n"
            f"  no write permission in ~/pb (mode {m})\n" + told("~/.claude and ~/pb"))


def the_settings_file_shut(home, monkeypatch):
    sp = home / ".claude" / "settings.json"
    os.chmod(sp, 0o444)
    if os.name == "nt":                                        # P276, P298: the read-only mark, and the line for it
        return (HEAD + "the settings file cannot be written.\n  the file is read-only: ~/.claude/settings.json\n"
                "Nothing changed.\n" + "".join(ln + "\n" for ln in leave.tell_block([native(
                    "Pit Board's setup changed nothing: ~/.claude/settings.json is read-only. Clear its read-only mark "
                    f"{WITH_THE_LINE}, then run setup once more.\nIn PowerShell:\nattrib -r '{sp}'\n"
                    f"In Command Prompt or Git Bash:\nattrib -r \"{sp}\"")])))
    return (HEAD + "the settings file cannot be written.\n"
            "  no write permission on the file: ~/.claude/settings.json (mode 444)\n" + told("~/.claude/settings.json"))


def no_settings_folder_and_none_can_be_made(home, monkeypatch):
    os.remove(home / ".claude" / "settings.json")
    (home / ".claude").rmdir()
    (home / "pb").mkdir(mode=0o700)
    m = shut_to_writing(home, 0o555)
    return (HEAD + "the settings file cannot be written.\n"
            "  ~/.claude is not there, and it cannot be made: no write permission in ~ " + f"(mode {m})\n" + told("~"))


CASES = [no_home_and_none_can_be_made, home_shut, a_folder_in_the_home_shut, the_settings_folder_and_the_home_shut,
         the_settings_file_shut, no_settings_folder_and_none_can_be_made]


@pytest.mark.parametrize("case", CASES, ids=[c.__name__ for c in CASES])
def test_G18_1_P87_the_plan_refuses_what_the_apply_could_not_write_and_nothing_changes(world, monkeypatch, case):
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    home = world
    want = native(case(home, monkeypatch))
    if os.name == "nt":                                        # P374: no mode is said there, for Windows has none
        want = re.sub(r" \(mode \d+\)", "", want)
    before = listing(home)
    faults = []
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):       # the plan and the apply alike
        code, out, err = run(*argv)
        if (code, out, err) != (6, "", want):
            faults.append(f"{' '.join(argv)}: exit {code}, {out!r}\n{err}")
        if listing(home) != before:
            faults.append(f"{' '.join(argv)}: the home changed: {sorted(set(listing(home)) ^ set(before))}")
    if max(len(ln) for ln in want.splitlines() if not ln.strip().startswith("attrib -r ")) > 100:
        faults.append("a line is over the CLI's 100 columns")
    assert not faults, "\n".join(faults)


def test_G18_1_P87_a_write_that_fails_in_the_apply_says_what_was_done_and_how_to_take_it_back(world):
    """The name setup writes its new settings file under is taken by a folder, which the plan cannot know: that
    step stops. The person is told the steps done, by the plan's own numbers, the step that failed and why, that the
    settings file is as it was, and the one command that takes the done steps back; that command then does."""
    if IS_ROOT:
        pytest.skip("root reads and writes whatever the mode")
    home = world
    sp = home / ".claude" / "settings.json"
    tmp = f"{sp}.{os.getpid()}.tmp"
    os.mkdir(tmp)
    with pytest.raises(OSError) as e:                      # what setup does first to that name; the system's own word
        os.unlink(tmp)                                     # for it is not the same on every system
    taken = (errno.EACCES,) if os.name == "nt" else (errno.EISDIR, errno.EPERM)
    assert e.value.errno in taken, e.value                 # no other error becomes the expected text
    before = listing(home)
    plan, at = plan_of()                                   # the plan's own numbers and names
    n = len(plan)
    assert (at, n) == ((8, 10) if os.name == "nt" else (7, 8)) and listing(home) == before       # P88: what
    # stands after it is only named, never written
    code, out, err = run("setup", "--minimal", "--apply")
    assert (code, out) == (6, ""), (code, out, err)
    assert err == (native(f"pitboard: setup: stopped at step {at} of {n} (status line setting): the system refused the "
                   "write.\n"
                   "  where: ~/.claude/settings.json\n"
                   f"  why: {e.value.strerror}\n"
                   "Written before the stop, and left on disk:\n")
                   + "".join(f"  {ln}\n" for ln in plan[:at - 1]).replace(str(home), "~")
                   + native("  the record of what setup did: ~/pb/setup-record.json\n"
                   f"Nothing from step {at} on was written.\n"
                   "Your settings file is as it was: ~/.claude/settings.json\n")
                   + "".join(ln + "\n" for ln in leave.tell_block([native(
                       f"Pit Board's setup stopped at step {at} of {n}: the system refused its write to "
                       "~/.claude/settings.json, and the steps before it are left on disk. Put that right and run "
                       "setup once more. To take these back, run:\n") + back_step(home)]))), err
    assert wide(err) <= 100
    assert sp.read_bytes() == before[os.path.join(".claude", "settings.json")][1]
    after = listing(home)
    assert {k: v for k, v in after.items() if not k.startswith("pb")} == before     # only Pit Board's home was made
    assert sorted(k for k in after if k.startswith("pb" + os.sep) and after[k][1] is not None) == sorted(
        [ln.split(": ", 1)[1].replace(str(home) + os.sep, "") for ln in plan[:at - 1]]
        + [os.path.join("pb", "setup-record.json")])
    code, out, err = run("uninstall", "--apply")                                    # the one command it names
    assert code == 0 and listing(home) == before, (code, out, err, sorted(set(listing(home)) ^ set(before)))


@pytest.mark.parametrize("late", [False, True], ids=["the wrapper's", "the settings file's"])
def test_G18_1_P87_a_record_that_cannot_be_written_after_its_step_is_not_said_as_that_step_not_written(
        world, monkeypatch, late):
    """The step's own file is written, and then the system refuses the write of setup's record (a full disk, say). The
    step stands under what was written, nothing says it was not, and the settings file is said to be as it was only
    when it is."""
    home = world
    before, real = listing(home), setup.note
    was = json.loads(before[os.path.join(".claude", "settings.json")][1])
    plan, step = plan_of()
    n, wrapper = len(plan), "statusline.cmd" if os.name == "nt" else "statusline.sh"     # the step before it
    step -= not late

    def note(where, **more):
        if ("settings" in more) if late else (more.get("made") == [wrapper]):
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return real(where, **more)
    monkeypatch.setattr(setup, "note", note)
    code, out, err = run("setup", "--minimal", "--apply")
    assert (code, out) == (6, ""), (code, out, err)
    name = plan[step - 1].split(". ", 1)[1].split(":", 1)[0]
    assert err == (native(f"pitboard: setup: stopped at step {step} of {n} ({name}): the write of setup's record "
                   "failed.\n"
                   "  where: ~/pb/setup-record.json\n"
                   f"  why: {os.strerror(errno.ENOSPC)}\n"
                   "Written before the stop, and left on disk:\n")
                   + "".join(f"  {ln}\n" for ln in plan[:step]).replace(str(home), "~")
                   + native("  the record of what setup did: ~/pb/setup-record.json\n"
                   f"Nothing after step {step} was written.\n")
                   + (native("Your settings file is as it was: ~/.claude/settings.json\n") if not late else "")
                   + "".join(ln + "\n" for ln in leave.tell_block([native(
                       f"Pit Board's setup stopped at step {step} of {n}: the system refused its write to "
                       f"~/pb/setup-record.json, and the steps up to {step} are left on disk. Put that right and run "
                       "setup once more. To take these back, run:\n") + back_step(home)]))), err
    assert wide(err) <= 100
    monkeypatch.setattr(setup, "note", real)
    changed = json.loads((home / ".claude" / "settings.json").read_text()) != was
    assert changed == late
    code, out, err = run("uninstall", "--apply")                                    # the one command it names
    assert code == 0 and json.loads((home / ".claude" / "settings.json").read_text()) == was, (out, err)
    assert "your own status line is back" in out or not late, (out, err)
    assert not (home / "pb" / wrapper).exists(), out
