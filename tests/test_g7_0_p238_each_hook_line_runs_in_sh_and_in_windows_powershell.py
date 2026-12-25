"""P238, P262, P264 (G7.0): each command in hooks/hooks.json runs, and does its work, in both shells Claude Code may
hand it: sh (Linux, macOS, Git Bash) and, on a Windows with no Git Bash, Windows PowerShell 5.1. Each tries python3,
python, then py -3. Where no Python can run, the person hears it once, at the session's start, with the one next step,
and no hook fails.

Seen 2026-12-17 inside a Claude Code session on Windows 10 with Git hidden: the lines went to PowerShell, did not parse
there and ended 1 at every start, prompt and end. Seen the same day in PowerShell 5.1: a line can parse with no error
and still lose the first statement after its block comment, so these tests run each line and read what it did.

Worlds: a real Python as python3, as python and as py only; no Python at all; stand-ins that end 9009 (the Store's
alias) and 6 (the install manager with no runtime). The powershell.exe cases run on Windows only, the sh cases on
every system.
"""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from pitboard import winline
from hookline import AFTER                              # "#>;": where a line's PowerShell part begins

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = os.name == "nt"
SID = "00000000-0000-4000-8000-0000000000d8"
with open(os.path.join(ROOT, "hooks", "hooks.json"), encoding="utf-8") as _f:
    LINES = {h["command"].split(" hook ")[-1].split()[0].rstrip(";"): h["command"]
             for groups in json.load(_f)["hooks"].values() for g in groups for h in g["hooks"]}
EVENTS = ["session-start", "user-prompt-submit", "pre-tool-use", "stop", "cwd-changed", "session-end"]
SH = shutil.which("sh") or winline.git_bash()
SHELLS = ["sh"] + (["powershell"] if WINDOWS else [])
OF_WINDOWS = ("LOCALAPPDATA", "PSMODULEPATH", "PSMODULEANALYSISCACHEPATH", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA",
              "COMMONPROGRAMFILES", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP")

# What a hook line starts in place of Pit Board's launcher: it writes down how it was started and answers.
LAUNCH = """import json, os, sys
said = sys.stdin.buffer.read().decode("utf-8")
with open(os.environ["SEEN"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin": said, "auto": os.environ.get("PYTHON_MANAGER_AUTOMATIC_INSTALL"),
                        "isolated": sys.flags.isolated}) + "\\n")
sys.stdout.buffer.write("answer \\u00b7 \\u00e9 \\U0001f534\\n".encode("utf-8"))
sys.exit(int(os.environ.get("ENDS", "0")))
"""
SAID = json.dumps({"session_id": SID, "source": "startup", "prompt": "h\u00e9 \u00b7 \U0001f534"}, ensure_ascii=False)


def test_G7_0_P238_the_six_lines_are_read():
    assert sorted(LINES) == sorted(EVENTS)


def program(folder, name, text_sh, text_cmd):
    if WINDOWS:                                             # Git Bash runs a script by its name; PowerShell the .cmd
        with open(os.path.join(folder, name + ".cmd"), "w", newline="") as f:
            f.write(text_cmd.replace("\n", "\r\n"))
    path = os.path.join(folder, name)
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write(text_sh)
    os.chmod(path, 0o755)


def path_with(tmp_path, pythons):
    """A PATH of its own: the system's few programs a line may use, and `pythons`: {name: "real" or a stand-in's exit
    code}. A name that is not there is absent."""
    folder = tmp_path / "bin"
    folder.mkdir(parents=True)
    for name, kind in pythons.items():
        if kind == "real":
            py = sys.executable.replace("\\", "/")
            shift = 'shift; ' if name == "py" else ""
            program(folder, name, f'#!/bin/sh\n[ "{name}" != py ] || [ "$1" = -3 ] || exit 77\n{shift}exec "{py}" "$@"\n',
                    f'@echo off\n"{sys.executable}" {"%2 %3 %4 %5 %6 %7" if name == "py" else "%*"}\n@exit /b %ERRORLEVEL%\n')
        else:
            program(folder, name, f"#!/bin/sh\necho 'a stand-in: no Python' >&2\nexit {kind % 256}\n",
                    f"@echo a stand-in: no Python 1>&2\n@exit /b {kind}\n")
    if WINDOWS:
        root = os.environ["SystemRoot"]
        # Not the Windows folder itself: python.org's launcher for all accounts puts a real py.exe there (CI's runner).
        return os.pathsep.join([str(folder), root + "\\System32", root + "\\System32\\WindowsPowerShell\\v1.0"])
    os.symlink(SH, folder / "sh")
    return str(folder)


def world(tmp_path, pythons, launch=LAUNCH, folder="plug in \u00e9"):
    plugin = tmp_path / folder
    (plugin / "pitboard").mkdir(parents=True)
    (plugin / "pitboard" / "launch.py").write_text("ENDED = True\n" + launch, encoding="utf-8")    # P417
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PATH", "PYTHON_MANAGER_AUTOMATIC_INSTALL")
           and not k.startswith("PITBOARD_")}
    env.update(PATH=path_with(tmp_path, pythons), CLAUDE_PLUGIN_ROOT=str(plugin), SEEN=str(tmp_path / "seen.jsonl"),
               HOME=str(tmp_path), USERPROFILE=str(tmp_path))
    return env


def run(shell, line, env, said=SAID):
    """The line as Claude Code hands it over: to `sh -c`, or to powershell.exe -Command where there is no Git Bash."""
    argv = ([SH, "-c", line] if shell == "sh" else
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", line])
    if shell == "powershell":        # every real session hands these on; without them PowerShell on GitHub's Windows
        own = {k.upper() for k in env}                                                    # took 27 s a start, not 0.5
        env = {**{k: v for k, v in os.environ.items() if k.upper() in OF_WINDOWS and k.upper() not in own}, **env}
    return subprocess.run(argv, input=said.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                          timeout=120)


def seen(env):
    try:
        with open(env["SEEN"], encoding="utf-8") as f:
            return [json.loads(x) for x in f]
    except FileNotFoundError:
        return []


@pytest.mark.skipif(not WINDOWS, reason="Windows PowerShell 5.1 is on Windows only")
@pytest.mark.parametrize("event", EVENTS)
def test_G7_0_P238_windows_powershell_reads_each_line_with_no_error(event, tmp_path):
    (tmp_path / "line.txt").write_text(LINES[event], encoding="utf-8")
    script = ("$t=[IO.File]::ReadAllText($env:LINE); $e=$null; $k=$null; "
              "[void][Management.Automation.Language.Parser]::ParseInput($t,[ref]$k,[ref]$e); "
              "[Console]::Out.Write([string]$PSVersionTable.PSVersion.Major + ' ' + $e.Count)")
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], timeout=120,
                       capture_output=True, text=True, env=dict(os.environ, LINE=str(tmp_path / "line.txt")))
    assert r.stdout.split() == ["5", "0"], r.stdout + r.stderr


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("event", EVENTS)
def test_G7_0_P238_each_line_does_its_work_in_each_shell(event, shell, tmp_path):
    """Its event, the input whole, the answer byte for byte, nothing on stderr, and Python's own exit handed on
    (but for a 2: P416)."""
    env = world(tmp_path, {"python3": 9009, "python": "real"})
    r = run(shell, LINES[event], env)
    assert (r.returncode, r.stdout.replace(b"\r\n", b"\n")) == (0, "answer \u00b7 \u00e9 \U0001f534\n".encode()), r
    assert r.stderr == b"", r.stderr
    assert seen(env) == [{"argv": ["hook", event], "stdin": SAID, "auto": "0", "isolated": 1}], seen(env)
    assert run(shell, LINES[event], dict(env, ENDS="3")).returncode == 3       # a 2 is not: P416


@pytest.mark.skipif(not WINDOWS, reason="Windows PowerShell 5.1 is on Windows only")
@pytest.mark.parametrize("event", EVENTS)
def test_G7_0_P238_the_first_statement_after_the_comment_is_run(event, tmp_path):
    line = LINES[event]
    assert line.count(AFTER) == 1, line
    env = world(tmp_path, {"python": "real"})
    r = run("powershell", line.replace(AFTER, AFTER + " [Console]::Error.Write('FIRST');"), env)
    assert (r.returncode, r.stderr) == (0, b"FIRST"), r


@pytest.mark.skipif(not WINDOWS, reason="Windows PowerShell 5.1 is on Windows only")
@pytest.mark.parametrize("event", EVENTS)
def test_G7_0_P238_a_name_that_is_not_there_sends_powershell_through_no_module(event, tmp_path):
    """python3 is absent (a python.org install) and a module of the person's has a command of that name: PowerShell's
    search would load it. It took 1.7 s of a hook's 5 on a quiet laptop. No module is loaded, the work is done."""
    env = world(tmp_path, {"python": "real"})
    folder = tmp_path / "modules" / "finds"
    folder.mkdir(parents=True)
    (folder / "finds.psm1").write_text("[IO.File]::WriteAllText($env:LOADED, 'loaded')\nfunction python3 { exit 0 }\n"
                                       "Export-ModuleMember -Function python3\n", encoding="ascii")
    own = os.environ["SystemRoot"] + "\\System32\\WindowsPowerShell\\v1.0\\Modules"
    env.update(PSModulePath=str(tmp_path / "modules") + os.pathsep + own, LOADED=str(tmp_path / "loaded"))
    r = run("powershell", LINES[event], env)
    assert (r.returncode, r.stderr) == (0, b""), r
    assert not (tmp_path / "loaded").exists(), "PowerShell looked for python3 in its modules"
    assert [x["argv"] for x in seen(env)] == [["hook", event]], seen(env)


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("pythons", [{"python3": "real"}, {"python": "real"}, {"py": "real"},
                                     {"python3": 9009, "python": 9009, "py": "real"},
                                     {"python3": 6, "python": 6, "py": "real"}],
                         ids=["python3", "python", "py alone", "py beside the Store's names", "py, the others end 6"])
def test_G7_0_P262_each_line_starts_the_python_that_runs_py_the_last(pythons, shell, tmp_path):
    env = world(tmp_path, pythons)
    r = run(shell, LINES["stop"], env)
    assert (r.returncode, r.stderr) == (0, b""), r
    assert [(x["argv"], x["auto"]) for x in seen(env)] == [(["hook", "stop"], "0")], seen(env)


@pytest.mark.parametrize("pythons", [{"python3": "real"}, {"python": "real"}, {"py": "real"},
                                     {"python3": 6, "python": 6, "py": "real"}],
                         ids=["python3", "python", "py alone", "py, the others end 6"])
def test_G7_0_P262_the_launcher_starts_the_python_that_runs_py_the_last_and_hands_its_words_on_whole(pythons, tmp_path):
    env = world(tmp_path, pythons)
    env["PATH"] += os.pathsep + os.path.dirname(shutil.which("dirname") or SH)              # bin/pitboard's own dirname
    env["PITBOARD_HOME"] = str(tmp_path / "pb")
    if not WINDOWS:
        env["PATH"] = env["PATH"].split(os.pathsep)[0]                                      # no system Python beside
        os.symlink(shutil.which("dirname"), tmp_path / "bin" / "dirname")
        os.symlink(shutil.which("uname"), tmp_path / "bin" / "uname")
    r = subprocess.run([SH, os.path.join(ROOT, "bin", "pitboard"), "add", "--lane", "a", "--title", "two  words -3",
                        "--suggested", "yes"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=env, timeout=120)
    assert (r.returncode, r.stderr) == (0, b"") and b'"A1: two  words -3"' in r.stdout, r


NONE = {"no Python": {}, "the Store's names": {"python3": 9009, "python": 9009},
        "the install manager with no runtime": {"python3": 6, "python": 6, "py": 6}}


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("which", sorted(NONE))
def test_G21_4_P264_with_no_python_the_person_hears_it_once_at_the_sessions_start_and_no_hook_fails(which, shell,
                                                                                                  tmp_path):
    env = world(tmp_path, NONE[which])

    def said(event, **more):
        r = run(shell, LINES[event], env, json.dumps(dict({"session_id": SID, "hook_event_name": "x"}, **more)))
        assert (r.returncode, r.stderr) == (0, b""), (event, more, r)
        return r.stdout.decode("utf-8")

    for source in ("startup", "resume", "clear"):           # each is a start; a second session hears it again
        words = json.loads(said("session-start", source=source))
        assert list(words) == ["systemMessage"], words
        assert re.search(r"^Pit Board .*needs Python 3\.9 or newer.*Next step: ", words["systemMessage"]), words
    assert said("session-start", source="compact") == "", "a compaction is not the session's start"
    for event in EVENTS[1:]:
        assert said(event) == "", event
    left = sorted(p.name for p in tmp_path.iterdir() if p.name != "AppData")       # PowerShell's own, in any home
    assert seen(env) == [] and left == ["bin", "plug in \u00e9"], left


@pytest.mark.parametrize("shell", SHELLS)
def test_G7_0_P238_a_plugin_folder_that_is_gone_is_no_error(shell, tmp_path):
    env = dict(world(tmp_path, {"python": "real"}), CLAUDE_PLUGIN_ROOT=str(tmp_path / "gone"))
    for event in EVENTS:
        r = run(shell, LINES[event], env)
        assert (r.returncode, r.stdout, r.stderr) == (0, b"", b""), (event, r)
