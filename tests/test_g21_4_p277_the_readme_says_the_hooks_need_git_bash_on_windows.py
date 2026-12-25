"""P277 (G21.4): on Windows, Pit Board's hooks are lines for a POSIX shell, which Claude Code runs in Git Bash. Seen
2026-12-13 on a Windows 11 test machine: each of the six hook lines of Pit Board 0.1.5, given to Windows PowerShell 5.1
as written, ends in a parse error, exit 1. Read the same day in Claude Code's hooks documentation, not seen in a
session: a hook line with no shell set runs in Git Bash on Windows, or in PowerShell when Git Bash isn't installed; and
there a failing hook before a tool call can stop that call (P278). The README named Python for the hooks and said
nothing of Git Bash. Seen 2026-12-13 on a stock Windows 11 virtual machine with no Git for Windows (Claude Code 2.1.346,
a stand-in for the model): every hook line of Pit Board 0.1.5 failed there, and the one before CronCreate stopped that
call; so the README says it as seen, no longer by the documentation alone.

From 0.1.7 each hook line runs in Windows PowerShell too (P238), so the hooks no longer need Git Bash, and the README says
that. This test reads its install paragraph: the two shells, and where Git Bash comes from; what 0.1.5 and 0.1.6 did
without it, as it was seen; and that Claude Code's catalog add still needs git, with its one next step.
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
    need = [s for s in sentences(p) if "hooks" in s and "PowerShell" in s and "Git Bash" in s and "Git for Windows" in s]
    if len(need) != 1:
        faults.append("no one sentence says the hooks run in Git Bash, from Git for Windows, or in PowerShell")
    without = [s for s in sentences(p) if s.startswith("Without Git Bash")]
    if len(without) != 1:
        faults.append("no one sentence begins 'Without Git Bash'")
    whole = p[p.index(without[0]):] if without else p
    for words in ("PowerShell: from 0.1.7 they work there", "in 0.1.5 and 0.1.6 each of them failed there",
                  "(seen on Windows 11 with Claude Code 2.1.346)", "recorded no answer"):
        if words not in whole:
            faults.append(f"what happens without Git Bash does not say {words!r}: {whole[:300]!r}")
    step = [s for s in sentences(p) if "https://git-scm.com" in s and "new terminal" in s]
    if len(step) != 1 or "catalog add" not in p[:p.index(step[0])]:
        faults.append("no one sentence names Git for Windows from https://git-scm.com, for the catalog add, and then a new terminal")
    if re.search(r"not on (your|the) PATH[^.]*Git Bash|Git Bash[^.]*not on (your|the) PATH", p):
        faults.append("the paragraph says what Claude Code does with a Git that is not on the PATH, which is not seen")
    assert not faults, "\n".join(faults)
