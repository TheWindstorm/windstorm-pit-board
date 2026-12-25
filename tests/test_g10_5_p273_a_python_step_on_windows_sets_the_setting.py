"""P273 (G10.5, 0.1.6): on Windows, every step setup or uninstall prints that has a person run python, python3 or py
gives it as a line in each shell's own form that sets PYTHON_MANAGER_AUTOMATIC_INSTALL to 0 first, or names Python by
its full path; never a bare python word in words only.

Seen 2026-12-12 on a Windows 11 Pro seat read clean first, with python.org's install manager 26.5, no runtime and the
setting unset: python --version installed Python 3.14.11 by itself. Setup's step where it could not tell whether the
python on the PATH can run the status line was "Check that python --version answers in a terminal": that very launch.

The step's shape (ruled 2026-12-12): one line for each shell and no label lines, each line naming its shell at its own
end in a form that shell ignores, so a line pasted whole runs exactly its command, and the block stays within P20's
seven lines with the longest answer the probe can give.
"""
import ast
import os
import re
import sys

import pytest

from pitboard import setup as S
from test_g10_5_p191_the_status_line_on_windows import as_windows, run, world  # noqa: F401 (world: a fixture)
from test_g18_p216_every_line_runs_in_each_windows_shell import _run_in, _shells
from test_g6_3_p20_one_block import block_faults

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETTING = "PYTHON_MANAGER_AUTOMATIC_INSTALL"
COULD_NOT_TELL = ("could not tell", "python --version ended with exit 1 and no version")
# The three lines, in order, and the shell each is for (the name it carries at its end).
LINES = [("bash", f"{SETTING}=0 python --version  # Git Bash"),
         ("powershell", f"$env:{SETTING}='0'; python --version  # PowerShell"),
         ("cmd", f'set "{SETTING}=0" && python --version & rem Command Prompt')]
# The longest answers the probe can give, each kind (the system's own words in an error can be any length).
LONGEST = [("could not tell", "python could not be started (" + "the system's own words, long " * 12 + ")"),
           ("could not tell", "python --version ended with exit -1073741515 and no version"),
           ("could not tell", f"python --version did not answer in {S.PROBE_SECONDS} seconds")]

# A python, python3 or py command a person could be handed, in one of Pit Board's own strings.
COMMAND = re.compile(r"(?<![\w/\\.$-])(?:python3?|py)(?:\.exe)? (?:--version|-V\b|-I\b|-c\b|-m\b|-0p|-3\b)")
# Each string that holds such a command and is not a step a person on Windows is handed, with the reason. A string
# not named here that holds one must set the setting in it, or the test fails: a new step is read, never let by.
NOT_A_WINDOWS_STEP = {
    ("setup.py", "python --version did not answer in "): "what setup's own probe ran, said; it runs no line",
    ("setup.py", "python --version ended with exit "): "what setup's own probe ran, said; it runs no line",
    ("setup.py", "cap() { python3 -I -c "): "the sh wrapper's cap, written for Linux and macOS (statusline.sh)",
    ("alarm.py", "python3 -I ~/.windstorm/"): "how to see all of the alarm off Windows (see's last branch)",
    ("leave.py", "python3 -I "): "uninstall's step off Windows (next_step's else branch, os.name != 'nt')",
}


def step_of(said=COULD_NOT_TELL):
    """The could-not-tell stop's one next step, as setup hands it on: (its sentence, its command lines)."""
    with pytest.raises(S.Stop) as e:
        S.python_word(probe=lambda: said)
    assert len(e.value.tell) == 1, e.value.tell
    sentence, *lines = e.value.tell[0].split("\n")
    return sentence, lines


def test_G10_5_P273_the_step_for_a_python_that_could_not_be_told_is_one_line_for_each_shell_with_the_setting():
    sentence, lines = step_of()
    assert lines == [line for _, line in LINES], lines
    assert not COMMAND.search(sentence), sentence                  # the sentence hands no python command of its own


def test_G10_5_P273_the_first_line_is_the_one_that_runs_python_bare_in_no_other_shell():
    # The first line is the one a hurried reader copies. Pasted in another shell, the Git Bash line runs nothing
    # (seen on Windows, the table below), so the first line is safe in every shell; the other two are not.
    _, lines = step_of()
    assert lines[0] == f"{SETTING}=0 python --version  # Git Bash", lines
    assert not {own for own, _ in BARE_IN_ANOTHER_SHELL} & {"bash"}, BARE_IN_ANOTHER_SHELL


@pytest.mark.parametrize("said", LONGEST, ids=["could not be started", "exit and no version", "did not answer"])
def test_G10_5_P273_the_block_stays_one_block_of_seven_lines_at_most_with_the_longest_answer(world, monkeypatch, said):
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "python_on_path", lambda: said)
        m.setattr(S, "py_runs", lambda: False)
        code, out, err = run("setup", "--minimal", "--apply")
    assert code == 6 and out == "", (code, out, err)
    assert block_faults(err) == [], err                            # P20: one block, seven lines at most
    shown = [ln[4:] for ln in err.split("\n") if ln.startswith("    ")]       # a command stands four spaces in
    assert shown == [line for _, line in LINES], err
    flat = " ".join(err[err.index("tell the person 1 of 1"):].split())
    assert "the system's own words" not in flat, err                           # the short form, of fixed length


def test_G10_5_P273_every_python_command_in_pit_boards_strings_sets_the_setting_or_is_named_as_no_windows_step():
    faults, seen = [], set()
    for name in sorted(os.listdir(os.path.join(ROOT, "pitboard"))):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(ROOT, "pitboard", name), encoding="utf-8") as f:
            tree = ast.parse(f.read())
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        for n in ast.walk(tree):
            if not (isinstance(n, ast.Constant) and isinstance(n.value, str)) or id(n) in docs:
                continue
            if not COMMAND.search(n.value) or SETTING in n.value:
                continue
            key = next((k for k in NOT_A_WINDOWS_STEP if k[0] == name and n.value.startswith(k[1])), None)
            if key:
                seen.add(key)
            else:
                faults.append(f"pitboard/{name}:{n.lineno}: a python command with no setting: {n.value[:120]!r}")
    faults += [f"named as no Windows step but not found: {k}" for k in NOT_A_WINDOWS_STEP if k not in seen]
    assert not faults, "\n".join(faults)


# ------------------------------------------------------------------ on the Windows leg: each line in each shell
NEEDS_WINDOWS = "each line is run whole by Windows' own shells (PowerShell, pwsh, Command Prompt, Git Bash)"
WITH, BARE, NOTHING = "python ran with the setting", "python ran bare", "nothing run"
# Seen 2026-12-12 on a Windows 11 Pro seat (Windows PowerShell 5.1, cmd, Git Bash; no pwsh there): a line pasted
# whole in another shell than its own runs nothing, except these two in Git Bash, which run python with no setting
# (a PowerShell line: $env expands to nothing and the ; runs python; a Command Prompt line: set takes the words as
# its own arguments and && runs python). Named here so that any other paste that runs python bare fails, by name.
BARE_IN_ANOTHER_SHELL = {("powershell", "bash"), ("cmd", "bash")}


def stand_in(tmp_path):
    """A python first on the PATH that says the setting it was started with, then runs this Python: a folder for
    PowerShell and Command Prompt (python.cmd) and one for Git Bash (python, a sh script)."""
    cmd_dir, sh_dir = tmp_path / "bincmd", tmp_path / "binsh"
    cmd_dir.mkdir()
    sh_dir.mkdir()
    with open(cmd_dir / "python.cmd", "w", newline="") as f:
        f.write(f"@echo off\r\nif defined {SETTING} (echo STANDIN setting=%{SETTING}%) else (echo STANDIN setting=unset)"
                f'\r\n"{sys.executable}" %*\r\n')
    with open(sh_dir / "python", "w", newline="\n") as f:
        f.write(f'#!/bin/sh\necho "STANDIN setting=${{{SETTING}-unset}}"\nexec "{sys.executable.replace(chr(92), "/")}" "$@"\n')
    return {"powershell": cmd_dir, "pwsh": cmd_dir, "cmd": cmd_dir, "bash": sh_dir}


def pasted(tmp_path, shell, exe, line, dirs):
    """The line pasted whole in that shell, the setting not set in the window: what it ran, and what it printed."""
    env = {k: v for k, v in os.environ.items() if k.upper() != SETTING}
    env["PATH"] = f"{dirs[shell]}{os.pathsep}{os.environ['PATH']}"
    said = _run_in(shell, exe, [line], env, str(tmp_path))
    m = re.search(r"STANDIN setting=(\S*)", said)
    return (NOTHING if not m else WITH if m.group(1) == "0" else BARE), said


@pytest.mark.skipif(sys.platform != "win32", reason=NEEDS_WINDOWS)
def test_G10_5_P273_on_windows_each_line_runs_in_its_own_shell_with_the_setting_and_python_answers(tmp_path):
    dirs, shells, faults = stand_in(tmp_path), _shells(), []
    for own, line in LINES:
        for shell in ([own, "pwsh"] if own == "powershell" else [own]):
            if shells.get(shell) is None:
                faults.append(f"no {shell} on this Windows")
                continue
            what, said = pasted(tmp_path, shell, shells[shell], line, dirs)
            if what != WITH or not re.search(r"^Python 3\.\d+", said, re.M):
                faults.append(f"{line!r} in {shell}: {what}: {said[-300:]!r}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(sys.platform != "win32", reason=NEEDS_WINDOWS)
def test_G10_5_P273_on_windows_a_line_pasted_in_another_shell_runs_python_bare_only_where_named(tmp_path):
    dirs, shells, table, faults = stand_in(tmp_path), _shells(), [], []
    for own, line in LINES:
        for shell, exe in shells.items():
            if shell == own or (own == "powershell" and shell == "pwsh"):
                continue
            if exe is None:
                faults.append(f"no {shell} on this Windows")
                continue
            what, said = pasted(tmp_path, shell, exe, line, dirs)
            table.append(f"the {own} line in {shell}: {what}")
            if (what == BARE) != ((own, shell) in BARE_IN_ANOTHER_SHELL):
                faults.append(f"the {own} line in {shell}: {what}, not as named: {said[-200:]!r}")
    assert not faults, "\n".join(faults + ["the whole table:"] + table)
