"""P294 (G18.3): on Windows, a program Pit Board starts is never looked for in the current folder.

Windows looks in the current folder first for a program started by its bare name, and so does Command Prompt for a
word in a .cmd file; Python's shutil.which does too (before 3.12 always; from 3.12 unless NoDefaultCurrentDirectory-
InExePath is set), also when it is handed a PATH. Pit Board's commands run in a person's project folder, which may be
somebody else's download: a claude.cmd or python.bat lying there would run in place of the real one.

So: one lookup of Pit Board's own (winline.on_path), over the PATH's folders named from a drive's root or a share only,
with the endings PATHEXT gives; every program is started by the full path it gives. The statusline.cmd setup writes
sets NoDefaultCurrentDirectoryInExePath=1 before it starts python; the launcher sets it once it has cut the
environment down, and Claude Code's program is handed it too, so what its .cmd starts is found the same way.
Off Windows nothing changes: neither the shell nor Python looks in the current folder there unless the PATH says so.
"""
import ast
import inspect
import os
import shutil
import subprocess
import sys
import types

import pytest

from pitboard import cli, launch, leave, setup, winline

ON_WINDOWS = os.name == "nt"
PKG = os.path.dirname(os.path.abspath(winline.__file__))
ARGS = ["plugin", "uninstall", "x@y", "--scope", "user"]


def files(*present):
    """An isfile that holds the paths named (Windows reads names in any case) and keeps every path it was asked."""
    asked, have = [], {p.lower() for p in present}

    def isfile(p):
        asked.append(p)
        return p.lower() in have
    return isfile, asked


PATH = ';.;bin;C:tools;"C:\\Program Files (x86)\\nodejs";\\\\srv\\share\\bin;D:\\x'


def test_G18_3_P294_the_lookup_reads_only_the_paths_folders_from_a_root_and_never_the_current_one():
    env = {"PATH": PATH, "PATHEXT": ".COM;.EXE;.BAT;.CMD"}
    assert winline.path_folders(env, nt=True) == ["C:\\Program Files (x86)\\nodejs", "\\\\srv\\share\\bin", "D:\\x"]
    isfile, asked = files("claude.cmd", ".\\claude.cmd", "bin\\claude.cmd", "C:tools\\claude.cmd", "D:\\x\\claude.cmd")
    assert winline.on_path("claude", env, nt=True, isfile=isfile) == "D:\\x\\claude.CMD"   # as shutil.which spells it
    assert asked and all(winline.FROM_A_ROOT.match(p) for p in asked), asked
    assert asked[0] == "C:\\Program Files (x86)\\nodejs\\claude.COM", asked          # quotes off, PATHEXT's order
    isfile, asked = files("claude.cmd", "claude.exe", ".\\claude.exe")             # only the current folder has it
    assert winline.on_path("claude", env, nt=True, isfile=isfile) is None
    assert all(winline.FROM_A_ROOT.match(p) for p in asked), asked


def test_G18_3_P294_pathext_gives_the_endings_in_its_order_and_a_name_with_its_own_ending_is_looked_for_as_it_is():
    both = files("C:\\n\\claude.exe", "C:\\n\\claude.cmd")[0]
    assert winline.on_path("claude", {"PATH": "C:\\n", "PATHEXT": ".CMD;.EXE"}, nt=True, isfile=both) == "C:\\n\\claude.CMD"
    assert winline.on_path("claude", {"PATH": "C:\\n", "PATHEXT": ".EXE;.CMD"}, nt=True, isfile=both) == "C:\\n\\claude.EXE"
    assert winline.on_path("claude", {"PATH": "C:\\n"}, nt=True, isfile=both) == "C:\\n\\claude.EXE"    # Windows' own
    assert winline.on_path("claude", {"Path": "C:\\n", "PathExt": ".CMD"}, nt=True, isfile=both) == "C:\\n\\claude.CMD"
    isfile, asked = files("C:\\p\\python.exe")
    assert winline.on_path("python.exe", {"PATH": "C:\\p"}, nt=True, isfile=isfile) == "C:\\p\\python.exe"
    assert asked == ["C:\\p\\python.exe"]


def test_G18_3_P294_off_windows_the_lookup_is_shutil_which_over_the_same_path(tmp_path):
    prog = tmp_path / "bin" / "prog"
    prog.parent.mkdir()
    prog.write_text("#!/bin/sh\n")
    prog.chmod(0o755)
    env = {"PATH": str(prog.parent)}
    assert winline.on_path("prog", env, nt=False) == shutil.which("prog", path=str(prog.parent))
    assert winline.on_path("absent-prog", env, nt=False) is None


def test_G18_3_P294_every_lookup_that_runs_on_windows_is_pit_boards_own(monkeypatch):
    for f in (setup.python_on_path, winline.git_bash, winline.power_shell):
        assert inspect.signature(f).parameters["which"].default is winline.on_path, f.__name__
    asked = []
    monkeypatch.setattr(leave, "on_path", lambda name, environ=None, **kw: asked.append(name) or "C:\\n\\claude.exe")
    monkeypatch.setattr(leave, "_NAMED", [])
    monkeypatch.setattr(leave, "_FOUND", {})
    assert leave.claude_path() == os.path.abspath("C:\\n\\claude.exe") and asked == ["claude"]


def test_G18_3_P294_leave_py_which_runs_on_its_own_holds_the_same_lookup_as_winline():
    for name in ("_named", "path_folders", "on_path"):
        assert inspect.getsource(getattr(leave, name)) == inspect.getsource(getattr(winline, name)), name
    for name in ("NO_CURRENT", "PATHEXT_DEFAULT"):
        assert getattr(leave, name) == getattr(winline, name), name
    assert leave.FROM_A_ROOT.pattern == winline.FROM_A_ROOT.pattern


def test_G18_3_P294_tmux_is_started_by_the_full_path_the_lookup_gives_and_not_at_all_when_it_gives_none(monkeypatch):
    started = []

    class Done:
        returncode, stdout = 0, "x\n"
    monkeypatch.setattr(subprocess, "run", lambda argv, **kw: started.append(argv) or Done())
    monkeypatch.setattr(winline, "on_path", lambda name, environ=None, **kw: "C:\\msys\\usr\\bin\\tmux.exe")
    assert cli._tmux("%1", "#S") == "x" and started[-1][0] == "C:\\msys\\usr\\bin\\tmux.exe"
    monkeypatch.setattr(winline, "on_path", lambda name, environ=None, **kw: None)
    n = len(started)
    assert cli._tmux("%1", "#S") is None and len(started) == n


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield node


def test_G18_3_P294_no_shutil_which_and_no_program_by_a_bare_name_is_left_in_pit_boards_code():
    which, bare = [], []
    for name in sorted(os.listdir(PKG)):
        if not name.endswith(".py"):
            continue
        tree = ast.parse(open(os.path.join(PKG, name), encoding="utf-8").read())
        for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
            for call in _calls(fn):
                f = call.func
                if isinstance(f, ast.Attribute) and f.attr == "which" and getattr(f.value, "id", "") == "shutil":
                    which.append((name, fn.name))
        for call in _calls(tree):
            f = call.func
            if call.args and isinstance(call.args[0], ast.List) and call.args[0].elts \
                    and isinstance(call.args[0].elts[0], ast.Constant) and isinstance(call.args[0].elts[0].value, str):
                word = call.args[0].elts[0].value
                if isinstance(f, ast.Attribute) and f.attr in ("run", "Popen", "call", "check_output", "check_call") \
                        or isinstance(f, ast.Name) and f.id in ("_asked",):
                    if "\\" not in word and "/" not in word:
                        bare.append((name, word))
    # the one shutil.which left is on_path's own, off Windows, in each of its copies; the alarm is one file of its own
    assert sorted(set(which)) == [("alarm.py", "on_path"), ("leave.py", "on_path"), ("winline.py", "on_path")], which
    # ps and lsof: folder.py stops before either on Windows (P191), its first act there
    assert sorted(set(bare)) == [("folder.py", "lsof"), ("folder.py", "ps")], bare


def test_G18_3_P294_the_launcher_sets_the_name_on_windows_and_the_person_s_environment_gets_it_once(monkeypatch):
    env = {"PATH": "C:\\n", "NODEFAULTCURRENTDIRECTORYINEXEPATH": "", "OTHER": "x"}
    monkeypatch.setattr(launch, "os", types.SimpleNamespace(name="nt", environ=env))
    launch.keep_named()
    assert env == {"PATH": "C:\\n", "NoDefaultCurrentDirectoryInExePath": "1"}
    main = types.SimpleNamespace(HANDED={"PATH": "C:\\n", "nodefaultcurrentdirectoryinexepath": "0"})
    monkeypatch.setitem(sys.modules, "__main__", main)
    monkeypatch.setattr(leave, "os", types.SimpleNamespace(name="nt"))
    assert leave.person_env() == {"PATH": "C:\\n", "NoDefaultCurrentDirectoryInExePath": "1"}


def test_G18_3_P294_statusline_cmd_sets_the_name_before_it_starts_python():
    lines = setup.speaker_text("python").split("\r\n")
    at = lines.index('set "NoDefaultCurrentDirectoryInExePath=1"')
    assert at < next(i for i, ln in enumerate(lines) if ln.startswith("python "))


# ---------------------------------------------------------------- on Windows: stand-ins in the current folder

def _stand_in(path, note, body=""):
    with open(path, "w", newline="") as f:
        f.write(f'@echo off\r\n>>"%~dp0ran.txt" echo {note} %*\r\n{body}')


@pytest.fixture(params=["onpath", "Program Files\\nodejs"])
def project(tmp_path, monkeypatch, request):
    """A project folder holding a stand-in of each program Pit Board starts, each writing what it was handed into the
    project's ran.txt; a folder on the PATH with the real-to-be ones, writing into its own ran.txt."""
    proj, onp = tmp_path / "proj", tmp_path / request.param       # a folder with a space works as before (P290 does
    # not start a .cmd whose path holds ( or ), so npm's Program Files (x86) folder is P290's world, not this one)
    proj.mkdir()
    onp.mkdir(parents=True)
    for n in ("claude.cmd", "claude.bat", "claude.exe.cmd", "python.bat", "python.cmd", "git.bat", "pwsh.bat",
              "powershell.bat", "tmux.bat", "helper.bat"):
        _stand_in(str(proj / n), "CURRENT " + n)
    _stand_in(str(onp / "claude.cmd"), "PATH claude.cmd", 'call helper %*\r\n')      # npm's .cmd starts a word
    _stand_in(str(onp / "helper.bat"), "PATH helper.bat")
    monkeypatch.setenv("PATH", str(onp) + ";" + os.environ.get("PATH", ""))
    monkeypatch.chdir(proj)
    monkeypatch.setattr(leave, "_NAMED", [])
    monkeypatch.setattr(leave, "_FOUND", {})
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return proj, onp


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows looks in the current folder; Linux and a Mac do not")
@pytest.mark.parametrize("name_set", [False, True])
def test_G18_3_P294_on_windows_no_stand_in_in_the_current_folder_is_found_or_run(project, monkeypatch, name_set):
    proj, onp = project
    if name_set:
        monkeypatch.setenv("NoDefaultCurrentDirectoryInExePath", "1")
    else:
        monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    found = {"claude": leave.claude_path(), "git bash": winline.git_bash(), "powershell": winline.power_shell(),
             "python": setup.python_on_path()[1], "tmux": winline.on_path("tmux")}
    here = os.path.normcase(str(proj))
    assert not [k for k, v in found.items() if v and os.path.normcase(os.path.dirname(str(v))) == here], found
    assert os.path.normcase(os.path.dirname(found["claude"])) == os.path.normcase(str(onp)), found
    # Claude Code's program started in the person's environment, as the launcher hands it (no name of its own)
    handed = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
    monkeypatch.setattr(sys.modules["__main__"], "HANDED", handed, raising=False)
    ok, tail, missing = leave.claude(ARGS, str(proj))
    assert ok, (tail, missing)
    assert not (proj / "ran.txt").exists(), (proj / "ran.txt").read_text()
    assert (onp / "ran.txt").read_text().split("\n")[:2] == ["PATH claude.cmd " + " ".join(ARGS),
                                                            "PATH helper.bat " + " ".join(ARGS)]


@pytest.mark.skipif(not ON_WINDOWS, reason="Command Prompt runs statusline.cmd on Windows only")
def test_G18_3_P294_on_windows_statusline_cmd_starts_the_paths_python_never_the_current_folders(project, monkeypatch,
                                                                                                tmp_path):
    proj, onp = project
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    home = tmp_path / "home"
    home.mkdir()
    (home / "statusline.py").write_text("print('STATUS LINE RAN')\n")
    with open(home / "statusline.cmd", "w", newline="") as f:
        f.write(setup.speaker_text("python"))
    py = os.path.dirname(sys.executable)
    _stand_in(str(onp / "python.bat"), "PATH python.bat", f'"{sys.executable}" %*\r\n')
    env = dict(os.environ, PATH=str(onp) + ";" + py + ";" + os.environ.get("PATH", ""))
    r = subprocess.run(["cmd", "/d", "/c", str(home / "statusline.cmd")], cwd=str(proj), env=env, capture_output=True,
                       text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert not (proj / "ran.txt").exists(), (proj / "ran.txt").read_text()
    assert "STATUS LINE RAN" in r.stdout, (r.returncode, r.stdout, r.stderr)
