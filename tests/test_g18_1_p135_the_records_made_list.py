"""P135 (#215, G18.1): the record's "made" list holds only names of what setup made in Pit Board's home, however often
setup runs and whatever happens to the settings file between the runs.

Seen 2026-11-26 in a made home with the 0.1.3 release head: with the settings file written anew between setups, the
record's "made" list held the name of the settings file's backup of the run before, one more with each run. Those
backups stand beside the settings file, not in Pit Board's home. Uninstall kept them and named them.

The test builds its own home and runs setup three times."""
import io
import json
import os

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from pitboard import cli

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "kept"}
BETWEEN = {                                                  # what happens to the settings file between two setups
    "written anew without the status line": lambda f: f.write_text(json.dumps({"model": "kept"}, indent=4) + "\n"),
    "the person's own status line put back": lambda f: f.write_text(json.dumps(MINE, indent=4) + "\n"),
    "removed": os.remove,
}


@pytest.mark.parametrize("between", list(BETWEEN))
def test_G18_1_P135_the_records_made_list_holds_only_what_setup_made_in_pit_boards_home(tmp_path, monkeypatch, between):
    home = tmp_path / "home"
    settings = home / ".claude" / "settings.json"
    (home / ".claude" / "plugins").mkdir(parents=True)
    settings.write_text(json.dumps(MINE, indent=4) + "\n")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
        "windstorm-pit-board@thewindstorm": [{"scope": "user", "installPath": str(tmp_path / "nowhere"), "version": "0"}]}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    pb = home / ".pitboard"
    first, faults = None, []
    for run in (1, 2, 3):
        if run > 1:
            BETWEEN[between](settings)
        out, err = io.StringIO(), io.StringIO()
        assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
        rec = json.loads((pb / "setup-record.json").read_text())
        made = rec.get("made")
        if first is None:                                    # the first run's list: what setup made, each in the home
            first = list(made)
            assert first and all((pb / n).is_file() for n in first), first
            assert not [n for n in first if n.startswith("settings.json")], first
        for n in made:
            if n.startswith("settings.json") or not (pb / n).exists():
                faults.append(f'run {run}: "made" names {n}, which setup did not make in Pit Board\'s home')
        if made != first:
            faults.append(f'run {run}: "made" is {made}; after the first run it was {first}')
    # The world is the one meant: the settings file was backed up, and the record lists each backup where it belongs.
    beside = sorted(n for n in os.listdir(settings.parent) if n.startswith("settings.json.bak-"))
    entry = [e for e in rec["files"] if e["path"] == str(settings)]
    assert beside and len(entry) == 1 and sorted(entry[0]["backups"]) == beside, (beside, entry)
    assert not faults, "\n".join(faults)
