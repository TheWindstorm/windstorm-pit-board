"""P26 (G18.1): setup keeps the mode a settings file had when it changes it. For a file an earlier setup made private
(600), uninstall puts the recorded mode back when the file's mode is still 600; when the person changed the mode since,
it leaves it and the census says so."""
import io
import json
import os
import stat

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    st.write_text(json.dumps(MINE, indent=2) + "\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    return home, st


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def _another_key(st):
    """The person changes another key after setup, so the file is no longer what setup wrote byte for byte."""
    d = json.loads(st.read_text())
    d["model"] = "y"
    m = mode(st)
    st.write_text(json.dumps(d, indent=2) + "\n")
    os.chmod(st, m)


@pytest.mark.parametrize("before", [0o664, 0o644, 0o640, 0o600])
def test_G18_1_P26_setup_keeps_the_mode_a_settings_file_had(world, before):
    """Seen 2026-11-23 on a shared workstation and a cloud server: the person's settings file went from 664 to 600.
    Setup's plan says that the file keeps its mode, setup changes the setting and the mode stays; the backup has it
    too; and a leave that takes only Pit Board's entry out leaves the mode as it was."""
    home, st = world
    os.chmod(st, before)
    code, out, _ = run("setup", "--minimal")
    assert code == 0 and "written private" not in out, out
    if before != 0o600:
        assert f"the file keeps its mode ({before:o})" in out, out
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert mode(st) == before and "statusline.sh" in st.read_text()
    assert [mode(b) for b in (home / ".claude").glob("settings.json.bak-*")] == [before]
    _another_key(st)
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == before and json.loads(st.read_text()) == dict(MINE, model="y")


def _made_private_by_an_earlier_setup(home, st, was):
    """What a setup before this one left: the file 600, and the record keeping the mode it had before."""
    os.chmod(st, was)
    assert run("setup", "--minimal", "--apply")[0] == 0
    rec = json.loads((home / ".pitboard" / "setup-record.json").read_text())
    entry, = [e for e in rec["files"] if e.get("path") == str(st)]
    assert entry["before_mode"] == was
    os.chmod(st, 0o600)


def test_G18_1_P26_uninstall_puts_the_recorded_mode_back_when_the_file_is_still_600(world):
    home, st = world
    _made_private_by_an_earlier_setup(home, st, 0o664)
    _another_key(st)
    assert mode(st) == 0o600
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == 0o664 and json.loads(st.read_text()) == dict(MINE, model="y")
    assert "its mode is back to 664, as it was before setup" in " ".join(out.split()), out


def test_G18_1_P26_a_mode_the_person_changed_since_is_left_and_the_census_says_so(world):
    home, st = world
    _made_private_by_an_earlier_setup(home, st, 0o664)
    _another_key(st)
    os.chmod(st, 0o640)                                        # the person's own choice since
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == 0o640
    assert ("its mode (640) is neither the 664 it had before setup nor the 600 setup gave it: you changed it, left "
            "as it is") in " ".join(out.split()), out
