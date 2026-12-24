"""P169 (G18.1, #242): where the person's shell points Claude Code at another config folder (CLAUDE_CONFIG_DIR),
Pit Board's uninstall does not run `claude plugin` (P56) and prints the line that takes the plugin off Claude Code's
list in the folder Pit Board reads. That line works where the person types it: typed as printed, in that same shell,
it takes the plugin off HOME's list, leaves the other folder's list as it was, and leaves the shell's
CLAUDE_CONFIG_DIR as it was, also where claude ends with an error part-way (the PowerShell form puts it back in a
finally; a Ctrl+C there is not something a test can type, so it is held for a claude that fails).

Seen 2026-12-01 on a stock Linux guest: the line was a bare `claude plugin uninstall ...`. Typed in that shell, Claude
Code acted on the other folder, said the plugin was not found and changed nothing.

The stand-in claude acts on the folder Claude Code would: CLAUDE_CONFIG_DIR when set, else HOME/.claude. Every
system types the line in its shell; on Windows each of the four shells types its own form."""
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import PWSH, stand_in_claude
from pitboard import folder as F
from pitboard import leave

PLUGIN = "windstorm-pit-board@thewindstorm"
NAME = "CLAUDE_CONFIG_DIR"

# A claude that takes `plugin uninstall NAME --scope S` off the list of the folder it is pointed at, as Claude Code
# does: CLAUDE_CONFIG_DIR when set and not empty, else the home's .claude. Not there: "not found", exit 1.
CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
if os.environ.get("P169_CLAUDE_FAILS"):         # a claude that ends with an error, before it changes anything
    print("stand-in: failed", file=sys.stderr)
    sys.exit(3)
if a[:2] != ["plugin", "uninstall"]:
    sys.exit(0)
name, scope = a[2], a[a.index("--scope") + 1]
conf = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
reg = os.path.join(conf, "plugins", "installed_plugins.json")
d = json.load(open(reg)) if os.path.isfile(reg) else {"version": 2, "plugins": {}}
here = os.path.realpath(os.getcwd())          # an install for one folder is taken off only from that folder
kept = [e for e in d["plugins"].get(name, []) if e.get("scope") != scope or
        scope == "local" and os.path.realpath(e.get("projectPath") or "") != here]
if len(kept) == len(d["plugins"].get(name, [])):
    print("Plugin %s not found in installed plugins" % name, file=sys.stderr)
    sys.exit(1)
if kept:
    d["plugins"][name] = kept
else:
    d["plugins"].pop(name)
json.dump(d, open(reg, "w"))
'''


def _registry(conf, entry):
    (conf / "plugins").mkdir(parents=True, exist_ok=True)
    reg = conf / "plugins" / "installed_plugins.json"
    reg.write_text(json.dumps({"version": 2, "plugins": {PLUGIN: [entry]}}))
    return reg


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, other, lane, bindir = tmp_path / "home", tmp_path / "other-claude", tmp_path / "work" / "lane", tmp_path / "bin"
    (home / ".claude").mkdir(parents=True)
    other.mkdir()
    lane.mkdir(parents=True)
    stand_in_claude(bindir, CLAUDE)
    if sys.platform == "win32":     # the test's world: Git Bash finds no .cmd by its bare name, so an extensionless
        # claude beside claude.cmd, as npm writes it (a real Git Bash finds claude.exe or that shim)
        with open(bindir / "claude", "w", encoding="utf-8", newline="\n") as f:
            f.write('#!/bin/sh\nexec "{}" "{}" "$@"\n'.format(
                sys.executable.replace("\\", "/"), str(bindir / "claude_stand_in.py").replace("\\", "/")))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("COLUMNS", "200")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", NAME):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(leave, "_FOUND", {}).clear()
    return home, other, lane


def _step(census, what):
    """The step a kept row names after 'run it yourself:', whole."""
    rows = [y for st, w, y in census.rows if st == "kept" and w.startswith(what)]
    assert len(rows) == 1 and "run it yourself:\n" in rows[0], census.rows
    return rows[0].split("run it yourself:\n", 1)[1]


def _account_step(world, monkeypatch):
    home, other, _ = world
    _registry(home / ".claude", {"scope": "user", "version": "0.1.5", "installPath": "/x"})
    monkeypatch.setenv(NAME, str(other))
    getattr(leave, "_FOUND", {}).clear()
    _, _, census, _ = leave.uninstall(apply=True, run=lambda *a, **k: pytest.fail("claude was run"))
    return _step(census, f"plugin {PLUGIN} (user scope)")


def _folder_step(world, monkeypatch):
    home, other, lane = world
    getattr(leave, "_FOUND", {}).clear()

    class Run:                                    # setup --folder's own claude: records the install in HOME's list
        def __call__(self, argv, cwd=None, env=None, **kw):
            if argv[1:3] == ["plugin", "install"]:
                _registry(home / ".claude", {"scope": "local", "projectPath": cwd, "version": "0.1.5"})

            class R:
                returncode, stdout, stderr = 0, "", ""
            return R()
    F.apply(str(lane), run=Run())
    monkeypatch.setenv(NAME, str(other))
    getattr(leave, "_FOUND", {}).clear()
    census = leave.Census(True)
    leave.folder_undo(str(lane), run=lambda *a, **k: pytest.fail("claude was run"), census=census, apply=True)
    return _step(census, f"plugin {PLUGIN} in ")


def _own_install_step(world, monkeypatch):
    """The whole account's uninstall, where the person ran Claude Code's own install for one folder: setup has no
    record of that folder, and the line is typed elsewhere, so it goes to that folder itself."""
    home, other, lane = world
    _registry(home / ".claude", {"scope": "local", "projectPath": str(lane), "version": "0.1.5", "installPath": "/x"})
    monkeypatch.setenv(NAME, str(other))
    getattr(leave, "_FOUND", {}).clear()
    _, _, census, _ = leave.uninstall(apply=True, run=lambda *a, **k: pytest.fail("claude was run"))
    return _step(census, f"plugin {PLUGIN} (local scope)")


def _staying_step(world, monkeypatch, scope, what):
    """The line of a row that names an install which stays: a repository's own, and the plugin cache's of any."""
    home, other, lane = world
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.5"
    ver.mkdir(parents=True)
    _registry(home / ".claude", {"scope": scope, "projectPath": str(lane), "version": "0.1.5", "installPath": str(ver)})
    monkeypatch.setenv(NAME, str(other))
    getattr(leave, "_FOUND", {}).clear()
    _, _, census, _ = leave.uninstall(apply=True, run=lambda *a, **k: pytest.fail("claude was run"))
    rows = [y for st, w, y in census.rows if st == "kept" and what in w]
    assert len(rows) == 1 and ":\n" in rows[0], census.rows
    return rows[0].split(":\n", 1)[1]


ROADS = {"the whole account": (_account_step, "user"), "one folder": (_folder_step, "local"),
         "a folder's own install": (_own_install_step, "local"),
         "a repository's own install": (lambda *a: _staying_step(*a, "project", "(project scope)"), "project"),
         "the plugin cache, for a repository": (lambda *a: _staying_step(*a, "project", "cache"), "project"),
         "the plugin cache, for a folder": (lambda *a: _staying_step(*a, "local", "cache"), "local")}


def _typed(lines, shell, exe, env, cwd, after):
    """The step's lines typed as printed in that shell, then the shell writes what its CLAUDE_CONFIG_DIR holds after
    (or 'unset') into the file `after`. Exit code and output of the shell."""
    if shell == "sh":
        tail = f'printf %s "${{{NAME}-unset}}" > "{after}"'
        r = subprocess.run([exe, "-c", "\n".join(lines + [tail])], env=env, cwd=cwd, capture_output=True, timeout=120)
    elif shell in ("powershell", "pwsh"):
        tail = f"if (Test-Path Env:{NAME}) {{ [IO.File]::WriteAllText('{after}', $env:{NAME}) }} " \
               f"else {{ [IO.File]::WriteAllText('{after}', 'unset') }}"
        r = subprocess.run([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", "\n".join(lines + [tail])],
                           env=env, cwd=cwd, capture_output=True, timeout=120)
    elif shell == "cmd":
        tail = f'(if defined {NAME} (echo %{NAME}%) else (echo unset)) > "{after}"'
        r = subprocess.run(f'"{exe}" /d /v:off /s /c "{" & ".join(lines + [tail])}"', env=env, cwd=cwd,
                           capture_output=True, timeout=120)
    else:                                          # Git Bash
        tail = f'printf %s "${{{NAME}-unset}}" > "$(cygpath -u \'{after}\')"'
        r = subprocess.run([exe, "-c", "\n".join(lines + [tail])], env=env, cwd=cwd, capture_output=True, timeout=120)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def _check(world, tmp_path, step_lines, shell, exe, scope, ends="well"):
    home, other, lane = world
    mine = home / ".claude" / "plugins" / "installed_plugins.json"
    theirs = _registry(other, {"scope": scope, "version": "0.1.4", "installPath": "/y", "projectPath": str(lane)})
    theirs_before = theirs.read_bytes()
    env = dict(os.environ)
    env[NAME] = str(other)
    if ends == "with an error":
        env["P169_CLAUDE_FAILS"] = "1"
    after = tmp_path / "after.txt"
    code, said = _typed(step_lines, shell, exe, env, str(tmp_path), str(after))
    left = json.loads(mine.read_text())["plugins"].get(PLUGIN, []) if mine.exists() else []
    if ends == "well":
        assert not [e for e in left if e.get("scope") == scope], (step_lines, said)      # off HOME's list
    else:
        assert "stand-in: failed" in said and [e for e in left if e.get("scope") == scope], (step_lines, said)
    assert theirs.read_bytes() == theirs_before, (step_lines, said)                        # the other list as it was
    assert after.read_text().strip() == str(other), (step_lines, said)                    # the shell's own value kept


@pytest.mark.skipif(sys.platform == "win32", reason="Windows types each of its shells' own forms, below")
@pytest.mark.parametrize("ends", ["well", "with an error"])
@pytest.mark.parametrize("road", sorted(ROADS))
def test_G18_1_P169_the_plugin_line_typed_where_another_config_folder_is_set_takes_the_plugin_off_homes_list(
        world, monkeypatch, tmp_path, road, ends):
    make, scope = ROADS[road]
    step = make(world, monkeypatch)
    _check(world, tmp_path, step.split("\n"), "sh", shutil.which("sh"), scope, ends)


# ------------------------------------------------------------------ each shell of Windows (the Windows leg)
LABELS = {"powershell": "In PowerShell:", "pwsh": "In PowerShell:", "cmd": "In Command Prompt:",
          "bash": "In Git Bash:"}


def _shells():
    """The four shells, as they are on this Windows: a missing one is a red, never a skip."""
    git = os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Git", "bin", "bash.exe")
    return {"powershell": shutil.which("powershell.exe"), "pwsh": shutil.which("pwsh"),
            "cmd": os.environ.get("ComSpec") or shutil.which("cmd.exe"), "bash": git if os.path.isfile(git) else None}


def _form(step, shell):
    """The lines under that shell's own label (or the one line said for every shell)."""
    out, at = {}, None
    for line in step.split("\n"):
        if line in LABELS.values():
            at = line
            out[at] = []
        else:
            out.setdefault(at, []).append(line)
    return out.get(LABELS[shell]) or out.get(None)


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: every other system "
                    "types the line above")
@pytest.mark.parametrize("ends", ["well", "with an error"])
@pytest.mark.parametrize("shell", ["powershell", PWSH, "cmd", "bash"])
@pytest.mark.parametrize("road", sorted(ROADS))
def test_G18_1_P169_on_windows_each_shell_types_its_line_and_takes_the_plugin_off_homes_list(
        world, monkeypatch, tmp_path, road, shell, ends):
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows"
    make, scope = ROADS[road]
    step = make(world, monkeypatch)
    lines = _form(step, shell)
    assert lines, step
    _check(world, tmp_path, lines, shell, exe, scope, ends)
