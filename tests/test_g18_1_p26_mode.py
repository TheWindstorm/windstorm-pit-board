"""P26 (G18.1): setup keeps the mode a settings file had when it changes it. For a file a setup of 0.1.3 or 0.1.4 made
private (600), uninstall puts the recorded mode back when the file's mode is still 600 and that opens nothing; when the
person changed the mode since, it leaves it and the census says so. P250 (2026-12-09): only a record one of those setups
wrote last shows that Pit Board made the file 600 (since 0.1.5 setup keeps the mode), so the record here is planted as
theirs. P347 (2026-12-22): uninstall never leaves the file more open than it found it, so a file that was 664 before such
a setup stays 600, and the census hands the line that gives it 664 back. The backup is made 600 (P347)."""
import io
import json
import os
import stat

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE
from pitboard import cli, leave

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    st.write_text(json.dumps(MINE, indent=2) + "\n")
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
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


def _setup_and_a_leave(home, st, before):
    """The plan, setup, a change of the person's own to another key, and uninstall: what each says and what the settings
    file holds, on every system. Returns the modes: (the file's after setup, its backups', the file's at the end)."""
    os.chmod(st, before)
    was = st.read_bytes()
    code, out, _ = run("setup", "--minimal")
    assert code == 0 and "written private" not in out, out
    # the mode is named where there is one to keep; Windows has none, and setup names none there (P188)
    named = f"the file keeps its mode ({before:o})" if os.name != "nt" else "keeps its mode"
    assert (named in out) == (before != 0o600 and os.name != "nt"), out
    assert run("setup", "--minimal", "--apply")[0] == 0
    ours = json.loads(st.read_text())
    assert leave.setting_kind(ours["statusLine"]["command"], str(home / ".pitboard" / leave.wrapper_name())) == "ours"
    backups = list((home / ".claude").glob("settings.json.bak-*"))
    assert [b.read_bytes() for b in backups] == [was]
    modes = mode(st), [mode(b) for b in backups]
    _another_key(st)
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert json.loads(st.read_text()) == dict(MINE, model="y")
    return modes + (mode(st),)


@pytest.mark.parametrize("before", [0o664, 0o644, 0o640, 0o600])
def test_G18_1_P26_setup_keeps_the_mode_a_settings_file_had(world, before):
    """Seen 2026-11-23 on a shared workstation and a cloud server: the person's settings file went from 664 to 600.
    Setup's plan says that the file keeps its mode, setup changes the setting and keeps a backup of the file as it was,
    and a leave takes only Pit Board's entry out. The modes themselves: the sibling below."""
    _setup_and_a_leave(*world, before)


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("before", [0o664, 0o644, 0o640, 0o600])
def test_G18_1_P26_setup_keeps_the_mode_a_settings_file_had_mode(world, before):
    """The mode half of the test above: the file's mode stays at setup and at the leave; the backup is 600 (P347)."""
    assert _setup_and_a_leave(*world, before) == (before, [0o600], before)


def _made_private_by_an_earlier_setup(home, st, was, version="0.1.4"):
    """What a setup of 0.1.3 or 0.1.4 left: the file 600, and its record (the version it wrote) keeping the mode the
    file had before. The record's entry is this setup's: the fields are the same since 0.1.3."""
    os.chmod(st, was)
    assert run("setup", "--minimal", "--apply")[0] == 0
    rp = home / ".pitboard" / "setup-record.json"
    rec = json.loads(rp.read_text())
    entry, = [e for e in rec["files"] if e.get("path") == str(st)]
    assert entry["before_mode"] == was or os.name == "nt"      # Windows keeps no such mode (P188)
    rec["version"] = version
    rp.write_text(json.dumps(rec, indent=1) + "\n")
    os.chmod(st, 0o600)


@pytest.mark.skipif(os.name == "nt", reason="P26 is for Linux and macOS: Windows keeps no such modes")
@pytest.mark.parametrize("version", ["0.1.3", "0.1.4"])
def test_G18_1_P26_uninstall_leaves_a_file_an_earlier_setup_made_600_as_closed_and_hands_the_line(world, version):
    home, st = world
    _made_private_by_an_earlier_setup(home, st, 0o664, version)
    _another_key(st)
    assert mode(st) == 0o600
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == 0o600 and json.loads(st.read_text()) == dict(MINE, model="y")      # P347: never more open
    assert "its mode is back to" not in out and "\n      chmod 664 ~/.claude/settings.json\n" in out, out


@pytest.mark.parametrize("was, since", [(0o664, None), (0o600, None), (0o664, 0o640)])
def test_G18_1_P26_after_an_earlier_setup_uninstall_takes_pit_boards_entry_alone_out(world, was, since):
    """What the three tests of the modes around this one do to the settings file's content, on every system: the
    person's own status line is back, and the key they changed since setup stays."""
    home, st = world
    _made_private_by_an_earlier_setup(home, st, was)
    _another_key(st)
    if since:
        os.chmod(st, since)
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert json.loads(st.read_text()) == dict(MINE, model="y")


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("version", ["0.1.3", "0.1.4"])
def test_G18_1_P26_uninstall_puts_the_recorded_mode_back_when_the_file_is_still_600(world, version):
    home, st = world
    _made_private_by_an_earlier_setup(home, st, 0o600, version)
    rp = home / ".pitboard" / "setup-record.json"
    rec = json.loads(rp.read_text())
    rec["files"][0]["before_mode"] = 0o400                     # setup now refuses such a file: the record is planted
    rp.write_text(json.dumps(rec, indent=1) + "\n")
    _another_key(st)
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == 0o400 and json.loads(st.read_text()) == dict(MINE, model="y")
    assert "its mode is back to 400, as it was before setup" in " ".join(out.split()), out


@NOT_ON_WINDOWS_MODE
def test_G18_1_P26_a_mode_the_person_changed_since_is_left_and_the_census_says_so(world):
    home, st = world
    _made_private_by_an_earlier_setup(home, st, 0o664)
    _another_key(st)
    os.chmod(st, 0o640)                                        # the person's own choice since
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert mode(st) == 0o640
    assert "its mode (640) is not the 664 it had before setup: it was changed since setup, left as it is" \
        in " ".join(out.split()), out
