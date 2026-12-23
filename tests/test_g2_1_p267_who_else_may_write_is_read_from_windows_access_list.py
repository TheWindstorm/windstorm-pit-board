"""P267 (G2.1, issue 424): on Windows, who else may write in Pit Board's home, and in the settings file it rewrites, is
read from each one's access list, where Linux and macOS read the mode, and is said in the same places: setup's plan and
`version`. Three answers: nobody else, these accounts, could not be read.

The list is read by Windows (GetNamedSecurityInfoW); what it says is worked out in plain Python from its bytes, so that
part runs on every system, on lists put together here as Windows lays them out ([MS-DTYP] 2.4.2 to 2.4.5). The last
tests make real folders and real lists, on Windows only."""
import os
import struct
import subprocess

import pytest

from pitboard import cli, setup as S
from test_g18_1_p188_setup_minimal_on_windows import FALSE_ON_WINDOWS, run, windows  # noqa: F401

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="a real access list is Windows' own")
ME, OTHER = "S-1-5-21-1-2-3-1001", "S-1-5-21-1-2-3-1002"
SYSTEM, ADMINS, USERS, EVERYONE, OWNER = "S-1-5-18", "S-1-5-32-544", "S-1-5-32-545", "S-1-1-0", "S-1-3-4"
FULL, READ, MODIFY = 0x1F01FF, 0x1200A9, 0x1301BF
ALLOW, DENY, INHERIT_ONLY = 0, 1, 0x08


def sid_bytes(sid):
    _, rev, auth, *subs = sid.split("-")
    return bytes([int(rev), len(subs)]) + int(auth).to_bytes(6, "big") + b"".join(struct.pack("<I", int(s)) for s in subs)


def acl(*entries):
    body = b""
    for kind, flags, mask, sid in entries:
        s = sid_bytes(sid)
        body += struct.pack("<BBHI", kind, flags, 8 + len(s), mask) + s
    return struct.pack("<BBHHH", 2, 0, 8 + len(body), len(entries), 0) + body


OWN = [(ALLOW, 0, FULL, SYSTEM), (ALLOW, 0, FULL, ADMINS), (ALLOW, 0, FULL, ME)]        # what a profile hands down

LISTS = {
    "its own three": (ME, OWN, []),
    "made elevated: administrators own it": (ADMINS, OWN, []),
    "the group Users may only read": (ME, OWN + [(ALLOW, 0, READ, USERS)], []),
    "the group Users may change": (ME, OWN + [(ALLOW, 0, MODIFY, USERS)], [USERS]),
    "another account and everyone": (ME, OWN + [(ALLOW, 0, FULL, OTHER), (ALLOW, 0, 0x2, EVERYONE)], [EVERYONE, OTHER]),
    "only the right to change the list": (ME, OWN + [(ALLOW, 0, 0x40000, OTHER)], [OTHER]),
    "a generic right": (ME, OWN + [(ALLOW, 0, 0x10000000, OTHER)], [OTHER]),
    "for what is made in it, not for itself": (ME, OWN + [(ALLOW, INHERIT_ONLY, FULL, USERS)], []),
    "denied before it is allowed": (ME, [(DENY, 0, FULL, OTHER)] + OWN + [(ALLOW, 0, FULL, OTHER)], []),
    "denied to everyone first": (ME, [(DENY, 0, FULL, EVERYONE)] + OWN + [(ALLOW, 0, FULL, OTHER)], []),
    "denied only after it is allowed": (ME, OWN + [(ALLOW, 0, FULL, OTHER), (DENY, 0, FULL, OTHER)], [OTHER]),
    "a part of it denied": (ME, [(DENY, 0, 0x2, OTHER)] + OWN + [(ALLOW, 0, FULL, OTHER)], [OTHER]),
    "another account owns it": (OTHER, OWN, [OTHER]),
    "another owner, who is held to reading": (OTHER, OWN + [(ALLOW, 0, READ, OWNER)], []),
    "an app of this person's": (ME, OWN + [(ALLOW, 0, FULL, "S-1-15-2-1")], []),
}


@pytest.mark.parametrize("case", LISTS, ids=list(LISTS))
def test_G2_1_P267_who_else_may_write_is_worked_out_from_the_lists_own_entries(case):
    from pitboard import winacl as W
    owner, entries, want = LISTS[case]
    assert W.entries(acl(*entries)) == entries
    assert W.who(owner, W.entries(acl(*entries)), ME) == want


def test_G2_1_P267_no_list_at_all_lets_everyone_write_and_an_empty_one_nobody():
    """Microsoft: "A null DACL grants full access to any user that requests it"; "An empty DACL grants no access"."""
    from pitboard import winacl as W
    assert W.who(ME, None, ME) == [EVERYONE]
    assert W.who(ME, W.entries(acl()), ME) == []


@pytest.fixture
def lists(windows, monkeypatch):
    """Faked Windows, each path's list given by the test: {path: entries, or an error}; every other path is closed."""
    from pitboard import winacl as W
    given = {}

    def read(path):
        got = given.get(str(path), OWN)
        if isinstance(got, OSError):
            raise got
        return ME, got
    monkeypatch.setattr(W, "read", read)
    monkeypatch.setattr(W, "me", lambda: ME)
    monkeypatch.setattr(W, "name", lambda sid: {USERS: "BUILTIN\\Users", OTHER: "STUDIO\\guest"}.get(sid, sid))
    home, pb = windows
    pb.mkdir()
    (pb / "lanes").mkdir()
    (pb / "lanes" / "a.jsonl").write_text("")
    return home / ".claude" / "settings.json", pb, given


def said_by_both(pb):
    rc, plan, err = run("setup", "--minimal")
    assert rc == 0, err
    assert [w for w in FALSE_ON_WINDOWS if w in plan] == [], plan
    return plan, "\n".join(cli._open_lines(str(pb)))


def test_G2_1_P267_a_home_only_its_account_may_write_is_said_as_read(lists):
    _, pb, _ = lists
    plan, version = said_by_both(pb)
    assert version == ""
    assert "only your account and this computer's administrators" in " ".join(plan.split()), plan
    assert "others may write" not in plan


def test_G2_1_P267_a_home_or_file_other_accounts_may_write_is_named_with_who_and_one_command(lists):
    settings, pb, given = lists
    given[str(pb)] = OWN + [(ALLOW, 0, MODIFY, USERS)]
    given[str(pb / "lanes" / "a.jsonl")] = OWN + [(ALLOW, 0, FULL, OTHER)]
    given[str(settings)] = OWN + [(ALLOW, 0, MODIFY, USERS)]
    plan, version = said_by_both(pb)
    for text in (plan, version):
        lines = [ln.strip() for ln in text.split("\n")]
        assert "Pit Board's home: others may write, by access list: 2" in lines, text
        assert "who: STUDIO\\guest, BUILTIN\\Users" in lines, text
        assert "your settings file: others may write, by access list: 1" in lines, text
        assert f'icacls "{pb}" /inheritance:d /grant "*{ME}:(OI)(CI)F" /remove:g "*{OTHER}" "*{USERS}" /t /c' in text
        assert f'icacls "{settings}" /inheritance:d /grant "*{ME}:F" /remove:g "*{USERS}" /c' in text


def test_G2_1_P267_a_list_that_could_not_be_read_is_said_as_that(lists):
    _, pb, given = lists
    given[str(pb / "lanes")] = PermissionError(13, "Access is denied")
    plan, version = said_by_both(pb)
    for text in (plan, version):
        assert "Pit Board's home: access list could not be read: 1" in text, text
        assert str(pb / "lanes") in text or "lanes" in text
    assert "only your account and this computer's administrators" not in " ".join(plan.split()), plan


def test_G2_1_P267_nothing_behind_a_link_in_the_home_is_read(lists, tmp_path):
    from pitboard import winacl as W
    _, pb, _ = lists
    away = tmp_path / "away"
    away.mkdir()
    (away / "theirs").write_text("x")
    try:
        os.symlink(away, pb / "views", target_is_directory=True)
    except OSError:
        pytest.skip("this account may make no link")
    paths, unread = W.under(str(pb))
    assert not unread and str(pb / "lanes" / "a.jsonl") in paths
    assert not [p for p in paths if "views" in p or "theirs" in p], paths


def test_G2_1_P267_the_readme_says_what_is_read_on_windows():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    assert "issue #424" not in text and "neither sets nor reads" not in text
    assert text.count("which Pit Board reads and never sets: setup's plan and `pitboard version` name who else may "
                      "write there") == 1
    flat = " ".join(S.NOT_READ_ON_WINDOWS.split())
    assert "installed copy" in flat and "reads and sets none of their lists" in flat


# ------------------------------------------------------------------------------------- Windows itself
def icacls(*args):
    subprocess.run(["icacls", *map(str, args)], check=True, capture_output=True)


@pytest.fixture
def real(tmp_path):
    """A folder of this account's alone, whatever list the runner's temp folder hands down."""
    from pitboard import winacl as W
    d = tmp_path / "own"
    d.mkdir()
    icacls(d, "/inheritance:r", "/grant:r", f"*{W.me()}:(OI)(CI)F", f"*{SYSTEM}:(OI)(CI)F", f"*{ADMINS}:(OI)(CI)F")
    (d / "sub").mkdir()
    (d / "sub" / "f.txt").write_text("x")
    return d


@WINDOWS
def test_G2_1_P267_on_windows_the_real_lists_are_read_and_the_command_named_closes_them(real):
    from pitboard import winacl as W
    who = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, check=True).stdout
    assert W.me() == who.strip().split(",")[-1].strip('"')
    every = [str(real), str(real / "sub"), str(real / "sub" / "f.txt")]
    assert W.others(str(real)) == ([], [], [])
    icacls(real, "/grant", f"*{USERS}:(OI)(CI)M")
    icacls(real / "sub" / "f.txt", "/grant", f"*{EVERYONE}:F")
    paths, who, unread = W.others(str(real))
    assert (sorted(paths), who, unread) == (sorted(every), [EVERYONE, USERS], [])
    assert W.name(USERS).endswith("Users") and "S-1-" not in W.name(EVERYONE)
    r = subprocess.run(W.closing(str(real), who), shell=True, capture_output=True, text=True)     # as printed
    assert r.returncode == 0, r.stdout + r.stderr
    assert W.others(str(real)) == ([], [], [])
    (real / "sub" / "new.txt").write_text("x")                    # what is made after it takes the closed list
    assert W.others(str(real)) == ([], [], [])
    assert (real / "sub" / "f.txt").read_text() == "x"


@WINDOWS
def test_G2_1_P267_on_windows_a_home_pit_board_makes_is_its_accounts_own(real, monkeypatch):
    from pitboard import store, winacl as W
    monkeypatch.setenv("PITBOARD_HOME", str(real / "pb"))
    store.ensure_home()
    store.write_json_atomic(store.state_path("api"), {"a": 1})
    assert W.others(str(real / "pb")) == ([], [], [])
