"""P271 (G18.3, 0.1.7): on Windows a person may write the status line setting from ~, as on Linux and macOS.

Claude Code runs "~/.pitboard/statusline.cmd" there (seen on Windows 10 with Git Bash, Claude Code 2.1.355), so a
setting of that form still runs Pit Board's wrapper. Before, uninstall read it as not about Pit Board: it said nothing
of it, took the wrapper away, and the setting was left naming a file that was gone.

These run on every system with Windows stood in; the Windows leg runs them as they are.
"""
import json
import os

import pytest

from claude_list import taken_off_by_claude_code
from pitboard import leave, setup as S
from test_g10_5_p191_the_status_line_on_windows import as_windows, run, setting
from test_g10_5_p217_on_windows_a_status_line_with_no_python_says_so import user

OURS = ["~/.pitboard/statusline.cmd", " ~/.pitboard/statusline.cmd ", "~/.PitBoard/StatusLine.CMD"]
CHANGED = ["~/.pitboard/statusline.cmd --mine", "~\\.pitboard\\statusline.cmd", "~\\.PITBOARD/statusline.cmd --mine",
           '"~/.pitboard/statusline.cmd"', "python -I ~/.pitboard/statusline.py", "echo a && ~/.pitboard/statusline.cmd"]
OTHER = ["~/statusline.cmd", "~/.pitboard/mine.cmd", "echo ~", "~"]
UNSURE = ["~/.pitboard2/statusline.cmd", "~other/.pitboard/statusline.cmd"]      # P371: in a folder that is not there


@pytest.fixture
def windows(tmp_path, monkeypatch):
    """A made home set up as on Windows, with its settings file's path and its wrapper's."""
    home = user(tmp_path, monkeypatch, "pbplain")
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", True)
        assert run("setup", "--minimal", "--apply")[0] == 0
        assert leave.win_cmd(setting(home))
        yield home


def leaves(home):
    """The person's road: Claude Code took the plugin off, then uninstall runs."""
    taken_off_by_claude_code(home / ".claude")
    return run("uninstall", "--apply")


def put(home, command):
    p = home / ".claude" / "settings.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    d["statusLine"]["command"] = command
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def test_G18_3_P271_a_setting_from_the_home_sign_is_read_as_on_linux(windows):
    w = str(windows / ".pitboard" / "statusline.py")
    got = {c: leave.setting_kind(c, w) for c in OURS + CHANGED + OTHER + UNSURE}
    assert got == {**dict.fromkeys(OURS, "ours"), **dict.fromkeys(CHANGED, "changed"),
                   **dict.fromkeys(OTHER, "other"), **dict.fromkeys(UNSURE, "unsure")}, got
    apart = str(windows.parent / "apart" / "statusline.py")         # a home that is not under the person's: no ~ names it
    # P371: ~/.pitboard is not there in this world, so a statusline.cmd in it is nobody's for sure
    assert {leave.setting_kind(c, apart) for c in OURS + CHANGED} == {"other", "unsure"}
    assert leave.setting_kind("python -I ~/.pitboard/statusline.py", apart) == "other"


def test_G18_3_P271_a_home_in_the_other_case_or_in_windows_short_form_is_the_same_home(windows, monkeypatch):
    h = str(windows)
    monkeypatch.setattr(leave, "win_long", lambda p: p.replace("PBPLAI~1", "pbplain"))
    short = h.replace("pbplain", "PBPLAI~1")
    for home, under in ((h, short), (short, h), (h.upper(), h)):
        w = os.path.join(under, ".pitboard", "statusline.py")
        assert leave.setting_kind(OURS[0], w, home) == "ours", (home, under)
        assert leave.setting_kind(CHANGED[0], w, home) == "changed", (home, under)


@pytest.mark.parametrize("command", CHANGED, ids=["more-words", "backslash", "both-signs", "quoted", "python", "two"])
def test_G18_3_P271_uninstall_keeps_and_names_the_persons_change_and_the_wrapper_it_runs(windows, command):
    put(windows, command)
    code, out, err = leaves(windows)
    said = out + err
    assert code != 0 and "in a form setup did not write, so you changed it" in " ".join(said.split()), said
    assert setting(windows) == command
    for name in ("statusline.cmd", "statusline.py"):
        assert os.path.isfile(windows / ".pitboard" / name), (name, said)


def test_G18_3_P271_uninstall_puts_the_persons_own_line_back_over_the_plain_form(windows):
    put(windows, OURS[0])
    code, out, err = leaves(windows)
    assert code == 0, out + err
    assert setting(windows) == "echo mine"
    assert not os.path.lexists(windows / ".pitboard" / "statusline.cmd")


def test_G18_3_P271_setup_run_again_leaves_the_plain_form_as_it_is(windows):
    put(windows, OURS[0])
    code, out, err = run("setup", "--minimal", "--apply")
    assert code == 0 and "already points at the wrapper" in " ".join(out.split()), out + err
    assert setting(windows) == OURS[0]
