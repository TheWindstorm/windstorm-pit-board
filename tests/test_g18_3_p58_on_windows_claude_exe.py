"""A red before its row: on Windows, Claude Code's program at its own install place is named claude.exe, and the
leave finds it there as it finds `claude` on Linux and macOS (P58's middle answer). Claude Code's installer puts it in
the account's .local\\bin, a place P58 looks at; a search for a file named `claude` there finds nothing on Windows, and
the leave would then say Claude Code is not on the account.
"""
import os
import shutil
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import leave as L


@pytest.mark.skipif(sys.platform != "win32", reason="claude.exe is the name of Claude Code's program on Windows only")
def test_G18_3_P58_on_windows_claude_exe_at_its_install_place_is_found(tmp_path, monkeypatch):
    home = tmp_path / "home"
    exe = home / ".local" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    shutil.copyfile(sys.executable, exe)                    # a real program, by the name Windows gives it
    for k in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)              # not on the PATH: P58's middle answer
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    assert L.claude_path() is None
    assert L.claude_place() == (str(exe), None)


@pytest.mark.skipif(sys.platform != "win32", reason="claude.exe is the name of Claude Code's program on Windows only")
def test_G18_3_P58_on_windows_the_uninstall_names_claude_exe_and_never_says_claude_code_is_gone(tmp_path, monkeypatch):
    """The README's road on Windows: Pit Board installed as a plugin for the user and switched on, Claude Code's own
    program at its installer's place and that folder not on the PATH, `pitboard uninstall --apply` run in a terminal
    Claude Code did not start. P58's middle answer: it names that path and the one line, ends unfinished, and never
    says Claude Code is not on the account. What Claude Code's own list and settings hold after it is named on failure."""
    import io
    import json
    import subprocess
    name = "windstorm-pit-board@thewindstorm"
    home = tmp_path / "home"
    exe = home / ".local" / "bin" / "claude.exe"
    exe.parent.mkdir(parents=True)
    shutil.copyfile(sys.executable, exe)
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    reg = plugins / "installed_plugins.json"
    reg.write_text(json.dumps({"version": 2, "plugins": {name: [{"scope": "user", "version": "0.1.5",
                                                                 "installPath": str(plugins / "cache" / "x")}]}}))
    settings = home / ".claude" / "settings.json"
    settings.write_text(json.dumps({"enabledPlugins": {name: True}}))
    for k in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    calls = []

    def run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")
    o, e = io.StringIO(), io.StringIO()
    code = L.main(["--apply"], stdin=io.StringIO(""), stdout=o, stderr=e, run=run)
    said = " ".join((o.getvalue() + e.getvalue()).split())
    left = (f"exit {code}; claude run: {calls}; Claude Code's list after: {reg.read_text()}; its settings after: "
            f"{settings.read_text()}; said: {said}")
    assert "Claude Code was not found on this account" not in said, left
    assert code == L.INCOMPLETE and f"it is at {exe}" in said, left


# P197 (G18.3): the same look with Windows stood in (L.WINDOWS), so the Linux and macOS legs and the release suite hold
# it too. The real Windows tests above are the row's own; these hold the names and their order on every leg.
def _stood_in(tmp_path, monkeypatch, windows, pathext=None):
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    for k in ("USERPROFILE", "HOME"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    if pathext is None:
        monkeypatch.delenv("PATHEXT", raising=False)
    else:
        monkeypatch.setenv("PATHEXT", pathext)
    for k in L.IN_SESSION:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    monkeypatch.setattr(L, "SYSTEM_PLACES", ())
    monkeypatch.setattr(L, "WINDOWS", windows, raising=False)
    return home


def _program(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sys.executable, path)
    os.chmod(path, 0o755)
    return str(path)


@pytest.mark.parametrize("pathext", [None, ".COM;.EXE;.BAT;.CMD;.VBS;.VBE;.JS;.JSE;.WSF;.WSH;.MSC;.CPL"])
def test_G18_3_P197_with_windows_stood_in_claude_exe_is_found_before_the_versions_entry(tmp_path, monkeypatch, pathext):
    """The laptop's case (2026-12-07): claude.exe at .local\\bin and the installer's versions entry beside it. The
    leave names claude.exe, which runs as printed in every shell, never the entry with no .exe (P235)."""
    home = _stood_in(tmp_path, monkeypatch, True, pathext)
    exe = _program(home / ".local" / "bin" / "claude.exe")
    _program(home / ".local" / "share" / "claude" / "versions" / "2.1.336")
    assert L.claude_place() == (exe, None)


@pytest.mark.parametrize("pathext, first", [(".COM;.CMD;.EXE", "claude.cmd"), (".cmd;.exe", "claude.cmd"),
                                            (".EXE;.CMD", "claude.exe"), (".COM;.BAT", "claude.exe"), ("", "claude.exe")])
def test_G18_3_P197_with_windows_stood_in_pathext_orders_the_names(tmp_path, monkeypatch, pathext, first):
    """Both names at one place: the one PATHEXT puts first is named. Where PATHEXT names neither (or is empty), Windows'
    own order: claude.exe, then claude.cmd."""
    home = _stood_in(tmp_path, monkeypatch, True, pathext)
    for n in ("claude.exe", "claude.cmd"):
        _program(home / ".local" / "bin" / n)
    assert L.claude_place() == (str(home / ".local" / "bin" / first), None)


@pytest.mark.parametrize("pathext", [None, ".COM;.EXE;.BAT;.CMD;.VBS;.VBE;.JS;.JSE;.WSF;.WSH;.MSC;.CPL"])
def test_G18_3_P197_with_windows_stood_in_the_versions_entry_alone_is_found(tmp_path, monkeypatch, pathext):
    """The installer's versions entry with nothing at any place (claude.exe moved aside, nothing on PATH): the entry is
    still Claude Code's program and is named (P235 words the line that runs it)."""
    home = _stood_in(tmp_path, monkeypatch, True, pathext)
    entry = _program(home / ".local" / "share" / "claude" / "versions" / "2.1.336")
    assert L.claude_place() == (entry, None)


def test_G18_3_P197_with_windows_stood_in_claude_cmd_alone_is_found(tmp_path, monkeypatch):
    home = _stood_in(tmp_path, monkeypatch, True)
    cmd = _program(home / ".npm-global" / "bin" / "claude.cmd")
    assert L.claude_place() == (cmd, None)


def test_G18_3_P197_with_windows_stood_in_a_file_named_claude_at_a_place_is_not_taken(tmp_path, monkeypatch):
    """On Windows a file named claude with no extension at a place (npm puts one beside claude.cmd) is a script for
    another shell: PowerShell and Command Prompt cannot run it as printed. The versions folder's entries are the program
    itself and are still found (P235 words that road)."""
    home = _stood_in(tmp_path, monkeypatch, True)
    bare = _program(home / ".local" / "bin" / "claude")
    assert L.claude_place() == (None, f"{bare} is there and is not a program this account can run")   # P243
    entry = _program(home / ".local" / "share" / "claude" / "versions" / "2.1.336")
    monkeypatch.setattr(L, "_FOUND", {})
    assert L.claude_place() == (entry, None)


def test_G18_3_P197_on_linux_and_macos_the_name_stays_claude(tmp_path, monkeypatch):
    """Nothing changes off Windows: claude.exe or claude.cmd at a place is not Claude Code's program there; claude is."""
    home = _stood_in(tmp_path, monkeypatch, False, ".EXE;.CMD")
    _program(home / ".local" / "bin" / "claude.exe")
    _program(home / ".local" / "bin" / "claude.cmd")
    assert L.claude_place() == (None, None)
    claude = _program(home / ".local" / "bin" / "claude")
    assert L.claude_place() == (claude, None)


def test_G18_3_P197_windows_is_read_from_the_system():
    assert L.WINDOWS is (os.name == "nt")
