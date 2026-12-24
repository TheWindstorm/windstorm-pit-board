"""P235 (G18.3, #364): on Windows, the line uninstall prints when claude is not on the PATH runs as printed.

Seen 2026-12-07 on a Windows 11 test laptop: with Claude Code installed by its installer and not on the PATH,
`uninstall --apply` named the installer's versions entry (~\\.local\\share\\claude\\versions\\2.1.336, a file with no
.exe) as the program. PowerShell did not start it ("The operation attempted is not supported"); Command Prompt's form
of the same line ran and finished the uninstall.

(a) Where ~\\.local\\bin\\claude.exe is there, it is named (held since P197 at 082640d; its red read from that
sighting). (b) Where only the versions entry is there, the step is Command Prompt's line, said once, with how to reach
Command Prompt from PowerShell or Git Bash (type cmd first) and back (type exit); where a word of it holds % or ",
no shell both starts the file and takes the line, and that is said with no line.

Every system reads the words and the line; the Windows leg types them in each shell.

The part that names claude.exe: held since P197 (082640d); red read from the 12-07 sighting."""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

import winform as W
from conftest import NO_CLAUDE_PATH, PWSH
from pitboard import leave as L

NAME = "windstorm-pit-board@thewindstorm"
ENTRY = "C:\\Users\\Sam\\.local\\share\\claude\\versions\\2.1.336"
AGAIN = ["C:\\Python313\\python.exe", "-I", "C:\\Users\\Sam\\.pitboard\\pitboard\\launch.py", "uninstall", "--apply"]


# ------------------------------------------------------------------ the words and the line, every system
@pytest.mark.parametrize("road", ["the whole account", "one folder"])
def test_G18_3_P235_a_versions_entry_with_no_exe_gets_command_prompts_line_with_the_way_there_and_back(road):
    steps = ([["pushd", "C:\\Users\\Sam\\work\\lane"]] if road == "one folder" else []) + [
        [ENTRY, "plugin", "uninstall", NAME, "--scope", "local" if road == "one folder" else "user"], AGAIN]
    said = L._cmd_only(ENTRY, steps)
    head, line = said.rsplit("\n", 1)
    assert line == " && ".join(W.cmd(c) for c in steps), said             # Command Prompt's own form, once
    assert f"it is at {ENTRY}, a file with no .exe, which PowerShell does not start and Command Prompt does" in head
    assert "In PowerShell or Git Bash, type cmd and press Enter first" in head, said
    assert "after the line type exit to go back to your shell" in head, said
    assert W.PS_LABEL not in said and W.BASH_LABEL not in said, said        # no line handed to a shell that fails


@pytest.mark.parametrize("sign", ["%", '"'])
def test_G18_3_P235_where_a_word_holds_a_sign_command_prompt_changes_no_line_is_handed(sign):
    folder = f"C:\\Users\\Sam\\work\\50{sign} lane"
    steps = [["pushd", folder], [ENTRY, "plugin", "uninstall", NAME, "--scope", "local"], AGAIN]
    said = L._cmd_only(ENTRY, steps)
    assert "\n" not in said and "no shell both starts it and takes the line" in said, said
    assert "Pit Board cannot hand one" in said and "plugin uninstall" not in said, said


def test_G18_3_P235_a_program_powershell_starts_keeps_the_line_in_each_shell():
    for end in L.STARTED:
        assert os.path.splitext("C:\\x\\claude" + end)[1].lower() in L.STARTED
    assert os.path.splitext(ENTRY)[1].lower() not in L.STARTED                # "2.1.336": ".336" is no program end


@contextlib.contextmanager
def _nt(monkeypatch):
    """Windows stood in around Pit Board's call only (as in P184's tests: a Path made while os.name is "nt" is a
    WindowsPath, which POSIX refuses when pytest builds a red test's report)."""
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        m.setattr(sys, "platform", "win32")
        yield


@pytest.mark.parametrize("road", ["the whole account", "one folder"])
@pytest.mark.parametrize("program", ["the versions entry", "claude.exe"])
def test_G18_3_P235_the_uninstall_with_claude_off_the_path_hands_a_step_each_shell_it_names_can_run(
        tmp_path, monkeypatch, road, program):
    """The road the Windows test laptop took (2026-12-07), through the uninstall's own answer: claude at a place of
    its own, not on the PATH. A versions entry gets Command Prompt's line alone, with the way there and back; a
    program PowerShell starts keeps the one line in each shell."""
    home = tmp_path / "home"
    (home / ".pitboard" / "pitboard").mkdir(parents=True)
    (home / ".pitboard" / "bin").mkdir()
    (home / ".pitboard" / "bin" / "pitboard").write_text("#!/bin/sh\n")
    (home / ".pitboard" / "pitboard" / "launch.py").write_text("# launch\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    folder = None
    if road == "one folder":
        folder = tmp_path / "work" / "lane"
        folder.mkdir(parents=True)
    place = str(home / ".local" / ("share/claude/versions/2.1.336" if program == "the versions entry" else "bin/claude.exe"))
    monkeypatch.setattr(L, "claude_place", lambda: (place, None))
    monkeypatch.setattr(L, "_path_folders", lambda: [])
    scope = "local" if folder else "user"
    with _nt(monkeypatch):
        text, code = L.no_claude(L.Census(), [str(home / ".pitboard")],
                                 f"claude plugin uninstall {NAME} --scope {scope}", str(folder) if folder else None)
    assert code == L.INCOMPLETE, text
    # P247 (ruled 2026-12-09): one command, Pit Board's own, told which claude, for both programs. PowerShell starts
    # the launcher (Python by its full path), and the launcher starts the program by its full path, as Command Prompt
    # does, so a versions entry with no .exe needs no Command Prompt line any more; no pushd (the uninstall runs that
    # claude in the folder the install is for).
    want = [[sys.executable, "-I", str(home / ".pitboard" / "pitboard" / "launch.py"), "uninstall", "--apply",
             "--claude", place]]
    assert text.endswith("stays until this is run:\n" + W.said(want)), text
    assert "a file with no .exe" not in text and "type cmd" not in text and "pushd" not in text, text


# ------------------------------------------------------------------ each shell of Windows (the Windows leg)
def _shells():
    git = os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Git", "bin", "bash.exe")
    return {"powershell": shutil.which("powershell.exe"), "pwsh": shutil.which("pwsh"),
            "cmd": os.environ.get("ComSpec") or shutil.which("cmd.exe"), "bash": git if os.path.isfile(git) else None}


# Run by the copy of Python that stands for Claude Code's program: `<entry> plugin uninstall ...` runs this file,
# named plugin, from the folder the line is typed in. It takes the plugin off HOME's list and writes its words to a log.
PLUGIN_SCRIPT = r'''import json, os, sys
with open(os.environ["P235_LOG"], "a") as f:
    f.write("plugin " + " ".join(sys.argv[1:]) + "\n")
reg = os.path.join(os.environ["USERPROFILE"], ".claude", "plugins", "installed_plugins.json")
d = json.load(open(reg))
d["plugins"].pop(sys.argv[2], None)
json.dump(d, open(reg, "w"))
'''


# The copy of Python that stands for Claude Code's program is the base install's own python.exe. Where the suite runs
# from a virtual environment, sys.executable is that environment's launcher, which runs only beside its pyvenv.cfg: a
# copy of it elsewhere ends with "No pyvenv.cfg file" (seen 2026-12-15 on a Windows 11 lab seat; CI's runner has none).
PROGRAM = getattr(sys, "_base_executable", None) or sys.executable


def _world(tmp_path, monkeypatch, exe_too):
    home = tmp_path / "home"
    versions = home / ".local" / "share" / "claude" / "versions"
    versions.mkdir(parents=True)
    entry = versions / "2.1.336"
    shutil.copyfile(PROGRAM, entry)                                       # a real program, with no .exe
    exe = None
    if exe_too:
        exe = home / ".local" / "bin" / "claude.exe"
        exe.parent.mkdir(parents=True)
        shutil.copyfile(PROGRAM, exe)
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {NAME: [
        {"scope": "user", "version": "0.1.5", "installPath": str(plugins / "cache" / "x")}]}}))
    (home / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {NAME: True}}))
    for k in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    return home, entry, exe


def _printed(tmp_path, monkeypatch, exe_too):
    home, entry, exe = _world(tmp_path, monkeypatch, exe_too)
    o, e = io.StringIO(), io.StringIO()
    code = L.main(["--apply"], stdin=io.StringIO(""), stdout=o, stderr=e,
                  run=lambda args, **kw: subprocess.CompletedProcess(args, 0, "", ""))
    return home, entry, exe, code, o.getvalue() + e.getvalue()


def _block(text):
    """The step's lines: those set in under the kept row, as uninstall prints a step."""
    lines = text.rstrip("\n").split("\n")
    block = []
    while lines and lines[-1].startswith("    "):
        block.insert(0, lines.pop()[4:])
    return block


def _typed(shell, exe, lines, env, cwd):
    """The lines typed into that shell's input, one after another, as a person types them; what it printed."""
    if shell in ("powershell", "pwsh"):
        argv = [exe, "-NoLogo", "-NoProfile", "-Command", "-"]
    elif shell == "cmd":
        argv = [exe, "/d", "/q"]
    else:
        argv = [exe, "--norc", "--noprofile", "-s"]
    r = subprocess.run(argv, input="\r\n".join(lines + ["exit", ""]).encode("utf-8"), env=env, cwd=cwd,
                       capture_output=True, timeout=180)
    return r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def _env(home, log):
    env = dict(os.environ)
    env["P235_LOG"] = str(log)
    env["PYTHONHOME"] = sys.base_prefix                                  # the copy finds its library where it is
    env["PATH"] = os.path.dirname(PROGRAM) + os.pathsep + env["PATH"]          # and its DLLs
    system = os.path.join(os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows", "System32")
    env["PATH"] += os.pathsep + system      # the test's world: Windows' own programs (cmd) on PATH, as a person's PATH has it
    return env


MARK = "P235-back-in-shell"
# Seen 2026-12-08 on a Windows 11 test laptop: lines piped into PowerShell (5.1 and 7) cannot stand for lines typed at
# its prompt. It reads its input ahead, so the cmd it starts gets none, prints its banner and ends, and PowerShell then
# reads Command Prompt's line itself. Seen 12-08 with keys sent through ssh's terminal (Windows' ConPTY) by a program
# (steered), not a person: cmd, the line, exit and a mark worked in PowerShell 5.1, pwsh 7 and Git Bash, one uninstall
# call each, the plugin off the list, the first shell back after exit. The proof of the typed road stays the test
# account's walk at an interactive prompt on the laptop, before the tag.
PIPED_PS = ("piped lines cannot stand for typing at a PowerShell prompt: it reads its input ahead, so the cmd it "
            "starts gets none (seen 2026-12-08); the typed road is the laptop's walk at an interactive prompt")


def test_G18_3_P235_the_piped_powershell_skip_names_its_sighting_and_the_typed_proof():
    """The two cases skipped on Windows (piped PowerShell and pwsh, the versions entry alone) say why, with the day it
    was seen, and where the typed road is proven; never a bare skip."""
    assert "seen 2026-12-08" in PIPED_PS and "reads its input ahead" in PIPED_PS, PIPED_PS
    assert "the laptop's walk at an interactive prompt" in PIPED_PS, PIPED_PS
# Each shell prints the mark from two parts, so a shell that only echoes the typed line (Command Prompt reading input
# echoes it) never shows it whole: the mark whole is that shell's own output, after exit.
MARKS = {"cmd": "echo P235-back-^in-shell", "bash": 'echo "P235-back-""in-shell"',
         "powershell": "Write-Output ('P235-back-' + 'in-shell')", "pwsh": "Write-Output ('P235-back-' + 'in-shell')"}


@pytest.mark.skipif(sys.platform != "win32", reason="the versions entry with no .exe is Windows' own; every system "
                    "reads the words and the line above")
@pytest.mark.parametrize("shell", ["powershell", PWSH, "cmd", "bash"])
@pytest.mark.parametrize("world", ["claude.exe and the versions entry", "the versions entry alone"])
def test_G18_3_P235_on_windows_the_uninstalls_step_runs_as_printed_in_each_shell(tmp_path, monkeypatch, world, shell):
    """P247 (ruled 2026-12-09): the step is one command, Pit Board's own, told which claude, in each shell's own form,
    typed as printed in that shell alone (no cmd first, no exit after). The launcher runs that program by its full
    path, in the folder the install is for (the home folder for the account's install), where the copy of Python that
    stands for it finds its `plugin` file."""
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows"
    home, entry, claude_exe, code, said = _printed(tmp_path, monkeypatch, world.startswith("claude.exe"))
    flat = " ".join(said.split())
    assert code == L.INCOMPLETE and "Claude Code was not found on this account" not in flat, said
    named = claude_exe or entry
    assert f"it is at {named}" in flat and "a file with no .exe" not in flat and "type cmd" not in flat, said
    block = _block(said)
    line = _line_for(block, shell)
    assert "--claude" in line and "&&" not in line and "if ($?)" not in line, said
    (home / "plugin").write_text(PLUGIN_SCRIPT)                         # what the stand-in runs, in the home folder
    log = tmp_path / "calls.log"
    log.write_text("")
    cwd = tmp_path / "typed-here"
    cwd.mkdir()
    typed = _typed(shell, exe, [line, MARKS[shell]], _env(home, log), str(cwd))
    calls = log.read_text()
    assert calls.count(f"plugin uninstall {NAME} --scope user") == 1, f"{typed}\n{calls}"
    reg = json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())
    assert NAME not in reg["plugins"], typed
    assert MARK in typed, f"the shell did not go on after the line\n{typed}"


def _line_for(block, shell):
    """The line a shell takes, from the step as Pit Board prints it: the one line where it is the same in every
    shell, else the line under that shell's own label."""
    labels = {W.PS_LABEL: ("powershell", "pwsh"), W.BOTH_LABEL: ("cmd", "bash"), W.CMD_LABEL: ("cmd",),
              W.BASH_LABEL: ("bash",)}
    names = [b.strip() for b in block]  # labels matched stripped (the census sets a step deeper than _block takes off)
    if not any(b in labels for b in names):
        assert len(block) == 1, block
        return block[0]
    for i, b in enumerate(names):
        if b in labels and shell in labels[b]:
            return block[i + 1]                                  # typed as printed, its leading spaces with it
    raise AssertionError(f"no line for {shell}: {block}")


# ------------------------------------------------------------------ no bare claude where claude is off the PATH (12-09)
# Seen 2026-12-09 in the suite's copy of a stock machine's world (claude at ~/.local/bin, not on the PATH, an install
# still listed): the census handed the line naming claude by its place, and the row for Pit Board's code in Claude
# Code's plugin cache, two rows below, handed "claude plugin uninstall ..." bare, in that same terminal.
from test_g18_3_p236_the_plugin_cache_on_every_road import KINDS, _kept_world  # noqa: E402
from test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder import _bash  # noqa: E402


@pytest.mark.skipif(os.name == "nt", reason="Windows: each shell's form is typed on the test laptop (W1); bash here")
@pytest.mark.parametrize("apply", [True, False], ids=["--apply", "the plan"])
@pytest.mark.parametrize("kind", KINDS)
def test_G18_3_P235_where_claude_is_off_the_path_no_line_names_a_bare_claude(tmp_path, monkeypatch, kind, apply):
    """In a run whose census found claude off the PATH, every line handed runs as printed in that terminal: none
    starts with a bare claude, in --apply and in the plan."""
    home, v, pb, env, settings, before = _kept_world(tmp_path, monkeypatch, kind)
    code, said = _bash(f"{v}/bin/pitboard uninstall" + (" --apply" if apply else ""), env)
    assert "the claude command is not on the PATH" in said, said
    bare = [ln for ln in said.splitlines() if re.match(r"^\s*(cd \S+ && )?claude\s", ln)
            or re.search(r"\brun:?\s+claude\s", ln)]
    assert not bare, said
