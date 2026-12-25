"""P319: on Windows, a folder of Pit Board's that a stopped uninstall keeps is said to be needed by the step below only
where that step runs a file in it: there the step runs Python on the home's launch.py and leave.py, else leave.py
alone, and never bin/pitboard, so bin is never said to be needed by it.

Read 2026-12-17 in the join's lines: P311's tests of the real road stop the run with a folder made read-only by its
mode, which stops nothing on Windows, so they are held to Linux and macOS; its reading of the Windows step sets the
system's name by hand, which says nothing of Windows. Here the run is stopped on Windows itself, by a deny in the
home's access list on deleting what is in it. Red on the code before P311's change, where bin was said to be needed.
"""
import os
import subprocess
import sys

import pytest

from conftest import NOT_CLOSED, native
from test_g18_3_p306_the_step_for_the_home_pitboard_home_names_names_it import _stopped, _two_homes
from test_g18_3_p311_a_kept_folder_names_the_step_only_where_the_step_runs_it import LEFT, NEEDS

EVERYONE = "*S-1-1-0"           # by its number: the name differs with the system's language


def _kept_line(text, folder):
    """The line the run printed for that kept folder of the default home, as Windows shows its path."""
    flat = [" ".join(ln.split()) for ln in text.splitlines()]
    said = [ln for ln in flat if native(f"~/.pitboard/{folder}") in ln and LEFT in ln]
    assert len(said) == 1, text
    return said[0]


def _deny(folder):
    subprocess.run(["icacls", str(folder), "/deny", EVERYONE + ":(OI)(CI)(DE,DC)"], check=True, capture_output=True)


def _deny_holds_or_skip(folder):
    """The same deny on a folder of the test's own: where a file in it can be deleted all the same (CI's elevated
    account goes past an access list), nothing would stop the uninstall, and the test is skipped by name."""
    folder.mkdir()
    (folder / "probe").write_text("x")
    _deny(folder)
    try:
        os.remove(folder / "probe")
    except PermissionError:
        return
    else:
        pytest.skip(f"{NOT_CLOSED}: a file under it is deleted")
    finally:
        subprocess.run(["icacls", str(folder), "/remove:d", EVERYONE], check=True, capture_output=True)


def _stopped_by_a_deny(monkeypatch, home):
    """The real uninstall, with deleting denied to everyone in the home and all under it, given back after."""
    _deny(home)
    try:
        return _stopped(monkeypatch, home, [])
    finally:
        subprocess.run(["icacls", str(home), "/remove:d", EVERYONE], check=True, capture_output=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own access list and Windows' own step")
@pytest.mark.parametrize("whole", [True, False], ids=["home-whole", "launch-py-gone"])
def test_G18_3_P319_on_windows_a_stopped_run_never_says_the_step_needs_bin(tmp_path, monkeypatch, whole):
    _deny_holds_or_skip(tmp_path / "deny-probe")
    user, default, a = _two_homes(tmp_path, monkeypatch)
    if not whole:
        (default / "pitboard" / "launch.py").unlink()
    code, text = _stopped_by_a_deny(monkeypatch, default)
    assert code != 0 and "Pit Board is off this computer" not in text, text
    assert os.path.join("pitboard", "launch.py" if whole else "leave.py") in text, text     # the step handed
    assert NEEDS in _kept_line(text, "pitboard"), text
    assert NEEDS not in _kept_line(text, "bin"), text
