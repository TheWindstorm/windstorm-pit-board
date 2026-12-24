"""P145 (G21.4): Pit Board's own start fails plainly. A hook's start never ends with Claude Code's blocking code, never
in a traceback, and leaves its line in the hook log; a typed command on a computer where no Python runs says so in Pit
Board's words, with the step; the status line says that a file could not be read where the launcher ran a version anyway.

Seen before this row: with no python3 on the PATH a typed command ended 127 with the shell's own line ("exec: python:
not found"), and with the Store's stand-ins on Windows in Windows' words; a hook whose version's code raised at its
import ended 0 and left nothing in any log; and a status line drawn by a version the launcher fell back to said
nothing of it, where the hooks' log line did."""
import os
import subprocess
import sys

import pytest

from scratch import scratch_env
from test_g10_7_p253_code_that_raises_at_its_import_is_said_in_words import plant
from test_g6_2_p64_version_says_what_is_there import by_copy, world  # noqa: F401  (the fixture)

from pitboard import launch as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_sh = pytest.mark.skipif(os.name == "nt", reason="a PATH of made stand-ins is a folder of links here: Linux, macOS")
NONE_RUNS = "Pit Board needs Python 3.9 or newer and found none that runs"


def no_python(tmp_path, stand_in=False):
    """A PATH that holds what bin/pitboard calls and no Python; with stand_in, names that are there and are no Python,
    as the Microsoft Store's: they print a line of their own and end 9009 (113 through a shell)."""
    d = tmp_path / ("path-stand-in" if stand_in else "path-none")
    d.mkdir()
    for tool in ("sh", "dirname", "uname", "cat"):
        where = next(p for p in (os.path.join(x, tool) for x in ("/bin", "/usr/bin")) if os.path.exists(p))
        (d / tool).symlink_to(where)
    for name in ("python3", "python", "py") if stand_in else ():
        (d / name).write_text("#!/bin/sh\necho 'Python was not found; run without arguments to install'\nexit 113\n")
        (d / name).chmod(0o755)
    return str(d)


def typed(tmp_path, path, *argv):
    env = scratch_env({"HOME": str(tmp_path), "PATH": path, "PITBOARD_HOME": str(tmp_path / "pb")})
    return subprocess.run([os.path.join(ROOT, "bin", "pitboard"), *argv], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


@needs_sh
@pytest.mark.parametrize("stand_in", [False, True], ids=["no python at all", "names that are no python"])
def test_G21_4_P145_a_typed_command_with_no_python_says_what_is_missing_and_the_step(tmp_path, stand_in):
    path = no_python(tmp_path, stand_in)
    r = typed(tmp_path, path, "add", "--title", "x")
    assert (r.returncode, r.stdout) == (10, ""), (r.returncode, r.stdout, r.stderr)
    assert r.stderr.startswith("pitboard: " + NONE_RUNS + ", so nothing was done.\n"), r.stderr
    assert "Install Python" in r.stderr and "run the same command again." in r.stderr and "not found" not in r.stderr
    hook, status = typed(tmp_path, path, "hook", "stop"), typed(tmp_path, path, "status")
    assert (hook.returncode, hook.stdout, hook.stderr) == (0, "", "")
    assert (status.returncode, status.stdout, status.stderr) == (0, NONE_RUNS, "")
    assert not (tmp_path / "pb").exists()


@needs_sh
def test_G21_4_P145_control_the_same_path_with_a_python_runs(tmp_path):
    path = no_python(tmp_path)
    py = tmp_path / "path-none" / "py"                             # the last name asked for: the words are not said
    py.write_text(f"#!/bin/sh\nshift\nexec '{sys.executable}' \"$@\"\n")
    py.chmod(0o755)
    r = typed(tmp_path, path, "board")
    assert NONE_RUNS not in r.stderr and r.returncode not in (10, 127), (r.returncode, r.stderr)


def test_G21_4_P145_a_hook_whose_code_cannot_start_ends_0_in_quiet_and_leaves_its_log_line(world):
    home, pb, ver, reg = world
    plant(ver)
    r = by_copy(home, "hook", "stop")
    assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), (r.returncode, r.stdout, r.stderr)
    log = pb / "logs" / "pitboard.log"
    line = log.read_text(encoding="utf-8").splitlines()[-1] if log.exists() else "no log"
    assert line.endswith(f" stop - the launcher could not start Pit Board {ver.name} (ImportError); nothing run"), line


@pytest.mark.parametrize("argv,code", [(["hook", "stop"], 0), (["board"], 1), (["status"], 1)], ids=["hook", "board", "status"])
def test_G21_4_P145_a_choice_that_raises_is_said_and_never_a_traceback(tmp_path, monkeypatch, capsys, argv, code):
    (tmp_path / "logs").mkdir()
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path))

    def raises(**_):
        raise ValueError("planted")
    monkeypatch.setattr(L, "choose", raises)
    assert L.main(argv) == code
    out, err = capsys.readouterr()
    log = tmp_path / "logs" / "pitboard.log"
    if argv[0] == "hook":
        assert (out, err) == ("", "")
        assert "could not tell which version to run (ValueError); nothing run" in log.read_text(encoding="utf-8")
    else:
        assert out == "" and not log.exists()
        assert err.startswith("pitboard: the launcher could not tell which version of Pit Board to run (ValueError)")


@pytest.mark.parametrize("asks", [0, 1])
def test_G21_4_P145_the_status_line_says_that_a_file_could_not_be_read_where_a_version_ran_anyway(world, asks):
    """bad-versions cannot be read (a folder in its place): the plugin folder's own launcher runs its own version."""
    home, pb, ver, reg = world
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})

    def run(*argv, given=None):
        return subprocess.run([sys.executable, "-I", str(ver / "pitboard" / "launch.py"), *argv], env=env, timeout=60,
                              input=given or "", capture_output=True, text=True, encoding="utf-8")
    made = run("add", "--lane", "one", "--title", "Which colour?", "--kind", "decision",
               "--suggested", "Blue")
    assert made.returncode == 0, made.stderr
    if not asks:
        assert run("withdraw", "A1", "--lane", "one", "--reason", "planted").returncode == 0
    before = run("status", "--lane", "one").stdout
    assert ("1 ask" in before) == bool(asks) and "could not read" not in before, before
    (pb / "update").mkdir(exist_ok=True)
    (pb / "update" / "bad-versions").mkdir()
    after = run("status", "--lane", "one")
    said = "Pit Board could not read one of its files"
    assert after.returncode == 0 and said in after.stdout, (before, after)
    if asks:
        assert after.stdout.startswith(before + " · " + said), (before, after.stdout)
    assert "version" in after.stdout.split(said)[1], after.stdout           # the step, in each system's own form
    names = run("version").stdout
    assert "bad-versions" in names, names                                   # and that command names the file
