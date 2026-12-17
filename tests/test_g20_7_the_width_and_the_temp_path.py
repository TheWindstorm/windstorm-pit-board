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


class _NoLinks(OSError):
    winerror = 1314                      # Windows' "a required privilege is not held by the client", as os.symlink


class _Denied(OSError):
    winerror = 5


def test_needs_a_real_link(monkeypatch):
    from conftest import make_link

    def refused(*args, **kwargs):
        raise _NoLinks(1, "A required privilege is not held by the client")

    monkeypatch.setattr(os, "symlink", refused)
    make_link("to", "at")


def test_meets_1314_outside_make_link():
    raise _NoLinks(1, "A required privilege is not held by the client")


def test_meets_another_windows_error():
    raise _Denied(13, "Access is denied")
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


def test_G20_7_a_long_temp_folder_gives_a_short_base_of_the_suites_own(tmp_path):
    root = plant(tmp_path)
    long_tmp = tmp_path / ("a-temp-folder-whose-path-is-long-as-a-macs-is-" + "x" * 30)
    long_tmp.mkdir()
    out = run(root, dict(os.environ, TMPDIR=str(long_tmp)), "-k", "base")
    assert verdict(out, "test_the_base_is_short") == ["PASSED"], out[-3000:]
    assert not [p for p in os.listdir(str(long_tmp)) if p.startswith("pb")], os.listdir(str(long_tmp))


def test_G20_7_a_failed_test_with_a_long_base_says_so(tmp_path):
    root = plant(tmp_path)
    long_base = tmp_path / ("a-base-temp-path-longer-than-the-suite-is-written-for-" + "y" * 20) / "b"
    out = run(root, dict(os.environ), "-k", "on_purpose", "--basetemp", str(long_base))
    assert verdict(out, "test_fails_on_purpose") == ["FAILED"], out[-3000:]
    assert "the temp path" in out and "characters long, over the 32 the suite is written for" in out, out[-3000:]


def _short_base(tmp_path):
    """A folder of this test's own whose base (it + "b") is as short as this system gives: under /var/tmp, or where
    there is none (Windows) at the root of the temp folder's drive; else in tmp_path. (folder, base)."""
    import tempfile
    tried = ["/var/tmp"] if os.path.isdir("/var/tmp") else []
    if os.name == "nt":
        tried.append(os.path.splitdrive(str(tmp_path))[0] + os.sep)
    for where in tried + [str(tmp_path)]:
        try:
            made = os.path.realpath(tempfile.mkdtemp(prefix="pb", dir=where))
        except OSError:
            continue
        return made, os.path.join(made, "b")
    raise AssertionError(f"no folder could be made in {tried + [str(tmp_path)]}")


def test_G20_7_a_failed_test_with_a_short_base_does_not_say_so(tmp_path):
    """The other half, never silent: where no base of 32 characters or fewer can be made here, a skip that names the
    length (before, the check stood under an if and passed unseen on Windows, where there is no /var/tmp)."""
    root = plant(tmp_path)
    made, base = _short_base(tmp_path)
    try:
        if len(base) > 32:
            pytest.skip(f"the shortest base this run could make is {len(base)} characters long ({base}), over the 32 "
                        "the suite is written for")
        out = run(root, dict(os.environ), "-k", "on_purpose", "--basetemp", base)
        assert verdict(out, "test_fails_on_purpose") == ["FAILED"], out[-3000:]
        assert "characters long, over the" not in out, out[-3000:]
    finally:
        shutil.rmtree(made, ignore_errors=True)


def test_G20_7_a_test_whose_link_this_account_may_not_make_is_skipped_by_that_name(tmp_path):
    """A standard Windows user may not make links (WinError 1314); the suite copies its own stand-ins there, and a test
    that itself needs a real link makes it with make_link, which skips that test, saying so: never passed on a copy,
    never failed as a fault. A 1314 met anywhere else (Pit Board's own code) fails, as does another Windows error: no
    hook turns an error into a skip. Planted with the error itself, so it is read on every system."""
    root = plant(tmp_path)
    out = run(root, dict(os.environ), "-k", "real_link or 1314_outside or another_windows_error")
    assert [ln for ln in out.splitlines() if "test_planted.py::test_needs_a_real_link SKIPPED" in ln], out[-3000:]
    assert "this account may not make a link here (WinError 1314" in out, out[-3000:]
    assert verdict(out, "test_meets_1314_outside_make_link") == ["FAILED"], out[-3000:]
    assert verdict(out, "test_meets_another_windows_error") == ["FAILED"], out[-3000:]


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
