"""P135 (#215, G18.1), a record an earlier version wrote: 0.1.3's setup put the names of the settings file's backups in
the record's "made" list, the list of what setup made in Pit Board's home. Setup from this version does not rewrite an
older record: the names stay as they were, and a run adds none. Uninstall reads such a record whole: every backup
setup made beside the settings file is kept and named, the settings file is the person's again, and Pit Board's home
goes.

The test builds its own home. Setup runs three times with the settings file written anew between the runs, then the
record is given the shape 0.1.3 left in that world (seen 2026-11-26 with the 0.1.3 release head: "made" held the name
of each backup but the last), then setup and uninstall run as this version."""
import io
import json
import os

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, native
from pitboard import cli

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "kept"}


def anew(settings):
    settings.write_text(json.dumps({"model": "kept"}, indent=4) + "\n")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    rc = cli.main(list(argv), stdout=out, stderr=err)
    return rc, out.getvalue(), err.getvalue()


def test_G18_1_P135_a_record_0_1_3_wrote_keeps_its_names_and_uninstall_keeps_every_backup(tmp_path, monkeypatch):
    home = tmp_path / "home"
    settings = home / ".claude" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(json.dumps(MINE, indent=4) + "\n")
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("COLUMNS", "200")
    pb = home / ".pitboard"
    path = pb / "setup-record.json"
    for n in (1, 2, 3):
        if n > 1:
            anew(settings)
        rc, _, err = run("setup", "--minimal", "--apply")
        assert rc == 0, err

    # The record as 0.1.3 left it here: the name of each backup but the last added to "made".
    rec = json.loads(path.read_text())
    entry = [e for e in rec["files"] if e["path"] == str(settings)]
    assert len(entry) == 1 and len(entry[0]["backups"]) == 3, entry
    rec["made"] = list(rec["made"]) + entry[0]["backups"][:-1]
    rec["version"] = "0.1.3"
    path.write_text(json.dumps(rec, indent=1) + "\n")
    old_made = list(rec["made"])
    assert [n for n in old_made if n.startswith("settings.json.bak-")], old_made     # the world meant

    anew(settings)
    rc, _, err = run("setup", "--minimal", "--apply")
    assert rc == 0, err
    rec = json.loads(path.read_text())
    assert rec.get("made") == old_made, ("setup rewrote the older record's \"made\"", old_made, rec.get("made"))
    beside = sorted(n for n in os.listdir(settings.parent) if n.startswith("settings.json.bak-"))
    entry = [e for e in rec["files"] if e["path"] == str(settings)]
    assert len(beside) == 4 and sorted(entry[0]["backups"]) == beside, (beside, entry)

    faults = []
    for argv in (["uninstall"], ["uninstall", "--apply"]):
        rc, out, err = run(*argv)
        if rc != 0:
            faults.append(f"`pitboard {' '.join(argv)}`: exit {rc}:\n{out}{err}")
        kept = [ln for ln in out.splitlines() if ln.strip().startswith("kept:") and "settings.json.bak-" in ln]
        if len(kept) != 1:
            faults.append(f"`pitboard {' '.join(argv)}`: {len(kept)} kept line(s) naming the backups:\n{out}")
        else:
            missing = [b for b in beside if native(f"~/.claude/{b}") not in kept[0]]
            if missing:
                faults.append(f"`pitboard {' '.join(argv)}`: the kept line names none of {missing}: {kept[0]}")
        now = sorted(n for n in os.listdir(settings.parent) if n.startswith("settings.json.bak-"))
        if now != beside:
            faults.append(f"`pitboard {' '.join(argv)}`: the backups beside the settings file are {now}, not {beside}")
    assert not faults, "\n".join(faults)
    assert json.loads(settings.read_text()) == {"model": "kept"}
    assert not pb.exists(), sorted(os.listdir(pb))
