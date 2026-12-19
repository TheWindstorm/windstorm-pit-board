"""P277 (G21.4): on Windows, Pit Board's hooks are lines for a POSIX shell, which Claude Code runs in Git Bash. Seen
2026-12-13 on a Windows 11 test machine: each of the six hook lines of Pit Board 0.1.5, given to Windows PowerShell 5.1
as written, ends in a parse error, exit 1. Read the same day in Claude Code's hooks documentation, not seen in a
session: a hook line with no shell set runs in Git Bash on Windows, or in PowerShell when Git Bash isn't installed; and
there a failing hook before a tool call can stop that call (P278). The README named Python for the hooks and said
nothing of Git Bash. Seen 2026-12-13 on a stock Windows 11 virtual machine with no Git for Windows (Claude Code 2.1.346,
a stand-in for the model): every hook line of Pit Board 0.1.5 failed there, and the one before CronCreate stopped that
call; so the README says it as seen, no longer by the documentation alone.

This test reads the README's install paragraph: on Windows the hooks need Git Bash, which comes with Git for Windows;
what happens without it, what was seen kept apart from what Claude Code's documentation says; and the one next step.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install_paragraph():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    i = text.index("It needs Python 3.9 or newer")
    j = text.find("\n\n", i)
    return text[i:j if j >= 0 else len(text)]


def sentences(p):
    return re.split(r"(?<=[.:])\s+(?=[A-Z])", p)


def test_G21_4_P277_the_readme_says_the_hooks_need_git_bash_on_windows_and_what_happens_without_it():
    p = install_paragraph()
    faults = []
    need = [s for s in sentences(p) if "hooks" in s and "POSIX shell" in s and "Git Bash" in s and "Git for Windows" in s]
    if len(need) != 1:
        faults.append("no one sentence says the hooks are for a POSIX shell and run in Git Bash, from Git for Windows")
    without = [s for s in sentences(p) if s.startswith("Without Git Bash")]
    if len(without) != 1:
        faults.append("no one sentence begins 'Without Git Bash'")
    else:
        s = without[0]
        for words in ("PowerShell", "(seen on Windows 11 with Claude Code 2.1.346)", "CronCreate", "ScheduleWakeup",
                      "records no answer"):
            if words not in s:
                faults.append(f"the sentence without Git Bash does not say {words!r}: {s!r}")
    step = [s for s in sentences(p) if "https://git-scm.com" in s and "new Claude Code session" in s]
    if len(step) != 1:
        faults.append("no one sentence names Git for Windows from https://git-scm.com and then a new Claude Code session")
    if re.search(r"not on (your|the) PATH[^.]*Git Bash|Git Bash[^.]*not on (your|the) PATH", p):
        faults.append("the paragraph says what Claude Code does with a Git that is not on the PATH, which is not seen")
    assert not faults, "\n".join(faults)
