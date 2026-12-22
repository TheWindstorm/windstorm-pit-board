"""P300 (G7.7): on Windows, a bare `pitboard` typed in PowerShell (bin on PATH) opened Windows' "choose an app" window
and the console waited on it, nothing recorded and $? True (seen 2026-12-14 on a Windows 11 test machine at 0bce672).
PowerShell picks a pitboard.ps1 before the file with no extension beside it, so bin/pitboard.ps1 stands there. It
never runs Python (Windows PowerShell 5.1 drops an ask's double quotes on the way to a native program): where the
policy lets it run it prints one stop line, never the words typed, and exits with a code that is not 0. Under the
default policy PowerShell's own loud stop stands (read on a Windows desktop, not here: a GitHub runner is not set as
Windows comes). It stands in the plugin's bin, the folder that was on PATH; a home's copy never carries it.
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

from pitboard import launch, leave, stablecopy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHIM = os.path.join(ROOT, "bin", "pitboard.ps1")
ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
STOP = "Pit Board: `pitboard` does not run in PowerShell, and nothing was recorded."


def code_lines():
    with open(SHIM, encoding="utf-8") as f:
        return [s.strip() for s in f.read().split("\n") if s.strip() and not s.strip().startswith("#")]


def test_G7_7_P300_the_shim_stands_beside_the_launcher_and_never_runs_python():
    lines = code_lines()
    text = re.sub(r'"[^"]*"', '""', "\n".join(lines))                     # what it runs, its words aside
    assert os.path.isfile(os.path.join(ROOT, "bin", "pitboard"))
    assert not re.search(r"\$args|\$input|Start-Process|Invoke-Expression|\biex\b|&\s|\.exe|python", text, re.I), text
    assert lines[-1] == "exit 2"


def test_G7_7_P300_it_stands_in_the_plugins_bin_only_never_in_a_home():
    """The fault was the plugin's bin on PATH. A home's bin is never put on PATH by Pit Board, and a copy already
    released (0.1.3 on) takes a name in a home it does not know for the person's: its setup refuses that home and its
    uninstall leaves the name behind (P120). So the stable copy does not carry the shim."""
    assert os.path.join("bin", "pitboard.ps1") not in [rel for rel, _ in stablecopy.FILES]
    for own in (launch.OWN_IN["bin"], leave.OWN_NAMES["bin"]):
        assert not own.fullmatch("pitboard.ps1")


def test_G7_7_P300_the_readme_part_the_stop_line_names_is_there():
    """The maintainer's word of 2026-12-14: a person at a console of their own may have no session note, so the stop
    line names the README's Windows part too, and that part is there at this head."""
    with open(SHIM, encoding="utf-8") as f:
        place = re.search(r"under '([^']+)' in Pit Board's README", f.read()).group(1)
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        assert "**" + place + "**" in f.read(), place


def shells():
    found = [PS51] if os.path.isfile(PS51) else []
    pwsh = shutil.which("pwsh")
    return found + ([pwsh] if pwsh else [])


@pytest.mark.skipif(not ON_WINDOWS, reason="PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G7_7_P300_on_windows_a_bare_pitboard_add_stops_loudly_and_records_nothing(tmp_path, shell):
    env = dict(os.environ, PITBOARD_HOME=str(tmp_path / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC")
    env.pop("PITBOARD_LANE", None)
    bin_dir = os.path.join(ROOT, "bin").replace("'", "''")
    r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                        f"$env:PATH = '{bin_dir};' + $env:PATH; pitboard add --lane api --title 'zq secret words' "
                        "--suggested 'yes'; exit $LASTEXITCODE"],
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
    assert r.returncode != 0, (r.stdout, r.stderr)
    assert STOP in r.stderr and "zq" not in r.stdout + r.stderr, (r.stdout, r.stderr)
    assert not os.path.exists(tmp_path / "pb" / "state"), os.listdir(tmp_path / "pb")
