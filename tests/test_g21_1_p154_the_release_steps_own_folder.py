"""P154 (G21.1): the release step's suite runs as CI's does, in a temp folder of the step's own.

Seen 2026-11-30: the release step, run on a shared workstation, was refused with three red tests that CI had never
shown. Two tests start a nested test run, and its collection stopped at an entry of another account in the shared
temp folder. With the temp folder elsewhere, a long folder name put in front of every temp path cut lines held to a
width. And a branch whose whole suite passed there went red in CI: the workflow's test step set a terminal width the
local run never had.

So the step makes its own temp folder (under /var/tmp where it can write there, mode 700, a short name), names it in
its first line, gives it to the suite as TMPDIR, and removes it at its end. The suite runs with every environment
value the workflow's test step sets, read from the clone's own .github/workflows/tests.yml; two steps that set one
name differently, or a value only CI can give, refuse the run. The nested runs' own part is in the tests that start
one (tests/beside.py)."""
import ast
import glob
import os
import re

from conftest import NOT_ON_WINDOWS_MODE
from test_g21_1_p138_the_release_step import Made

OWN_FOLDER = '''import os


def test_made():
    t = os.environ["TMPDIR"]
    outer = os.environ["PB_OUTER_TMP"]
    assert os.path.realpath(t) != os.path.realpath(outer), t
    assert os.getcwd().startswith(os.path.realpath(t) + os.sep), (os.getcwd(), t)
    if os.name == "nt":                            # Windows has no /var/tmp: the folder is made in the temp folder
        assert os.path.dirname(t) == outer and len(os.path.basename(t)) <= 10, t
        return
    assert not t.startswith(outer + os.sep), t
    if os.path.isdir("/var/tmp") and os.access("/var/tmp", os.W_OK | os.X_OK):
        assert os.path.dirname(t) == "/var/tmp" and len(t) <= 19, t
'''

OWN_MODE = '''import os
import stat


def test_made():
    t = os.environ["TMPDIR"]
    assert stat.S_IMODE(os.stat(t).st_mode) == 0o700, oct(os.stat(t).st_mode)
'''

SETS = '''import os


def test_made():
    assert os.environ.get("COLUMNS") == "4096", os.environ.get("COLUMNS")
    assert os.environ.get("PB_MADE_WORD") == "a word with spaces", os.environ.get("PB_MADE_WORD")
'''

WORKFLOW = '''name: tests
jobs:
  test:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      # the test step
      - run: python -m pytest -v --junitxml=report.xml tests/
        env:
          COLUMNS: "4096"
          PB_MADE_WORD: 'a word with spaces'
      - run: python -I tests/report_check.py report.xml tests/
        env:
          NOT_THE_TEST_STEP: "1"
{more}'''

SECOND_STEP = '''  test-mac:
    runs-on: macos-26
    steps:
      - run: python -m pytest -v --junitxml=report.xml tests/
        env:
          COLUMNS: "{columns}"
'''


def with_workflow(m, text):
    """The made origin's commit gains .github/workflows/tests.yml; the step is then pointed at that commit."""
    wf = m.src / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "tests.yml").write_text(text)
    m.git(m.src, "add", "-A")
    m.git(m.src, "commit", "-q", "-m", "the workflow")
    m.git(m.src, "push", "-q", str(m.origin), "HEAD")
    m.commit = m.git(m.src, "rev-parse", "HEAD")
    return m


def first_folder(said):
    first = (said.splitlines() or [""])[0]
    got = re.match(r"^release step: its own temp folder (\S+) ", first)
    return first, (got.group(1) if got else None)


def test_G21_1_P154_the_suite_runs_in_a_temp_folder_of_the_steps_own_named_first_and_removed(tmp_path):
    m = Made(tmp_path, OWN_FOLDER)
    m.env["PB_OUTER_TMP"] = m.env["TMPDIR"]
    rc, said = m.step()
    first, folder = first_folder(said)
    assert rc == 0 and "1 passed" in said and "REFUSED" not in said, said
    assert folder and not os.path.exists(folder), (first, folder)
    assert not m.faults(rc, said, 0, pushed=False), (m.faults(rc, said, 0, pushed=False), said)
    assert "tests.yml's test step sets no environment value here" in said, said


@NOT_ON_WINDOWS_MODE
def test_G21_1_P154_the_suite_runs_in_a_temp_folder_of_the_steps_own_named_first_and_removed_mode(tmp_path):
    """The mode half of the test above: the step's own temp folder is 700 while the suite runs in it."""
    rc, said = Made(tmp_path, OWN_MODE).step()
    assert rc == 0 and "1 passed" in said and "REFUSED" not in said, said


def test_G21_1_P154_the_suite_runs_with_what_the_workflows_test_step_sets(tmp_path):
    m = with_workflow(Made(tmp_path, SETS), WORKFLOW.format(more=SECOND_STEP.format(columns="4096")))
    m.env.update(COLUMNS="80", PB_MADE_WORD="the step's own")
    rc, said = m.step()
    assert rc == 0 and "1 passed" in said and "REFUSED" not in said, said
    assert "the suite runs with COLUMNS=4096, PB_MADE_WORD=a word with spaces, as" in said, said
    assert "NOT_THE_TEST_STEP" not in said, said
    assert not m.faults(rc, said, 0, pushed=False), (m.faults(rc, said, 0, pushed=False), said)


def test_G21_1_P154_two_test_steps_that_set_one_name_differently_refuse_the_run(tmp_path):
    m = with_workflow(Made(tmp_path, SETS), WORKFLOW.format(more=SECOND_STEP.format(columns="100")))
    rc, said = m.step("--push")
    assert rc == 1 and "REFUSED" in said and "COLUMNS" in said and "passed" not in said, said
    assert "test steps set COLUMNS to '4096' and to '100'" in said and "pytest ended" not in said, said   # no suite ran
    assert not m.faults(rc, said, 1, pushed=False), (m.faults(rc, said, 1, pushed=False), said)
    _, folder = first_folder(said)
    assert folder and not os.path.exists(folder), said


def test_G21_1_P154_a_value_only_ci_can_give_refuses_the_run(tmp_path):
    text = WORKFLOW.format(more="").replace("PB_MADE_WORD: 'a word with spaces'", "PB_MADE_WORD: ${{ matrix.python }}")
    m = with_workflow(Made(tmp_path, SETS), text)
    rc, said = m.step()
    assert rc == 1 and "REFUSED" in said and "PB_MADE_WORD" in said and "passed" not in said, said
    assert "sets PB_MADE_WORD to a value only CI can give" in said and "pytest ended" not in said, said   # no suite ran
    assert not m.faults(rc, said, 1, pushed=False), (m.faults(rc, said, 1, pushed=False), said)


def test_G21_1_P154_each_nested_run_of_the_suite_collects_under_its_own_folder_alone():
    """A run given the null device as its configuration takes /dev as the top of its collection, so it walks every
    folder above its own unless --confcutdir names that folder. Each one in the suite names the folder it was given as
    its --rootdir."""
    here, found, faults = os.path.dirname(os.path.abspath(__file__)), [], []
    for path in sorted(glob.glob(os.path.join(here, "*.py"))):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for n in ast.walk(tree):
            if not isinstance(n, ast.List):
                continue
            items = [ast.unparse(e) for e in n.elts]
            if "'-c'" not in items or "os.devnull" not in items:
                continue
            where = f"{os.path.basename(path)}:{n.lineno}"
            found.append(os.path.basename(path))
            after = {a: b for a, b in zip(items, items[1:])}
            if "'--rootdir'" not in after or after.get("'--confcutdir'") != after["'--rootdir'"]:
                faults.append(f"{where}: a nested run that collects above its own folder: {' '.join(items)}")
    assert not faults, "\n".join(faults)
    # the scan still finds the nested runs known when this was written; a new one is held by the assert above
    known = ["test_g20_3_p116_umask.py", "test_g20_3_p79_suite_own_things.py",
             "test_g20_7_the_width_and_the_temp_path.py", "test_g20_ci.py", "test_g20_ci.py"]
    assert all(found.count(k) >= known.count(k) for k in set(known)), found
