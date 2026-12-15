"""P295 (G7.7): from PowerShell, `pitboard add ...` recorded nothing and said nothing (seen 2026-12-14 on a Windows 11
test machine on 0.1.5: no output, $? True, nothing written, and Windows opened its "Pick an app" box). bin/pitboard is
an sh script with no extension, which PowerShell hands to Windows to open, not to run; an ask the model believed
recorded was recorded nowhere.

The road (ruled 2026-12-14): no .ps1 (a stock Windows 11 refuses to run one) and no .cmd (Command Prompt reads an
ask's words). On Windows the SessionStart reminder hands the model PowerShell's line for Python by its full path on
Pit Board's launch.py (P200's form, P184's road), in place of `pitboard` there; the skill says `pitboard` runs only in
Git Bash and points to that line. On every system the skill says that `pitboard add` prints the ask's ID, and that no
ID printed means nothing was recorded.

A bare name run the way PowerShell runs it cannot be tried on Linux: the suite holds the words and the line, the
Windows leg runs that line in Windows PowerShell, and the proof of the fault's end is a walk on a Windows desktop.
"""
import json
import os
import subprocess
import sys
import types
from datetime import datetime, timezone

import pytest

from pitboard import hooks, leave, render, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ON_WINDOWS = sys.platform == "win32"
PS = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
NO_ID = "`pitboard add` prints the ask's ID. No ID printed means nothing was recorded: ask in the chat as usual."
WIN_SKILL = ("On Windows, `pitboard` runs only in Git Bash (your Bash tool). In PowerShell, use the line Pit Board's "
             "note at the session's start gives in its place.")
LINE = "& 'C:\\Program Files\\Python313\\python.exe' -I 'C:\\Users\\you\\.pitboard\\pitboard\\launch.py'"


def skill():
    with open(os.path.join(ROOT, "skills", "pit-board", "SKILL.md"), encoding="utf-8") as f:
        return f.read()


def reminder(**kw):
    return render.reminder_text("k", "Lane", "m", [], timezone.utc, datetime(2026, 12, 14, tzinfo=timezone.utc),
                                cfg={"operator_name": "Dana"}, **kw)


def test_G7_7_P295_the_skill_says_what_no_id_means_and_where_pitboard_runs_on_windows():
    text = skill()
    assert NO_ID in text and WIN_SKILL in text


def test_G7_7_P295_on_windows_the_reminder_hands_powershells_line_in_place_of_pitboard():
    told = reminder(win_line=LINE)
    assert ("On Windows `pitboard` runs only in Git Bash (your Bash tool). In PowerShell it records nothing: there, "
            "in place of `pitboard`, type " + LINE) in told.splitlines()
    assert "Windows" not in reminder() and "Windows" not in reminder(win_line=None)


def test_G7_7_P295_the_hooks_line_is_powershells_for_python_on_the_homes_launch_py_and_none_off_windows(
        tmp_path, monkeypatch):
    home = tmp_path / "pb"
    (home / "pitboard").mkdir(parents=True)
    (home / "pitboard" / "launch.py").write_text("")
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    if not ON_WINDOWS:
        assert hooks._win_line() is None
    monkeypatch.setattr(hooks, "os", types.SimpleNamespace(name="nt"))       # the system's name, for this call only
    line = hooks._win_line()
    monkeypatch.undo()
    want = [sys.executable, "-I", os.path.abspath(str(home / "pitboard" / "launch.py"))]
    assert line == leave._ps_line(want)


def test_G7_7_P295_the_session_start_reminder_carries_the_line(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setattr(hooks, "_win_line", lambda: LINE)
    text, _ = hooks._reminder("k", "Lane", store.config())
    assert "type " + LINE in text


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
def test_G7_7_P295_on_windows_the_reminders_line_records_the_ask_in_windows_powershell(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    line = hooks._win_line()
    assert line
    env = dict(os.environ, PITBOARD_HOME=str(tmp_path / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC",
               PITBOARD_WORDS_WHOLE="")                     # PowerShell's road: no sh launcher before Python

    env.pop("PITBOARD_LANE", None)

    def ps(words):
        path = tmp_path / "typed.ps1"                       # as typed: a file UTF-8 with a BOM, which 5.1 reads so
        path.write_bytes(b"\xef\xbb\xbf" + (words if "\n" in words else f"{line} {words}").replace(
            "\n", "\r\n").encode("utf-8"))
        r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)],
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        assert r.returncode == 0, (words, r.stdout, r.stderr)
        return r.stdout

    form = leave.ps_words(line, ["add", "--lane", "api", "--kind", "hand"],    # P295 (c): the note's form, its words
                          [("title", "Log in"), ("yours", "login"), ("step", "/login")])   # on standard input
    assert ps(form).startswith("A1 recorded")
    asks = json.loads(ps("list --all --lane api --json"))["asks"]
    assert [(a["ask"], a["title"], a["steps"]) for a in asks] == [("A1", "Log in", ["/login"])]
