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
