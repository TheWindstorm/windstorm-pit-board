"""P402 (G18.1, G18.3): on Windows a settings file that another account owns is never written, as on Linux and macOS.

Read in the code 2026-12-23, and run with Windows' owners stood in for: setup's plan had the settings file twice, once
as a file whose status line it sets, once as "owned by account ...; setup does not change it"; --apply then wrote it, and
uninstall wrote it with no word of its owner. Whose a file is was asked off Windows only (P183).

A file an elevated window made belongs to the Administrators group there, not to the account: that is never another
account's, and neither is one of Windows' own. Where the owner cannot be read, the write's own answer stands (P183).

Off Windows the owners are stood in for, in the world of P268's tests. On Windows they are Windows' own.
"""
import json
import os
import subprocess
import sys

import pytest

from conftest import make_link
from pitboard import folder as F, leave as L, winacl
from test_g18_1_p144_a_settings_file_that_is_a_link import run as said_by, world as own_home     # noqa: F401
from test_g2_1_p268_on_windows_a_folder_another_account_owns_is_named import ME, OTHER, run, world  # noqa: F401

ADMINISTRATORS, SYSTEM, EVERYONE = "S-1-5-32-544", "S-1-5-18", "S-1-1-0"
MINE = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=4) + "\n"
THEIRS = "is another account's; Pit Board writes nothing into another account's file"
ON_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="Windows' own owners: the Windows leg")


@pytest.fixture
def stood_in(world, monkeypatch):  # noqa: F811
    """P268's world, where Pit Board's leave reads an owner from the same table: (the settings file, the home, owners)."""
    home, pb, owners = world
    monkeypatch.setattr(L, "_owner", lambda path: winacl.read(path)[0])
    monkeypatch.setattr(L, "win_me", lambda: ME, raising=False)              # raising: the red on older code
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "claude_path", lambda: None)                      # no `claude` in this world, at no place
    monkeypatch.setattr(L, "claude_place", lambda: (None, None))             # (shutil.which needs Windows itself)
    st = home / ".claude" / "settings.json"
    st.write_text(MINE)
    return st, pb, owners


def flat(*texts):
    return " ".join(" ".join(texts).split())


def stamp(p):
    st = os.stat(p)
    return p.read_bytes(), st.st_ino, st.st_mtime_ns


def refused(st, pb, run):  # noqa: F811
    """Setup's plan and its --apply stop at the settings file, say whose it is, and make nothing."""
    before, beside = stamp(st), sorted(os.listdir(st.parent))
    for more in ((), ("--apply",)):
        code, *said = run("setup", "--minimal", *more)
        text = flat(*said)
        assert code == 6 and THEIRS in text and "Nothing changed." in text, said
        assert "There is no step for Pit Board to name." in text and "set statusLine.command" not in text, said
        assert "Done" not in text and stamp(st) == before, said
        assert sorted(os.listdir(st.parent)) == beside and not pb.exists(), said


def test_G18_1_P402_on_windows_a_settings_file_of_another_account_is_never_written(stood_in):
    st, pb, owners = stood_in
    owners[str(st)] = OTHER
    refused(st, pb, run)
    del owners[str(st)]                                       # this account's own: set up, and then it changes hands
    assert run("setup", "--minimal", "--apply")[0] == 0 and st.read_text() != MINE
    owners[str(st)] = OTHER
    before = stamp(st)
    for more in ((), ("--apply",)):
        code, *said = run("uninstall", *more)
        text = flat(*said)
        assert code == L.INCOMPLETE and f"it {THEIRS}; the file was not touched" in text, said
        assert "put back byte for byte" not in text and stamp(st) == before and pb.exists(), said
    d = json.loads(st.read_text())
    del d["statusLine"]
    st.write_text(json.dumps(d))                              # its owner's step, taken; it is still the owner's file
    before = stamp(st)
    code, *said = run("uninstall", "--apply")
    assert code == 0 and stamp(st) == before and not (pb / "bin").exists(), said


@pytest.mark.parametrize("owner", [ADMINISTRATORS, SYSTEM, EVERYONE, PermissionError(13, "Access is denied")],
                         ids=["the administrators", "the system", "a disk that keeps no owners", "not read"])
def test_G18_1_P402_the_machines_own_and_an_owner_not_read_refuse_nothing(stood_in, owner):
    """An elevated window's file is the Administrators group's: the same person in an ordinary window goes on."""
    st, pb, owners = stood_in
    owners[str(st)] = owner
    code, *said = run("setup", "--minimal", "--apply")
    assert code == 0 and "another account's" not in flat(*said) and st.read_text() != MINE, said
    code, *said = run("uninstall", "--apply")
    assert code == 0 and "another account's" not in flat(*said) and st.read_text() == MINE, said


def test_G18_1_P402_the_file_a_link_leads_to_is_asked_too(stood_in, tmp_path):
    st, pb, owners = stood_in
    target = tmp_path / "dots.json"
    os.rename(st, target)
    make_link(target, st)
    owners[str(target)] = OTHER
    before = stamp(target)
    for more in ((), ("--apply",)):
        code, *said = run("setup", "--minimal", *more)
        assert code == 6 and THEIRS in flat(*said) and "is a link" in flat(*said), said
    assert stamp(target) == before and st.is_symlink() and not pb.exists()


def test_G18_1_P402_one_folders_settings_file_of_another_account_is_left(stood_in, tmp_path):
    st, pb, owners = stood_in
    lane = tmp_path / "work" / "lane"
    (lane / ".claude").mkdir(parents=True)
    ls = lane / ".claude" / "settings.local.json"
    ls.write_text('{"model": "y"}\n')
    owners[str(ls)] = OTHER
    before = stamp(ls)
    for more in ((), ("--apply",)):
        code, *said = run("setup", "--folder", str(lane), *more)
        assert code != 0 and THEIRS in flat(*said) and "Nothing changed." in flat(*said), said
    assert stamp(ls) == before and not pb.exists()


def test_G18_1_P402_uninstall_hands_the_files_owner_its_step_on_every_system(own_home, monkeypatch):  # noqa: F811
    """The person cannot take a line out of another account's file: the step says who does it, and names the file."""
    st = own_home / ".claude" / "settings.json"
    st.write_text(MINE)
    assert said_by("setup", "--minimal", "--apply")[0] == 0
    real, them = L._owner, OTHER if os.name == "nt" else os.geteuid() + 1
    monkeypatch.setattr(L, "_owner", lambda path: them if os.path.realpath(path) == os.path.realpath(st) else real(path))
    code, said = said_by("uninstall")
    text = flat(said)
    assert code == L.INCOMPLETE and THEIRS in text, said
    assert "The account that owns" in text, said
    assert "takes Pit Board's wrapper out of statusLine.command there. Then run:" in text, said
    assert "Take Pit Board's wrapper out" not in text, said
    d = json.loads(st.read_text())
    del d["statusLine"]
    st.write_text(json.dumps(d))                              # the owner has done it: the line after it finishes
    before = stamp(st)
    code, said = said_by("uninstall", "--apply")
    assert code == 0 and stamp(st) == before and not (own_home / ".pitboard").exists(), said


# ---------------------------------------------------------------- Windows itself

@ON_WINDOWS
def test_G18_1_P402_on_windows_itself_the_owner_is_read_and_another_accounts_settings_file_is_left(
        own_home, monkeypatch):  # noqa: F811
    """An ordinary account cannot give a file to another one, so the same file is asked about as an account that owns
    nothing; first as itself, where setup goes on."""
    st, pb = own_home / ".claude" / "settings.json", own_home / ".pitboard"
    st.write_text(MINE)
    owner = L.win_owner(str(st))
    assert owner == winacl.read(str(st))[0] and (owner == L.win_me() or owner in winacl.MACHINE), owner
    assert L._theirs(str(st)) is False and L._theirs(str(st) + "-not-there") is False
    assert said_by("setup", "--minimal")[0] == 0
    if owner in winacl.MACHINE:                               # an elevated account's own files: the group's
        monkeypatch.setattr(L, "win_owner", lambda path: OTHER if path == str(st) else owner)
    else:
        monkeypatch.setattr(L, "win_me", lambda: OTHER)
    refused(st, pb, said_by)


@ON_WINDOWS
@pytest.mark.parametrize("owner", ["another account", "the administrators"])
def test_G18_1_P402_on_windows_a_file_given_to_an_owner_is_read_as_that(own_home, owner):  # noqa: F811
    """Windows' own change of owner, where this account may make it: the Guest account every Windows has, and the
    Administrators group, which owns what an elevated window makes."""
    st, pb = own_home / ".claude" / "settings.json", own_home / ".pitboard"
    st.write_text(MINE)
    mine = L.win_me()
    sid = ADMINISTRATORS if owner == "the administrators" else mine.rsplit("-", 1)[0] + "-501"
    r = subprocess.run(["icacls", str(st), "/setowner", "*" + sid], capture_output=True, text=True, errors="replace")
    if r.returncode != 0:
        pytest.skip("this account may not give a file to another owner")
    try:
        assert L.win_owner(str(st)) == sid
        if owner == "another account":
            refused(st, pb, said_by)
        else:
            code, said = said_by("setup", "--minimal", "--apply")
            assert code == 0 and "another account's" not in said and st.read_text() != MINE, said
    finally:
        subprocess.run(["icacls", str(st), "/setowner", "*" + mine], capture_output=True)
