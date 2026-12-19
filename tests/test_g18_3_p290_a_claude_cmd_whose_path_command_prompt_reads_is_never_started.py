"""P290 (G18.3): Claude Code's program, where it is a .cmd or .bat whose path holds a sign Command Prompt acts on, is
never started, that is said, and its line is handed in PowerShell only.

Windows runs a .cmd or .bat through Command Prompt even when it is started from an argument list, and Python quotes
a word only where it holds a space. Seen 2026-12-13 on Windows 11 with an npm-style claude.cmd in a folder named
a&echo.CANARY: the text after the & ran as a command of its own, the program never started, and the call ended 0.
Git Bash's line did the same, quoted or not; PowerShell's & '<path>' ran it right in every folder tried.

What passes is what is allowed: letters (of any language), digits, space, \\ : / . _ - ~ and an apostrophe. Every
other printable sign Windows allows in a folder's name is refused. A plain path is started as before.

A % is counted over the whole line Command Prompt gets, the program and its arguments (the maintainer's ruling,
2026-12-13): one alone stays as it is there (a folder named 50%off, where 0.1.5 worked), and two make a pair, the text
between them read as a variable's name. The plan and --apply judge alike. A .cmd or .bat whose path holds a [ or whose
line holds a pair gets no line in any shell, said (PowerShell reads the [ as a pattern: P292).
"""
import json
import os
import shutil
import subprocess

import pytest

from pitboard import folder as F
from pitboard import leave

ON_WINDOWS = os.name == "nt"
PLUGIN = "x@y"
ARGS = ["plugin", "uninstall", PLUGIN, "--scope", "user"]
PB = "windstorm-pit-board@thewindstorm"   # the name uninstall looks for in Claude Code's list
# printable ASCII a folder's name may hold on Windows (not < > : " / \ | ? *), letters and digits aside
NAME_SIGNS = [c for c in map(chr, range(0x20, 0x7f)) if not c.isalnum() and c not in '<>:"/\\|?*']
PASSES = set(" '-._~%")                                              # a lone %: P290's ruling
LETTERS = ["\u00e9", "\u00fc", "\u4e2d", "\u0416", "\u00df"]        # letters of other languages pass
OTHER = ["\u2013", "\u00a9", "\u00a7"]                              # an en dash, (c), the section sign: refused


def npm_cmd(sign, ext=".cmd"):
    return f"C:\\Users\\a{sign}b\\AppData\\Roaming\\npm\\claude{ext}"


class Ended0:
    returncode, stdout, stderr = 0, "", ""


def calls_of(monkeypatch, path, windows=True):
    """leave.claude and folder._claude, each named path as Claude Code's program; the argument lists each started."""
    started = []
    monkeypatch.setattr(leave, "WINDOWS", windows)
    monkeypatch.setattr(leave, "_NAMED", [path])
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)

    def run(argv, **kw):
        started.append(argv)
        return Ended0()

    got = [leave.claude(ARGS, os.getcwd(), run=run), F._claude(["plugin", "install", PLUGIN, "--scope", "local"],
                                                              os.getcwd(), run=run)]
    return started, got


def test_G18_3_P290_every_sign_a_folder_name_may_hold_is_refused_unless_allowed_and_a_refused_one_is_never_started(
        monkeypatch):
    faults = []
    for sign in NAME_SIGNS + LETTERS + OTHER:
        refused = not (sign.isalnum() or sign in PASSES)
        for ext in (".cmd", ".bat"):
            started, got = calls_of(monkeypatch, npm_cmd(sign, ext))
            if refused and started:
                faults.append(f"{sign!r} {ext}: started: {started}")
            if refused and not all(not g[0] and sign in g[1] and g[1].startswith("not run:") for g in got):
                faults.append(f"{sign!r} {ext}: not said as not run, naming the sign: {got}")
            if not refused and len(started) != 2:
                faults.append(f"{sign!r} {ext}: a path allowed was not started: {started}")
    assert not faults, "\n".join(faults)


def test_G18_3_P290_a_plain_npm_path_an_exe_and_any_path_off_windows_are_started_as_before(monkeypatch):
    for path, windows in ((npm_cmd(""), True), (npm_cmd(" o'neil-x.y_z~"), True),
                          ("C:\\Users\\a&b\\.local\\bin\\claude.exe", True), ("/home/you/a&b/.local/bin/claude", False),
                          ("/home/you/a&b/bin/claude.cmd", False)):
        started, got = calls_of(monkeypatch, path, windows)
        assert started == [[path] + ARGS, [path, "plugin", "install", PLUGIN, "--scope", "local"]], (path, started)
        assert got == [(True, "", False), (True, "")], (path, got)


@pytest.mark.parametrize("path,args,refused", [
    ("C:\\Users\\a\\50%off\\npm\\claude.cmd", ARGS, False),
    ("C:\\Users\\a\\50%OS%off\\npm\\claude.cmd", ARGS, True),
    ("C:\\Users\\a\\100%\\x%y\\claude.bat", ARGS, True),
    ("C:\\Users\\a\\50%off\\npm\\claude.cmd", ["plugin", "uninstall", "x%y@z", "--scope", "user"], True),
    ("C:\\Users\\a\\50%OS%off\\npm\\claude.exe", ARGS, False),
], ids=["one % started", "two in the path", "two in the path, .bat", "one in the path, one in an argument", "an .exe"])
def test_G18_3_P290_a_percent_is_counted_over_the_whole_line_and_a_pair_is_never_started(monkeypatch, path, args,
                                                                                          refused):
    monkeypatch.setattr(leave, "WINDOWS", True)
    started = []
    r, said = leave.start_claude(path, args, lambda argv, **kw: started.append(argv) or Ended0())
    assert (r is None, bool(said)) == (refused, refused) and started == ([] if refused else [[path] + args]), said
    if refused:
        assert said.startswith("not run:") and "two or more %" in said and "variable's name" in said, said
        assert said == leave.not_run_text(path, leave.cmd_reads(path, args)), said
    if refused and path.endswith((".cmd", ".bat")):            # the handed line: none in any shell, said
        text = str(leave._win_steps([[path] + args]))
        assert text.startswith(leave.NO_LINE_HEAD) and "\n" not in text and "two or more %" in text, text
        assert "/plugin" not in text and "In PowerShell" not in text, text


@pytest.mark.parametrize("path,refused", [("C:\\a\\50%off\\claude.cmd", False), ("C:\\a\\50%OS%off\\claude.cmd", True),
                                          ("C:\\a\\b&c\\claude.cmd", True), ("C:\\a\\plain\\claude.cmd", False)],
                         ids=["one %", "a pair", "an &", "plain"])
@pytest.mark.parametrize("apply", [False, True], ids=["plan", "apply"])
def test_G18_3_P290_the_plan_and_apply_judge_alike(tmp_path, monkeypatch, path, refused, apply):
    """The whole uninstall's user-scope row: the plan says not run exactly where --apply starts nothing."""
    home = tmp_path / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {PB: [{"scope": "user", "version": "0.1.5", "installPath": "/x"}]}}))
    monkeypatch.setenv("HOME", str(home))
    for var in ("PITBOARD_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(leave, "WINDOWS", True)
    monkeypatch.setattr(leave, "_NAMED", [path])
    calls = []

    def run(argv, **kw):
        calls.append(list(argv))
        (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {}}))
        return Ended0()

    out, _, census, _ = leave.uninstall(apply=apply, run=run)
    rows = [f"{st}: {w} ({y})" for st, w, y in census.rows if w.startswith(f"plugin {PB}")]
    said = "\n".join(out + rows)
    assert rows, census.rows
    if refused:                                       # said as not run, never as going, and the entry kept
        assert calls == [] and all(r.startswith("kept: ") for r in rows) and "not run:" in said, said
        assert leave.not_run_text(path, leave.cmd_reads(path, ["plugin", "uninstall", PB, "--scope", "user"])) in said
    else:
        assert "not run:" not in said and calls == ([[path, "plugin", "uninstall", PB, "--scope", "user"]] if apply
                                                    else []), (said, calls)
        assert apply or any(r.startswith("would go: ") and path in r for r in rows), rows


def test_G18_3_P290_the_line_handed_for_such_a_program_is_powershells_alone_with_why(monkeypatch):
    path = "C:\\Users\\a&echo.CANARY\\AppData\\Roaming\\npm\\claude.cmd"
    text = leave._win_steps([[path] + ARGS])
    lines = text.split("\n")
    assert lines[0] == "In PowerShell:" and lines[1] == f"& '{path}' {' '.join(ARGS)}", text
    assert "Command Prompt" not in "\n".join(lines[:2]) and "In Git Bash" not in text, text
    assert lines[2].startswith("Command Prompt and Git Bash get no line here:") and "holds &" in lines[2], text
    assert lines[2].endswith("Run it in PowerShell, as above.") and len(lines) == 3, text
    plain = leave._win_steps([[npm_cmd("")] + ARGS])
    assert "In Command Prompt or Git Bash:" in plain, plain                  # a plain path: every shell, as before


@pytest.mark.skipif(not ON_WINDOWS, reason="Command Prompt runs the .cmd on Windows only")
@pytest.mark.parametrize("name", ["a&echo.CANARY", "c^&echo.CANARY", "pb a&echo CANARY", "d(e)f", "o'neil", "plain"])
def test_G18_3_P290_on_windows_pit_board_never_starts_it_and_powershells_line_typed_as_printed_runs_it(
        tmp_path, monkeypatch, name):
    """The stand-in writes what it was handed beside it (%~dp0, quoted): written = it started, with those words."""
    bindir = tmp_path / name / "bin"
    bindir.mkdir(parents=True)
    exe = str(bindir / "claude.cmd")
    with open(exe, "w", newline="") as f:
        f.write('@echo off\r\n>"%~dp0ran.txt" echo RAN %*\r\n')
    ran = bindir / "ran.txt"
    monkeypatch.setattr(leave, "_NAMED", [exe])
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    said = []
    ok, tail, missing = leave.claude(ARGS, str(tmp_path), said=said)
    refused = bool(leave.cmd_reads(exe)) if hasattr(leave, "cmd_reads") else name not in ("o'neil", "plain")
    if refused:
        assert (ok, missing) == (False, False) and tail.startswith("not run:"), (ok, tail, said)
        assert tail == leave.not_run_text(exe, leave.cmd_reads(exe)) and said == [], (tail, said)   # nothing ran
        assert not ran.exists(), (tail, said)
    else:
        assert ok and ran.read_text().strip() == "RAN " + " ".join(ARGS), (ok, tail, said)
        ran.unlink()
    line = str(leave.by_path("claude " + " ".join(ARGS), None, exe)).split("\n")
    assert line[0] == "In PowerShell:", line
    ps = shutil.which("powershell") or shutil.which("pwsh")
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", line[1]], capture_output=True, text=True,
                       timeout=60, stdin=subprocess.DEVNULL)
    assert "CANARY" not in r.stdout + r.stderr, (line[1], r.stdout, r.stderr)
    assert ran.read_text().strip() == "RAN " + " ".join(ARGS), (line[1], r.returncode, r.stdout, r.stderr)
