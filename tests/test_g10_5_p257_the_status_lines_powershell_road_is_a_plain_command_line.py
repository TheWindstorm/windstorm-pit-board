"""P257 (G10.5): on Windows with no Git Bash, the status line's PowerShell road runs the person's own status line
command as Claude Code runs it, and Pit Board adds nothing to that line that decodes text: no iex, no base64, no
-EncodedCommand. Stock Microsoft Defender judges such command lines by their content (a powershell -c iex of
base64-decoded text was blocked as Trojan:Win32/Commando.B!ml on a stock Windows seat, 2026-12-11), so a line of that
shape could stop the status line at launch with no words of Pit Board's own. The person's own text is passed as they
wrote it, with only the placeholder rewrite; it is theirs, and may hold anything.

The test builds the line on every system, for several of a person's commands, with and without
CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY, and reads that it is exactly the plain line and that nothing Pit Board
adds holds a decoding word.
"""
import re

import pytest

from pitboard import winline

PS = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
OWN = [
    "C:/Users/you/status.ps1",
    'Write-Output ("own line " + $PSVersionTable.PSVersion.ToString())',
    "& 'C:/Program Files/My Tools/line.ps1' ${CLAUDE_PROJECT_DIR}",
    'node "C:/Users/you/o\'neil/line.js" --plugin ${CLAUDE_PLUGIN_ROOT} --data ${CLAUDE_PLUGIN_DATA}',
    "iex (Get-Content C:/Users/you/line.txt -Raw)",              # the person's own iex is theirs, passed as written
]
DECODING = re.compile(r"(?i)encodedcommand|frombase64string|\biex\b|invoke-expression|-e(nc)?\s")


def placeholders(command):
    return re.sub(r"\$\{(CLAUDE_PROJECT_DIR|CLAUDE_PLUGIN_ROOT|CLAUDE_PLUGIN_DATA)\}", r"${env:\1}", command)


@pytest.mark.parametrize("respect", [False, True], ids=["bypass", "respect-policy"])
@pytest.mark.parametrize("own", OWN, ids=[f"own{i}" for i in range(len(OWN))])
def test_G10_5_P257_the_status_lines_powershell_road_is_a_plain_command_line(own, respect):
    env = {"CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY": "1"} if respect else {}
    argv = winline.own_argv(own, bash=None, powershell=PS, environ=env)
    policy = [] if respect else ["-ExecutionPolicy", "Bypass"]
    assert argv == [PS, "-NoProfile", "-NonInteractive"] + policy + ["-Command", placeholders(own) + winline.PS_EXIT_LINE]
    added = argv[:-1] + [winline.PS_EXIT_LINE]                 # what Pit Board adds: every word but the person's text
    assert not [w for w in added if DECODING.search(w)], added
    assert argv[-1].startswith(placeholders(own)), "the person's text is not passed first and whole"
