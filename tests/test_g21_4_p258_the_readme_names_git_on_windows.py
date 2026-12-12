"""P258 (G21.4): on Windows, Claude Code's catalog add clones the catalog with git, and a stock Windows has none. Seen on
a stock Windows 11 seat over ssh, 2026-12-11: `claude plugin marketplace add TheWindstorm/windstorm-pit-stop` exited 1
with "Failed to clone marketplace repository: Command 'git' not found or is in an unsafe location (current directory)",
and the install line after it exited 1, while the README said Pit Board needs Python "and nothing else". Claude Code's
own installer also left its folder off the PATH there and printed the step to add it.

These tests read the README: the install paragraph names Git for Windows on Windows, for the catalog add, as the
person's own install, and the one sentence for a `claude` that is not found after Claude Code's installer; the issue
paragraph's Python line on Windows sets PYTHON_MANAGER_AUTOMATIC_INSTALL to 0 in PowerShell's own form (P260).
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def paragraph(text, start):
    i = text.index(start)
    j = text.find("\n\n", i)
    return text[i:j if j >= 0 else len(text)]


def test_G21_4_P258_the_install_paragraph_names_git_on_windows_for_the_catalog_add():
    p = paragraph(readme(), "It needs Python 3.9 or newer")
    assert "and nothing else" not in p or "On Windows" in p.split("and nothing else", 1)[1], p
    m = re.search(r"On Windows[^.]*Claude Code's catalog add[^.]*\bgit\b[^.]*\.", p)
    assert m, f"no sentence naming git for Claude Code's catalog add on Windows in: {p!r}"
    assert "Git for Windows" in p and "https://git-scm.com" in p, p
    assert "Command 'git' not found" in p, "the README does not quote what the person sees with no git"


def test_G21_4_P258_a_claude_not_found_after_its_own_installer_is_pointed_at_that_installers_path_step():
    p = paragraph(readme(), "It needs Python 3.9 or newer")
    assert re.search(r"If `claude` is not found after Claude Code's own installer, follow the step[^.]*PATH[^.]*\.", p), p


def test_G21_4_P258_the_issue_paragraphs_python_line_on_windows_lets_no_install_manager_install_python():
    p = paragraph(readme(), "Open an issue at")
    assert "`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version` on Windows" in p, p
    assert "`python --version` on Windows" not in p, p
