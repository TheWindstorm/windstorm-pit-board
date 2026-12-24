"""P412 (G18.1): `setup --folder` says that Pit Board is on in a folder only where Claude Code loads it there.

Seen 2026-12-23 with the real Claude Code 2.1.356 on Linux in made homes, with the code of 0.1.7 and of 0.1.8. It reads an
entry of its plugin list as a folder's only where the path there is, letter for letter, the real path of the folder it
runs in, and it loads the plugin only where a settings file switches it on. Setup took an entry for the folder's by the
real path of both, and never looked for the switch. So where a folder had been moved, with a link left in its place, or
where its settings had been taken away and the entry had stayed, setup kept the entry, ran no install, ended 0 and said
"Pit Board is on in DIR only", and a session there ran none of its hooks.

The stand-in for Claude Code keeps the list as the real one does and switches the plugin on in the folder's settings.
"""
import json
import os
import shutil

import pytest

from conftest import make_link
from pitboard import folder as F, setup as S
from test_g18_1_folder import PLUGIN, ls_of, run, world  # noqa: F401 - `world` is a fixture

not_on_windows = pytest.mark.skipif(os.name == "nt", reason="setup for one folder stops on Windows: it counts no sessions")
ON = "Pit Board is on in "


def rows(home):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    return [(e.get("scope"), e.get("projectPath")) for e in json.loads(p.read_text())["plugins"].get(PLUGIN, [])]


def installs(tmp_path):
    p = tmp_path / "calls.log"
    return [ln for ln in p.read_text().splitlines() if ln.startswith("plugin install ")] if p.exists() else []


def flat(text):
    return " ".join(text.split())


@pytest.fixture(params=["the folder", "a folder above it"])
def moved(world, tmp_path, request):  # noqa: F811
    """The folder set up, then it, or the one above it, moved, with a link in its place; then taken off there."""
    home, pb, lane = world
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    at, to = lane if request.param == "the folder" else lane.parent, tmp_path / "elsewhere"
    shutil.move(str(at), str(to))
    make_link(str(to), str(at), target_is_directory=True)
    now = os.path.realpath(lane)
    assert run("uninstall", "--folder", now, "--apply")[0] == 0 and rows(home) == [("local", str(lane))]
    (tmp_path / "calls.log").unlink()
    return home, lane, now


@not_on_windows
@pytest.mark.parametrize("by", ["its path now", "the link"])
def test_G18_1_P412_a_folder_that_was_moved_gets_claude_codes_install_where_it_is_now(moved, tmp_path, by):
    home, lane, now = moved
    named = now if by == "its path now" else str(lane)
    code, out, err = run("setup", "--folder", named)          # the plan says the install too
    assert code == 0 and " plugin install " in out and "already installed" not in out and not installs(tmp_path), out
    code, out, err = run("setup", "--folder", named, "--apply")
    assert code == 0 and ON + now in flat(out), (code, out, err)
    assert len(installs(tmp_path)) == 1 and ("local", now) in rows(home), (rows(home), out)
    assert json.loads(ls_of(lane).read_text())["enabledPlugins"] == {PLUGIN: True}
    assert "Claude Code installs the plugin for that folder" in flat(out + err), (out, err)     # P28
    assert "already installed" not in out + err, (out, err)
    assert json.loads((lane / ".claude" / F.RECORD).read_text())["installed_before"] is False
    code, out, err = run("uninstall", "--folder", now, "--apply")
    assert code == 0 and rows(home) == [("local", str(lane))], (rows(home), out, err)           # its own entry alone


def stops(monkeypatch):
    def read_back(path, want):
        raise RuntimeError("a later step stopped")
    monkeypatch.setattr(S, "read_back", read_back)


@not_on_windows
def test_G18_1_P412_a_setup_that_stops_takes_off_its_own_install_and_not_the_older_entry(moved, monkeypatch):
    home, lane, now = moved
    stops(monkeypatch)
    code, out, err = run("setup", "--folder", now, "--apply")
    assert code != 0 and "; undone" in err and ON not in out + err, (code, out, err)
    assert rows(home) == [("local", str(lane))] and not (lane / ".claude" / F.RECORD).exists(), (rows(home), err)


@pytest.fixture
def entry_alone(world, tmp_path):  # noqa: F811
    """The list names the folder's own path, and no settings file switches the plugin on: its settings were deleted."""
    home, pb, lane = world
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    ls_of(lane).unlink()
    (lane / ".claude" / F.RECORD).unlink()
    (tmp_path / "calls.log").unlink()
    return home, lane


@not_on_windows
def test_G18_1_P412_an_entry_that_no_settings_file_switches_on_gets_claude_codes_install(entry_alone, tmp_path):
    home, lane = entry_alone
    code, out, err = run("setup", "--folder", str(lane))
    assert code == 0 and " plugin install " in out and "already installed here: kept" not in out, out
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    assert code == 0 and ON in out and len(installs(tmp_path)) == 1, (code, out, err)
    assert json.loads(ls_of(lane).read_text())["enabledPlugins"] == {PLUGIN: True} and len(rows(home)) == 1
    assert json.loads((lane / ".claude" / F.RECORD).read_text())["installed_before"] is True    # P165's words


@not_on_windows
def test_G18_1_P412_a_setup_that_stops_leaves_an_entry_that_was_there(entry_alone, monkeypatch):
    home, lane = entry_alone
    was = rows(home)
    stops(monkeypatch)
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    assert code != 0 and "; undone" in err and rows(home) == was and not ls_of(lane).exists(), (rows(home), err)


@not_on_windows
@pytest.mark.parametrize("where", ["the account's settings", "the folder's shared settings"])
def test_G18_1_P412_an_entry_that_loads_already_is_kept_and_nothing_is_installed(entry_alone, tmp_path, where):
    home, lane = entry_alone
    p = home / ".claude" / "settings.json" if where == "the account's settings" else lane / ".claude" / "settings.json"
    p.write_text(json.dumps({"enabledPlugins": {PLUGIN: True}}))
    code, out, err = run("setup", "--folder", str(lane))
    assert code == 0 and "already installed here: kept" in out, out
    code, out, err = run("setup", "--folder", str(lane), "--apply")
    assert code == 0 and ON in out and "kept" in out and not installs(tmp_path), (code, out, err)
