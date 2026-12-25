"""P356 (G21.1): most people who come to a plugin from a talk or a podcast use Windows, and the first thing they need is
whether it works there. The README says it in one plain line near its top, above the install part: what works in the
released version, what it needs, and what may not show. It names no day and no version to come."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def faults(text):
    lines = text.split("\n")
    at = [n for n, ln in enumerate(lines) if ln.startswith("**On Windows:**")]
    if len(at) != 1:
        return ["not one line begins **On Windows:**"]
    line, out = lines[at[0]], []
    if at[0] >= 25:
        out.append("it is not in the first 25 lines")
    install = [n for n, ln in enumerate(lines) if re.match(r"#+ Install", ln)]
    if not install or at[0] > install[0]:
        out.append("it is not above the install part")
    for need in ("Windows 10", "Windows 11", "Python 3.9", "Git for Windows", "Pit Board: not read this time", "records nothing"):
        if need not in line:
            out.append(f"it does not say: {need}")
    released = re.search(r"\*\*Status: ([0-9.]+), released", text)
    for v in re.findall(r"\b[0-9]+\.[0-9]+\.[0-9]+\b", line):
        if not released or [int(x) for x in v.split(".")] > [int(x) for x in released.group(1).split(".")]:
            out.append(f"it names a version that is not released: {v}")
    if re.search(r"\b20[0-9]{2}-[0-9]{2}|\bsoon\b|\bplanned\b", line):
        out.append("it names a day, or what is still to come")
    return out


def test_G21_1_P356_the_first_screen_says_what_works_on_windows_today():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        assert faults(f.read()) == []


def test_G21_1_P356_the_check_finds_each_fault():
    good = ("# X\n> **Status: 0.1.6, released 2026-12-22.**\n**On Windows:** Windows 10 and Windows 11, Python 3.9, Git for Windows, "
            "`Pit Board: not read this time`, records nothing\n## Install and update\n")
    assert faults(good) == []
    line = good.split("\n")[2]
    for bad, said in ((good.replace(line, ""), "not one line"), (good + line, "not one line"), (good.replace("# X", "# X" + "\n" * 25), "25 lines"),
                      ("## Install\n" + good, "above the install"), (good.replace("Git for Windows", "Git"), "does not say"),
                      (good.replace("records nothing", "records nothing; 0.1.7 does"), "not released"),
                      (good.replace("records nothing", "records nothing until 2027-01"), "a day")):
        assert any(said in f for f in faults(bad)), (said, faults(bad))
