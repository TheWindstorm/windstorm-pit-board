"""P233 (G20.2, due 0.1.6): a scratch environment the tests hand a child process holds what Windows' Python needs to
start at all. Seen on CI's Windows leg with Python 3.9: a child started with only HOME, PATH and NO_COLOR stopped
before its first line ("Fatal Python error: _Py_HashRandomization_Init: failed to get random numbers"), so a test of
what Pit Board prints read Python's own error instead; Python 3.13 starts without it. scratch.scratch_env adds
SYSTEMROOT and PATHEXT on Windows and returns the environment as it is elsewhere."""
import os
import subprocess
import sys

from conftest import NO_CLAUDE_PATH
from scratch import scratch_env


def test_G20_2_P233_a_python_started_with_a_scratch_env_runs_its_first_line(tmp_path):
    env = scratch_env({"HOME": str(tmp_path), "PATH": NO_CLAUDE_PATH, "NO_COLOR": "1"})
    r = subprocess.run([sys.executable, "-I", "-c", "import random, sys; sys.stdout.write('started')"], env=env,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert (r.returncode, r.stdout) == (0, "started"), (r.returncode, r.stderr)


def test_G20_2_P233_scratch_env_keeps_the_tests_own_names_and_adds_only_what_windows_needs(tmp_path):
    mine = {"HOME": str(tmp_path), "PATH": NO_CLAUDE_PATH, "SYSTEMROOT": "kept as the test set it", "PATHEXT": ".COM"}
    assert scratch_env(dict(mine)) == mine
    got = scratch_env({"HOME": str(tmp_path)})
    if os.name == "nt":
        assert got == {"HOME": str(tmp_path), **{n: os.environ[n] for n in ("SYSTEMROOT", "PATHEXT")}}, got
    else:
        assert got == {"HOME": str(tmp_path)}, got
