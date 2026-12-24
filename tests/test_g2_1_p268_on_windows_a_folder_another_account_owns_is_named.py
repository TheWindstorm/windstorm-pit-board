"""P268 (G2.1, issue 425): on Windows, a folder or file on setup's way that another account owns is named.

An owner may always change who may write in what they own. On Linux and macOS setup and `pitboard version` named such a
folder; on Windows nothing read an owner, and the plan said so. Now the owner is read there by the account's SID, for
the same folders and files (setup.runs_from) and every folder above them, and named with no command to run: only an
administrator can hand it back. SYSTEM, the administrators and Windows' own installer are never "another account".

Off Windows the owners are stood in for. On Windows they are Windows' own; there "another account" is made by asking as
an account that owns nothing, since an ordinary account cannot give a folder to another one.
"""
import io
import json
import os
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from pitboard import cli, setup as S, winacl, winline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ME, OTHER = "S-1-5-21-1-1-1-1001", "S-1-5-21-1-1-1-1002"
WHY = "owned by account PC\\other; only an administrator can hand it back"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A Windows as P188's tests stand in for it, with this account's own folders; `owners` says whose a path is."""
    if sys.platform == "win32":
        pytest.skip("Windows' own owners are read by this file's Windows test")
    home, pb = tmp_path / "home", tmp_path / "home" / ".pitboard"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text("{}\n")
    listed_for_the_account(home / ".claude")
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PATH", NO_CLAUDE_PATH),
                 ("PITBOARD_MACHINE", "studio-1")):
        monkeypatch.setenv(k, v)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        monkeypatch.delattr(os, name, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setitem(sys.modules, "grp", None)
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    monkeypatch.setattr(winline, "capped", lambda *a, **k: (127, b""))       # Windows' own call starts version's child
    owners = {"/": "S-1-5-18", str(tmp_path.parent): "S-1-5-32-544"}                 # as C:\\ and C:\\Users are

    def read(path):
        got = owners.get(path, ME)
        if isinstance(got, OSError):
            raise got
        return got, []
    monkeypatch.setattr(winacl, "me", lambda: ME)
    monkeypatch.setattr(winacl, "read", read)
    monkeypatch.setattr(winacl, "name", lambda sid: {OTHER: "PC\\other"}.get(sid, sid))
    return home, pb, owners


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def way(home, pb):
    return S.way_open(str(pb), str(home / ".claude" / "settings.json"))


def row_is(row, full):
    """`row` is that text, or its start where `version` cut a row wider than the page (a long temporary folder)."""
    row = row.strip()
    return row == full or row.endswith("…") and len(row) > 60 and full.startswith(row[:-1])


def test_G2_1_P268_a_folder_another_account_owns_is_named_with_no_command(world):
    home, pb, owners = world
    assert way(home, pb) == []                                         # this account's own, and the machine's above it
    owners[str(home / ".claude")] = OTHER
    assert way(home, pb) == [(str(home / ".claude"), 0, WHY, None)]
    code, out, err = run("setup", "--minimal")
    flat = " ".join(out.split())
    assert code == 0 and "a folder on the way, not Pit Board's" in flat and WHY in flat, (out, err)
    assert "setup does not change it read from its owner; its access list (ACL) is not read" in flat, out
    assert run("setup", "--minimal", "--apply")[0] == 0
    rows = run("version")[1].splitlines()
    at = [i for i, r in enumerate(rows) if row_is(r, f"open to other accounts: {home / '.claude'}")]
    assert len(at) == 1 and rows[at[0] + 1].strip() == WHY, rows


@pytest.mark.parametrize("which", ["the folder above the home", "the settings file", "a file of the installed copy"])
def test_G2_1_P268_every_place_that_decides_what_runs_is_asked_and_named_once(world, which):
    home, pb, owners = world
    reg = json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())
    copy = [e["installPath"] for es in reg["plugins"].values() for e in es][0]
    inside = [os.path.join(d, f) for d, _, fs in os.walk(copy) for f in fs]
    path = {"the folder above the home": str(home.parent), "the settings file": str(home / ".claude" / "settings.json"),
            "a file of the installed copy": inside[0]}[which]
    owners[path] = OTHER
    assert way(home, pb) == [(path, 0, WHY, None)]


def test_G2_1_P268_an_owner_that_cannot_be_read_is_said_as_that_never_as_nobody_else(world):
    home, pb, owners = world
    owners[str(home / ".claude")] = PermissionError(13, "Access is denied")
    owners[str(home / ".claude" / "settings.json")] = PermissionError(13, "Access is denied")
    assert way(home, pb) == [(str(home / ".claude"), 0, "who owns it could not be read (nor of 1 more)", None)]
    rows = [r.strip() for r in run("version")[1].splitlines()]
    assert any(row_is(r, f"not read: {home / '.claude'}") for r in rows), rows
    assert "who owns it could not be read (nor of 1 more)" in rows, rows
    owners[str(home / ".claude")] = owners[str(home / ".claude" / "settings.json")] = FileNotFoundError(2, "gone")
    assert way(home, pb) == []                                                 # gone since it was listed: nobody's


def test_G2_1_P268_the_plan_and_the_readme_say_what_is_read_and_what_is_not():
    said = " ".join(S.NOT_READ_ON_WINDOWS.split())
    assert "Pit Board reads who owns each and names one that another account owns." in said
    assert "It reads and sets none of their lists, so it does not say whether another account can write there." in said
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert "setup does not read who owns" not in text and "issue #425" not in text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own owners: the Windows leg")
def test_G2_1_P268_on_windows_itself_the_owner_is_read_and_another_accounts_folder_is_named(tmp_path, monkeypatch):
    mine = tmp_path / "mine"
    mine.mkdir()
    (mine / "f.txt").write_text("x")
    paths = [str(mine / "f.txt"), str(mine)]
    owner = winacl.read(str(mine))[0]
    assert owner == winacl.me() or owner in winacl.MACHINE                      # an administrator's own may be the group's
    found, unread = winacl.not_mine(paths)
    assert not [p for p, _ in found if p in paths] and not [p for p in unread if p in paths], (found, unread)
    system = os.environ["SystemRoot"]
    assert winacl.not_mine([os.path.join(system, "System32")]) == ([], []), "Windows' own folders are nobody's fault"
    if owner in winacl.MACHINE:
        pytest.skip("this account is an administrator whose files belong to the group: no owner of its own to name")
    monkeypatch.setattr(winacl, "me", lambda: OTHER)                             # asked as an account that owns nothing
    named = dict(winacl.not_mine(paths)[0])
    assert named[paths[0]] == named[paths[1]] == owner
    assert os.environ.get("USERNAME", "").lower() in winacl.name(owner).lower(), winacl.name(owner)
