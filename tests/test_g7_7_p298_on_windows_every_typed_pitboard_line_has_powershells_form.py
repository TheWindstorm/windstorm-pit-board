"""P298 (G7.7): on Windows, a line Pit Board prints for someone to type that hands a bare `pitboard` alone records
nothing in PowerShell (P295's fault: Windows' app picker, and the console waits on it, P300). Every such line, in the
next steps after add, in the board's and show's cut lines, in a refusal's way on and in the hooks' lines, comes with
PowerShell's line in place of `pitboard` (P295's form: Python by its full path on the home's launch.py), once, at the
end of what is printed. One road for all of it (leave.ps_beside, through cli._emit and hooks._context), so no line is
left out; off Windows every message is as it was, byte for byte.

The Windows leg types each such line in Windows PowerShell (and in PowerShell 7 where the runner has it), with
`pitboard` replaced by that line, and reads it back as on Linux.
"""
import io
import json
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import cli, hooks, leave, store

ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
KEY = "api"
LINE = "& 'C:\\Program Files\\Python313\\python.exe' -I 'C:\\Users\\you\\.pitboard\\pitboard\\launch.py'"
SAID = ("On Windows `pitboard` runs only in Git Bash. In PowerShell it records nothing: there, in place of `pitboard`, "
        "type " + LINE)


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "UTC")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("PITBOARD_LANE", raising=False)
    return tmp_path


def windows(monkeypatch):
    """Windows, for Pit Board's one check of it, and the line it hands; nothing else of the system changes."""
    monkeypatch.setattr(leave, "_windows", lambda: True)
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: LINE)


def run(*words, as_json=False):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(words) + (["--json"] if as_json else []), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def add_without_stops():
    return run("add", "--lane", KEY, "--kind", "hand", "--title", "Log in", "--step", "/login")


def test_G7_7_P298_off_windows_every_message_is_as_it_was(pb):
    code, out, err = add_without_stops()
    assert code == 0 and "pitboard update A1 --lane api" in out
    assert "PowerShell" not in out + err
    assert leave.ps_beside("run pitboard show A1 --lane api\n", str(pb / "pb")) == "run pitboard show A1 --lane api\n"


def test_G7_7_P298_on_windows_add_ends_with_powershells_line_once(pb, monkeypatch):
    windows(monkeypatch)
    code, out, _ = add_without_stops()
    assert code == 0 and "pitboard update A1 --lane api" in out
    assert out.rstrip("\n").split("\n")[-1] == SAID and out.count(LINE) == 1


def test_G7_7_P298_on_windows_the_json_message_carries_it_too(pb, monkeypatch):
    windows(monkeypatch)
    code, out, _ = run("add", "--lane", KEY, "--kind", "hand", "--title", "Log in", "--step", "/login", as_json=True)
    assert code == 0 and json.loads(out)["message"].endswith("\n" + SAID)


def test_G7_7_P298_on_windows_a_refusals_way_on_carries_it(pb, monkeypatch):
    windows(monkeypatch)
    code, out, err = run("add", "--title", "No lane", "--suggested", "yes")
    assert code != 0 and "`pitboard lanes`" in err
    assert err.rstrip("\n").split("\n")[-1] == SAID


def test_G7_7_P298_on_windows_show_and_the_board_carry_it_when_they_name_pitboard(pb, monkeypatch):
    add_without_stops()
    windows(monkeypatch)
    for words in (("board", "--lane", KEY, "--plain"), ("show", "A1", "--lane", KEY), ("list", "--lane", KEY)):
        code, out, _ = run(*words)
        assert code == 0, words
        assert (out.rstrip("\n").split("\n")[-1] == SAID) == bool(leave.TYPED.search(out.replace(SAID, ""))), words
        assert out.count(LINE) <= 1, words


def test_G7_7_P298_a_path_a_lane_key_or_a_program_label_is_not_a_typed_line(monkeypatch):
    windows(monkeypatch)
    for text in ("C:/Users/you/.pitboard/bin/pitboard add", "lane windstorm-pitboard show", "pitboard: no such ask",
                 "Pit Board shows it"):
        assert leave.ps_beside(text, "h") == text, text
    assert leave.ps_beside("`pitboard show A1`", "h") == "`pitboard show A1`\n" + SAID


def test_G7_7_P298_the_hooks_lines_carry_it_and_the_note_has_it_once(pb, monkeypatch):
    windows(monkeypatch)
    said = hooks._context("UserPromptSubmit", ["To record it, run:", "pitboard answer <ID> --by operator --answer x"])
    assert said["hookSpecificOutput"]["additionalContext"].endswith("\n" + SAID)
    note = "Rules: ... in place of `pitboard`, type " + LINE + "\n`pitboard add`"
    said = hooks._context("SessionStart", [note])
    assert said["hookSpecificOutput"]["additionalContext"] == note


def test_G7_7_P298_the_note_and_the_cli_hand_the_same_line(pb, monkeypatch):
    want = leave.ps_pitboard(store.home())
    monkeypatch.setattr(hooks, "os", type("nt", (), {"name": "nt"}))          # the system's name, for this call only
    note_line = hooks._win_line()
    monkeypatch.undo()
    assert note_line == want


# The Windows leg: each typed line, in PowerShell, as on Linux.

def shells():
    found = [PS51] if os.path.isfile(PS51) else []
    pwsh = shutil.which("pwsh")
    return found + ([pwsh] if pwsh else [])


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G7_7_P298_on_windows_each_typed_line_runs_in_powershell_as_on_linux(pb, shell):
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", NO_COLOR="1")
    env.pop("PITBOARD_LANE", None)
    line = leave.ps_pitboard(str(pb / "pb"))

    def ps(words):
        r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", f"{line} {words}"],
                           capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        return r.returncode, r.stdout + r.stderr

    code, out = ps("add --lane api --kind hand --title 'Log in' --step '/login'")
    assert code == 0 and out.startswith("A1 recorded"), out
    assert out.rstrip("\n").split("\n")[-1].endswith("type " + line), out
    typed = [s.strip() for s in out.split("\n") if s.strip().startswith("pitboard update ")]
    assert typed, out
    for t in typed:
        code, said = ps(t.replace("pitboard", "", 1).replace('"WORDS"', "'the deploy'").replace("WORDS", "x"))
        assert code == 0, (t, said)
    code, out = ps("show A1 --lane api")
    assert code == 0 and "Log in" in out, out


QUOTES = [("say \"hi\"", "'say \"hi\"'"), ("a\\\"b", "'a\\\"b'"), ("ends with a backslash\\", "'ends with a backslash\\'"),
          ("", "''")]


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
@pytest.mark.parametrize("words,typed", QUOTES)
def test_G7_7_P298_on_windows_words_typed_on_the_printed_line_arrive_whole_or_are_refused_loudly(pb, shell, words,
                                                                                                    typed):
    """The maintainer's test of 2026-12-14: a double quote, a backslash before one, a trailing backslash and an empty
    value, typed in single quotes on PowerShell's line, are stored byte for byte, or refused with a code that is not 0
    and nothing recorded. Never stored changed with exit 0 (Windows PowerShell 5.1 drops double quotes on the way to
    a native program: P300's reading)."""
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", NO_COLOR="1")
    env.pop("PITBOARD_LANE", None)
    line = leave.ps_pitboard(str(pb / "pb"))

    def ps(rest):
        return subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", f"{line} {rest}"],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)

    r = ps(f"add --lane api --title 'Merge now' --suggested {typed}" if words == "" else
           f"add --lane api --title {typed} --suggested yes")
    asks = json.loads(ps("list --all --lane api --json").stdout or '{"asks": []}')["asks"]
    if r.returncode == 0:
        got = asks[0]["suggested"] if words == "" else asks[0]["title"]
        assert len(asks) == 1 and got == words, (shell, typed, got, r.stdout)
    else:
        assert asks == [], (shell, typed, r.stdout, r.stderr)
