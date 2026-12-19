"""P265: on an account whose temporary folders are all inside its home, as Windows keeps them (AppData\\Local\\Temp),
the suite runs as it does elsewhere. Its guard never stops a test for pytest's own folders, whether the run picks its
base or is given one with --basetemp inside the home, and it still stops a test that reaches anything else in the home.
Planted here in a copy of the suite's conftest run by its own pytest, as G20.7's tests plant it; the copy's home is a
planted one (the one line that names the account's home is followed by one that names the planted home)."""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# The one place the guard learns the account's home: the line after it is added in the planted copy only.
HOME_LINE = '    REAL_HOME = os.path.realpath(os.path.expanduser("~"))\n'
PLANTED_HOME_LINE = 'REAL_HOME = os.path.realpath(os.environ["PB_PLANTED_HOME"])\n'

PLANTED = '''import os


def test_writes_in_its_own_folder(tmp_path):
    (tmp_path / "f.txt").write_text("x")
    assert (tmp_path / "f.txt").read_text() == "x"


def test_reaches_the_home():
    with open(os.path.join(os.environ["PB_PLANTED_HOME"], "not-the-tests.txt"), "w") as f:
        f.write("x")
'''


def plant(tmp_path):
    root = tmp_path / "planted"
    (root / "tests").mkdir(parents=True)
    with open(os.path.join(HERE, "conftest.py"), encoding="utf-8") as f:
        text = f.read()
    assert text.count(HOME_LINE) == 1, "the guard's home line moved: this test plants its home after that line"
    with open(root / "tests" / "conftest.py", "w", encoding="utf-8") as f:
        f.write(text.replace(HOME_LINE, HOME_LINE + PLANTED_HOME_LINE))
    (root / "tests" / "test_planted.py").write_text(PLANTED)
    return root


def run(root, home, *extra):
    temp = os.path.join(str(home), "AppData", "Local", "Temp")       # the account's only temporary folder
    env = dict(os.environ, PB_PLANTED_HOME=str(home), TMPDIR=temp, TEMP=temp, TMP=temp)
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rA", "-p", "no:cacheprovider", "--rootdir", str(root),
                        "-c", os.devnull, "--confcutdir", str(root), *extra, str(root / "tests")],
                       cwd=str(root), env=env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr


def verdict(out, name):
    return [ln.split()[1] for ln in out.splitlines() if f"test_planted.py::{name} " in ln
            and ln.split()[1:2] in (["PASSED"], ["FAILED"])][:1]


def test_G20_3_P265_a_home_that_holds_its_temp_folder_runs_the_suite_and_the_guard_still_stops_the_rest(tmp_path):
    home = tmp_path / "home"
    os.makedirs(os.path.join(str(home), "AppData", "Local", "Temp"))
    root = plant(tmp_path)
    given = os.path.join(str(home), "AppData", "Local", "Temp", "pbgiven", "b")
    os.makedirs(os.path.dirname(given))                              # pytest makes the base, not its parent
    for extra in ((), ("--basetemp", given)):                         # the base the run picks, then one given to it
        out = run(root, home, *extra)
        said = f"base {'given inside the home' if extra else 'the run picked'}:\n{out[-3000:]}"
        assert verdict(out, "test_writes_in_its_own_folder") == ["PASSED"], said
        assert verdict(out, "test_reaches_the_home") == ["FAILED"], said
        # counted above the short summary: pytest cuts its line to the width, but prints it whole where CI is set
        body = out.split("short test summary info")[0]
        assert body.count("rule 17: this test reached the home") == 1 and "not-the-tests.txt" in body, said
    shutil.rmtree(os.path.dirname(given), ignore_errors=True)
    out = run(root, home, "--basetemp", str(home))                      # the home itself given as the base: never
    assert verdict(out, "test_writes_in_its_own_folder") == ["FAILED"], out[-3000:]       # left out of the watch
    assert "rule 17: this test reached the home" in out, out[-3000:]
