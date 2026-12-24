"""P300 (G7.7): on Windows, a bare `pitboard` typed in PowerShell (bin on PATH) opened Windows' "choose an app" window
and the console waited on it, nothing recorded and $? True (seen 2026-12-14 on a Windows 11 test machine at 0bce672).
PowerShell picks a pitboard.ps1 before the file with no extension beside it, so bin/pitboard.ps1 stands there. In 0.1.6
and 0.1.7 it printed one stop line and ran nothing; since P303 it runs Pit Board, with the words whole
(tests/test_g6_1_p303_*). Under the default policy PowerShell's own loud stop stands. It stands in the plugin's bin, the
folder that was on PATH; a home's copy never carries it.
"""
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import launch, leave, stablecopy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"


def test_G7_7_P300_the_shim_stands_beside_the_launcher():
    for name in ("pitboard", "pitboard.ps1"):
        assert os.path.isfile(os.path.join(ROOT, "bin", name)), name


def test_G7_7_P300_it_stands_in_the_plugins_bin_only_never_in_a_home():
    """The fault was the plugin's bin on PATH. A home's bin is never put on PATH by Pit Board, and a copy already
    released (0.1.3 on) takes a name in a home it does not know for the person's: its setup refuses that home and its
    uninstall leaves the name behind (P120). So the stable copy does not carry the shim."""
    assert os.path.join("bin", "pitboard.ps1") not in [rel for rel, _ in stablecopy.FILES]
    for own in (launch.OWN_IN["bin"], leave.OWN_NAMES["bin"]):
        assert not own.fullmatch("pitboard.ps1")


def shells():
    found = [PS51] if os.path.isfile(PS51) else []
    pwsh = shutil.which("pwsh")
    return found + ([pwsh] if pwsh else [])


@pytest.mark.skipif(not ON_WINDOWS, reason="PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G7_7_P300_on_windows_a_bare_pitboard_runs_or_stops_loudly_under_each_policy(tmp_path, shell):
    """Never the app picker: the call ends by itself, and either Pit Board answers or PowerShell says why it did not."""
    env = dict(os.environ, PITBOARD_HOME=str(tmp_path / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC")
    env.pop("PITBOARD_LANE", None)
    bin_dir = os.path.join(ROOT, "bin").replace("'", "''")
    for policy in ("Bypass", "Restricted"):
        r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", policy, "-Command",
                            f"$env:PATH = '{bin_dir};' + $env:PATH; pitboard add --lane api --title 'zq words' "
                            "--suggested 'yes'; if ($?) { exit 0 } else { exit 7 }"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)
        recorded = "A1 recorded" in r.stdout
        assert (r.returncode == 0) == recorded == (policy == "Bypass"), (policy, r.returncode, r.stdout, r.stderr)
        assert recorded or "pitboard.ps1" in r.stderr, (policy, r.stderr)
