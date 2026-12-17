"""P160: a folder the person already took the plugin off with Claude Code's own `claude plugin uninstall --scope local`.
Pit Board's folder uninstall starts Claude Code's uninstall there as always, and Claude Code stays the judge. Only
where that call ended with an error is Claude Code's plugin list read: where it does not name the folder's install,
one line says nothing was left to take off there, and the run goes on to the settings and the record and ends
complete. Listed, or a list that could not be read: as before. The stand-in refuses an uninstall of an install its
list does not hold, with exit 1, as the real program was seen to; the tests go by the exit and the stand-in's log,
never by the real program's sentence."""
import io
import json
import os
import subprocess

import pytest

from conftest import NO_CLAUDE_PATH, stand_in_claude
from claude_list import LIST
from pitboard import cli, leave as L

PLUGIN = "windstorm-pit-board@thewindstorm"

STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''with open(os.environ["STAND_IN_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + " in " + os.getcwd() + "\n")
if sys.argv[1:3] == ["plugin", "uninstall"] and os.environ.get("STAND_IN_FAILS"):
    sys.stderr.write("stand-in: failed on purpose\n"); sys.exit(1)
if sys.argv[1:3] in (["plugin", "install"], ["plugin", "uninstall"]):
    as_claude_code_does()                 # the list first: an uninstall it does not hold ends here, exit 1
    ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
    d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
    ep = d.setdefault("enabledPlugins", {})
    if sys.argv[2] == "install":
        ep[sys.argv[3]] = True
    else:
        ep.pop(sys.argv[3], None)
        if not ep: d.pop("enabledPlugins")
    os.makedirs(os.path.dirname(ls), exist_ok=True)
    json.dump(d, open(ls, "w"), indent=2)
'''


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, lane = tmp_path / "home", tmp_path / "work" / "lane"
    (home / ".claude").mkdir(parents=True)
    (lane / ".claude").mkdir(parents=True)
    (lane / ".claude" / "settings.local.json").write_text('{"model": "y"}\n')
    bindir = tmp_path / "bin"
    bindir.mkdir()
    claude = stand_in_claude(bindir, STAND_IN)            # claude.cmd on Windows
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
    monkeypatch.delenv("STAND_IN_FAILS", raising=False)
    from pitboard import folder as F
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    assert run_cli("setup", "--folder", str(lane), "--apply")[0] == 0
    return home, lane, claude, tmp_path / "calls.log"


def uninstalls(log):
    return [ln for ln in log.read_text().splitlines() if ln.startswith("plugin uninstall ")]


def test_G18_3_P160_the_stand_in_refuses_an_install_its_list_does_not_hold(world):
    home, lane, claude, log = world
    by_hand = [str(claude), "plugin", "uninstall", PLUGIN, "--scope", "local"]
    assert subprocess.run(by_hand, cwd=lane, capture_output=True).returncode == 0
    assert subprocess.run(by_hand, cwd=lane, capture_output=True).returncode == 1


LINE = (f"plugin {PLUGIN}: Claude Code's plugin list does not name it for this folder, so nothing was left for it "
        "to take off there")


def test_G18_3_P160_a_folder_claude_code_already_left_ends_at_the_first_run(world):
    home, lane, claude, log = world
    rec = lane / ".claude" / L.FOLDER_RECORD
    assert rec.exists()
    by_hand = [str(claude), "plugin", "uninstall", PLUGIN, "--scope", "local"]
    assert subprocess.run(by_hand, cwd=lane, capture_output=True).returncode == 0     # the person's own, first
    assert len(uninstalls(log)) == 1
    code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, out + err
    assert len(uninstalls(log)) == 2                          # the call is made, as always, and refused
    assert (lane / ".claude" / "settings.local.json").read_text() == '{"model": "y"}\n'
    assert not rec.exists()
    assert LINE in out and "did part of its work" not in out
    assert f"Pit Board is off in {lane}." in out


def test_G18_3_P160_a_folder_the_list_still_names_is_as_before(world):
    home, lane, claude, log = world
    code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, out + err
    assert len(uninstalls(log)) == 1 and f"plugin {PLUGIN}: removed from this folder" in out
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists()


def test_G18_3_P160_an_error_with_the_row_still_listed_is_as_before(world, monkeypatch):
    home, lane, claude, log = world
    monkeypatch.setenv("STAND_IN_FAILS", "1")
    code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == L.INCOMPLETE, out + err
    assert len(uninstalls(log)) == 1 and LINE not in out and "did part of its work" in out


def test_G18_3_P160_an_error_with_a_list_that_cannot_be_read_is_as_before(world, monkeypatch):
    home, lane, claude, log = world
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text("not json")
    monkeypatch.setenv("STAND_IN_FAILS", "1")
    code, out, err = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == L.INCOMPLETE, out + err
    assert len(uninstalls(log)) == 1 and LINE not in out and "did part of its work" in out
