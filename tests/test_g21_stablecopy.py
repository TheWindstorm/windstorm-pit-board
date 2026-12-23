"""G21.4 / G7.1 step 5 (plan 1.16): the session-start hook refreshes the stable launcher copy."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import as_agent
from pitboard import __version__, stablecopy as SC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = __version__
OLD_LAUNCH = b"# a launcher from an earlier release\n" + open(os.path.join(ROOT, "pitboard", "launch.py"), "rb").read()
OLD_BIN = open(os.path.join(ROOT, "bin", "pitboard"), "rb").read()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake HOME whose plugin cache holds this code as an installed version, and a Pit Board home
    set up by an earlier release (its launcher differs, no copied-from)."""
    home, pb = tmp_path / "home", tmp_path / "pb"
    claude = home / ".claude"
    ver = claude / "plugins" / "cache" / "mk" / "windstorm-pit-board" / V
    shutil.copytree(os.path.join(ROOT, "pitboard"), ver / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), ver / "bin")
    (claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@mk": [{"scope": "user", "installPath": str(ver), "version": V}]}}))
    (pb / "bin").mkdir(parents=True)
    (pb / "pitboard").mkdir()
    (pb / "update").mkdir()
    (pb / "bin" / "pitboard").write_bytes(OLD_BIN)
    os.chmod(pb / "bin" / "pitboard", 0o755)
    (pb / "pitboard" / "launch.py").write_bytes(OLD_LAUNCH)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.delenv("PITBOARD_SELF_UPDATE", raising=False)
    monkeypatch.setattr(SC, "CHECK_SECONDS", 120)   # the check's limit is the test's own, not 3 s of a loaded machine's time
    return home, pb, ver


def go(w, cfg=None, root=None):
    home, pb, ver = w
    return SC.refresh(str(pb), cfg or {"self_update": True}, root=str(root or ver), claude_dir=str(home / ".claude"))


def copy_of(pb):
    return (pb / "bin" / "pitboard").read_bytes(), (pb / "pitboard" / "launch.py").read_bytes()


def new_of(ver):
    return (ver / "bin" / "pitboard").read_bytes(), (ver / "pitboard" / "launch.py").read_bytes()


def leftovers(pb):
    return [n for d in (pb, pb / "bin", pb / "pitboard") for n in os.listdir(d)
            if n.startswith(".refresh-") or n.endswith(".tmp")]


def test_G21_4_refresh_replaces_an_older_copy_after_its_check(world):
    home, pb, ver = world
    assert go(world) == f"stable launcher before-0.1.2 -> {V}, backup kept"
    assert copy_of(pb) == new_of(ver) and (pb / "pitboard" / "copied-from").read_text() == V + "\n"
    assert (pb / "pitboard" / "launch.py.prev").read_bytes() == OLD_LAUNCH     # one backup of what it replaced
    assert not (pb / "bin" / "pitboard.prev").exists()                          # the same file is not backed up
    assert os.access(pb / "bin" / "pitboard", os.X_OK) and leftovers(pb) == []
    assert go(world) is None                                                    # up to date: nothing more



def test_G21_4_P222_after_an_update_the_status_lines_road_runs_the_new_launcher(world, monkeypatch):
    """P222, what the person gets first: after an update the home's copy is the new launcher, run by the road the
    status line takes on this system (Windows: python -I <home>/pitboard/launch.py, pitboard/winline.py; elsewhere
    statusline.sh runs <home>/bin/pitboard), and its version line is the new version's. Red first on the Windows leg:
    the check could not start bin/pitboard, a #!/bin/sh file (WinError 193), so the copy stayed the earlier release's
    and answered its own version. The form last: the check runs the copy as this system starts it."""
    home, pb, ver = world
    old = b"print('0.0.1 (installed by an earlier release)')\n"
    (pb / "pitboard" / "launch.py").write_bytes(old)
    ran, real = [], subprocess.run

    def run(argv, *a, **k):
        ran.append([str(x) for x in argv])
        return real(argv, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(SC.subprocess, "run", run)
        said = go(world)
    road = ([sys.executable, "-I", str(pb / "pitboard" / "launch.py"), "version"] if os.name == "nt"
            else [str(pb / "bin" / "pitboard"), "version"])
    r = subprocess.run(road, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=120)
    first = (r.stdout.splitlines() or [""])[0]
    assert (r.returncode, first.split(" (installed ")[0]) == (0, V), (said, r.returncode, r.stdout, r.stderr)
    assert said == f"stable launcher before-0.1.2 -> {V}, backup kept"
    assert copy_of(pb) == new_of(ver) and (pb / "pitboard" / "launch.py.prev").read_bytes() == old
    assert len(ran) == 1, ran                                                     # the form, last
    if os.name == "nt":
        assert ran[0][:2] == [sys.executable, "-I"] and ran[0][3:] == ["version"], ran
        assert ran[0][2].endswith(os.path.join("pitboard", "launch.py")), ran
    else:
        assert ran[0][1:] == ["version"] and ran[0][0].endswith(os.path.join("bin", "pitboard")), ran


def test_G21_4_refresh_never_writes_older_over_newer(world):
    home, pb, ver = world
    (pb / "pitboard" / "copied-from").write_text("9.9.9\n")
    assert go(world) is None and copy_of(pb) == (OLD_BIN, OLD_LAUNCH)


def test_G21_4_refresh_mends_a_torn_copy(world):
    home, pb, ver = world
    (pb / "pitboard" / "copied-from").write_text(V + "\n")                     # marker says ours, files do not
    assert go(world) == f"stable launcher {V} -> {V}, backup kept" and copy_of(pb) == new_of(ver)


def test_G21_4_refresh_only_from_a_good_installed_version_with_self_update_on(world):
    home, pb, ver = world
    assert go(world, cfg={"self_update": False}) is None
    assert go(world, root=ROOT) is None                                         # a checkout, not the cache
    (pb / "update" / "bad-versions").write_text(V + "\n")
    assert go(world) is None
    assert copy_of(pb) == (OLD_BIN, OLD_LAUNCH) and not (pb / "pitboard" / "copied-from").exists()


def test_G21_4_refresh_never_makes_a_copy(world):
    home, pb, ver = world
    shutil.rmtree(pb / "pitboard")
    assert go(world) is None and not (pb / "pitboard").exists()


def test_G21_4_same_files_get_the_marker_only(world):
    home, pb, ver = world
    for rel in ("launch.py", "leave.py"):
        (pb / "pitboard" / rel).write_bytes((ver / "pitboard" / rel).read_bytes())
    assert go(world) is None and (pb / "pitboard" / "copied-from").read_text() == V + "\n"
    assert not (pb / "pitboard" / "launch.py.prev").exists()


with open(os.path.join(ROOT, "pitboard", "launch.py"), "rb") as _f:
    END = _f.read().rstrip(b"\n").rsplit(b"\n", 1)[-1] + b"\n"     # P129: the home's launcher runs a whole file only


@pytest.mark.parametrize("broken, limit, why", [
    (b"raise SystemExit(3)\n" + END, 120, "answered exit 3"),
    (b"print('not a version line')\n" + END, 120, "answered exit 0"),
    (b"import time\ntime.sleep(30)\n" + END, 1, "did not answer in 1 s"),
    (b"raise SystemExit(3)\n", 120, "answered exit 12"),        # P129: not whole, so it never ran (G6.3)
])
def test_G21_4_a_broken_launcher_never_replaces_a_working_one(world, monkeypatch, broken, limit, why):
    home, pb, ver = world
    if os.name == "nt":                 # there no sh launcher reads the last line first: Python runs the file itself
        why = why.replace("exit 12", "exit 3")
    # only the timeout case leans on the limit; the others get the test's own, not 1 s of a loaded machine's time
    monkeypatch.setattr(SC, "CHECK_SECONDS", limit)
    (ver / "pitboard" / "launch.py").write_bytes(broken)
    assert go(world) == f"stable launcher: this hook left the copy as it was (it read before-0.1.2 when it started): the {V} launcher {why}"
    assert copy_of(pb) == (OLD_BIN, OLD_LAUNCH) and leftovers(pb) == []
    assert not (pb / "pitboard" / "copied-from").exists() and not (pb / "pitboard" / "launch.py.prev").exists()


def test_G21_4_many_hooks_at_once_leave_one_whole_copy(world):
    """Twelve real session-start hooks of one home at the same moment, as after a reboot."""
    home, pb, ver = world
    env = dict(os.environ, HOME=str(home), PITBOARD_HOME=str(pb))
    env.pop("CLAUDE_ENV_FILE", None)
    procs = [subprocess.Popen([str(ver / "bin" / "pitboard"), "hook", "session-start"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) for _ in range(12)]
    for i, p in enumerate(procs):       # each has its input at once, as Claude Code gives it: a hook waits 3 s for it (P353)
        with p.stdin:
            p.stdin.write(json.dumps({"session_id": f"s{i}", "source": "resume", "cwd": str(home / f"lane{i}")}).encode())
        p.stdin = None
    outs = [p.communicate(timeout=120) for p in procs]
    assert [p.returncode for p in procs] == [0] * 12 and all(e == b"" for _, e in outs)
    assert all(json.loads(o)["hookSpecificOutput"]["hookEventName"] == "SessionStart" for o, _ in outs)
    assert copy_of(pb) == new_of(ver) and (pb / "pitboard" / "copied-from").read_text() == V + "\n"
    assert (pb / "pitboard" / "launch.py.prev").read_bytes() == OLD_LAUNCH and leftovers(pb) == []
    log = (pb / "logs" / "pitboard.log").read_text()
    assert log.count(f"stable launcher before-0.1.2 -> {V}, backup kept") >= 1   # a hook slowed past its check keeps the copy
    argv, _ = as_agent([pb / "bin" / "pitboard", "version"], env)        # on Windows by Git Bash (env has its Python)
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
    assert r.returncode == 0 and r.stdout.startswith(f"{V} (installed {V}")
