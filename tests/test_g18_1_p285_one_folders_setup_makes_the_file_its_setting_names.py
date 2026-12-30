"""P285 (c) (G18.1): on Windows, setup for one folder makes the file that the folder's status line setting names.

Seen 2026-12-22 on a Windows 11 machine, in P99's one-folder test: the setting named statusline.cmd in a new Pit Board
home, setup had never made that file, and Git Bash ended 127, "No such file or directory". A second setup would not
have made it either: the home held the launcher's copy and the wrapper, and that was taken for a whole home.

`setup --folder` refuses on Windows before it gets here, because it cannot count the folder's sessions: P389's world
stubs that count. Off Windows, Windows is stood in, as in P217's tests."""
import json
import os
import shutil

import pytest

from pitboard import folder as F, leave, setup as S
from test_g10_5_p191_the_status_line_on_windows import as_windows
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import flat, run, w  # noqa: F401

A = ("--apply",)
MINE = '{"env": {"X": "1"}}'


@pytest.fixture
def win(w, monkeypatch):  # noqa: F811
    """Windows, in a world whose paths are bare words; 8.3 short names stood in by the test that needs them."""
    monkeypatch.setenv("COLUMNS", "400")
    monkeypatch.setattr(S, "python_on_path", lambda: ("yes", "python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    if os.name != "nt":
        ours = str(w.top / "bin" / "claude")                  # the stand-in, by its path: `which` asks Windows itself
        assert os.path.isfile(ours)
        as_windows(monkeypatch)
        monkeypatch.setattr(shutil, "which", lambda name, *a, **k: ours if name == "claude" else None)
        monkeypatch.setattr(S, "CMD_RUNS", True)
        monkeypatch.setattr(S, "short_path", lambda p: None)
    return w


def one(w, *more):  # noqa: F811
    return run("setup", "--folder", w.lane, *more)


def setting(w):  # noqa: F811
    return json.loads((w.lane / ".claude" / "settings.local.json").read_text())["statusLine"]["command"]


def whole(w, pb=None):  # noqa: F811
    """The setting names statusline.cmd by a bare path, and that file is there, as setup --minimal writes it."""
    cmd = (pb or w.pb) / "statusline.cmd"
    assert setting(w) == S.windows_line(str(pb or w.pb)) and setting(w).endswith("/statusline.cmd"), setting(w)
    assert cmd.is_file(), f"the setting names {setting(w)}, and it is not there"
    assert cmd.read_bytes() == S.speaker_text(S.python_word()).encode()


def test_G18_1_P285_one_folders_setup_makes_the_statusline_cmd_its_setting_names(win):
    code, plan = one(win)
    assert code == 0 and not win.pb.exists(), plan
    assert "status line speaker: " in plan and "statusline.cmd" in plan, plan
    code, said = one(win, *A)
    assert code == 0, said
    whole(win)


def test_G18_1_P285_a_home_named_by_its_short_form_once_made_gets_the_file_too(win, monkeypatch):
    """The home's own folder holds a space and is not made yet: the .cmd can be named only once setup makes it (P217)."""
    if os.name == "nt":
        pytest.skip("whether this disk gives short names is its own: the stand-in decides it elsewhere")
    pb = win.top / "pb home"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    short = str(win.top / "PBHOME~1")
    monkeypatch.setattr(S, "short_path", lambda p: short if p == str(pb) else None)
    monkeypatch.setattr(leave, "win_long", lambda p: p.replace("\\", "/").replace(short, str(pb)))
    code, plan = one(win)
    assert code == 0 and flat(S.SPEAKER_LATER) in flat(plan) and not pb.exists(), plan
    code, said = one(win, *A)
    assert code == 0, said
    assert (pb / "statusline.cmd").is_file() and "PBHOME~1/statusline.cmd" in setting(win), (setting(win), said)


@pytest.mark.parametrize("home", ["new", "there"])
def test_G18_1_P285_where_the_file_cannot_be_named_the_plan_and_the_end_say_why(win, monkeypatch, home):
    pb = win.top / "pb o'neil"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    if home == "there":
        assert run("setup", "--minimal", *A)[0] == 0
    (code, plan), (code2, said) = one(win), one(win, *A)
    why = flat(S.no_python_line(S.speaker_word(str(pb))[1]))  # asked now: the home is there, as Windows needs it
    assert (code, code2) == (0, 0), plan + said
    if home == "new":                                         # P217: it is told once setup has made the home
        assert why in flat(plan) or flat(S.SPEAKER_LATER) in flat(plan), plan
    else:
        assert why in flat(plan), plan
    assert why in flat(said), said
    assert not (pb / "statusline.cmd").exists() and "statusline.py" in setting(win)


@pytest.mark.parametrize("again", ["the same folder", "another folder"])
def test_G18_1_P285_a_home_without_the_file_is_not_whole_and_the_next_setup_makes_it(win, again):
    assert one(win, *A)[0] == 0
    whole(win)
    cmd, local = win.pb / "statusline.cmd", win.lane / ".claude" / "settings.local.json"
    cmd.unlink()                                              # as setup left the home before this row
    was, account = local.read_bytes(), win.settings.read_bytes()
    if again == "another folder":
        win.lane = win.top / "work" / "second"
        win.lane.mkdir()
    before = win.tree()
    code, plan = one(win)
    assert code == 0 and "status line speaker: " in plan and win.tree() == before, plan
    assert ("One step is left" in plan) is (again == "the same folder"), plan
    assert "older setup" not in plan and "create: config file" not in plan, plan      # true of this home
    code, said = one(win, *A)
    assert code == 0 and "statusline.cmd" in said, said
    whole(win)
    assert local.read_bytes() == was and win.settings.read_bytes() == account
    code, said = one(win, *A)                                 # nothing is left to do: refused, as before
    assert code == 2 and "already set up here" in said, said


def test_G18_1_P285_a_setup_that_stops_takes_the_file_back_and_uninstall_takes_it_away(win, monkeypatch):
    before = win.tree()
    with monkeypatch.context() as m:
        m.setattr(S, "read_back", lambda *a: False)           # the last step before the end stops
        code, said = one(win, *A)
    after = {p: v for p, v in win.tree().items() if v != before.get(p) and str(win.lane) in p or str(win.pb) in p}
    assert code == 6 and "undone" in said and not after, (said, after)
    assert one(win, *A)[0] == 0 and (win.pb / "statusline.cmd").exists()
    code, said = run("uninstall", "--folder", win.lane, *A)
    assert code == 0 and json.loads((win.lane / ".claude" / "settings.local.json").read_text()) == json.loads(MINE), said
    code, said = run("uninstall", *A)
    assert not (win.pb / "statusline.cmd").exists() and not (win.pb / leave.WRAPPER_WIN).exists(), said


def test_G18_1_P285_control_off_windows_no_such_file_is_planned_or_asked_for(w):  # noqa: F811
    if os.name == "nt":
        pytest.skip("this is what Linux and macOS do")
    code, plan = one(w)
    assert code == 0 and "speaker" not in plan and "statusline.cmd" not in plan, plan
    assert one(w, *A)[0] == 0 and not (w.pb / "statusline.cmd").exists() and F._home_made(str(w.pb))
