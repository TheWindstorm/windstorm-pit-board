"""P260 (G7.0): on a Windows machine where python.org's install manager is the only Python and no runtime is
installed, a launch of python, python3 or py can install a runtime and ask nothing ("any launch command will try to
install the requested version", python.org's Windows documentation, read 2026-12-11; seen by another skill of this
family in a wiped Windows 11 seat over ssh, 2026-12-11: python3 -I -c pass installed 3.14.11 and asked nothing; not
seen with Pit Board). PYTHON_MANAGER_AUTOMATIC_INSTALL=0 stops it, given before the launch in the shell that runs it.

Pit Board's launches that are not run by a Python already started:
- each hooks.json command (sh: Git Bash on Windows) and bin/pitboard: `export PYTHON_MANAGER_AUTOMATIC_INSTALL=0;`
  before the first python word, and the variable reaches the Python they start;
- statusline.cmd (cmd.exe, from either shell): `set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"` as its second line;
- the fallback status line setting, written where the .cmd cannot be named (one line Git Bash and PowerShell both
  run, so no variable form of one shell): it names the Python setup ran under by its own path, a runtime's
  python.exe, never the bare python; setup refuses, in words, a Python whose path is an app execution alias
  (WindowsApps) and a path neither shell reads as one bare word, even in Windows' short form.
"""
import hashlib
import json
import os
import re
import stat
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import setup as S
from test_g10_5_p191_the_status_line_on_windows import as_windows, run, world  # noqa: F401 (world: a fixture)
from test_g10_5_p217_on_windows_a_status_line_with_no_python_says_so import user
from test_g21_p210_on_windows_the_hooks_python import every_road

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAR = "PYTHON_MANAGER_AUTOMATIC_INSTALL"
EXPORT = f"export {VAR}=0"
LAUNCH = re.compile(r"(?<![\w$./-])(?:python3?|py)(?![\w.-])")
ON_WINDOWS = sys.platform == "win32"


def test_G7_0_P260_every_hook_command_and_the_launcher_set_the_variable_before_the_first_python_word():
    roads = every_road()
    assert len(roads) >= 7, sorted(roads)
    late = {}
    for name, text in roads.items():
        body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        first = LAUNCH.search(body)
        at = body.find(EXPORT + ";") if "\n" not in body.strip() else body.find(EXPORT)
        if at < 0 or (first and first.start() < at):
            late[name] = body[:160]
    assert not late, late


@pytest.mark.skipif(ON_WINDOWS, reason="a stand-in python3 as an sh script on the PATH: Linux and macOS legs")
def test_G7_0_P260_the_variable_reaches_the_python_each_hook_and_the_launcher_start(tmp_path):
    fake = tmp_path / "bin"
    fake.mkdir()
    seen = tmp_path / "seen.txt"
    (fake / "python3").write_text(f'#!/bin/sh\necho "${{{VAR}-unset}} $1 $2" >> "{seen}"\nexit 0\n')
    (fake / "python3").chmod(0o755)
    root = tmp_path / "plugin"
    (root / "pitboard").mkdir(parents=True)
    (root / "pitboard" / "launch.py").write_text("")
    env = {k: v for k, v in os.environ.items() if k != VAR}
    env.update(PATH=f"{fake}{os.pathsep}{NO_CLAUDE_PATH}", CLAUDE_PLUGIN_ROOT=str(root), HOME=str(tmp_path))
    for name, text in every_road().items():
        seen.write_text("")
        if name == "bin/pitboard":
            argv = ["sh", os.path.join(ROOT, "bin", "pitboard"), "version"]
        else:
            argv = ["sh", "-c", text]
        r = subprocess.run(argv, input="{}", capture_output=True, text=True, env=env, timeout=30)
        lines = [l for l in seen.read_text().splitlines() if l]
        assert r.returncode == 0 and lines, (name, r.returncode, r.stderr, lines)
        assert all(l.split()[0] == "0" for l in lines), (name, lines)


def test_G7_0_P260_statusline_cmd_sets_the_variable_on_its_second_line_before_the_python_line():
    for word in ("python", "C:/Python314/python.exe", "C:/PROGRA~1/PYTHON~1/python.exe"):
        lines = S.speaker_text(word).split("\r\n")
        assert lines[0] == "@echo off" and lines[1] == f'set "{VAR}=0"', lines[:3]
        launch = next(i for i, l in enumerate(lines) if l.startswith(f"{word} -I "))
        assert launch > 1, lines


def fallback(home, monkeypatch, exe, short=None):
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", False)                     # the .cmd cannot be named: the fallback setting
        m.setattr(sys, "executable", exe)
        m.setattr(S, "short_path", lambda p: short)
        return S.windows_setting(str(home / ".pitboard"))[0]


@pytest.mark.parametrize("exe, short, word", [
    ("C:\\Users\\you\\AppData\\Local\\Python\\pythoncore-3.14-64\\python.exe", None,
     "C:/Users/you/AppData/Local/Python/pythoncore-3.14-64/python.exe"),
    ("C:\\Program Files\\Python313\\python.exe", "C:\\PROGRA~1\\PYTHON~1\\python.exe", "C:/PROGRA~1/PYTHON~1/python.exe"),
], ids=["the manager's runtime", "a space, by its short form"])
def test_G7_0_P260_the_fallback_setting_names_the_started_pythons_own_path_as_one_bare_word(tmp_path, monkeypatch,
                                                                                         exe, short, word):
    home = user(tmp_path, monkeypatch, "pbplain")                # the PATH's python answers: still not the bare word
    line = fallback(home, monkeypatch, exe, short)
    w = str(home / ".pitboard" / "statusline.py").replace(os.sep, "/")
    assert line == f'{word} -I "{w}"', line
    assert not line.startswith("python ")
    first = line.split(" ", 1)[0]
    assert S._bare(first) == first                             # one bare word: Git Bash and PowerShell read it alike


@pytest.mark.parametrize("exe, short, said", [
    ("C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe", None, "app execution alias"),
    ("C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\python3.exe", None, "app execution alias"),
    ("C:\\pya&b\\python.exe", None, "'&'"),
    ("C:\\py a&b\\python.exe", "C:\\PYA&B~1\\python.exe", "'&'"),
], ids=["the alias", "the python3 alias", "an ampersand, no short form", "an ampersand kept in the short form"])
def test_G7_0_P260_setup_refuses_a_fallback_python_it_cannot_name_or_that_is_an_alias_in_words(tmp_path, monkeypatch,
                                                                                             exe, short, said):
    home = user(tmp_path, monkeypatch, "pbplain")
    with pytest.raises(S.Stop) as e:
        fallback(home, monkeypatch, exe, short)
    words = " ".join(str(e.value).split())
    assert said in words and "Nothing changed." in words, words


def test_G7_0_P260_the_fallbacks_line_says_the_one_next_step_after_its_python_moves():
    line = " ".join(S.no_python_line("'&'").split())
    assert ("The setting names the Python setup ran under by its own path: if that Python is moved or removed, "
            "run setup again.") in line, line


def _own_stops_then_settles(world, monkeypatch, exe):
    """P20 for the fallback's two stops: setup --minimal, the plan and --apply, on Windows where the .cmd is not
    written, with setup running under `exe`: each ends 6 with one block and changes nothing; then the step as printed
    (setup run under a Python's own python.exe at a plain path, as a python on the PATH gives it) and setup ends 0."""
    from test_g6_3_p20_one_block import block_faults
    home = world["home"]
    before = (home / ".claude" / "settings.json").read_bytes()
    faults = []
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", False)                                 # the fallback setting, not the .cmd
        m.setattr(S, "python_on_path", lambda: ("yes", "C:\\Python314\\python.exe"))
        m.setattr(sys, "executable", exe)
        m.setattr(S, "short_path", lambda p: None)
        for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
            code, out, err = run(*argv)
            faults += [f"{' '.join(argv)}: {f}" for f in ([f"exit {code}"] if code != 6 else []) + block_faults(err)]
        last = err
    faults += [] if (home / ".claude" / "settings.json").read_bytes() == before else ["the setting changed"]
    faults += [] if not (home / ".pitboard" / "statusline.py").exists() else ["the wrapper was written"]
    with monkeypatch.context() as m:                                     # the step: this test's own Python, plain
        as_windows(m)
        m.setattr(S, "CMD_RUNS", False)
        m.setattr(S, "python_on_path", lambda: ("yes", "C:\\Python314\\python.exe"))
        code, out, err = run("setup", "--minimal", "--apply")
    faults += [] if code == 0 else [f"setup once more after the step: exit {code}\n{out}{err}"]
    assert not faults, "\n".join(faults) + "\n" + last
    return last


def test_G7_0_P260_an_alias_setup_runs_under_ends_with_one_block_and_its_step_works(world, monkeypatch):
    err = _own_stops_then_settles(world, monkeypatch, "C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe")
    said = " ".join(err.split())                                         # the block's lines are wrapped
    assert "is an app execution alias" in said and "Add python.exe to PATH" in said, err


def test_G7_0_P260_a_path_of_its_own_python_no_shell_names_ends_with_one_block_and_its_step_works(world, monkeypatch):
    err = _own_stops_then_settles(world, monkeypatch, "C:\\pya&b\\python.exe")
    said = " ".join(err.split())
    assert "cannot be named in the status line setting" in said and "Add python.exe to PATH" in said, err


def _blob(path):
    """Git's id of a file's bytes, as `git rev-parse HEAD:<path>` says it (LF on every system, by .gitattributes)."""
    with open(path, "rb") as f:
        data = f.read()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def test_G7_0_P260_the_proven_line_names_the_hook_lines_hooks_json_holds_now():
    """P260's proven line was seen with hooks.json at one blob: a change to the hook lines since is said here, so the
    line never outlives the lines it was seen with (the maintainer's ruling of 2026-12-12)."""
    with open(os.path.join(ROOT, "PROMISES.json"), encoding="utf-8") as f:
        row = next(r for r in json.load(f)["rows"] if r["id"] == "P260")
    named = re.findall(r"\bblob ([0-9a-f]{40})\b", row.get("proven") or "")
    assert len(named) == 1, row.get("proven")
    assert named[0] == _blob(os.path.join(ROOT, "hooks", "hooks.json")), (
        "hooks/hooks.json changed since P260's proven line was seen: see it again on a manager-only seat, then write "
        "the line again with the new blob")
