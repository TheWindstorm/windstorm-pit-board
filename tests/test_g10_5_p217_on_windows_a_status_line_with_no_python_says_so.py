"""P217 (G10.5, 0.1.6): on Windows, when the status line cannot start Python at a redraw (no python on the PATH,
Windows' Store alias in its place, or the Python setup named since removed), the status line says so in one short
line, never nothing.

Claude Code shows nothing for a status line that exits with an error, and its error text goes only to its debug log
(read in its own program). So setup's setting names statusline.cmd beside the wrapper, by a path that is one bare
word: cmd prints the line when no Python starts (9009: not found, or the Store's alias; 3: its folder is gone) and
exits 0. Windows keeps & ^ ' in a short name, and cmd /c strips the outer quotes and runs what a folder name says, so
a path that is not one bare word is never written; there setup writes the quoted python line it wrote before, and
says the one thing that line cannot do (the maintainer's ruling, 2026-12-06).

The setup tests run on every system with Windows stood in; the redraws run in real shells on the Windows leg: Git
Bash, Windows PowerShell, PowerShell 7 and cmd, in a user folder of each kind, with a CANARY echo in the names.
"""
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from capped import again_while_cut, cut_or_not
from claude_list import listed_for_the_account, taken_off_by_claude_code
from pitboard import __version__, lane as L, leave, setup as S, winline as W
from test_g10_5_p191_the_status_line_on_windows import ROOT, SID, as_windows, run, sample, setting

ON_WINDOWS = sys.platform == "win32"
WORLDS = ["pbplain", "pb sp test", "pb a&echo CANARY", "pb b^&echo CANARY", "pb o'neil c", "pb\u00e9 echo CANARY"]
# the last: a non-ASCII letter (family rule 58); its short form is whatever Windows gives, read on the Windows leg


def user(tmp_path, monkeypatch, name, said=("yes", "python on the PATH")):
    """A person whose user folder is tmp_path/name, with a status line of their own; Pit Board's home is the default
    one under it."""
    home = tmp_path / name
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command",
                                                                               "command": "echo mine"}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS",
              "PITBOARD_LAUNCH_NS", "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(S, "python_on_path", lambda: said)
    monkeypatch.setattr(S, "py_runs", lambda: False)
    return home


# ------------------------------------------------------------------ the .cmd's path: one bare word, or why not
SHORTS = {"pbplain": None, "pb sp test": "PBSPTE~1", "pb a&echo CANARY": "PBA&EC~1", "pb b^&echo CANARY": "PBB^&E~1",
          "pb o'neil c": "PBO'NE~1", "pb\u00e9 echo CANARY": None}         # none seen yet: stood in as no short form
SAID = {"pbplain": None, "pb sp test": None, "pb a&echo CANARY": "'&'", "pb b^&echo CANARY": "'^'",
        "pb o'neil c": '"\'"', "pb\u00e9 echo CANARY": "'\u00e9'"}


@pytest.mark.parametrize("name", WORLDS)
def test_G10_5_P217_the_cmds_path_is_one_bare_word_long_or_short_never_one_holding_and_caret_or_quote(
        tmp_path, name):
    """Short names as Windows gave them on a Windows 11 machine (2026-12-06): & ^ ' are kept, a space is not."""
    folder = tmp_path / name
    folder.mkdir()
    pb = str(folder / ".pitboard")                             # not made yet: its folder's short form, then the rest

    def short(p):
        return os.path.join(os.path.dirname(p), SHORTS[name]) if SHORTS[name] and p == str(folder) else None
    word, odd = S.speaker_word(pb, short=short)
    if SAID[name] is None:
        assert odd is None and word.endswith("/.pitboard/statusline.cmd") and leave._WIN_PY.fullmatch(word), word
        assert (SHORTS[name] or name) in word
    else:
        assert word is None and odd == SAID[name], (word, odd)
    no_short = S.speaker_word(pb, short=lambda p: None)          # 8.3 names off on the disk: a space is named too
    first = "'\u00e9'" if "\u00e9" in name else "a space"            # the first character that is not a bare word's
    assert no_short == ((word, None) if name == "pbplain" else (None, first)), no_short


def test_G10_5_P217_the_cmd_says_so_only_when_no_python_starts_and_passes_every_other_code_through():
    text = S.speaker_text("C:/Python314/python.exe")
    assert text == ("@echo off\r\n"
                    'set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"\r\n'          # P260
                    'set "NoDefaultCurrentDirectoryInExePath=1"\r\n'         # P294
                    "rem Written by pitboard setup (plan G10.5, P217). Claude Code's status line setting names this "
                    "file.\r\n"
                    "rem It runs statusline.py beside it, and when no Python starts it says so in one line, never "
                    "nothing.\r\n"
                    'C:/Python314/python.exe -I "%~dp0statusline.py"\r\n'
                    "if %errorlevel%==9009 goto nopython\r\n"
                    "if %errorlevel%==3 goto nopython\r\n"
                    "exit /b %errorlevel%\r\n"
                    ":nopython\r\n"
                    "echo Pit Board could not start: no Python to run its status line\r\n"
                    "exit /b 0\r\n")
    assert leave.MARKS["statusline.cmd"].encode() in text.encode()[:400] and "statusline.cmd" in leave.TOOL


# ------------------------------------------------------------------ setup, with Windows stood in where it is not
@pytest.mark.parametrize("name", ["pbplain", "pb o'neil c"])
def test_G10_5_P217_setup_names_the_cmd_by_a_bare_path_or_writes_the_python_line_and_says_why(tmp_path, monkeypatch,
                                                                                               name):
    home = user(tmp_path, monkeypatch, name)
    pb = home / ".pitboard"
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", True)
        m.setattr(S, "short_path", lambda p: os.path.join(os.path.dirname(p), SHORTS[name]) if SHORTS[name] else None)
        rc, plan, err = run("setup", "--minimal")
        assert rc == 0, err
        rc, out, err = run("setup", "--minimal", "--apply")
        assert rc == 0, out + err
        taken_off_by_claude_code(home / ".claude")    # P63 (c): then Claude Code's own uninstall took the plugin off
        cmd, w = pb / "statusline.cmd", pb / "statusline.py"
        if name == "pbplain":
            assert setting(home) == str(cmd).replace(os.sep, "/")
            assert cmd.read_bytes() == S.speaker_text("python").encode()
            assert "status line with no Python" not in plan and S.CMD_NO_PYTHON not in plan
        else:
            line = S.no_python_line('"\'"')
            assert setting(home) == f'{S.own_python_word()} -I "{str(w).replace(os.sep, "/")}"' and not cmd.exists()
            assert " ".join(line.split()) == ("With no Python at a redraw, the status line shows nothing in this folder: its path holds "
                            "\"'\", which Windows shells do not read alike. Next step: set PITBOARD_HOME to a folder "
                            "whose path holds only letters, digits and . _ -, then run setup once more. The setting names "
                            "the Python setup ran under by its own path: if that Python is moved or removed, run setup "
                            "again.")                                   # P260
            assert " ".join(line.split()) in " ".join(plan.split()) and " ".join(line.split()) in " ".join(out.split())
        assert leave.reads_as(setting(home), str(w)) is True and leave.setting_kind(setting(home), str(w)) == "ours"
        rc, out, err = run("setup", "--minimal")                 # a second run keeps the setting it wrote
        assert rc == 0 and "keep (already points at the wrapper)" in out, out + err
        rc, out, err = run("uninstall", "--apply")
        assert rc == 0, out + err
    assert setting(home) == "echo mine" and not cmd.exists() and not w.exists()


def test_G10_5_P217_an_older_setups_python_line_moves_to_the_cmd(tmp_path, monkeypatch):
    home = user(tmp_path, monkeypatch, "pbplain")
    w = home / ".pitboard" / "statusline.py"
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", False)                         # 0.1.5's line, as a setup before this one wrote it
        assert run("setup", "--minimal", "--apply")[0] == 0
        assert setting(home) == f'{S.own_python_word()} -I "{str(w).replace(os.sep, "/")}"'
        m.setattr(S, "CMD_RUNS", True)
        rc, plan, err = run("setup", "--minimal")
        assert rc == 0 and "an older setup's line shows nothing when no Python starts" in plan, plan + err
        assert run("setup", "--minimal", "--apply")[0] == 0
        assert setting(home) == str(w.parent / "statusline.cmd").replace(os.sep, "/")
        rc, out, err = run("setup", "--minimal")
        assert rc == 0 and "keep (already points at the wrapper)" in out, out + err


@pytest.mark.parametrize("names", ["on", "off"], ids=["8.3 names on", "8.3 names off"])
def test_G10_5_P217_a_home_not_made_yet_is_named_once_setup_makes_it_and_the_same_at_every_run(tmp_path, monkeypatch,
                                                                                               names):
    """The maintainer's ruling (2026-12-06, after P99's test on the Windows leg went from the python line at the first
    run to the .cmd at the second): where a folder of Pit Board's home is not made yet, the plan says the .cmd is named
    once setup makes it; --apply makes the home, then names it. A volume with 8.3 names off gives the long form back
    (GetShortPathNameW; stood in here): there the python line and the one line that says why, at every run."""
    home = user(tmp_path, monkeypatch, "pbplain")
    pb = home / "pb home"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    short = str(home / "PBHOME~1").replace(os.sep, "/")
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", True)
        m.setattr(S, "short_path", lambda p: short if names == "on" and p == str(pb) else p)
        m.setattr(leave, "win_long", lambda p: p.replace("\\", "/").replace(short, str(pb).replace(os.sep, "/")))
        rc, plan, err = run("setup", "--minimal")
        assert rc == 0 and " ".join(S.SPEAKER_LATER.split()) in " ".join(plan.split()) and not pb.exists(), plan + err
        line = " ".join(S.no_python_line("a space").split())
        assert line not in " ".join(plan.split()), plan
        rc, out, err = run("setup", "--minimal", "--apply")
        assert rc == 0, out + err
        first = setting(home)
        if names == "on":
            assert first == short + "/statusline.cmd" and (pb / "statusline.cmd").exists(), first
            assert line not in " ".join(out.split()), out
        else:
            assert first == f'{S.own_python_word()} -I "{str(pb / "statusline.py").replace(os.sep, "/")}"', first
            assert not (pb / "statusline.cmd").exists() and line in " ".join(out.split()), out
        rc, again, err = run("setup", "--minimal")
        assert rc == 0 and "keep (already points at the wrapper)" in again, again + err
        assert (line in " ".join(again.split())) is (names == "off"), again
        assert run("setup", "--minimal", "--apply")[0] == 0 and setting(home) == first


def test_G10_5_P217_a_setting_that_names_the_cmd_with_more_is_the_persons_change_never_other(tmp_path, monkeypatch):
    """Uninstall reads whose the setting is (P99). The .cmd named with more words after it, in its long form or in
    Windows' short form, is the person's change: kept and named, so uninstall never says done while the setting still
    runs a .cmd it took away (seen on the Windows leg, 2026-12-06: P70's "--mine" world)."""
    pb = tmp_path / "pb home" / ".pitboard"
    w, cmd = str(pb / "statusline.py"), (str(pb / "statusline.cmd")).replace(os.sep, "/")
    short = cmd.replace("/pb home/", "/PBHOME~1/")              # setup writes this one; the long one holds a space
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(leave, "win_long", lambda p: cmd if p.replace("\\", "/") == short else p)
        kinds = {c: leave.setting_kind(c, w) for c in (cmd, short, cmd + " --mine", short + " --mine",
                                                       '"' + cmd + '" --mine', "echo mine")}
    assert kinds == {cmd: "changed", short: "ours", cmd + " --mine": "changed", short + " --mine": "changed",
                     '"' + cmd + '" --mine': "changed", "echo mine": "other"}, kinds


def test_G10_5_P217_the_home_a_cmd_setting_runs_is_named_as_the_python_lines_is(tmp_path, monkeypatch):
    """P133 reads which Pit Board home the account's setting runs (a home apart from the one uninstall takes away is
    named, never left unsaid). The .cmd form names the home it sits in, as the python line names its wrapper's."""
    home = user(tmp_path, monkeypatch, "pbplain")
    acct = str(home / ".claude" / "settings.json")
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", True)
        assert run("setup", "--minimal", "--apply")[0] == 0
        assert leave.win_cmd(setting(home))
        named = leave._setting_names(acct)
    assert named == str(home / ".pitboard"), named


@pytest.mark.parametrize("exe,short,said", [
    ("C:\\pba&b\\python.exe", None, "holds '&', and Windows gives the path no short form"),
    ("C:\\Program Files\\o'neil\\python.exe", "C:\\PROGRA~1\\O'NEIL\\python.exe",
     "holds \"'\", even in Windows' short form of it"),
    ("C:\\Program Files\\Python314\\python.exe", None, "holds a space, and Windows gives the path no short form"),
], ids=["and-no-short-form", "quote-in-short-form", "space-no-short-form"])
def test_G10_5_P217_a_python_path_setup_cannot_name_is_said_by_its_own_character(exe, short, said):
    with pytest.raises(S.Stop) as e:
        S.python_word(probe=lambda: ("no", "there is no python on the PATH"), exe=exe, short=lambda p: short)
    assert said in str(e.value) and "Nothing changed" in str(e.value) and S.PY_FIX in e.value.tell[0], str(e.value)


# ------------------------------------------------------------------ redraws in real shells, on Windows itself
def shells():
    """Each shell as Claude Code runs a status line in it (P191's own_argv), and cmd as cmd /d /s /c "<line>"."""
    out = []
    bash = W.git_bash() if ON_WINDOWS else None
    if bash:
        out.append(("Git Bash", lambda c, b=bash: W.own_argv(c, bash=b)))
    for name, exe in (("Windows PowerShell", shutil.which("powershell")), ("PowerShell 7", shutil.which("pwsh"))):
        if exe:
            out.append((name, lambda c, e=exe: W.own_argv(c, powershell=e, environ={})))
    out.append(("cmd", lambda c: f'cmd.exe /d /s /c "{c}"'))
    return out


def system_path(python):
    """Windows' own folders, the Store's alias folder when it is there, and the Python's folder when one is given."""
    root = os.environ.get("SystemRoot", "C:\\Windows")
    dirs = ([os.path.dirname(python)] if python else []) + [os.path.join(root, "System32"), root,
                                                             os.path.join(root, "System32", "WindowsPowerShell", "v1.0")]
    apps = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps")
    return ";".join(dirs + ([apps] if os.path.isdir(apps) else []))


def redraw(argv, path, data):
    env = {k: v for k, v in os.environ.items() if k not in ("PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME")}
    env["PATH"] = path
    r = subprocess.run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


def canary(out):
    return any(ln.startswith("CANARY") for ln in out.splitlines())


def installed(home):
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), v / "bin")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}))
    L.resolve(SID, "API Server")
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0


@pytest.mark.skipif(not ON_WINDOWS, reason="a redraw in Windows' own shells: the Windows leg (cmd.exe, PowerShell)")
@pytest.mark.parametrize("name", WORLDS)
def test_G10_5_P217_on_windows_with_no_python_at_a_redraw_the_status_line_says_so_in_every_shell(tmp_path,
                                                                                                 monkeypatch, name):
    py = sys.executable
    if not leave._WIN_PY.fullmatch(os.path.dirname(py).replace("\\", "/")):
        pytest.skip("this Python's folder is not one bare word")
    home = user(tmp_path, monkeypatch, name)
    rc, plan, err = run("setup", "--minimal", "--apply")
    assert rc == 0, plan + err
    installed(home)
    word, odd = S.speaker_word(str(home / ".pitboard"))
    if word:
        assert leave.win_cmd(setting(home)) and (home / ".pitboard" / "statusline.cmd").exists()   # written before the
        assert leave.reads_as(setting(home), str(home / ".pitboard" / "statusline.py")) is True    # home was: its form
    else:                                                       # & ^ ' (and a space where 8.3 names are off)
        assert name != "pbplain" and " ".join(S.no_python_line(odd).split()) in " ".join(plan.split()), plan
    assert name not in ("pb a&echo CANARY", "pb b^&echo CANARY", "pb o'neil c") or word is None, word
    if not word:                                    # P260: the Python setup named, moved or removed after setup ran:
        first = S.own_python_word()                 # the same setting with a path where no python.exe is
        assert setting(home).startswith(first + " -I "), setting(home)
        gone = S._bare(os.path.join(os.path.dirname(py) + "gone", "python.exe"))
        assert gone and not os.path.exists(gone), py
        moved = gone + setting(home)[len(first):]
    faults = []
    for shell, argv in shells():
        times = []

        def once(argv=argv, times=times):                     # P142: made again only while the cap cut it
            t = time.monotonic()
            got = redraw(argv(setting(home)), system_path(py), sample())
            times.append(time.monotonic() - t)
            return got
        try:
            code, out, err = again_while_cut(once, lambda got: "1 ask" in got[1])
        except AssertionError as e:                           # every try cut at the cap: said with each try's time
            faults.append(f"{shell}, with Python: {e}")
        else:
            if code != 0 or "1 ask" not in out or not out.rstrip().endswith("mine") or canary(out):
                faults.append(f"{shell}, with Python: exit {code}, out {out!r}, err {err[-300:]!r}; "
                              f"{cut_or_not(times)}")
        def bare(argv=argv):
            return redraw(argv(setting(home)), system_path(None), sample())
        if word:
            code, out, err = bare()
            bad = code != 0 or out.strip() != S.CMD_NO_PYTHON
        else:                                       # P260: the setting names setup's own Python by its path, so
            try:                                    # with no Python on the PATH the line is drawn whole all the same
                code, out, err = again_while_cut(bare, lambda got: "1 ask" in got[1])
            except AssertionError as e:
                faults.append(f"{shell}, no Python on the PATH: {e}")
                continue
            bad = code != 0 or "1 ask" not in out or not out.rstrip().endswith("mine")
        if bad or canary(out):
            faults.append(f"{shell}, no Python on the PATH: exit {code}, out {out!r}, err {err[-300:]!r}")
        if not word:                                # nothing drawn, as setup said: "run setup again"; never a hang
            t = time.monotonic()
            try:
                code, out, err = redraw(argv(moved), system_path(None), sample())
            except subprocess.TimeoutExpired:
                faults.append(f"{shell}, its Python moved: no end within the redraw's time")
                continue
            if out.strip() or canary(out):
                faults.append(f"{shell}, its Python moved: exit {code}, out {out!r}, err {err[-300:]!r}, "
                              f"{time.monotonic() - t:.1f} s")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(not ON_WINDOWS, reason="a redraw in Windows' own shells: the Windows leg (cmd.exe, PowerShell)")
def test_G10_5_P217_on_windows_a_removed_python_is_said_and_a_python_that_fails_is_passed_through(tmp_path):
    d = tmp_path / "pbcmd"
    d.mkdir()
    (d / "statusline.py").write_text("import sys\nsys.stdin.read()\nsys.exit(1)\n")
    (d / "gone.cmd").write_bytes(S.speaker_text("C:/Python399gone/python.exe").encode())
    (d / "fails.cmd").write_bytes(S.speaker_text(sys.executable.replace("\\", "/")).encode())
    faults = []
    for shell, argv in shells():
        code, out, err = redraw(argv(str(d / "gone.cmd").replace("\\", "/")), system_path(None), sample())
        if code != 0 or out.strip() != S.CMD_NO_PYTHON:
            faults.append(f"{shell}, a removed Python: exit {code}, out {out!r}, err {err[-200:]!r}")
        code, out, err = redraw(argv(str(d / "fails.cmd").replace("\\", "/")), system_path(sys.executable), sample())
        if code == 0 or out.strip():                            # Python ran: its own exit, never "no Python"
            faults.append(f"{shell}, a Python that ran and failed: exit {code}, out {out!r}, err {err[-200:]!r}")
    assert not faults, "\n".join(faults)
