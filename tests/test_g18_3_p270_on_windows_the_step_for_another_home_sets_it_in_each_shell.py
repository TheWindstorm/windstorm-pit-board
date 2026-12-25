"""P270: on Windows, where an uninstall's step is for a home that is neither the default nor the one PITBOARD_HOME
names, every part of the step is a line in each shell's own form, under that shell's name, so that pasted whole in
that shell the step finishes for that home whatever PITBOARD_HOME the window holds; never a part said only in words.

Seen 2026-12-12 on reading pitboard/leave.py (next_step): the person's block said "set PITBOARD_HOME to <home> first,
in the window you type the line in" in words only, and the lines under it carried no setting. A set PITBOARD_HOME wins
over the home a copy sits in (pitboard/launch.py), so in a window that held another home's PITBOARD_HOME the step as
printed took Pit Board off that other home, not the one it named.
"""
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import leave as L
import winform as W
from claude_list import listed_for_the_account, taken_off_by_claude_code
from test_g21_p184_windows_lines_name_python import _home, _nt, _step
from test_g18_p216_every_line_runs_in_each_windows_shell import LAUNCH, _env, _form_for, _run_in, _shells, forms

WORDS = "in the window you type the line in"


@pytest.fixture
def win(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "leave-py-only"])
@pytest.mark.parametrize("window", ["no PITBOARD_HOME", "another home's PITBOARD_HOME"])
def test_G18_3_P270_the_step_for_another_home_sets_pitboard_home_in_each_shells_own_form(win, monkeypatch, launcher,
                                                                                           window):
    """Windows stood in (os.name nt) around the call only. The default home's step carries no setting, as before; the
    other home's step sets PITBOARD_HOME to that home in PowerShell's, Command Prompt's and Git Bash's own forms, each
    under its name, the window's value put back; nothing of it is said in words."""
    if window != "no PITBOARD_HOME":
        monkeypatch.setenv("PITBOARD_HOME", str(win / "a-third-home"))
    default, other = _home(win / ".pitboard", launcher), _home(win / "other-pb", launcher)
    for h in (default, other):
        with _nt(monkeypatch):
            lines, tell, line = _step(h)
        target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
        cmds = [[sys.executable, "-I", str(target)] + (["uninstall", "--apply"] if launcher else ["--apply"])]
        said = "\n".join(tell)
        assert WORDS not in said and "set PITBOARD_HOME to" not in said, said          # never in words only
        if h == default:
            assert line == W.said(cmds), line
            assert "PITBOARD_HOME" not in line and "PITBOARD_HOME" not in said, said
        else:
            assert line == W.said_for_home(cmds, str(h), L.NO_CMD_LINE), line
            got = forms(line)
            assert list(got) == [W.PS_LABEL, W.CMD_LABEL, W.BASH_LABEL], line            # each shell under its name
            assert said.endswith(line), said                                             # the block hands the line


# P270's cure (ruled 2026-12-13, after a real cmd.exe cut "D:\R&D\pb" at the & and read "D:\R^D\pb" as
# "D:\RD\pb"): the sentence said where a child form cannot carry a character, naming that character.
NO_CMD = {"&": "Command Prompt gets no line here: it would cut the line at the & in this path. Run it in PowerShell, "
               "as above.",
          "^": "Command Prompt gets no line here: it would take out the ^ in this path. Run it in PowerShell, as above.",
          "&^": "Command Prompt gets no line here: it would cut the line at the & and take out the ^ in this path. Run "
                "it in PowerShell, as above."}


@pytest.mark.parametrize("chars", list(NO_CMD), ids=["ampersand", "caret", "both"])
def test_G18_3_P270_a_home_holding_an_ampersand_or_a_caret_gets_no_command_prompt_line_and_the_words_name_it(
        win, monkeypatch, chars):
    """The step for another home whose folder holds & or ^: PowerShell and Git Bash as before, Command Prompt no
    line (its child form would be cut or changed by the window's own cmd), and the sentence names the character."""
    monkeypatch.setenv("PITBOARD_HOME", str(win / "a-third-home"))
    h = _home(win / f"R{chars}D" / "pb", True)
    with _nt(monkeypatch):
        lines, tell, line = _step(h)
    cmds = [[sys.executable, "-I", str(h / "pitboard" / "launch.py"), "uninstall", "--apply"]]
    assert line == W.said_for_home(cmds, str(h), NO_CMD[chars]), line
    assert list(forms(line)) == [W.PS_LABEL, W.BASH_LABEL] and "cmd /c" not in line, line
    assert line.split("\n")[-1] == NO_CMD[chars] and "\n".join(tell).endswith(line), tell


@pytest.mark.parametrize("chars", list(NO_CMD), ids=["ampersand", "caret", "both"])
def test_G18_3_P270_a_step_run_without_a_variable_whose_word_holds_an_ampersand_or_a_caret_gets_no_command_prompt_line(
        chars):
    """P169's child form (cmd /c "set NAME=& ...") has the same quotes inside quotes: a folder holding & or ^ gets
    no Command Prompt line there either. The same words in a plain line (no child) keep their Command Prompt line:
    inside one pair of quotes the window's cmd takes & and ^ as they are."""
    folder = f"C:\\Users\\x\\R{chars}D"
    cmds = [["pushd", folder], ["C:\\Users\\x\\.local\\bin\\claude.exe", "plugin", "uninstall",
                                 "windstorm-pit-board@thewindstorm", "--scope", "project"]]
    got = L.Steps(cmds, clear="CLAUDE_CONFIG_DIR")
    assert got == W.said_without(cmds, "CLAUDE_CONFIG_DIR", NO_CMD[chars]), got
    assert "cmd /c" not in got and got.split("\n")[-1] == NO_CMD[chars], got
    plain = L.Steps(cmds)
    assert plain == W.said(cmds) and (W.CMD_LABEL in plain or W.BOTH_LABEL in plain), plain


@pytest.mark.skipif(os.name == "nt", reason="off Windows only: on Windows the step is the one the tests here read")
def test_G18_3_P270_off_windows_the_step_is_as_it_was(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(home / "a-third-home"))
    h = _home(home / "other-pb", launcher=False)
    lines, tell, line = _step(h)
    assert line.startswith(f"PITBOARD_HOME={h} python3 -I ") and WORDS not in "\n".join(tell)


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the forms are read on "
                    "every system above")
@pytest.mark.parametrize("folder", ["home A", "R&D A"], ids=["plain", "ampersand"])
@pytest.mark.parametrize("shell", ["powershell", "cmd", "bash"])
def test_G18_3_P270_on_windows_each_form_run_in_its_own_shell_takes_off_the_home_it_names(tmp_path, monkeypatch, shell,
                                                                                         folder):
    """Two homes set up for real, each on an account of its own (two homes on one account are one status line chain,
    and uninstall follows a wrapper into the home it leads to: P133). The step is made for home A while this process
    names neither; its form for the shell is run in that shell, in a window of A's account whose PITBOARD_HOME is
    home B. A is taken off, B is still there, and the window's PITBOARD_HOME is B again after the line (PowerShell's
    finally; Command Prompt's child; Git Bash's env). Once more with home A in a folder holding &: PowerShell and Git
    Bash take it off as before; Command Prompt gets the sentence and no line, so nothing is run in it (P270's cure)."""
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    user, user_b = tmp_path / "user", tmp_path / "user B"
    user.mkdir()
    user_b.mkdir()
    a, b = tmp_path / folder / "pb", tmp_path / "home B" / "pb"
    for pb, u in ((a, user), (b, user_b)):
        (u / ".claude").mkdir()
        listed_for_the_account(u / ".claude")          # P63 (c): Pit Board installed, as on the README's road
        r = subprocess.run([sys.executable, "-I", LAUNCH, "setup", "--minimal", "--apply"], env=_env(u, pb),
                           cwd=str(tmp_path), capture_output=True, timeout=120)
        assert r.returncode == 0 and (pb / "pitboard" / "launch.py").is_file(), r.stdout + r.stderr
        taken_off_by_claude_code(u / ".claude")         # so the uninstall below is Pit Board's own part alone
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "a third home"))      # this process names neither A nor B
    lines, tell, line = _step(a)
    assert WORDS not in "\n".join(tell), tell
    if "&" in folder and shell == "cmd":
        got = forms(line)
        assert W.CMD_LABEL not in got and W.BOTH_LABEL not in got and line.split("\n")[-1] == NO_CMD["&"], line
        return
    form = _form_for(shell, forms(line))
    assert form and len(form) == 1, line
    show = {"powershell": "echo \"window: $env:PITBOARD_HOME\"", "cmd": "echo window: %PITBOARD_HOME%",
            "bash": 'echo "window: $PITBOARD_HOME"'}[shell]
    said = _run_in(shell, exe, form + [show], _env(user, b), str(tmp_path))
    assert not a.exists(), said                                             # the home the step names is taken off
    assert (b / "pitboard" / "launch.py").is_file(), said                   # the window's own home is still there
    assert f"window: {b}" in said, said                                     # and the window still names it
