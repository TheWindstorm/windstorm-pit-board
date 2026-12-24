"""P183 (G18.3): uninstall runs on Windows, where Python has no os.geteuid.

Read 2026-12-03 in the code, and run here: on Windows, uninstall, the plan and --apply alike, asked who owns Claude
Code's settings file through os.geteuid, which Python has on Unix only. On any account with a ~/.claude/settings.json
it stopped there with "Stopped by an error uninstall does not know ... AttributeError: module 'os' has no attribute
'geteuid'" and exit 11, before it removed anything, and said nothing of Pit Board's that runs was left while the
plugin was still installed. Windows has no POSIX owner to compare: there the owner is read by its SID (P402), and where
Windows gives none, as here, the write's own answer stands.

These tests run on every system: sys.platform is "win32", os.name is "nt" and os.geteuid is gone, around the command
only. Python's own shutil.which takes its Windows road by sys.platform, which needs Windows itself; it runs its own
road here.
"""
import hashlib
import io
import json
import os
import shutil
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli
from pitboard import leave as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "windstorm-pit-board@thewindstorm"
SETTINGS = json.dumps({"model": "x"}, indent=2) + "\n"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Claude Code's settings file, one ask and Pit Board's own log; setup never ran (it was not built for Windows in 0.1.5)."""
    h = tmp_path / "home"
    (h / ".claude" / "plugins").mkdir(parents=True)
    (h / ".claude" / "settings.json").write_text(SETTINGS)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("USERPROFILE", str(h))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(L, "claude_place", lambda: (None, None))      # Claude Code is at none of its places
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["add", "--lane", "api", "--title", "Merge now?", "--suggested", "yes"], stdout=out, stderr=err) == 0
    (h / ".pitboard" / "logs").mkdir(exist_ok=True)
    (h / ".pitboard" / "logs" / "pitboard.log").write_text("2026-12-03T00:00:00.000Z session-start api started\n")
    return h


def tree(top):
    out = {}
    for d, dirs, files in os.walk(top):
        out.update({os.path.relpath(os.path.join(d, n), top) + "/": "dir" for n in dirs})
        for n in files:
            with open(os.path.join(d, n), "rb") as f:
                out[os.path.relpath(os.path.join(d, n), top)] = hashlib.sha256(f.read()).hexdigest()
    return out


def on_windows(monkeypatch, argv):
    which = shutil.which

    def own_which(*a, **k):
        with monkeypatch.context() as w:
            w.setattr(sys, "platform", "linux")
            return which(*a, **k)

    out, err = io.StringIO(), io.StringIO()
    with monkeypatch.context() as m:
        m.setattr(sys, "platform", "win32")
        m.setattr(os, "name", "nt")
        m.delattr(os, "geteuid", raising=False)
        m.setattr(shutil, "which", own_which)
        code = cli.main(argv, stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


@pytest.mark.parametrize("plugin", [False, True], ids=["no-plugin-entry", "plugin-installed"])
def test_G18_3_P183_uninstall_on_windows_takes_pit_board_off_and_keeps_the_asks(home, monkeypatch, plugin):
    if plugin:
        (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            KEY: [{"scope": "user", "version": "0.1.5", "installPath": ROOT}]}}))
    pb = home / ".pitboard"
    before = tree(home)
    code, text = on_windows(monkeypatch, ["uninstall"])
    assert code == 0 and "Stopped by an error" not in text and "geteuid" not in text, text
    assert "Nothing changed. Run again with --apply to do it." in text and tree(home) == before
    code, text = on_windows(monkeypatch, ["uninstall", "--apply"])
    assert code == 0 and "Stopped by an error" not in text and "geteuid" not in text, text
    assert "  gone: ~\\.pitboard\\state" in text.splitlines()        # P189: in one form, as on Windows itself
    assert not (pb / "state").exists() and not (pb / "views").exists()
    assert (pb / "lanes" / "api.jsonl").read_bytes() and (pb / "logs" / "pitboard.log").exists()
    assert (home / ".claude" / "settings.json").read_text() == SETTINGS
    if plugin:
        assert "Claude Code was not found on this account" in text


@pytest.mark.skipif(not hasattr(os, "geteuid"), reason="a system with no owner of a file")
def test_G18_3_P183_off_windows_another_accounts_settings_file_is_still_never_written(tmp_path, monkeypatch):
    p = tmp_path / "settings.json"
    p.write_text(SETTINGS)
    monkeypatch.setattr(L, "_owner", lambda path: os.geteuid() + 1)
    with pytest.raises(L.LinkStop):
        L.through_link(str(p))
