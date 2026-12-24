"""G20.7, the family's rule 92 (d): a test run leaves nothing behind in the temporary folder, and the run itself looks.

Seen 2026-12-23: about 600 folders named pitboard-tests-... had piled up in the temp folder of a machine this suite runs
on. Each held only what tests/conftest.py makes when it is imported; pytest's end took the folder away, and a script
that imports a test file and runs no pytest never came there. Planted here, each in a copy of the suite's conftest."""
import os
import subprocess
import sys

import pytest

from test_g20_7_the_width_and_the_temp_path import plant

LEAVES = """import tempfile


def test_leaves_a_folder():
    tempfile.mkdtemp(prefix="pb-left-")
"""
CHILD_LEAVES = """import subprocess
import sys


def test_a_child_leaves_a_folder():
    subprocess.run([sys.executable, "-I", "-c", "import tempfile; tempfile.mkdtemp(prefix='pb-left-')"], check=True)
"""
CLEAN = """import tempfile


def test_takes_its_folder_away(tmp_path):
    with tempfile.TemporaryDirectory() as d:
        assert d
    tempfile.mkdtemp(dir=str(tmp_path))
"""


def world(tmp_path, planted, empty=True):
    root, tmp = plant(tmp_path), tmp_path / "t"
    (root / "tests" / "test_planted.py").write_text(planted)
    tmp.mkdir()
    if not empty:
        (tmp / "another run's").mkdir()
    env = {**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(root), "-c",
                        os.devnull, "--confcutdir", str(root), str(root / "tests")], cwd=str(root), env=env,
                       capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    assert "1 passed" in r.stdout, r.stdout + r.stderr
    return r.returncode, r.stdout + r.stderr, sorted(os.listdir(tmp))


@pytest.mark.parametrize("planted, empty", [(LEAVES, True), (LEAVES, False), (CHILD_LEAVES, True)],
                         ids=["the run's own process", "a temp folder that others use too", "a child"])
def test_G20_7_a_run_that_leaves_a_folder_behind_is_not_green_and_names_it(tmp_path, planted, empty):
    code, said, left = world(tmp_path, planted, empty)
    mine = [n for n in left if n.startswith("pb-left-")]
    assert len(mine) == 1 and code == 1 and "rule 92 (d)" in said and mine[0] in said, (code, left, said)
    assert "another run's" not in said, said


@pytest.mark.parametrize("empty", [True, False], ids=["a temp folder of its own", "a temp folder that others use too"])
def test_G20_7_a_run_that_takes_its_folders_away_is_green_and_leaves_nothing(tmp_path, empty):
    code, said, left = world(tmp_path, CLEAN, empty)
    assert (code, left) == (0, [] if empty else ["another run's"]), (code, left, said)


def test_G20_7_a_script_that_imports_the_suites_conftest_leaves_nothing_and_a_forked_child_takes_nothing(tmp_path):
    root, tmp = plant(tmp_path), tmp_path / "t"
    tmp.mkdir()
    script = ("import os, sys; sys.path.insert(0, sys.argv[1]); import conftest\n"
              "if hasattr(os, 'fork'):\n"
              "    pid = os.fork()\n"
              "    if pid == 0:\n"
              "        sys.exit(0)\n"
              "    os.waitpid(pid, 0)\n"
              "assert os.path.isdir(conftest._SESSION_TMP)\n")
    r = subprocess.run([sys.executable, "-B", "-c", script, str(root / "tests")], capture_output=True, text=True,
                       env={**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}, timeout=60,
                       cwd=str(root), stdin=subprocess.DEVNULL)
    assert (r.returncode, os.listdir(tmp)) == (0, []), (r.stdout, r.stderr, os.listdir(tmp))
