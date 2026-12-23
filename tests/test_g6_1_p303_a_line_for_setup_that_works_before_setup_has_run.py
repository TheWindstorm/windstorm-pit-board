"""P303 (G6.1): where `pitboard` typed in PowerShell does not run, a line for setup is handed that works before setup
has run: no home of Pit Board, the plugin only in Claude Code's cache.

Seen 2026-12-23: a stranger with our README on a Windows laptop typed `pitboard setup --minimal` in the session's
PowerShell tool right after the install. The released pitboard.ps1 refused it, and each line it pointed to needed
the home that setup makes, or a note that a session gets only at its next start. From 0.1.8 pitboard.ps1 runs it. Two
stops are left: PowerShell's own, where no script may run, and the starter's, where the words did not arrive.

The lines are typed in PowerShell itself, and in Git Bash, on the Windows leg. Elsewhere the state is the same and
the program each line starts is run by its path.
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, as_agent, with_python
from pitboard import __version__
from scratch import scratch_env
from test_g7_7_p300_a_bare_pitboard_in_powershell_never_waits_on_the_app_picker import PS51, shells

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ON_WINDOWS = sys.platform == "win32"
BASH = "pitboard setup --minimal"
WHERE = '"$(Split-Path (Split-Path (Get-Command pitboard).Path))\\pitboard\\launch.py"'
AFTER = '"$env:USERPROFILE\\.pitboard\\pitboard\\launch.py"'
SET = "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; "
LINE = f"{SET}python -I {WHERE} setup --minimal"
in_powershell = pytest.mark.skipif(not ON_WINDOWS, reason="PowerShell: the Windows leg")


def read(*path):
    with open(os.path.join(ROOT, *path), encoding="utf-8") as f:
        return f.read()


@pytest.fixture
def installed(tmp_path):
    """Right after the install: (the person's folder, the version folder in Claude Code's cache). No Pit Board home."""
    home = tmp_path / "a home"
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    for d in ("bin", "pitboard", "hooks"):
        shutil.copytree(os.path.join(ROOT, d), ver / d, ignore=shutil.ignore_patterns("__pycache__"))
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": str(ver), "version": __version__}]}}))
    return home, ver


def around(home, ver, **more):
    path = os.pathsep.join([str(ver / "bin"), NO_CLAUDE_PATH])
    return with_python(scratch_env(dict({"HOME": str(home), "USERPROFILE": str(home), "PATH": path, "NO_COLOR": "1"},
                                        **more)))


def planned(r, home):
    """The plan of the first setup, whole, and nothing written."""
    assert r.returncode == 0 and "stable launcher copy" in r.stdout and "Nothing changed." in r.stdout, (
        r.returncode, r.stdout, r.stderr)
    assert not (home / ".pitboard").exists()


def starter(home, ver, **more):
    return subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "from_powershell.py")], cwd=str(home),
                          env=around(home, ver, **more), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", timeout=60)


def test_G6_1_P303_the_starters_refusal_names_a_line_for_setup_that_needs_no_home(installed):
    home, ver = installed
    r = starter(home, ver)                                    # the variable is not there: the words did not arrive
    assert r.returncode == 2 and "nothing was run or recorded" in r.stderr and not (home / ".pitboard").exists()
    lines = [ln.strip() for ln in r.stderr.splitlines()]
    quoted = "'" + sys.executable.replace("'", "''") + "'"
    assert lines[1:] == [f"{SET}& {quoted} -I {WHERE} setup --minimal",                # what works now comes first
                         f"{SET}& {quoted} -I {AFTER} list --all-lanes"], r.stderr
    assert "In Git Bash, type the same line again." in lines[0] and "before setup has run" in lines[0], r.stderr
    assert ".pitboard" not in lines[0] + lines[1] and str(ver) not in r.stderr, r.stderr      # P68


def test_G6_1_P303_the_readme_and_the_skill_hand_the_line_where_no_script_may_run():
    for path in (("README.md",), ("skills", "pit-board", "SKILL.md")):
        text = read(*path)
        para = [p for p in text.split("\n") if f"`{LINE}`" in p]
        assert len(para) == 1 and f"`{BASH}`" in para[0], (path, len(para))
    assert "running scripts is disabled" in [p for p in read("README.md").split("\n") if f"`{LINE}`" in p][0]


def test_G6_1_P303_the_programs_these_lines_start_plan_setup_before_setup_has_run(installed):
    """The state itself, on every system: launch.py found from pitboard.ps1's own path, as the line finds it; the
    starter as pitboard.ps1 starts it; and the sh launcher as Git Bash runs it."""
    home, ver = installed
    launch = os.path.join(os.path.dirname(os.path.dirname(str(ver / "bin" / "pitboard.ps1"))), "pitboard", "launch.py")
    planned(subprocess.run([sys.executable, "-I", launch, "setup", "--minimal"], env=around(home, ver), cwd=str(home),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60), home)
    planned(starter(home, ver, PITBOARD_POWERSHELL_WORDS='["setup", "--minimal"]'), home)
    argv, env = as_agent([str(ver / "bin" / "pitboard"), "setup", "--minimal"], around(home, ver))
    planned(subprocess.run(argv, env=env, cwd=str(home), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", timeout=60), home)


@in_powershell
@pytest.mark.parametrize("shell", shells() or [PS51])
@pytest.mark.parametrize("policy", ["Bypass", "Restricted"])
def test_G6_1_P303_on_windows_the_line_plans_setup_before_setup_has_run(installed, shell, policy):
    """As the README and the starter print it, where scripts may run and where none may. A bare `pitboard` too, where
    scripts may run."""
    home, ver = installed
    mine = re.search(r"^ *(\$env:.*setup --minimal)$", starter(home, ver).stderr, re.M).group(1)
    for line in [LINE, mine] + ([BASH] if policy == "Bypass" else []):
        planned(subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", policy, "-Command",
                                line + "; exit $LASTEXITCODE"], env=around(home, ver), cwd=str(home),
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=120), home)


@in_powershell
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G6_1_P303_on_windows_the_last_line_lists_the_asks_once_setup_has_run(installed, shell):
    home, ver = installed
    env = around(home, ver)
    r = subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), "setup", "--minimal", "--apply"],
                       env=env, cwd=str(home), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", timeout=120)
    assert (home / ".pitboard" / "pitboard" / "launch.py").exists(), (r.returncode, r.stdout, r.stderr)
    last = starter(home, ver).stderr.splitlines()[-1].strip()
    r = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Restricted", "-Command",
                        last + "; exit $LASTEXITCODE"], env=env, cwd=str(home), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    assert r.returncode == 0 and "no open ask" in r.stdout, (r.returncode, r.stdout, r.stderr)
