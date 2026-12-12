"""P259 (G18.3): with python.org's install manager on Windows and no Python installed yet, a python or python3 line
installs a Python by itself, even where the file it names is missing or it names none (seen 2026-12-11 and 2026-12-12 on
Windows 11 seats read clean first). Pit Board's launch.py has no first line naming Python, and the README's Windows
lines for a terminal of your own may name one that is not there (a home elsewhere, or after an uninstall). So each of
those lines sets PYTHON_MANAGER_AUTOMATIC_INSTALL to 0 before Python starts, in its shell's own form: in PowerShell on
the line itself, in Command Prompt by a set line first in the same block. Every other python line in the README's code
blocks is said, in its own sentence before it, to be for Linux and macOS (P269)."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS_SET = "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; "
CMD_SET = "set PYTHON_MANAGER_AUTOMATIC_INSTALL=0"
LAUNCH = re.compile(r"(?:^|[;&|]\s*)(?:python3?|py)(?:\.exe)?(?:\s|$)")


def blocks():
    """Each fenced block of the README: (the text before it back to the block before, its lines)."""
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    out, end = [], 0
    for m in re.finditer(r"^```[^\n]*\n(.*?)^```", text, re.S | re.M):
        out.append((text[end:m.start()], m.group(1).rstrip("\n").split("\n")))
        end = m.end()
    return out


def test_G18_3_P259_every_python_line_in_the_readme_sets_the_install_managers_setting_or_names_linux_and_macos():
    faults, found, ps, cmd = [], 0, 0, 0
    for before, lines in blocks():
        lead = before.rstrip().rsplit("\n\n", 1)[-1]                       # the words just before the block
        for line in lines:
            if not LAUNCH.search(line):
                continue
            found += 1
            if line.startswith(PS_SET) and LAUNCH.match(line[len(PS_SET):]):
                ps += 1
            elif lines[0] == CMD_SET and lead.rstrip().endswith("In Command Prompt:"):
                cmd += 1
            elif not re.search(r"\bfor Linux and macOS\b|\bLinux and macOS only\b", " ".join(before.split()[-80:])):
                faults.append(f"a python line that neither sets the setting nor is said to be for Linux and macOS: "
                              f"{line[:120]!r}")
    assert (ps, cmd) == (5, 5), f"the Windows lines for a terminal of your own: {ps} in PowerShell, {cmd} in Command Prompt"
    assert found >= 11, f"only {found} python lines found in the README's blocks: this check would hold little"
    assert not faults, "\n".join(faults)


def test_G18_3_P259_a_setting_line_in_powershell_form_never_stands_in_a_command_prompt_block():
    for before, lines in blocks():
        if before.rstrip().endswith("In Command Prompt:"):
            assert lines[0] == CMD_SET and not any(PS_SET in l for l in lines), lines
        if before.rstrip().endswith("In PowerShell:"):
            assert not any(l.startswith("set ") for l in lines), lines
