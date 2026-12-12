"""P269 (G18.3): the README's by-hand line for a home set up before 0.1.3 is python3 -c with no script, which on Windows,
with python.org's install manager and no Python installed yet, installs a Python by itself. Such a home is on Linux and
macOS only (setup came to Windows in 0.1.6), so the README says in its own sentence that the line is for them, and its
Windows lines for a terminal of your own say what a python line can do there."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def test_G18_3_P269_the_by_hand_line_for_a_home_from_before_0_1_3_says_it_is_for_linux_and_macos():
    text = readme()
    part = text[text.index("**A home set up before 0.1.3**"):]
    said = " ".join(part[:part.index("```")].split())
    assert "Such a home is on Linux and macOS only, since setup came to Windows in 0.1.6, and the line below is for " \
           "them." in said, said
    line = part[part.index("```\n") + 4:].split("\n", 1)[0]
    assert line.startswith("python3 -c "), line
    windows = " ".join(text[text.index("**On Windows, at a terminal of your own**"):].split("\n\n", 1)[0].split())
    assert re.search(r"with python\.org's install manager and no Python installed yet, a `python` or `python3` line "
                     r"installs a Python by itself, even where its file is missing or it names none\.", windows), windows
