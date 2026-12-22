"""P311: a folder of Pit Board's that a stopped uninstall keeps is said to be needed by the step below only where the
step handed for its home runs a file in it.

Read 2026-12-15 in release 0.1.6's next changes (leave.py): a run stopped with a home left keeps that home's bin and
pitboard folders, each "left because a line above was not finished: the step below needs it". Where the home's
pitboard folder was gone before the run, no step is handed (nothing of Pit Board's that runs is left), and bin was
still said to be needed by a step that is not there. On Windows the step runs Python on the home's own files by their
full paths and never bin/pitboard, so bin was said to be needed by a step that does not run it.
"""
import os
import shutil
import sys

import pytest

from conftest import IS_ROOT
from pitboard import leave as L
from test_g21_p184_windows_lines_name_python import _home, _nt
from test_g18_3_p306_the_step_for_the_home_pitboard_home_names_names_it import _stopped, _two_homes

NEEDS = "the step below needs it"
LEFT = "Pit Board's, left because a line above was not finished"


def _kept_line(text, folder):
    """The line the run printed for that kept folder of the default home, its words joined."""
    flat = [" ".join(ln.split()) for ln in text.splitlines()]
    said = [ln for ln in flat if f"~/.pitboard/{folder}" in ln and LEFT in ln]
    assert len(said) == 1, text
    return said[0]


POSIX = pytest.mark.skipif(sys.platform == "win32" or IS_ROOT, reason="a folder made read-only by its mode: Linux "
                           "and macOS, not as root")


@POSIX
def test_G18_3_P311_with_no_step_handed_bin_is_never_said_to_be_needed_by_one(tmp_path, monkeypatch):
    """The home's pitboard folder gone before the run: no step is handed, and bin is kept for the true reason alone."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    shutil.rmtree(default / "pitboard")
    code, text = _stopped(monkeypatch, default, [default])
    flat = " ".join(text.split())
    assert code != 0 and "nothing of Pit Board's that runs is left here" in flat, text
    assert "below finish" not in flat and "then run" not in flat, text                 # no step is handed
    line = _kept_line(text, "bin")
    assert NEEDS not in line, line
    assert NEEDS not in flat, text


@POSIX
def test_G18_3_P311_where_the_step_runs_the_launcher_both_folders_are_said_to_be_needed(tmp_path, monkeypatch):
    """The home whole: the step runs bin/pitboard, which runs the pitboard folder's files, so each is needed."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    code, text = _stopped(monkeypatch, default, [default])
    assert code != 0 and "the step below finishes it" in " ".join(text.split()), text
    assert NEEDS in _kept_line(text, "bin") and NEEDS in _kept_line(text, "pitboard"), text


@POSIX
def test_G18_3_P311_where_the_step_runs_leave_py_alone_bin_is_not_said_to_be_needed(tmp_path, monkeypatch):
    """launch.py gone before the run: the step runs the home's leave.py, so the pitboard folder is needed and bin is not."""
    user, default, a = _two_homes(tmp_path, monkeypatch)
    (default / "pitboard" / "launch.py").unlink()
    code, text = _stopped(monkeypatch, default, [default])
    assert code != 0 and "leave.py" in text, text
    assert NEEDS not in _kept_line(text, "bin"), text
    assert NEEDS in _kept_line(text, "pitboard"), text


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "launch-py-gone"])
def test_G18_3_P311_on_windows_the_step_never_runs_bin(tmp_path, monkeypatch, launcher):
    """Windows stood in (os.name nt) around the call only: the step names the home's Python files, never bin/pitboard,
    so what the step runs holds nothing in bin; on Linux and macOS the launcher's step runs bin/pitboard."""
    h = _home(tmp_path / "pb", launcher)
    (h / "bin").mkdir(exist_ok=True)
    (h / "bin" / "pitboard").write_text("#!/bin/sh\n", encoding="utf-8")
    with _nt(monkeypatch):
        runs = L._step_runs(str(h))
    assert runs and not [f for f in runs if f.startswith(os.path.join(str(h), "bin") + os.sep)], runs
    assert os.path.join(str(h), "pitboard", "leave.py") in runs, runs
    if os.name != "nt":
        whole = L._step_runs(str(h))
        assert (os.path.join(str(h), "bin", "pitboard") in whole) == launcher, whole


def test_G18_3_P311_a_home_with_no_leave_py_hands_no_step_and_its_runs_are_none(tmp_path, monkeypatch):
    """No leave.py: nothing runs, so no folder of the home is needed by a step, on every system's form."""
    h = _home(tmp_path / "pb", True)
    (h / "pitboard" / "leave.py").unlink()
    assert L._step_runs(str(h)) == ()
    with _nt(monkeypatch):
        assert L._step_runs(str(h)) == ()
