"""P188 (G18.1, issue 255): setup --minimal runs to its end on Windows, the plan and --apply.

In 0.1.4 it stopped at once on the person's own Windows laptop: os.getuid, which Windows' Python has not, in the check
for folders another account owns (setup.owned_by_another). Windows has no POSIX owner either, and its Python reads every
folder as 777 and every file as 666, so the owner and mode checks would have named every folder as open to every account
and given a chmod Windows has not. On Windows they are not made, and the plan says so once.

These run on every system with sys.platform "win32", os.getuid and os.geteuid taken away, pwd and grp not importable, and
the home's folders 777 and files 666 as Windows reads them. setup on Windows still meets P180's stop until W-SEGMENT lifts
it (0.1.6); here that stop alone is stepped over, so the road behind it is the one tested.
"""
import io
import json
import os
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH
from pitboard import cli, leave, setup as S, winacl


@pytest.fixture
def windows(tmp_path, monkeypatch):
    home, pb = tmp_path / "home", tmp_path / "home" / ".pitboard"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    for p in (home, home / ".claude"):
        os.chmod(p, 0o777)                                # as Windows' Python reads every folder
    os.chmod(home / ".claude" / "settings.json", 0o666)  # and every file
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        monkeypatch.delattr(os, name, raising=False)
    monkeypatch.setitem(sys.modules, "pwd", None)
    monkeypatch.setitem(sys.modules, "grp", None)
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))   # W-SEGMENT: no Windows API here
    monkeypatch.setattr(S, "py_runs", lambda: False)
    monkeypatch.setattr(winacl, "me", lambda: "S-1-5-21-1")                    # P267: the lists, stood in: this
    monkeypatch.setattr(winacl, "read", lambda path: ("S-1-5-21-1", []))       # account's own, open to nobody else
    yield home, pb
    os.chmod(home, 0o755)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


FALSE_ON_WINDOWS = ("chmod", "any account can", "open to other accounts", "group's members", "not the 700", "mode 777",
                    "(666)", "made 600", "600:")


def test_G18_1_P188_issue_255_setup_minimal_runs_on_windows(windows):
    home, pb = windows
    rc, out, err = run("setup", "--minimal")
    assert rc == 0, err
    assert "Nothing changed. Run again with --apply" in out and not pb.exists()
    rc, out2, err2 = run("setup", "--minimal", "--apply")
    assert rc == 0, err2
    for said in (out, out2):
        assert said.count("who else can write, on Windows") == 1, said
        assert "access list (ACL)" in said
        hits = [w for w in FALSE_ON_WINDOWS if w in said]
        assert hits == [], (hits, said)
    sl = json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]
    assert leave.reads_as(sl["command"], S.wrapper_path(str(pb))) is True
    assert S.original_from_wrapper(S.wrapper_path(str(pb))) == "echo mine"


def test_G18_1_P188_on_windows_the_settings_file_is_named_with_no_mode(windows, tmp_path):
    home, _ = windows
    assert S.mode_text(str(home / ".claude" / "settings.json")) == ("backup kept", [])
    said, more = S.mode_text(str(tmp_path / "none.json"))
    assert said == "no settings file before" and more == ["the file is made new; Windows gives it its folder's access list"]


def test_G18_1_P188_on_windows_no_owner_or_mode_is_read(windows):
    home, pb = windows
    pb.mkdir()
    os.chmod(pb, 0o777)
    (pb / "x").write_text("x")
    os.chmod(pb / "x", 0o666)
    assert S.own_open(str(pb)) == [] and S.own_read(str(pb)) == ([], [], [])
    assert S.owned_by_another(str(home / ".claude")) == []
    assert S.who_can_write(str(home / ".claude")) is None
    assert S.way_open(str(pb), str(home / ".claude" / "settings.json")) == []
    assert cli._open_lines(str(pb)) == []                 # `version` says nothing open either
    items = S.closing_items(str(pb), str(home / ".claude" / "settings.json"))
    assert [(it.name, it.name_only, it.close) for it in items] == [("who else can write, on Windows", True, None)]
    os.chmod(pb, 0o755)
