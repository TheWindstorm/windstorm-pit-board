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


CMD_SET = "set PYTHON_MANAGER_AUTOMATIC_INSTALL=0"
BLOCK_LINE = re.compile(r"(?:^|[;&|]\s*)(?:python3?|py)(?:\.exe)?(?:\s|$)")


def skill_files(root):
    """Every SKILL.md under skills/, so that a skill added later is read too."""
    base = os.path.join(root, "skills")
    return sorted(os.path.join("skills", d, "SKILL.md") for d in os.listdir(base)
                  if os.path.isfile(os.path.join(base, d, "SKILL.md")))


def block_faults(name, text):
    """The python lines in text's code blocks that neither set the setting in their shell's own form nor are said, in
    the words before the block, to be for Linux and macOS: P259's reading of the README, here for a SKILL.md."""
    faults, end = [], 0
    for m in re.finditer(r"^```[^\n]*\n(.*?)^```", text, re.S | re.M):
        before, lines = text[end:m.start()], m.group(1).rstrip("\n").split("\n")
        end = m.end()
        for line in lines:
            if not BLOCK_LINE.search(line):
                continue
            if line.startswith(PS_SET) and BLOCK_LINE.match(line[len(PS_SET):]):
                continue
            if lines[0] == CMD_SET and before.rstrip().endswith("In Command Prompt:"):
                continue
            if re.search(r"\bfor Linux and macOS\b|\bLinux and macOS only\b", " ".join(before.split()[-80:])):
                continue
            faults.append(f"{name}: a python line in a code block that neither sets the setting nor is said to be "
                          f"for Linux and macOS: {line[:120]!r}")
    return faults


def test_G18_3_P272_every_python_line_in_a_skill_files_code_blocks_sets_the_setting_or_is_said_for_linux_and_macos():
    names = skill_files(ROOT)
    assert len(names) >= 2, f"only {names} found: this check would hold little"
    faults = []
    for name in names:
        with open(os.path.join(ROOT, name), encoding="utf-8") as f:
            faults += block_faults(name, f.read())
    assert not faults, "\n".join(faults)


def test_G18_3_P272_the_code_block_reading_finds_a_bare_python_line_in_a_skill_file(tmp_path):
    (tmp_path / "skills" / "planted").mkdir(parents=True)
    (tmp_path / "skills" / "planted" / "SKILL.md").write_text(
        "Run this:\n\n```\npython3 ~/.pitboard/pitboard/launch.py board\n```\n\nOn Linux:\n\n```\nls\n```\n"
        "In PowerShell:\n\n```\n" + PS_SET + "python launch.py board\n```\n", encoding="utf-8")
    names = skill_files(str(tmp_path))
    assert names == [os.path.join("skills", "planted", "SKILL.md")], names
    said = block_faults(names[0], (tmp_path / names[0]).read_text(encoding="utf-8"))
    assert len(said) == 1 and "python3 ~/.pitboard/pitboard/launch.py board" in said[0], said
