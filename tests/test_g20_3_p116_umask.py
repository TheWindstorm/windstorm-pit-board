"""P116 (G20.3): the suite's result does not hang on the umask of the shell that starts it, and no test leaves the
process umask changed for the next one.

tests/conftest.py gives the whole run the umask the launcher gives every command (022 added to the shell's) before
anything imports the tool, and a test that leaves the umask changed fails in its own result, with the umask put back
(a fixture that leaves it changed is an error at its test's teardown).
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

from beside import an_unreadable_entry_beside

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALONE = os.path.join("tests", "test_g6_version_copy.py")      # the file first seen to pass or fail by the umask

PLANTED = """import os


def now():
    m = os.umask(0)
    os.umask(m)
    return m


def test_a_leaves_the_umask_changed():
    os.umask(0o027)


def test_b_starts_with_the_runs_own_umask_again():
    assert now() == 0o022, oct(now())


def test_c_changes_it_and_puts_it_back():
    old = os.umask(0)
    os.umask(old)


def test_d_a_fixture_that_puts_back_another_umask_is_caught(loose):
    pass


def test_e_starts_with_the_runs_own_umask_again():
    assert now() == 0o022, oct(now())
"""
PLANTED_CONF = """

@pytest.fixture
def loose():
    old = os.umask(os.umask(0) | 0o022)       # the line this row was found by: `old` is always 0
    yield
    os.umask(old)
"""


def _child(args, cwd, umask):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", *args], cwd=cwd, env=env,
                       capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL,
                       preexec_fn=lambda: os.umask(umask))
    return r.returncode, r.stdout + r.stderr


def _result(out):
    """pytest's own result line, wherever it stands: a plugin of the Python that runs it may print a warning after it."""
    return next((ln for ln in reversed(out.splitlines()) if re.search(r"\b[0-9]+ (passed|failed|errors?)\b", ln)), "")


def test_G20_3_P116_the_result_line_is_read_also_when_a_warning_stands_after_it():
    after = "\n  warnings.warn(PytestDeprecationWarning(_NOT_SET))\n"
    assert _result("....\n4 passed in 0.10s" + after) == "4 passed in 0.10s"
    assert _result("F...\n1 failed, 3 passed in 0.10s" + after) == "1 failed, 3 passed in 0.10s"
    assert _result("nothing ran" + after) == ""


@pytest.mark.skipif(sys.platform == "win32", reason="a child is started under a umask by preexec_fn, which Windows "
                    "has not; there a file's access is its access list, not its mode (P116; P267)")
def test_G20_3_P116_the_suites_result_does_not_hang_on_the_shells_umask_and_no_test_leaves_it_changed(tmp_path):
    """One file by itself, in a child started under umask 000, 002 and 077: the same result each time. Then a planted
    test that leaves the umask changed (it fails in its own result) and a planted fixture that puts back another umask
    than it found (an error at that test's teardown, under its own name): the test after each starts with the run's own
    umask again."""
    faults = []                                    # every part is run, so a red run says each thing that fails
    for umask in (0o000, 0o002, 0o077):
        code, out = _child(["-q", ALONE], ROOT, umask)
        last = _result(out)
        if not (code == 0 and " passed" in last and "failed" not in last):
            faults.append(f"{ALONE} by itself under umask {umask:03o}: exit {code}, {last}")

    root = tmp_path / "planted"
    (root / "tests").mkdir(parents=True)
    conf = open(os.path.join(ROOT, "tests", "conftest.py"), encoding="utf-8").read()
    (root / "tests" / "conftest.py").write_text(conf + PLANTED_CONF, encoding="utf-8")
    (root / "tests" / "test_planted.py").write_text(PLANTED)
    with an_unreadable_entry_beside(root):
        code, out = _child(["-v", "--rootdir", str(root), "-c", os.devnull, "--confcutdir", str(root),
                            str(root / "tests")], str(root), 0o002)
    verdict = {ln.split("::", 1)[1].split()[0]: ln.split()[1] for ln in out.splitlines()
               if "test_planted.py::" in ln and ln.split()[1:2] in (["PASSED"], ["FAILED"], ["ERROR"])}
    want = {"test_a_leaves_the_umask_changed": "FAILED",
            "test_b_starts_with_the_runs_own_umask_again": "PASSED",
            "test_c_changes_it_and_puts_it_back": "PASSED",
            "test_d_a_fixture_that_puts_back_another_umask_is_caught": "ERROR",     # caught at its teardown
            "test_e_starts_with_the_runs_own_umask_again": "PASSED"}
    for name, w in want.items():
        if verdict.get(name) != w:
            faults.append(f"planted {name}: {verdict.get(name)}, expected {w}")
    if not (code == 1 and "1 failed, 4 passed, 1 error" in out):
        faults.append(f"the planted run: exit {code}, {_result(out)}")
    for said in ("this test left the process umask changed", "it found 0o22 and left 0o27",
                 "it found 0o22 and left 0o0"):
        if said not in out:
            faults.append(f"the planted run does not say: {said}")
    shutil.rmtree(root)
    assert not faults, "\n".join(faults)
