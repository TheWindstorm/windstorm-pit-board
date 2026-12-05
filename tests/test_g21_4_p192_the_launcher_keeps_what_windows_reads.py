"""P192 (G21.4): on Windows the launcher keeps the names Windows' Python reads with no name in Pit Board's code.

Read 2026-12-05 in the 0.1.5 release head: the launcher's first act (P56, launch.keep_named) drops every name not in
launch.NAMES. NAMES held HOME and not USERPROFILE, HOMEDRIVE or HOMEPATH, and since Python 3.8 os.path.expanduser on
Windows reads USERPROFILE, else HOMEDRIVE with HOMEPATH, and never HOME: with all three gone it leaves "~" as it is. So
on Windows every road through the launcher (bin/pitboard, the hooks, the status line) took Claude Code's folder and
Pit Board's home as "~\\.claude" and "~\\.pitboard" under the current folder. Windows' Python also reads PATHEXT in
shutil.which (from 3.9 to 3.11 a PATH search finds no claude.exe without it) and SYSTEMROOT for Winsock, which
socket.gethostname needs (Pit Board's machine name when PITBOARD_MACHINE is not set).

The first two run on every system: ntpath is Windows' own path code, importable everywhere. The last runs the launcher
as a program, the hooks' road and bin/pitboard's, from an empty folder, on the Windows leg for real.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import __version__, launch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS_READS = ("USERPROFILE", "HOMEDRIVE", "HOMEPATH", "PATHEXT", "SYSTEMROOT")


def kept_after_the_first_act(env, code):
    """Run the real launcher's first act in a child with exactly `env`, then `code`; its printed lines."""
    prog = ("import sys; sys.path.insert(0, %r); from pitboard import launch; launch.keep_named()\n" % ROOT) + code
    r = subprocess.run([sys.executable, "-I", "-c", prog], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       timeout=60)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    return r.stdout.decode("utf-8").splitlines()


def base_env():
    env = {"PATH": NO_CLAUDE_PATH, "HOME": "/home/you"}
    if sys.platform == "win32":                     # a child Python on Windows starts only with these
        env.update({k: os.environ[k] for k in ("SYSTEMROOT",) if k in os.environ})
    return env


def test_G21_4_P192_the_launcher_keeps_every_name_windows_python_reads_for_the_home_and_programs():
    env = dict(base_env(), USERPROFILE="C:\\Users\\you", HOMEDRIVE="C:", HOMEPATH="\\Users\\you",
               PATHEXT=".COM;.EXE;.BAT;.CMD", SYSTEMROOT="C:\\Windows", PB_NOT_KEPT="x")
    got = kept_after_the_first_act(env, "import os\nfor k in sorted(os.environ): print(k)")
    assert [k for k in WINDOWS_READS if k not in got] == [], got
    assert "PB_NOT_KEPT" not in got                                   # the filter itself still holds


@pytest.mark.parametrize("given,home", [
    ({"USERPROFILE": "C:\\Users\\you"}, "C:\\Users\\you"),
    ({"HOMEDRIVE": "D:", "HOMEPATH": "\\Users\\you"}, "D:\\Users\\you"),
], ids=["userprofile", "homedrive-homepath"])
def test_G21_4_P192_after_the_launchers_first_act_windows_python_still_finds_the_home(given, home):
    got = kept_after_the_first_act(dict(base_env(), **given),
                                   "import ntpath\nprint(ntpath.expanduser('~'))\n"
                                   "print(ntpath.join(ntpath.expanduser('~'), '.pitboard'))")
    assert got == [home, home + "\\.pitboard"], got


@pytest.fixture
def installed(tmp_path):
    """A made account: Pit Board's version folder installed where the launcher looks, and an empty project folder."""
    home = tmp_path / "home"
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), v / "bin")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}))
    proj = tmp_path / "proj"
    proj.mkdir()
    env = {"PATH": NO_CLAUDE_PATH, "HOME": str(home), "USERPROFILE": str(home), "PITBOARD_MACHINE": "studio-1",
           "CLAUDE_PLUGIN_ROOT": str(v)}
    if sys.platform == "win32":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "PATHEXT") if k in os.environ})
        env.update(HOMEDRIVE=os.path.splitdrive(str(home))[0], HOMEPATH=os.path.splitdrive(str(home))[1])
    return {"home": home, "v": v, "proj": proj, "env": env}


@pytest.mark.parametrize("argv,stdin", [
    (["add", "--title", "Merge now?", "--suggested", "ok"], b""),
    (["hook", "session-start"], json.dumps({"session_id": "491fc210-0721-4fac-a44f-4ddaab42d465",
                                            "source": "startup", "cwd": "."}).encode()),
], ids=["bin-pitboard-road", "hooks-road"])
def test_G21_4_P192_the_launcher_run_as_a_program_finds_the_home_from_an_empty_folder(installed, argv, stdin):
    """The launcher as bin/pitboard and the hooks start it: python -I <version folder>/pitboard/launch.py, from the
    person's project folder. Nothing is made in that folder, and the home it reads is the account's. bin/pitboard is
    typed in a terminal, where Claude Code gives no CLAUDE_PLUGIN_ROOT; its `add` writes the ask into the home (`version`
    reads no home: the launcher falls back to its own folder, so on the 0.1.5 head it passed on Windows too)."""
    env = dict(installed["env"])
    if argv[0] != "hook":
        del env["CLAUDE_PLUGIN_ROOT"]
        env["PITBOARD_LANE"] = "api"
    r = subprocess.run([sys.executable, "-I", str(installed["v"] / "pitboard" / "launch.py"), *argv], input=stdin,
                       cwd=str(installed["proj"]), env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=120)
    said = (r.stdout + r.stderr).decode("utf-8", "replace")
    assert os.listdir(installed["proj"]) == [], (os.listdir(installed["proj"]), said)
    assert r.returncode == 0 and "no installed version" not in said, said
    if argv[0] == "hook":
        log = installed["home"] / ".pitboard" / "logs" / "pitboard.log"
        assert log.exists() and "session-start" in log.read_text(encoding="utf-8"), said
    else:
        assert "A1" in said and (installed["home"] / ".pitboard").is_dir(), said
