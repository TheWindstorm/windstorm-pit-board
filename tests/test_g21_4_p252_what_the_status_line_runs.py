"""P252 (G21.4): `version`'s last line says the status line runs a version only when that version's code can be read
as the launcher loads it. Seen 2026-12-09 on a stock Linux machine at c93582d, in P234's part of the walk: with the
code PLANTED unreadable, the launcher ran nothing and the status line said "Pit Board cannot read its files", yet
version's last line said "status line runs 0.1.6 (step 6)" (render.py alone) or "status line runs ? (step 6)" (every
file; __init__.py alone). The line asked the home's launcher copy which folder it picks and read that folder's
__init__.py; it never loaded the code. Now it asks the copy's own choose() and load() in a Python of its own, started
as the launcher is (this Python, -I), under cli.RUNS_CAP. Three answers: runs <v>; runs nothing, and why; not known.
"""
import io
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
import warnings

import pytest

from conftest import IS_ROOT, code_unreadable, unreadable
from scratch import scratch_env

from pitboard import cli, stablecopy, winline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = cli.__version__
NOTHING = f"status line runs nothing: the code of {V} could not be read (PermissionError)"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A made home: one version folder in Claude Code's plugin cache (this checkout's code), the list naming it, and
    the home's launcher copy as setup leaves it (P64's world)."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "PITBOARD_SELF_UPDATE"):
        monkeypatch.delenv(k, raising=False)
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / V
    for d in ("pitboard", "bin", "hooks"):
        shutil.copytree(os.path.join(ROOT, d), ver / d, ignore=shutil.ignore_patterns("__pycache__"))
    pb = home / ".pitboard"
    for rel, mode in stablecopy.FILES:
        (pb / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), pb / rel)
        os.chmod(pb / rel, mode)
    (pb / "logs").mkdir()
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    reg.write_text(json.dumps({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "installPath": str(ver), "version": V}]}}))
    return home, pb, ver


def last_line():
    """version's last line, by this checkout's code in this process (as P234's test reads its first line)."""
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["version"], stdout=out, stderr=err)
    assert code == 0, err.getvalue()[-400:]
    return out.getvalue().rstrip("\n").split("\n")[-1]


def by_copy(home, *argv, stdin="{}"):
    """The launcher copy, as the status line starts it."""
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})
    return subprocess.run([sys.executable, "-I", str(home / ".pitboard" / "pitboard" / "launch.py"), *argv],
                          input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)


SHUT = [("every file of it", lambda ver: code_unreadable(ver)),
        ("its __init__.py alone", lambda ver: unreadable(ver / "pitboard" / "__init__.py")),
        ("a module cli loads with it, alone", lambda ver: unreadable(ver / "pitboard" / "render.py"))]


@pytest.mark.skipif(IS_ROOT, reason="root reads a file of mode 0")
@pytest.mark.parametrize("how,shut", SHUT, ids=[u[0] for u in SHUT])
def test_G21_4_P252_version_never_says_the_status_line_runs_a_version_whose_code_cannot_be_read(world, how, shut):
    """P234's three plantings: the launcher runs nothing there, so version's last line says the status line runs
    nothing and why, never "runs <v>" and never "runs ?". With the code given back, "runs <v> (step 6)" as before."""
    home, pb, ver = world
    give_back = shut(ver)
    try:
        said = last_line()
        status = by_copy(home, "status")
    finally:
        give_back()
    assert said == NOTHING, f"{how}: the last line is {said!r}"
    assert status.returncode == 0 and status.stdout.startswith("Pit Board cannot read its files"), status.stdout
    assert last_line() == f"status line runs {V} (step 6)"                     # the control: readable again


def test_G21_4_P252_code_that_raises_at_its_import_is_said_as_the_launcher_meets_it(world):
    """A version whose code can be read but raises at its import: the launcher runs nothing (a hook ends 0, the status
    line and every command end 1 with P253's words), so the line says it stops at its import."""
    home, pb, ver = world
    with open(ver / "pitboard" / "render.py", "a", encoding="utf-8") as f:
        f.write("\nraise ImportError('planted at the import')\n")
    assert last_line() == f"status line runs nothing: the code of {V} stops at its import (ImportError)"
    status = by_copy(home, "status")
    assert (status.returncode, status.stdout) == (1, "") and status.stderr.startswith(
        f"pitboard: the code of {V} stops at its import (ImportError); nothing run\n"), status.stderr[-400:]
    assert by_copy(home, "hook", "stop").returncode == 0                         # a hook never breaks the session


def test_G21_4_P252_no_answer_in_time_or_no_python_is_the_third_answer_never_runs(world, monkeypatch):
    """Past cli.RUNS_CAP, or a child that cannot be started: "not known", never "runs nothing", never "runs <v>"."""
    home, pb, ver = world
    copy = pb / "pitboard" / "launch.py"
    whole = copy.read_text(encoding="utf-8")
    copy.write_text("import time\ntime.sleep(60)\n" + whole, encoding="utf-8")
    monkeypatch.setattr(cli, "RUNS_CAP", 1)
    t = time.monotonic()
    assert last_line() == "status line runs: not known: the launcher copy gave no answer in 1 s"
    assert time.monotonic() - t < 30                                             # the child was stopped at its cap
    copy.write_text(whole, encoding="utf-8")
    monkeypatch.setattr(sys, "executable", str(home / "no-such-python"))
    assert last_line() == "status line runs: not known: no answer from the launcher copy (exit 127)"
    monkeypatch.setattr(sys, "executable", "")
    assert last_line() == "status line runs: not known: this Python's own path is not known"


def test_G21_4_P252_the_child_is_started_as_the_launcher_is_and_its_cap_is_under_the_refreshs(world, monkeypatch):
    """P196, P222's road: the running Python's own executable, -I, on the home copy's launch.py; never a python
    looked up on the PATH. Its cap stays under the refresh's check, which runs `version` (stablecopy)."""
    home, pb, ver = world
    seen = []
    real = winline.capped

    def watch(argv, data, seconds=winline.STATUS_CAP_SECONDS, env=None):
        seen.append((list(argv), seconds, env))
        return real(argv, data, seconds, env)
    monkeypatch.setattr(winline, "capped", watch)
    assert last_line() == f"status line runs {V} (step 6)"
    (argv, seconds, env), = seen
    assert argv[:3] == [sys.executable, "-I", "-c"] and argv[4:] == [str(pb / "pitboard" / "launch.py"), str(pb)]
    assert seconds == cli.RUNS_CAP < stablecopy.CHECK_SECONDS and env is None


def test_G21_4_P252_an_older_launcher_copy_is_not_known_never_a_version(world):
    """A launcher copy from before load() (the refresh at the next session start replaces it): not known."""
    home, pb, ver = world
    copy = pb / "pitboard" / "launch.py"
    copy.write_text(copy.read_text(encoding="utf-8").replace("def load(", "def _before_load("), encoding="utf-8")
    assert last_line() == "status line runs: not known: the launcher copy is older than this version"


def test_G21_4_P252_the_status_lines_run_time_is_said_on_each_leg(world):
    """P252 (the skill's owner's condition 4): main()'s road must not get slower, so each leg says what one status
    line call by the launcher copy takes there, as a warning in the run's log: wall time, the median of 9 calls."""
    home, pb, ver = world
    took = []
    for _ in range(9):
        t = time.perf_counter()
        r = by_copy(home, "status")
        took.append((time.perf_counter() - t) * 1000)
        assert r.returncode == 0, r.stderr[-400:]
    ms = statistics.median(took)
    warnings.warn(f"status line run: {ms:.1f} ms wall, median of 9 (Python {sys.version.split()[0]}, {sys.platform})")


def test_G21_4_P252_the_new_versions_commands_run_beside_a_home_leave_py_still_at_0_1_5(world):
    """_copy_cmd moved from launch.py to leave.py. P222's world: the version is new while the home's leave.py is
    still 0.1.5's (the release's kept copy), before the first session start refreshes the copy. The running cli takes
    leave from its own version folder (from . import leave), never from the home's copy, so the status line's step
    to the home's copy is said as before. Seen failing with that 0.1.5 leave.py put in the version's own folder."""
    import winform as W
    home, pb, ver = world
    kept = os.path.join(ROOT, "tests", "fixtures", "releases", "0.1.5", "leave.py")
    shutil.copyfile(kept, pb / "pitboard" / "leave.py")
    with open(pb / "pitboard" / "leave.py", encoding="utf-8") as f:
        assert "def _copy_cmd(" not in f.read()                               # the 0.1.5 copy lacks the name
    (pb / "lanes.json").write_text("{not json")
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1",
                       "CLAUDE_CODE_SESSION_ID": "s-p252"})
    r = subprocess.run([sys.executable, "-I", str(pb / "pitboard" / "launch.py"), "status"], input="{}",
                       capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    head = "Pit Board could not read its asks (lane map: not JSON)"
    want = (W.status_line(head, str(pb), "version") if os.name == "nt"
            else head + " · run ~/.pitboard/bin/pitboard version")
    assert (r.returncode, r.stdout, r.stderr) == (0, want, ""), (r.returncode, r.stdout, r.stderr[-400:])
