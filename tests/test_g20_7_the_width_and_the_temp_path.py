"""The suite's width and temp path (tests/conftest.py). A CI step sets COLUMNS for its own log, and a Mac's temp
folder has a long path; neither may change what a test sees. Planted here, each in a copy of the suite's conftest run
by its own pytest: a test sees no COLUMNS of the runner's; a run with a long temp folder and no --basetemp gets a
short base of the suite's own; a failed test whose base is long says so in its report, and one whose base is short
does not; a run given a --basetemp outside its temp folder takes that base as its own temp area, so a stand-in a test
makes in its own folder is never taken for this machine's own program."""
import os
import shutil
import subprocess
import sys

import pytest

from beside import an_unreadable_entry_beside

HERE = os.path.dirname(os.path.abspath(__file__))

PLANTED = '''import os
import subprocess
import sys


def test_sees_no_columns_of_the_runners():
    assert "COLUMNS" not in os.environ, os.environ.get("COLUMNS")


def test_the_base_is_short(tmp_path_factory):
    base = os.path.realpath(str(tmp_path_factory.getbasetemp()))
    assert len(base) <= 32, (len(base), base)


def test_fails_on_purpose():
    assert False, "planted"


def test_runs_a_stand_in_it_made(tmp_path):
    name = "claude.cmd" if os.name == "nt" else "claude"
    (tmp_path / name).write_text("@exit /b 0\\n" if os.name == "nt" else "#!/bin/sh\\nexit 0\\n")
    os.chmod(str(tmp_path / name), 0o755)
    subprocess.run([sys.executable, "-I", "-c", "pass"], check=True,
                   env=dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"]))
'''


def plant(tmp_path):
    root = tmp_path / "planted"
    (root / "tests").mkdir(parents=True)
    shutil.copy(os.path.join(HERE, "conftest.py"), root / "tests" / "conftest.py")
    (root / "tests" / "test_planted.py").write_text(PLANTED)
    return root


def run(root, env, *extra):
    with an_unreadable_entry_beside(root):
        r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rA", "-p", "no:cacheprovider", "--rootdir",
                            str(root), "-c", os.devnull, "--confcutdir", str(root), *extra, str(root / "tests")],
                           cwd=str(root), env=env,
                           capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr


def verdict(out, name):
    return [ln.split()[1] for ln in out.splitlines() if f"test_planted.py::{name} " in ln
            and ln.split()[1:2] in (["PASSED"], ["FAILED"])][:1]


def test_G20_7_a_test_sees_no_COLUMNS_of_the_runners(tmp_path):
    root = plant(tmp_path)
    out = run(root, dict(os.environ, COLUMNS="4096"), "-k", "columns", "--basetemp", str(tmp_path / "b"))
    assert verdict(out, "test_sees_no_columns_of_the_runners") == ["PASSED"], out[-3000:]


@pytest.mark.skipif(os.name == "nt", reason="Windows has no short temp folder of the system's, as /tmp is, to go to")
def test_G20_7_a_long_temp_folder_gives_a_short_base_of_the_suites_own(tmp_path):
    root = plant(tmp_path)
    long_tmp = tmp_path / ("a-temp-folder-whose-path-is-long-as-a-macs-is-" + "x" * 30)
    long_tmp.mkdir()
    out = run(root, dict(os.environ, TMPDIR=str(long_tmp)), "-k", "base")
    assert verdict(out, "test_the_base_is_short") == ["PASSED"], out[-3000:]
    assert not [p for p in os.listdir(str(long_tmp)) if p.startswith("pb")], os.listdir(str(long_tmp))
    assert "temporary files: " in out and f"(not in {os.path.realpath(str(long_tmp))}, the temp folder" in out, out[:1500]


def test_G20_7_the_log_names_the_folder_of_the_runs_temporary_files(tmp_path):
    root = plant(tmp_path)
    out = run(root, dict(os.environ), "-k", "base", "--basetemp", str(tmp_path / "b"))
    assert f"temporary files: {tmp_path / 'b'}\n" in out.replace("\r", ""), out[:1500]
    assert "(not in " not in out, out[:1500]


def test_G20_7_a_failed_test_with_a_long_base_says_so_and_with_a_short_one_does_not(tmp_path):
    root = plant(tmp_path)
    long_base = tmp_path / ("a-base-temp-path-longer-than-the-suite-is-written-for-" + "y" * 20) / "b"
    out = run(root, dict(os.environ), "-k", "on_purpose", "--basetemp", str(long_base))
    assert verdict(out, "test_fails_on_purpose") == ["FAILED"], out[-3000:]
    assert "the temp path" in out and "characters long, over the 32 the suite is written for" in out, out[-3000:]
    short_base = "/var/tmp" if os.path.isdir("/var/tmp") else str(tmp_path)
    made = os.path.realpath(__import__("tempfile").mkdtemp(prefix="pb", dir=short_base))
    try:
        out = run(root, dict(os.environ), "-k", "on_purpose", "--basetemp", os.path.join(made, "b"))
        assert verdict(out, "test_fails_on_purpose") == ["FAILED"], out[-3000:]
        if len(os.path.join(made, "b")) <= 32:
            assert "characters long, over the" not in out, out[-3000:]
    finally:
        shutil.rmtree(made, ignore_errors=True)


def test_G20_7_a_basetemp_outside_the_temp_folder_is_the_runs_own_temp_area(tmp_path):
    """A run given --basetemp outside its temp folder (and outside /tmp) holds its tests' folders there: a test that
    makes a stand-in for claude in its own folder and starts a child with it first on PATH is not the guard's case."""
    root = plant(tmp_path)
    tmp = tmp_path / "t"
    tmp.mkdir()
    env = dict(os.environ, TMPDIR=str(tmp), TEMP=str(tmp), TMP=str(tmp))
    made = os.path.realpath(__import__("tempfile").mkdtemp(prefix="pb", dir="/var/tmp" if os.path.isdir("/var/tmp")
                                                                              else str(tmp_path)))
    try:
        out = run(root, env, "-k", "stand_in", "--basetemp", os.path.join(made, "b"))
        assert verdict(out, "test_runs_a_stand_in_it_made") == ["PASSED"], out[-3000:]
        assert "rule 17:" not in out, out[-3000:]
    finally:
        shutil.rmtree(made, ignore_errors=True)
