"""P382 (G18.3): with a folder set up by `setup --folder`, uninstall's plan says what --apply does with it. Seen
2026-12-23 on Linux in made homes: the plan said "would go: Pit Board in DIR" and, two rows on, that Claude Code still
lists that very install, with the line to take it off; --apply took it off by itself and ended 0. On 0.1.7's code the
plan also had two rows for the folder's settings, the second with "your own status line is back" where the folder never
had one.

Each world is a made home with a stand-in claude that keeps Claude Code's list as Claude Code's own does.
"""
import json
import os
import re

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, stand_in_claude
from pitboard import folder as F
from pitboard import leave as L
from test_g18_3_uninstall import STAND_IN, census, run_cli

NAME = "windstorm-pit-board@thewindstorm"
PLAIN = '{"model": "y"}\n'


def listed(home):
    """The scopes Claude Code's list holds an install of Pit Board in."""
    with open(home / ".claude" / "plugins" / "installed_plugins.json") as f:
        return [e.get("scope") for e in json.load(f)["plugins"].get(NAME, [])]


@pytest.fixture
def made(tmp_path, monkeypatch):
    """make(before, account): a home where one folder is set up by --folder, its settings file as given before."""
    def make(before, account=False):
        home, lane, bindir = tmp_path / "home", tmp_path / "work" / "lane", tmp_path / "bin"
        (home / ".claude").mkdir(parents=True)
        (lane / ".claude").mkdir(parents=True)
        bindir.mkdir()
        stand_in_claude(bindir, STAND_IN)
        monkeypatch.setenv("HOME", str(home))
        monkeypatch.delenv("PITBOARD_HOME", raising=False)
        monkeypatch.setenv("PATH", str(bindir) + os.pathsep + NO_CLAUDE_PATH)
        monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
        monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
        ls = lane / ".claude" / "settings.local.json"
        if before is not None:
            ls.write_bytes(before.encode())
        if account:
            listed_for_the_account(home / ".claude")
            assert run_cli("setup", "--minimal", "--apply")[0] == 0
        code, out, err = run_cli("setup", "--folder", str(lane), "--apply")
        assert code == 0, out + err
        # the version folder the installs name stands in Claude Code's cache, as a real install's does
        ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.5"
        ver.mkdir(parents=True)
        reg = home / ".claude" / "plugins" / "installed_plugins.json"
        d = json.loads(reg.read_text())
        for e in d["plugins"][NAME]:
            e["installPath"] = str(ver)
        reg.write_text(json.dumps(d))
        return home, lane, ls
    return make


def _key(d):
    d["theme"] = "dark"


SETTINGS = {"no settings file before": (None, None, "the file goes: there was none before"),
            "a settings file before": (PLAIN, None, "as it was before setup, byte for byte"),
            "a key set since": (PLAIN, _key, "Pit Board's entries taken out; the rest kept")}


@pytest.mark.parametrize("account", [False, True], ids=["the folder alone", "the account too"])
@pytest.mark.parametrize("which", SETTINGS)
def test_G18_3_P382_the_plan_says_stays_only_of_what_apply_leaves_and_names_a_file_once(made, which, account):
    before, change, words = SETTINGS[which]
    home, lane, ls = made(before, account)
    if change:
        d = json.loads(ls.read_text())
        change(d)
        ls.write_text(json.dumps(d))
    at_plan = ls.read_bytes()
    code, plan, _ = run_cli("uninstall")
    assert code == 0 and ls.read_bytes() == at_plan and "local" in listed(home), plan
    rows = census(plan)
    assert any(ln.startswith(f"  would go: Pit Board in {lane} (") for ln in rows), plan
    assert "still lists" not in plan, plan                    # no install stays, so none is named as staying
    about = [ln for ln in rows if "settings.local.json" in ln]
    assert about == [f"  would go: {ls}: Pit Board's settings ({words})"], plan
    code, said, _ = run_cli("uninstall", "--apply")
    assert code == 0 and listed(home) == [] and "still lists" not in said, said
    if which == "no settings file before":
        assert not ls.exists(), said
    elif which == "a settings file before":
        assert ls.read_bytes() == before.encode(), said
    else:
        assert json.loads(ls.read_text()) == {"model": "y", "theme": "dark"}, said


def test_G18_3_P382_the_plan_for_one_folder_names_its_settings_once_too(made):
    home, lane, ls = made(PLAIN)
    code, plan, _ = run_cli("uninstall", "--folder", str(lane))
    assert code == 0, plan
    assert [ln for ln in census(plan) if "settings.local.json" in ln] == [
        f"  would go: {ls}: Pit Board's settings (as it was before setup, byte for byte)"], plan


def test_G18_3_P382_an_install_apply_does_leave_is_still_named_as_staying(made):
    """The same folder holds a second install, in the repository's shared settings: uninstall never takes that off."""
    home, lane, ls = made(PLAIN)
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    d = json.loads(reg.read_text())
    d["plugins"][NAME].append(dict(d["plugins"][NAME][0], scope="project"))
    reg.write_text(json.dumps(d))
    (lane / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {NAME: True}}))    # as that install does
    plan = run_cli("uninstall")[1]
    assert re.search(r"still lists \(project scope, for " + re.escape(str(lane)), plan), plan
    assert "(local scope" not in plan and L.IN_USE_PLAN in plan, plan
