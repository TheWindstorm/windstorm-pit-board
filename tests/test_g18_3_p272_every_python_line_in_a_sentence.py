"""P272 (G18.3, 0.1.6): every python, python3 or py line the README or a SKILL.md file hands a reader, in a code block
or in a sentence, sets PYTHON_MANAGER_AUTOMATIC_INSTALL to 0 first in its shell's own form or is said in its own words
to be for Linux and macOS.

P259's test reads the README's code blocks. This one reads the lines inside sentences: each `...` span outside a code
block that runs python, python3 or py with something after it (a bare `python3` is a name, not a line). Seen
2026-12-12 on a Windows 11 Pro seat read clean first, with python.org's install manager and no runtime: python3
--version, a launch with no script, installed a Python by itself.
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS_SET = "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; "
FILES = ["README.md", os.path.join("skills", "pit-board", "SKILL.md"), os.path.join("skills", "board", "SKILL.md")]
LINE = re.compile(r"(?:python3?|py)(?:\.exe)?\s+\S")
SAID_FOR = re.compile(r"^\s*(?:on|for) Linux and macOS\b")


def spans(text):
    """(the span, the words after it up to the next ; or ) or sentence end) for each `...` outside a code block."""
    prose = re.sub(r"^```[^\n]*\n.*?^```", "", text, flags=re.S | re.M)
    for m in re.finditer(r"`([^`\n]+)`", prose):
        after = re.split(r"[;)]|\.\s", prose[m.end():], maxsplit=1)[0]
        yield m.group(1), after


def test_G18_3_P272_every_python_line_in_a_sentence_sets_the_setting_or_is_said_for_linux_and_macos():
    faults, found = [], 0
    for name in FILES:
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            text = f.read()
        for span, after in spans(text):
            if span.startswith(PS_SET):
                found += LINE.match(span[len(PS_SET):]) is not None
                continue
            if not LINE.match(span):
                continue
            found += 1
            if not SAID_FOR.match(after):
                faults.append(f"{name}: `{span}` neither sets the setting nor is said to be for Linux and macOS "
                              f"(words after it: {after[:80]!r})")
    assert found >= 3, f"only {found} python lines found in sentences: this check would hold little"
    assert not faults, "\n".join(faults)


def test_G18_3_P272_the_issue_paragraphs_python_version_line_is_said_for_linux_and_macos():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    para = next(p for p in text.split("\n\n") if p.startswith("Open an issue at "))
    assert "`python3 --version` on Linux and macOS; `" + PS_SET + "python --version` on Windows, in PowerShell" in para, para
