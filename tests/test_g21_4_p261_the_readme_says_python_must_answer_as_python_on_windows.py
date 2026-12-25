"""P261 (G21.4): on Windows, Pit Board's hooks and `pitboard` start Python as python3 or python on the PATH (to 0.1.6
never as py; from 0.1.7 as py -3 too, P262). python.org's installer, by its Install Now with its defaults, leaves "Add python.exe to PATH" unticked and puts only
py on the PATH; python and python3 are then the Microsoft Store's stand-in. Seen in a Windows 11 Pro desktop logon,
2026-12-12, python.org 3.14.11: the stand-in answered "Python was not found" (9009), a hook line as hooks.json writes it
and bin/pitboard, run by Git Bash, exited 49 with that line, while the README said Pit Board needs Python "and nothing
else". The same installer run again showed Modify Setup > Modify > Optional Features > Next > Advanced Options, where
"Add Python to environment variables" put python.exe on the PATH ahead of the Store's alias, and the hook line then
exited 0.

These tests read the README: the install paragraph says the hooks and `pitboard` need python3 or python on the PATH
(from 0.1.7 or py -3), names the installer's box and that Install Now leaves it off, quotes the stand-in's words, and gives
the installer's Modify road in the words its screens show; the lines for a terminal of the person's own say how to find
the real python.exe's full path with py -0p, and every py -0p in the README sets PYTHON_MANAGER_AUTOMATIC_INSTALL to 0
in the same line, in PowerShell's form.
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


def test_G21_4_P261_the_install_paragraph_says_python_must_answer_as_python_on_windows_and_names_the_box():
    p = paragraph(readme(), "It needs Python 3.9 or newer")
    m = re.search(r"On Windows, Pit Board's hooks and `pitboard` start Python as `python3`, `python` or `py` on your "
                  r"PATH, the first of the three that runs \(`py` is asked for a Python 3\)\.", p)
    assert m, f"no sentence saying which Pythons the hooks and pitboard try on the PATH, in: {p!r}"      # P262: py too
    assert '"Add python.exe to PATH"' in p, p
    assert "Install Now leaves it off" in p, p
    assert '"Python was not found"' in p, "the README does not quote what the Store's stand-in says"


def test_G21_4_P261_the_install_paragraph_gives_the_installers_modify_road_in_its_screens_words():
    p = paragraph(readme(), "It needs Python 3.9 or newer")
    road = re.search(r"run the same installer again[^.]*Modify[^.]*Next[^.]*"
                     r"\"Add Python to environment variables\"[^.]*Install\b[^.]*\.", p)
    assert road, f"no Modify road for a Python installed without the box, in: {p!r}"


def test_G21_4_P261_the_terminal_lines_say_how_to_find_the_real_python_exe_with_the_variable_set():
    p = paragraph(readme(), "**On Windows, at a terminal of your own**")
    assert "`$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; py -0p`" in p, p
    for m in re.finditer(r"py -0p", readme()):
        line = readme()[readme().rfind("`", 0, m.start()):m.end()]
        assert "PYTHON_MANAGER_AUTOMATIC_INSTALL" in line, f"a py -0p with no variable set before it: {line!r}"
