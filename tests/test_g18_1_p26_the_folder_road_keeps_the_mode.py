"""P26 (G18.1, G18.3), the folder road: a folder's .claude/settings.local.json keeps the mode it had, at setup, at the
undo of a setup that stopped, and at uninstall, and an undo writes nothing into a file whose bytes already are what it
would put back.

Seen once on a stock Linux guest: a setup for one folder that Claude Code's own install stopped said "undone", and
the folder's settings file had its bytes back but its mode changed from 664 to 600. Each test makes a home of its own;
the stand-in for `claude` keeps Claude Code's plugin list as the real one does, and can refuse an install.

Windows keeps no such modes: there each test holds what becomes of the file's content, and its sibling named ..._mode,
which holds the modes, is not run."""
import io
import json
import os

import pytest

from claude_list import LIST
from conftest import NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE, SETTING_NAMES, stand_in_claude, make_link
from pitboard import cli
from pitboard import folder as F
from pitboard import leave as L

LOCAL = json.dumps({"model": "y", "env": {"A": "1"}}, indent=4) + "\n"
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''if sys.argv[2:3] == ["install"] and os.environ.get("PB_TEST_INSTALL_FAILS"):
    print("✘ Failed to install plugin: the stand-in's own refusal", file=sys.stderr)
    sys.exit(1)
as_claude_code_does()
'''


@pytest.fixture
def lane(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    (home / "dots").mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("COLUMNS", "300")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR",
              "PB_TEST_INSTALL_FAILS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(L, "_FOUND", {}).clear()
    d = home / "work" / "lane"
    (d / ".claude").mkdir(parents=True)
    return d


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def ls_of(lane):
    return lane / ".claude" / "settings.local.json"


def mode(p):
    return os.stat(str(p)).st_mode & 0o777


def made(lane, m):
    p = ls_of(lane)
    p.write_bytes(LOCAL.encode())
    os.chmod(str(p), m)
    return p


def _there_and_back(lane, m):
    """Setup for one folder and its uninstall: the file's bytes are back. Returns its mode after each."""
    p = made(lane, m)
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert json.loads(p.read_text())["statusLine"]["command"].endswith(SETTING_NAMES)
    after_setup = mode(p)
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert p.read_bytes() == LOCAL.encode()
    return after_setup, mode(p)


@pytest.mark.parametrize("m", [0o664, 0o644, 0o640])
def test_G18_1_P26_setup_and_uninstall_for_one_folder_keep_the_settings_files_mode(lane, m):
    _there_and_back(lane, m)                                   # the modes: the sibling below


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("m", [0o664, 0o644, 0o640])
def test_G18_1_P26_setup_and_uninstall_for_one_folder_keep_the_settings_files_mode_mode(lane, m):
    after = _there_and_back(lane, m)
    assert after == (m, m), f"the file had {oct(m)}; after setup and after uninstall: {[oct(x) for x in after]}"


def _a_setup_that_stopped(lane, monkeypatch):
    p = made(lane, 0o664)
    st = os.stat(str(p))
    monkeypatch.setenv("PB_TEST_INSTALL_FAILS", "1")
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code != 0 and "undone" in said, said
    now = os.stat(str(p))
    faults = []
    if p.read_bytes() != LOCAL.encode():
        faults.append("the bytes changed")
    if (now.st_ino, now.st_mtime_ns) != (st.st_ino, st.st_mtime_ns):
        faults.append("the file was written although its bytes already were what the undo puts back")
    assert not faults, "\n".join(faults) + "\n" + said
    return mode(p)


def test_G18_1_P26_a_setup_that_stopped_is_undone_with_the_files_mode_and_nothing_written_into_it(lane, monkeypatch):
    """Claude Code's own install stops the setup (the stand-in refuses it): the undo finds the file's bytes as they
    were, so it writes nothing into it; the file is the same file, with the same bytes and (the sibling) mode."""
    _a_setup_that_stopped(lane, monkeypatch)


@NOT_ON_WINDOWS_MODE
def test_G18_1_P26_a_setup_that_stopped_is_undone_with_the_files_mode_and_nothing_written_into_it_mode(lane,
                                                                                               monkeypatch):
    now = _a_setup_that_stopped(lane, monkeypatch)
    assert now == 0o664, f"the mode changed to {oct(now)}"


def _uninstall_after_a_change_of_mode(lane):
    p = made(lane, 0o664)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    os.chmod(str(p), 0o640)                                   # the person's own change since setup
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert p.read_bytes() == LOCAL.encode()
    return mode(p)


def test_G18_1_P26_a_mode_the_person_changed_since_setup_stays_at_uninstall(lane):
    _uninstall_after_a_change_of_mode(lane)                    # the file's bytes are back; the mode: the sibling


@NOT_ON_WINDOWS_MODE
def test_G18_1_P26_a_mode_the_person_changed_since_setup_stays_at_uninstall_mode(lane):
    now = _uninstall_after_a_change_of_mode(lane)
    assert now == 0o640, oct(now)


def _uninstall_after_other_changes(lane):
    p = made(lane, 0o664)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    d = json.loads(p.read_text())
    d["model"] = "z"                                          # the person's own change since setup, in place
    with open(str(p), "w") as f:
        f.write(json.dumps(d, indent=2) + "\n")
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    now = json.loads(p.read_text())
    assert now["model"] == "z" and "statusLine" not in now, now
    return mode(p)


def test_G18_1_P26_other_changes_since_setup_keep_the_mode_when_only_pit_boards_entries_go(lane):
    _uninstall_after_other_changes(lane)                       # what stays in the file; the mode: the sibling


@NOT_ON_WINDOWS_MODE
def test_G18_1_P26_other_changes_since_setup_keep_the_mode_when_only_pit_boards_entries_go_mode(lane):
    now = _uninstall_after_other_changes(lane)
    assert now == 0o664, oct(now)


def test_G18_1_P26_a_file_the_person_moved_and_linked_since_setup_keeps_its_mode(lane):
    """The way back through a link the person made since setup: the file it leads to keeps its own mode."""
    p = made(lane, 0o664)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    target = lane.parent.parent / "dots" / "lane-local.json"
    os.rename(str(p), str(target))
    make_link(str(target), str(p))
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert os.path.islink(str(p)) and target.read_text() == LOCAL, target.read_text()
    assert os.name == "nt" or mode(target) == 0o664, oct(mode(target))      # Windows keeps no such mode (P188)


def _uninstall_with_the_bytes_already_back(lane):
    p = made(lane, 0o664)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    p.write_bytes(LOCAL.encode())                             # in place: the same file, its bytes as before setup
    st = os.stat(str(p))
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    now = os.stat(str(p))
    assert p.read_bytes() == LOCAL.encode()
    assert (now.st_ino, now.st_mtime_ns) == (st.st_ino, st.st_mtime_ns), "the file was written: its bytes were back"
    return mode(p)


def test_G18_1_P26_an_uninstall_that_finds_the_bytes_already_back_writes_nothing(lane):
    """The person took Pit Board's entry out by hand, leaving the bytes as they were before setup: uninstall writes
    nothing into the file (the same file, the same bytes and, in the sibling, mode)."""
    _uninstall_with_the_bytes_already_back(lane)


@NOT_ON_WINDOWS_MODE
def test_G18_1_P26_an_uninstall_that_finds_the_bytes_already_back_writes_nothing_mode(lane):
    now = _uninstall_with_the_bytes_already_back(lane)
    assert now == 0o664, oct(now)


def test_G18_1_P26_where_there_was_no_file_a_link_the_person_made_since_keeps_its_files_mode(lane):
    """No settings file before setup: setup made one; the person moved it into their own folder, linked it back and
    gave it a mode of their own. Uninstall takes Pit Board's entries out of that file and keeps its mode."""
    p = ls_of(lane)
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0 and p.is_file()
    target = lane.parent.parent / "dots" / "made-local.json"
    os.rename(str(p), str(target))
    make_link(str(target), str(p))
    os.chmod(str(target), 0o644)
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    assert os.path.islink(str(p)) and "statusLine" not in json.loads(target.read_text()), target.read_text()
    assert os.name == "nt" or mode(target) == 0o644, oct(mode(target))      # Windows keeps no such mode (P188)
