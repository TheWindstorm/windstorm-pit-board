"""P296 (G6.1): Git Bash, Claude Code's Bash tool on Windows, rewrites a word that starts with / into a Windows path
before the Python it starts sees it (seen 2026-12-14 on a Windows 11 test machine, twice: --step '/login' was stored
as C:/Program Files/Git/login, and an answer '/clear' likewise). bin/pitboard turns that rewriting off in Git Bash and
MSYS2 (MSYS_NO_PATHCONV=1 for Git for Windows, MSYS2_ARG_CONV_EXCL='*' for MSYS2) and gives the launcher's own path
in Windows form by cygpath, for every command but setup and uninstall: their --folder is a path the person types, and
~/proj or /c/x reaches Windows' Python only rewritten.

On Linux and macOS a stand-in uname, cygpath and python3 show what bin/pitboard hands Python; on the Windows leg the
real Git Bash runs it, and the stored ask holds each word as typed.
"""
import json
import os
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import winline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = os.path.join(ROOT, "bin", "pitboard")
ON_WINDOWS = sys.platform == "win32"
WORDS = ["/login", "/clear", "//x", "C:\\x"]
START = ["-I", "-c", 'import os; exec(os.environ.pop("PITBOARD_BOOT"))']   # P129: launch.py runs only whole


def stand_ins(tmp_path, system):
    """A python3 that writes its argv and the two variables, a uname that says system, a cygpath that gives C:/w/
    before the path it is handed."""
    fake = tmp_path / "bin"
    fake.mkdir()
    seen = tmp_path / "seen.json"
    (fake / "python3").write_text(
        "#!/bin/sh\n"
        f'[ "$1" = -I ] && [ "$2" = -c ] && [ "$3" = pass ] && exit 0\n'
        f"printf '%s\\0' \"${{MSYS_NO_PATHCONV-unset}}\" \"${{MSYS2_ARG_CONV_EXCL-unset}}\" \"$@\" > \"{seen}\"\n")
    (fake / "uname").write_text(f"#!/bin/sh\necho '{system}'\n")
    (fake / "cygpath").write_text('#!/bin/sh\n[ "$1" = -m ] && echo "C:/w/$2"\n')
    for name in ("python3", "uname", "cygpath"):
        (fake / name).chmod(0o755)
    return fake, seen


def hand(fake, seen, *argv):
    env = dict(os.environ, PATH=f"{fake}{os.pathsep}{NO_CLAUDE_PATH}")
    r = subprocess.run(["sh", LAUNCHER, *argv], capture_output=True, text=True, env=env, timeout=30)
    assert r.returncode == 0, r.stderr
    got = seen.read_bytes().decode().split("\0")[:-1]
    return got[0], got[1], got[2:]


@pytest.mark.skipif(ON_WINDOWS, reason="stand-ins as sh scripts on the PATH: Linux and macOS legs")
@pytest.mark.parametrize("command", ["add", "update", "answer", "done", "withdraw", "reopen", "list", "hook", "version"])
def test_G6_1_P296_in_git_bash_every_command_but_two_has_the_rewriting_off_and_the_launcher_in_windows_form(
        tmp_path, command):
    fake, seen = stand_ins(tmp_path, "MINGW64_NT-10.0-26100")
    off, excl, argv = hand(fake, seen, command, "--step", *WORDS)
    assert (off, excl) == ("1", "*"), (off, excl)
    assert argv[:3] == START and argv[3] == "C:/w/" + os.path.join(os.path.dirname(LAUNCHER), "../pitboard/launch.py")
    assert argv[4:] == [command, "--step", *WORDS]


@pytest.mark.skipif(ON_WINDOWS, reason="stand-ins as sh scripts on the PATH: Linux and macOS legs")
@pytest.mark.parametrize("command", ["setup", "uninstall"])
def test_G6_1_P296_setup_and_uninstall_keep_the_rewriting_for_the_folder_the_person_types(tmp_path, command):
    fake, seen = stand_ins(tmp_path, "MSYS_NT-10.0-26100")
    off, excl, argv = hand(fake, seen, command, "--folder", "/c/Users/you/proj")
    assert (off, excl) == ("unset", "unset")
    assert argv == [*START, os.path.dirname(LAUNCHER) + "/../pitboard/launch.py", command, "--folder", "/c/Users/you/proj"]


@pytest.mark.skipif(ON_WINDOWS, reason="stand-ins as sh scripts on the PATH: Linux and macOS legs")
@pytest.mark.parametrize("system", ["Linux", "Darwin", "CYGWIN_NT-10.0-26100"])
def test_G6_1_P296_elsewhere_nothing_changes_even_where_a_cygpath_is_on_the_path(tmp_path, system):
    fake, seen = stand_ins(tmp_path, system)
    off, excl, argv = hand(fake, seen, "add", "--step", *WORDS)
    assert (off, excl) == ("unset", "unset")
    assert argv == [*START, os.path.dirname(LAUNCHER) + "/../pitboard/launch.py", "add", "--step", *WORDS]


@pytest.mark.skipif(not ON_WINDOWS, reason="Git Bash: the Windows leg")
def test_G6_1_P296_on_windows_git_bash_hands_an_asks_words_to_pit_board_as_typed(tmp_path):
    bash = winline.git_bash()
    assert bash, "no Git Bash on this Windows machine"
    # The Python running this test first on Git Bash's PATH: a machine may have no Python of its own on it.
    env = dict(os.environ, PITBOARD_HOME=str(tmp_path / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC")
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
    env.pop("PITBOARD_LANE", None)

    def pb(*argv):
        r = subprocess.run([bash, LAUNCHER.replace("\\", "/"), *argv], capture_output=True, text=True,
                           encoding="utf-8", env=env, timeout=120)
        assert r.returncode == 0, (argv, r.stdout, r.stderr)
        return r.stdout

    assert pb("add", "--lane", "api", "--kind", "hand", "--yours", "login", "--title", "Log in",
              *[w for word in WORDS for w in ("--step", word)]).startswith("A1 recorded")
    assert pb("add", "--lane", "api", "--title", "Clear it?", "--suggested", "/clear").startswith("A2 recorded")
    pb("answer", "A2", "--lane", "api", "--answer", "/clear")
    asks = {a["ask"]: a for a in json.loads(pb("list", "--all", "--lane", "api", "--json"))["asks"]}
    assert asks["A1"]["steps"] == WORDS, asks["A1"]["steps"]
    assert (asks["A2"]["suggested"], asks["A2"]["answer"]) == ("/clear", "/clear"), asks["A2"]
