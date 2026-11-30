"""The suite's width and temp path (tests/conftest.py). A CI step sets COLUMNS for its own log; it may not change what
a test sees. Planted here in a copy of the suite's conftest run by its own pytest: a test sees no COLUMNS of the
runner's."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

PLANTED = '''import os


def test_sees_no_columns_of_the_runners():
    assert "COLUMNS" not in os.environ, os.environ.get("COLUMNS")
'''


def plant(tmp_path):
    root = tmp_path / "planted"
    (root / "tests").mkdir(parents=True)
    shutil.copy(os.path.join(HERE, "conftest.py"), root / "tests" / "conftest.py")
    (root / "tests" / "test_planted.py").write_text(PLANTED)
    return root


def run(root, env, *extra):
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rA", "-p", "no:cacheprovider", "--rootdir", str(root),
                        "-c", os.devnull, *extra, str(root / "tests")], cwd=str(root), env=env, capture_output=True,
                       text=True, timeout=120, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr


def verdict(out, name):
    return [ln.split()[1] for ln in out.splitlines() if f"test_planted.py::{name} " in ln
            and ln.split()[1:2] in (["PASSED"], ["FAILED"])][:1]


def test_G20_7_a_test_sees_no_COLUMNS_of_the_runners(tmp_path):
    root = plant(tmp_path)
    out = run(root, dict(os.environ, COLUMNS="4096"), "-k", "columns", "--basetemp", str(tmp_path / "b"))
    assert verdict(out, "test_sees_no_columns_of_the_runners") == ["PASSED"], out[-3000:]

