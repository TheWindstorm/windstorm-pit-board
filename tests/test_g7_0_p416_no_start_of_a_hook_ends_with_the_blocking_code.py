"""P416 (G7.0): the start of a hook never ends 2, Claude Code's blocking code, for a reason of Pit Board's own.

Seen 2026-12-23 on Linux in real Claude Code sessions (2.1.356 and 2.1.280, a stand-in for the model) with 0.1.6, 0.1.7
and the code of 0.1.8: where the installed launch.py could not be read, Python itself ended 2 ("can't open file"), and
the hook's line handed that on. CronCreate and ScheduleWakeup were refused, onFailure "continue" or not. Prompts went
through only because Claude Code took that text for a missing script: with other words the same 2 stopped every prompt,
and the Stop hook's 2 sent the session on 8 times by itself.

Worlds, each in every shell a line is handed to: a launch.py this account cannot read, one that goes away between the
line's own look and Python's, one another program holds (Windows), one that is damaged, and one that ends 2 itself;
and an environment without Windows' list of program endings (PATHEXT), where Python must still be found.
The refusal Pit Board means (P136: its JSON, exit 0) still comes through.
"""
import json
import os
import re
import subprocess
import sys

import pytest

from conftest import unreadable
from test_g7_0_p238_each_hook_line_runs_in_sh_and_in_windows_powershell import (EVENTS, LAUNCH, LINES, ROOT, SH, SHELLS,
                                                                               WINDOWS, program, run, seen, world)
from test_g7_2_p136_a_scheduled_prompt_is_not_an_answer import fixture, refusal

needs_modes = pytest.mark.skipif(not WINDOWS and os.geteuid() == 0, reason="root reads every file")
in_each_shell = pytest.mark.parametrize("shell", SHELLS)          # PowerShell's half runs on Windows only
FOLDER = "plug in \u00e9"


def launcher(env):
    return os.path.join(env["CLAUDE_PLUGIN_ROOT"], "pitboard", "launch.py")


def one_line(r, error):
    """The hook ended 1, said nothing to the agent, and one line to the person: the error, the step, the file."""
    said = r.stderr.decode("utf-8")
    assert (r.returncode, r.stdout) == (1, b""), r
    assert len(said.strip().splitlines()) == 1 and said.endswith("\n"), said
    close = "close any program that has it open, or " if WINDOWS else ""
    step = (r"\)\. Next step: " + close + r"let your account read it, or uninstall the plugin and install it again\. "
            r"The file: (?P<file>.*)$")
    m = re.search(r"^Pit Board cannot read its own file \(" + error + step, said.strip())
    assert m and re.search(FOLDER + r".pitboard.launch\.py$", m.group("file")), said
    assert WINDOWS or m.start("file") <= 150, "Claude Code cuts the line: the cause and the step stand first"


@needs_modes
@in_each_shell
@pytest.mark.parametrize("event", EVENTS)
def test_G7_0_P416_a_launcher_that_cannot_be_read_ends_1_and_says_the_file_and_the_step(event, shell, tmp_path):
    env = world(tmp_path, {"python3": "real"})
    give_back = unreadable(launcher(env))
    one_line(run(shell, LINES[event], env), "PermissionError")
    give_back()
    r = run(shell, LINES[event], env)                                          # the step works, at the next event
    assert (r.returncode, r.stderr, len(seen(env))) == (0, b"", 1), r


@pytest.mark.skipif(not WINDOWS, reason="a file held open stops a read on Windows only")
@in_each_shell
def test_G7_0_P416_a_launcher_another_program_holds_ends_1_until_it_is_let_go(shell, tmp_path):
    import ctypes
    from ctypes import wintypes
    env = world(tmp_path, {"python3": "real"})
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    held = k.CreateFileW(launcher(env), 0x80000000, 0, None, 3, 0, None)        # to read, shared with nobody
    assert held != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    try:
        got = [run(shell, LINES[event], env) for event in ("pre-tool-use", "user-prompt-submit")]
    finally:
        assert k.CloseHandle(held)
    for r in got:
        one_line(r, "PermissionError")
    r = run(shell, LINES["user-prompt-submit"], env)
    assert (r.returncode, r.stderr, len(seen(env))) == (0, b"", 1), r


@in_each_shell
def test_G7_0_P416_a_launcher_that_goes_away_after_the_lines_own_look_ends_1(shell, tmp_path):
    """As when an update takes the version's folder at that moment: the Python found here takes the file first."""
    env = world(tmp_path, {"python": "real"})
    gone = launcher(env)
    text = (tmp_path / "bin" / "python").read_text(encoding="utf-8")
    cmd = (tmp_path / "bin" / "python.cmd").read_text(encoding="utf-8") if WINDOWS else ""
    program(str(tmp_path / "bin"), "python", text.replace("\n", '\nrm -f "$GONE"\n' if WINDOWS else
                                                          f'\n/bin/rm -f "{gone}"\n', 1),
            cmd.replace("\n", '\n@del /q "%GONE%" 2>nul\n', 1))
    env["PATH"] += os.pathsep + r"C:\Program Files\Git\usr\bin" if WINDOWS else ""
    one_line(run(shell, LINES["stop"], dict(env, GONE=gone)), "FileNotFoundError")
    assert not os.path.exists(gone)


@in_each_shell
@pytest.mark.parametrize("text, error", [(b"def (\n", "SyntaxError"), (b"a = 1\n\0\0", "(SyntaxError|ValueError)")],
                         ids=["cut", "null bytes"])
def test_G7_0_P416_a_damaged_launcher_ends_1_in_one_line(text, error, shell, tmp_path):
    env = world(tmp_path, {"python3": "real"})
    with open(launcher(env), "wb") as f:
        f.write(text)
    one_line(run(shell, LINES["user-prompt-submit"], env), error)


@in_each_shell
@pytest.mark.parametrize("held", [None, ".CPL", ".EXE"], ids=["no PATHEXT", "only .CPL", "the person's own"])
@pytest.mark.parametrize("event", ["session-start", "user-prompt-submit"])
def test_G7_0_P416_python_is_found_where_the_list_of_program_endings_is_missing(event, held, shell, tmp_path):
    """A service, a task or a program that starts Claude Code with a cut environment: PowerShell found no Python then,
    the prompt's hook ended 0 without a word, and the start asked the person to install a Python that was there."""
    env = {k: v for k, v in world(tmp_path, {"python3": "real"}).items() if k.upper() != "PATHEXT"}
    if WINDOWS and held == ".EXE":                          # a list that names .EXE stays as the person set it
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env["PATH"]
    r = run(shell, LINES[event], dict(env, **({"PATHEXT": held} if held else {})))
    assert (r.returncode, r.stderr, len(seen(env))) == (0, b"", 1), r
    assert b"Pit Board needs Python" not in r.stdout, r.stdout


@in_each_shell
def test_G7_0_P416_the_launcher_runs_as_a_program_and_its_2_is_not_handed_on(shell, tmp_path):
    """Any other end is handed on as it is. The file is the program: its name, its own `__file__`, its words."""
    told = ("import os, sys\nimport __main__\n"
            "sys.stdout.write(ascii((__name__, __file__ == sys.argv[0], __main__.__dict__ is globals(), sys.argv[1:],\n"
            "                        sys.flags.isolated)))\n")
    env = world(tmp_path, {"python3": "real"}, launch=told + LAUNCH.split("sys.stdout.buffer")[0]
                + "sys.exit(int(os.environ['ENDS']))\n")
    for ends, want in ((0, 0), (1, 1), (2, 1), (3, 3)):
        r = run(shell, LINES["pre-tool-use"], dict(env, ENDS=str(ends)))
        assert (r.returncode, r.stderr) == (want, b""), (ends, r)
        assert r.stdout.decode().strip() == "('__main__', True, True, ['hook', 'pre-tool-use'], 1)", r.stdout


@in_each_shell
def test_G7_0_P416_the_refusal_pit_board_means_still_comes_through(shell, tmp_path):
    env = dict(world(tmp_path, {"python3": "real"}), CLAUDE_PLUGIN_ROOT=ROOT, PITBOARD_HOME=str(tmp_path / "pb"))
    for text, refused in (("ok A1", True), ("probe says hello", False)):
        r = run(shell, LINES["pre-tool-use"], env, json.dumps(fixture("CronCreate", text)))
        out = r.stdout.decode("utf-8")
        assert (r.returncode, r.stderr) == (0, b""), r
        assert refusal(out, "CronCreate", text) == [] if refused else out == "", out


@pytest.mark.skipif(WINDOWS, reason="Git Bash gives a program it starts a process of its own; there is no exec to see")
def test_G7_0_P416_the_process_claude_code_started_is_the_one_that_does_the_work(tmp_path):
    """Its time limit ends the process it started: a shell that waited there would leave Python running."""
    env = world(tmp_path, {"python3": "real"}, launch="import os\nprint(os.getpid())\n")
    p = subprocess.Popen([SH, "-c", LINES["stop"]], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    out, _ = p.communicate(timeout=60)
    assert int(out) == p.pid
