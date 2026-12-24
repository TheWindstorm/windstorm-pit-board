"""P171 (G6.3): two more stops end with the person's words as one numbered block, the last thing printed: the line
that deletes the asks and the log, typed with no terminal, and a folder's setup under another config folder.

Seen 2026-12-03 on a stock Linux guest: both were refused (exit 2) in words that are right, with no numbered block."""
import io
import os
import sys

import pytest

import winform as W
from pitboard import leave
from test_g21_4_p23_the_folder_installers_reads import run, world  # noqa: F401
from test_g21_p184_windows_lines_name_python import _nt
from test_g6_3_p20_one_block import block_faults
from told import told

DELETE = ("uninstall", "--apply", "--delete-asks-and-log")


def faults_of(code, said):
    return ([f"exit {code}"] if code != 2 else []) + block_faults(said)


def test_G6_3_P171_the_refused_delete_and_a_folder_under_another_config_folder_end_with_one_block(world, monkeypatch):
    home, lane, close = world
    code, said = run(*DELETE)
    faults = faults_of(code, said)
    items, line = told(said) or ([""], None)
    if not (len(items) == 1 and "Pit Board's uninstall changed nothing" in items[0] and "keep your asks" in items[0]):
        faults.append(f"the block does not say that nothing changed and which step keeps the asks: {items}")
    if not line or "--delete" in line or "uninstall --apply" not in line:
        faults.append(f"the step that keeps the asks is not the block's line: {line!r}")
    a, other = lane("a"), home / "other-claude"
    other.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    for more in ((), ("--apply",)):
        code, text = run("setup", "--folder", str(a), *more)
        faults += faults_of(code, text)
        items, line = told(text) or ([""], None)
        if not (len(items) == 1 and "other-claude" in items[0] and line is None
                and items[0].endswith("There is no step for Pit Board to name.")):
            faults.append(f"the block does not say that no step is known: {items}, {line!r}")
        said += text
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.parametrize("where", ["the default home", "another home", "another home with no copy"])
def test_G6_3_P171_on_windows_the_refused_deletes_step_is_each_shells_own_form(tmp_path, monkeypatch, where):
    """Windows stood in around the call only: Python by its full path, never a bare `pitboard`, and the home named
    where it is not the default one."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    pb = tmp_path / (".pitboard" if where == "the default home" else "other-pb")
    launch = pb / "pitboard" / "launch.py"
    if where == "another home with no copy":
        launch = os.path.join(os.path.dirname(os.path.abspath(leave.__file__)), "launch.py")
    else:
        launch.parent.mkdir(parents=True)
        launch.write_text("# launch\n")
    if where == "the default home":
        monkeypatch.delenv("PITBOARD_HOME", raising=False)
    else:
        monkeypatch.setenv("PITBOARD_HOME", str(pb))
    err = io.StringIO()
    with _nt(monkeypatch):
        assert leave.main(list(DELETE[1:]), stdin=io.StringIO(""), stdout=io.StringIO(), stderr=err) == 2
    line = (told(err.getvalue()) or ([""], None))[1]
    assert line, "no step on lines of its own in the block:\n" + err.getvalue()
    cmds = [[sys.executable, "-I", str(launch), "uninstall", "--apply"]]
    assert line == (W.said(cmds) if where == "the default home" else W.said_for_home(cmds, str(pb), leave.NO_CMD_LINE))
