"""P292 (G18.3): PowerShell reads [ ] in a path as a pattern, so Pit Board's PowerShell lines never hand it one there.

Seen 2026-12-13 on Windows 11 (PowerShell 5.1): & 'C:\\...\\w[ab]z\\bin\\claude.cmd' plugin ... ran the program in
...\\waz\\bin instead, and ended 0; the same with v[a]z and vaz. pushd 'C:\\...\\w[ab]z'; if ($?) { ... } went to
...\\waz and ran the second command there; with no waz, pushd stayed where it was and if ($?) held the second back.
cd does the same. Push-Location -LiteralPath (and Set-Location -LiteralPath) reached w[ab]z in every case.

So every folder step in PowerShell is Push-Location -LiteralPath (cd: Set-Location -LiteralPath), and a program whose
path holds a [ gets no PowerShell line, said in the maintainer's words. An .exe keeps its Command Prompt and Git Bash
lines; a .cmd or .bat whose path holds a [ gets no line in any shell (P290: Command Prompt runs it), said.
"""
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import leave

ON_WINDOWS = os.name == "nt"
FOLDERS = ["C:\\Users\\a\\proj", "C:\\Users\\a\\w[ab]z", "C:\\Users\\a\\v[a]z", "C:\\Users\\a\\x]y", "C:\\Users\\a\\o'neil [1]"]
PROGRAMS = ["C:\\Users\\a\\.local\\bin\\claude.exe", "C:\\Users\\a\\py[3]\\python.exe",
            "C:\\Users\\a\\AppData\\Roaming\\npm\\claude.cmd", "C:\\Users\\a\\w[ab]z\\npm\\claude.cmd"]
ARGS = ["plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "local"]
# the words, as the row has them (read here, not from the code, so a tree without them fails on what it hands)
NO_LINE_HEAD = "Pit Board has no line for this path:"
NO_PS_LINE = "PowerShell gets no line here: it reads the [ in this path as a pattern, and could start another program."


def ps_quote(word):
    return "'" + word.replace("'", "''") + "'"


def worlds():
    """Every folder step and every program line the builders make: each folder (or none) with each program, alone
    and with the two forms that keep a variable of the window (clear, home)."""
    for where in [None] + FOLDERS:
        for prog in PROGRAMS:
            for extra in ({}, {"clear": "CLAUDE_CONFIG_DIR"}, {"home": "C:\\Users\\a\\pb home"}):
                yield where, prog, extra


def sections(text):
    """{shell label: [lines]} of a handed step, and the lines said under none."""
    out, label = {}, None
    for line in str(text).split("\n"):
        if line.startswith("In ") and line.endswith(":"):
            label = line[3:-1]
            out[label] = []
        elif label and not line.startswith(("Command Prompt", "PowerShell", "Pit Board has no line")):
            out[label].append(line)
        else:
            out.setdefault(None, []).append(line)
    return out


def test_G18_3_P292_every_folder_step_in_powershell_is_literal_and_a_program_with_a_bracket_gets_no_powershell_line():
    faults = []
    for where, prog, extra in worlds():
        cmds = ([["pushd", where]] if where else []) + [[prog] + ARGS]
        text = str(leave._win_steps(cmds, **extra))
        got = sections(text)
        ps = " ".join(got.get("PowerShell", []))
        cmd_file = prog.endswith((".cmd", ".bat"))
        if "[" in prog and cmd_file:                          # no line in any shell, said
            if not text.startswith(NO_LINE_HEAD) or "\n" in text or "pattern" not in text:
                faults.append(f"{prog} in {where}: {text!r}")
            continue
        if "[" in prog:                                       # no PowerShell line, said in the maintainer's words
            if "PowerShell" in got or NO_PS_LINE not in text.split("\n"):
                faults.append(f"{prog} in {where}: a PowerShell line, or the sentence missing: {text!r}")
            if "Git Bash" not in got:
                faults.append(f"{prog} in {where}: the .exe lost its Git Bash line: {text!r}")
            continue
        if "PowerShell" not in got and "In PowerShell:" not in text and not text.startswith("Push-Location"):
            faults.append(f"{prog} in {where}: no PowerShell line: {text!r}")
            continue
        ps = ps or text                                       # one line for every shell is never the case with a folder
        if where and f"Push-Location -LiteralPath {ps_quote(where)}; if ($?) {{" not in ps:
            faults.append(f"{prog} in {where}: the folder step is not Push-Location -LiteralPath: {text!r}")
        if "pushd" in ps or "Set-Location '" in ps or "cd '" in ps:
            faults.append(f"{prog} in {where}: a folder step PowerShell reads as a pattern: {text!r}")
    assert not faults, "\n".join(faults)


def test_G18_3_P292_cd_is_set_location_literal_and_other_shells_keep_their_own_folder_step():
    assert leave._ps_line(["cd", "C:\\a\\w[ab]z"]) == "Set-Location -LiteralPath 'C:\\a\\w[ab]z'"
    assert leave._ps_line(["pushd", "C:\\a\\o'neil"]) == "Push-Location -LiteralPath 'C:\\a\\o''neil'"
    assert leave._cmd_line(["pushd", "C:\\a\\w[ab]z"]) == 'pushd "C:\\a\\w[ab]z"'
    assert leave._bash_line(["pushd", "C:\\a\\w[ab]z"]) == "pushd 'C:\\a\\w[ab]z'"


WRITER = "import os, sys\nopen(sys.argv[1], 'w').write(os.getcwd())\n"


@pytest.mark.skipif(not ON_WINDOWS, reason="PowerShell's patterns, on Windows")
@pytest.mark.parametrize("name,neighbour", [("w[ab]z", "waz"), ("v[a]z", "vaz")])
@pytest.mark.parametrize("shell", ["powershell", "cmd"])
def test_G18_3_P292_on_windows_the_folder_step_typed_as_printed_reaches_the_folder_named_never_its_neighbour(
        tmp_path, name, neighbour, shell):
    """Both folders there: the step, typed as printed, runs its second command in the folder it names, judged by
    the folder the stand-in wrote from."""
    for n in (name, neighbour):
        (tmp_path / n).mkdir()
    writer, said = tmp_path / "writer.py", tmp_path / "where.txt"
    writer.write_text(WRITER)
    text = str(leave._win_steps([["pushd", str(tmp_path / name)], [sys.executable, str(writer), str(said)]]))
    got = sections(text)
    if shell == "powershell":
        line = got["PowerShell"][0]
        argv = [shutil.which("powershell") or shutil.which("pwsh"), "-NoProfile", "-NonInteractive", "-Command", line]
    else:
        line = (got.get("Command Prompt") or got["Command Prompt or Git Bash"])[0]
        # as the P216 test runs a line: /s takes the outer quotes off, so the line goes in one more pair, as a string
        # (an argv list would be quoted by Python's rules, \" inside, which Command Prompt does not read)
        cmd = os.path.join(os.environ["SystemRoot"], "System32", "cmd.exe")
        argv = f'"{cmd}" /d /s /c "{line}"'
    r = subprocess.run(argv, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, cwd=str(tmp_path))
    where = said.read_text() if said.exists() else "(the second command wrote nothing)"
    assert where == str(tmp_path / name), (line, where, r.returncode, r.stdout, r.stderr)
