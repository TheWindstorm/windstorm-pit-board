"""G6.2, P64: `pitboard version` says "installed X" only when Claude Code's plugin list names X AND the folder it
names is there.

Seen 2026-11-24 in a scratch home: the list kept Pit Board's row while its version folder was gone, and `version`
said "installed 0.1.2"; a list that could not be read, and a list that was not there, were both said as "installed
none"; and the launcher took a key with an empty list, and a row with no folder, for Claude Code's own uninstall
("Pit Board was removed by Claude Code").

Each test here takes one thing away while the other stays, and reads the line. The one next step for a folder that
is gone is the command that was seen to put it back and to change nothing else (a stock Ubuntu 24.04 guest, Claude
Code 2.1.332, 2026-11-26): `claude plugin list`, run in the project's folder for an install of local or project
scope. The bare install line is not that step: beside a local or project row it was seen to add a second row.

The first line keeps its beginning, "<version> (installed ", in every form: the refresh's own check
(stablecopy.VERSION_LINE) reads it, and so does that check in every version already released.

Controls, named as such in their names: they pass on the code before this change and hold what must not move.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from conftest import FOLDER_AS_FILE, IS_ROOT, code_unreadable, native, unreadable
from scratch import scratch_env

import winform as W
from pitboard import cli, launch, stablecopy, winline

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = cli.__version__
KEY = "windstorm-pit-board@thewindstorm"
STEP = "  to put it back, run:\n    claude plugin list"          # the command alone on its own line
STEPS = STEP.splitlines()
NO_FOLDER = "its key for Pit Board names no folder"
REMOVED = "Pit Board was removed by Claude Code"


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A made home: one version folder in Claude Code's plugin cache (this checkout's code), the list naming it,
    and the home's launcher copy (the launcher alone, as setup leaves it)."""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "PITBOARD_SELF_UPDATE"):
        monkeypatch.delenv(k, raising=False)
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / V
    for d in ("pitboard", "bin", "hooks"):
        shutil.copytree(os.path.join(ROOT, d), ver / d, ignore=shutil.ignore_patterns("__pycache__"))
    pb = home / ".pitboard"
    for rel, mode in stablecopy.FILES:
        (pb / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel), pb / rel)
        os.chmod(pb / rel, mode)
    (pb / "logs").mkdir()
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    listed(reg, [{"scope": "user", "installPath": str(ver), "version": V}])
    return home, pb, ver, reg


def listed(reg, rows, key=KEY):
    reg.write_text(json.dumps({"version": 2, "plugins": {key: rows}}))


def by_code(*argv):
    """The command by this checkout's code, in this process: what `version` says when some version's code runs."""
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def by_copy(home, *argv, stdin=""):
    """The command by the home's launcher copy: what a person types, and what the status line runs."""
    env = scratch_env({"HOME": str(home), "PATH": os.environ["PATH"], "NO_COLOR": "1"})       # P233
    return subprocess.run([sys.executable, "-I", str(home / ".pitboard" / "pitboard" / "launch.py"), *argv],
                          input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)   # it writes UTF-8 (P195)


def unread_line(home):
    """The status line when the launcher copy cannot read its files: on Windows by P200's rule (ruling B), at 100
    columns (by_copy hands no COLUMNS)."""
    head = "Pit Board cannot read its files"
    if os.name == "nt":
        return W.status_line(head, home / ".pitboard", "version", cols=100)
    return head + " · run ~/.pitboard/bin/pitboard version"


def gone_line(home):
    """P231: the status line when the list names a version whose folder is gone, as its two siblings say theirs."""
    if os.name == "nt":
        return W.status_line(launch.GONE, home / ".pitboard", "version", cols=100)
    return launch.GONE + " · run ~/.pitboard/bin/pitboard version"


def first(out):
    return (out.splitlines() or [""])[0]


def gen_part(line):
    m = re.search(r", hooks gen (\d+|\?)\)$", line)
    return m.group(0) if m else ", hooks gen <NOT IN THE LINE>)"


def data(*argv):
    code, out, _ = by_code(*argv, "--json")
    return json.loads(out)["data"]


def check(faults):
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---------------------------------------------------------------- the folder gone, the list's row left

def test_P64_the_folder_gone_and_the_row_left_version_by_the_code_names_the_list_and_the_step(world):
    home, pb, ver, reg = world
    os.rename(ver, home / "the-version-folder-moved-away")           # the thing is taken away, the record stays
    code, out, err = by_code("version")
    lines = out.splitlines()
    faults = []
    want = f"{V} (installed folder gone: the plugin list names {V}{gen_part(first(out))}"
    if code != 0 or err:
        faults.append(f"exit {code}, error stream {err!r}")
    if first(out) != want:
        faults.append(f"the first line is {first(out)!r}, wanted {want!r}")
    if f"installed {V}" in out:
        faults.append(f'"installed {V}" is said while its folder is gone')
    if lines[1:3] != STEPS:
        faults.append(f"the lines under it are {lines[1:3]!r}, wanted {STEPS!r}")
    d = data("version")
    if d.get("installed") is not None or d.get("plugin_list") != "folder gone":
        faults.append(f"the JSON says installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    check(faults)


def test_P64_the_folder_gone_and_the_row_left_the_launcher_copy_says_it_and_runs_nothing(world):
    home, pb, ver, reg = world
    os.rename(ver, home / "the-version-folder-moved-away")
    faults = []
    want = (f"pitboard: Claude Code's plugin list names {V} and its folder is gone; nothing run\n"
            f"{STEP}\n")
    for cmd in ("version", "board"):
        r = by_copy(home, cmd)
        if (r.returncode, r.stdout, r.stderr) != (1, "", want):
            faults.append(f"{cmd}: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
        if REMOVED in r.stdout + r.stderr:
            faults.append(f"{cmd}: said as Claude Code's own uninstall")
    check(faults)


def test_G10_4_P231_P64_the_folder_gone_the_status_line_names_it_and_its_step_never_the_mark(world):
    """P231 (G10.4): a cause Pit Board can name is named on the status line, beside its two siblings (files it cannot
    read, removed by Claude Code): the line, exit 0, nothing on the error stream; never the wrapper's general mark. Its
    step, `pitboard version`, names the version and the one next step (the test above)."""
    home, pb, ver, reg = world
    os.rename(ver, home / "the-version-folder-moved-away")
    r = by_copy(home, "status", stdin='{"session_id": "s-p231"}')
    assert (r.returncode, r.stdout, r.stderr) == (0, gone_line(home), ""), r
    assert len(launch.GONE) == 36 and launch.GONE.isascii(), launch.GONE
    assert winline.NOT_READ not in r.stdout and REMOVED not in r.stdout
    r = by_copy(home, "version")
    assert r.returncode == 1 and f"names {V} and its folder is gone" in r.stderr and r.stderr.endswith(f"{STEP}\n"), r


@pytest.mark.parametrize("scope", ["local", "project"])
def test_P64_the_step_for_a_local_or_project_row_names_the_projects_folder(world, scope):
    home, pb, ver, reg = world
    proj = str(home / "work" / "repo")
    listed(reg, [{"scope": scope, "installPath": str(ver), "version": V, "projectPath": proj}])
    os.rename(ver, home / "the-version-folder-moved-away")
    step = [f"  to put it back, run in {proj}:", "    claude plugin list"]
    faults = []
    lines = by_code("version")[1].splitlines()
    if lines[1:3] != [cli.fit(step[0]), step[1]]:
        faults.append(f"by the code, the lines under the first are {lines[1:3]!r}, wanted {[cli.fit(step[0]), step[1]]!r}")
    r = by_copy(home, "version")
    if r.stderr.splitlines()[1:] != step:
        faults.append(f"by the launcher copy, the error stream is {r.stderr!r}, wanted its lines after the first {step!r}")
    check(faults)


def test_P64_a_user_row_beside_a_local_row_of_the_same_version_gives_the_plain_step(world):
    home, pb, ver, reg = world
    listed(reg, [{"scope": "local", "installPath": str(ver), "version": V, "projectPath": str(home / "repo")},
                 {"scope": "user", "installPath": str(ver), "version": V}])
    os.rename(ver, home / "the-version-folder-moved-away")
    faults = []
    lines = by_code("version")[1].splitlines()
    if lines[1:3] != STEPS:
        faults.append(f"by the code, the lines under the first are {lines[1:3]!r}, wanted {STEPS!r}")
    r = by_copy(home, "version")
    if r.stderr.splitlines()[1:] != STEPS:
        faults.append(f"by the launcher copy, the error stream is {r.stderr!r}")
    check(faults)


def test_P64_an_older_version_still_there_runs_and_says_the_newer_ones_folder_is_gone(world):
    home, pb, ver, reg = world
    newer = ver.parent / "98.7.6"
    listed(reg, [{"scope": "user", "installPath": str(ver), "version": "0.1.1"},
                 {"scope": "user", "installPath": str(newer), "version": "98.7.6"}])
    r = by_copy(home, "version")
    lines = r.stdout.splitlines()
    faults = []
    want = f"{V} (installed folder gone: the plugin list names 98.7.6{gen_part(first(r.stdout))}"
    if r.returncode != 0:
        faults.append(f"exit {r.returncode}, error stream {r.stderr!r}")
    if first(r.stdout) != want:
        faults.append(f"the first line is {first(r.stdout)!r}, wanted {want!r}")
    if lines[1:3] != STEPS:
        faults.append(f"the lines under it are {lines[1:3]!r}, wanted {STEPS!r}")
    if "installed 98.7.6" in r.stdout:
        faults.append('"installed 98.7.6" is said while its folder is gone')
    check(faults)


def test_P64_control_an_older_rows_folder_gone_while_the_newest_is_there_says_installed(world):
    """The newest is the newest by number: 0.1.10 over 0.1.9."""
    home, pb, ver, reg = world
    listed(reg, [{"scope": "user", "installPath": str(ver.parent / "0.1.9"), "version": "0.1.9"},
                 {"scope": "user", "installPath": str(ver), "version": "0.1.10"}])
    code, out, _ = by_code("version")
    assert code == 0 and first(out) == f"{V} (installed 0.1.10{gen_part(first(out))}", out


def test_P64_the_version_whose_folder_is_gone_is_the_newest_by_number(world):
    """0.1.9's folder is there (with no code in it), 0.1.10's is gone: both reads name 0.1.10."""
    home, pb, ver, reg = world
    (ver.parent / "0.1.9").mkdir()
    listed(reg, [{"scope": "user", "installPath": str(ver.parent / "0.1.9"), "version": "0.1.9"},
                 {"scope": "user", "installPath": str(ver.parent / "0.1.10"), "version": "0.1.10"}])
    faults = []
    out = by_code("version")[1]
    want = f"{V} (installed folder gone: the plugin list names 0.1.10{gen_part(first(out))}"
    if first(out) != want:
        faults.append(f"by the code, the first line is {first(out)!r}, wanted {want!r}")
    r = by_copy(home, "version")
    want = f"pitboard: Claude Code's plugin list names 0.1.10 and its folder is gone; nothing run\n{STEP}\n"
    if (r.returncode, r.stdout, r.stderr) != (1, "", want):
        faults.append(f"by the launcher copy: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
    check(faults)


# ---------------------------------------------------------------- the list could not be read

UNREADABLE = [("not JSON", "{not json", "JSONDecodeError"),
              ("not an object of plugins", json.dumps({"version": 2, "plugins": []}), "not a JSON object with plugins"),
              ("an empty list under the key", json.dumps({"version": 2, "plugins": {KEY: []}}), NO_FOLDER),
              ("a row with no installPath",
               json.dumps({"version": 2, "plugins": {KEY: [{"scope": "user", "version": V}]}}), NO_FOLDER),
              ("the key holds no list", json.dumps({"version": 2, "plugins": {KEY: {"scope": "user"}}}), NO_FOLDER)]


@pytest.mark.parametrize("how,text,why", UNREADABLE, ids=[u[0] for u in UNREADABLE])
def test_G6_2_P64_a_list_that_could_not_be_read_is_said_in_the_first_line_never_as_none(world, how, text, why):
    home, pb, ver, reg = world
    reg.write_text(text)
    code, out, err = by_code("version")
    lines = out.splitlines()
    faults = []
    want = f"{V} (installed not known: the plugin list could not be read{gen_part(first(out))}"
    under = cli.fit(native(f"  not read ({why}): ~/.claude/plugins/installed_plugins.json"))
    if code != 0 or err:
        faults.append(f"exit {code}, error stream {err!r}")
    if first(out) != want:
        faults.append(f"the first line is {first(out)!r}, wanted {want!r}")
    if lines[1:2] != [under]:
        faults.append(f"the line under it is {lines[1:2]!r}, wanted {[under]!r}")
    if "installed none" in out:
        faults.append('"installed none" is said of a list that could not be read')
    d = data("version")
    if d.get("installed") is not None or d.get("plugin_list") != "could not be read":
        faults.append(f"the JSON says installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    check(faults)


@pytest.mark.parametrize("how", ["no permission", "a folder in its place"])
def test_P64_a_list_that_cannot_be_opened_is_said_in_the_first_line_never_as_none(world, how, win):
    """No permission: mode 000 on Linux and macOS; on Windows, which gives a file no mode, a deny of reading its data
    (conftest WinWorld.shut_file: the list is opened). A folder in its place: on every system."""
    if how == "no permission" and IS_ROOT:
        pytest.skip("root opens a file of mode 0")
    home, pb, ver, reg = world
    why = "PermissionError"
    if how == "a folder in its place":
        reg.unlink()
        reg.mkdir()
        why = FOLDER_AS_FILE
    elif win is not None:
        win.shut_file(reg)
    else:
        os.chmod(reg, 0)
    try:
        code, out, _ = by_code("version")
    finally:
        if win is not None:
            win.reopen()
        elif how == "no permission":
            os.chmod(reg, 0o600)
    lines = out.splitlines()
    faults = []
    want = f"{V} (installed not known: the plugin list could not be read{gen_part(first(out))}"
    if first(out) != want:
        faults.append(f"the first line is {first(out)!r}, wanted {want!r}")
    if lines[1:2] != [native(f"  not read ({why}): ~/.claude/plugins/installed_plugins.json")]:
        faults.append(f"the line under it is {lines[1:2]!r}")
    if "installed none" in out:
        faults.append('"installed none" is said of a list that cannot be opened')
    check(faults)


FOLDER_LOOK_PASSES_ON_WINDOWS = (
    "Windows: an account with the backup privilege on (an elevated PowerShell, an ssh login, CI's runner) is let "
    "past every deny entry when a folder is looked at, so this state is not made there")


@pytest.mark.skipif(IS_ROOT, reason="root reads a folder of mode 0")
@pytest.mark.skipif(os.name == "nt", reason=FOLDER_LOOK_PASSES_ON_WINDOWS)
def test_P64_a_folder_that_could_not_be_read_is_not_said_as_installed_and_not_as_gone(world):
    """The folder above the version folder is shut: whether the version folder is there cannot be read. That is
    P108's state for the launcher (its words stay); `version` by another folder's code does not say "installed X".
    Shut as a person's folder is shut (conftest.unreadable): mode 000 on Linux and macOS.

    Not on Windows (the skill's owner, 2026-12-07). Seen on the Windows test laptop over ssh, Python 3.14.2: no deny
    entry made os.stat of the version folder fail, whether on that folder, on its parent, or on both (CI's Windows
    legs tried the parent's alone, the same). The account was in Administrators at high integrity with
    SeBackupPrivilege enabled, and Python looks at a folder with FILE_FLAG_BACKUP_SEMANTICS, which with that
    privilege passes the access list; opening a file to read takes no such flag and was refused. A person at their
    own desktop runs with that privilege off; that sighting is the Windows sitting's to make, from a process that is
    not elevated. Two facts for any deny a test plants: none holds READ_CONTROL or WRITE_DAC (the entry then blocks
    its own removal: icacls /remove:d exit 5), and a parent's entry is given back before its child's."""
    home, pb, ver, reg = world
    give_back = unreadable(ver.parent)
    try:
        code, out, _ = by_code("version")
        d = data("version")
        r = by_copy(home, "board")
    finally:
        give_back()
    faults = []
    want = f"{V} (installed not known: the folder of {V} could not be read{gen_part(first(out))}"
    if code != 0 or first(out) != want:
        faults.append(f"exit {code}; the first line is {first(out)!r}, wanted {want!r}")
    if d.get("installed") is not None or d.get("plugin_list") != "could not be read":
        faults.append(f"the JSON says installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    if "folder is gone" in out + r.stderr or "folder gone" in out:
        faults.append("a folder that could not be read is said as gone")
    if (r.returncode, r.stdout, r.stderr) != (1, "", "pitboard: could not read Claude Code's plugin cache "
                                                      "(PermissionError); nothing run\n"):
        faults.append(f"the launcher copy, board: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
    check(faults)


# ---------------------------------------------------------------- the folder there, its code not readable (P234)

SHUT = [("every file of it", lambda ver: code_unreadable(ver)),
        ("its __init__.py alone", lambda ver: unreadable(ver / "pitboard" / "__init__.py")),
        ("a module cli loads with it, alone", lambda ver: unreadable(ver / "pitboard" / "render.py"))]


@pytest.mark.skipif(IS_ROOT, reason="root reads a file of mode 0")
@pytest.mark.parametrize("how,shut", SHUT, ids=[u[0] for u in SHUT])
def test_G6_2_P234_code_that_cannot_be_read_is_never_said_as_installed_and_never_a_traceback(world, how, shut):
    """P234: the version folder and its files can be looked at, but its code cannot be read: every file of it
    (conftest.code_unreadable), or one file while its cli.py reads (its __init__.py, or a module cli loads with it).
    Seen 2026-12-07 on Linux: `version` said "installed 0.1.6", and the launcher's board and status line ran into a
    traceback. Windows reaches it whenever the backup privilege is on (an elevated PowerShell, an ssh login as an
    administrator, CI's runner): a look at a folder passes every deny entry, opening a file to read does not.
    A read that was refused gets the third answer, as a folder that could not be read does (P108's state); the
    launcher catches the refusal where it happens, at the version's import (the skill's owner, 2026-12-07)."""
    home, pb, ver, reg = world
    give_back = shut(ver)
    try:
        seen = os.path.isdir(ver) and os.path.isfile(ver / "pitboard" / "cli.py")
        code, out, _ = by_code("version")
        d = data("version")
        board = by_copy(home, "board")
        status = by_copy(home, "status", stdin="{}")
    finally:
        give_back()
    faults = []
    if not seen:
        faults.append("the state was not made: the version folder or its cli.py could not be looked at")
    want = f"{V} (installed not known: the code of {V} could not be read{gen_part(first(out))}"
    if code != 0 or first(out) != want:
        faults.append(f"version: exit {code}; the first line is {first(out)!r}, wanted {want!r}")
    if d.get("installed") is not None or d.get("plugin_list") != "could not be read":
        faults.append(f"the JSON says installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    said = f"pitboard: could not read Pit Board {V} in Claude Code's plugin cache (PermissionError); nothing run\n"
    if (board.returncode, board.stdout, board.stderr) != (1, "", said):
        faults.append(f"the launcher copy, board: exit {board.returncode}, out {board.stdout!r}, "
                      f"error stream {board.stderr[-300:]!r}")
    if (status.returncode, status.stdout) != (0, unread_line(home)):
        faults.append(f"the launcher copy, status: exit {status.returncode}, out {status.stdout!r}, "
                      f"error stream {status.stderr[-300:]!r}")
    check(faults)


@pytest.mark.parametrize("sub", ["board", "status"])
def test_G6_2_P234_a_refusal_in_a_folder_beside_the_version_is_not_said_as_its_code(world, sub):
    """P234 (the reviewer's nit, 2026-12-07): the launcher says "could not read Pit Board X" only for a refusal of a
    file inside X's own folder. A folder whose name starts with X's (X + "0" beside X) is another folder: a refusal
    there at the version's import is raised as any other error is, never said as X's code."""
    home, pb, ver, reg = world
    beside = os.path.join(str(ver) + "0", "pitboard", "cli.py")
    with open(ver / "pitboard" / "__init__.py", "a", encoding="utf-8") as f:
        f.write(f"\nraise PermissionError(13, 'planted refusal', {beside!r})\n")
    r = by_copy(home, sub, stdin="{}")
    assert "could not read Pit Board" not in r.stderr and "could not read Pit Board" not in r.stdout, r.stderr[-400:]
    assert r.returncode != 0 and "PermissionError: [Errno 13] planted refusal" in r.stderr, r.stderr[-400:]


BY_HAND = [u for u in UNREADABLE if u[2] == NO_FOLDER]


@pytest.mark.parametrize("how,text,why", BY_HAND, ids=[u[0] for u in BY_HAND])
def test_P64_a_key_with_no_row_that_names_a_folder_is_never_said_as_removed_by_claude_code(world, how, text, why):
    home, pb, ver, reg = world
    reg.write_text(text)
    faults = []
    could = f"could not read {reg} ({NO_FOLDER}); nothing run"
    r = by_copy(home, "board")
    if (r.returncode, r.stdout, r.stderr) != (1, "", f"pitboard: {could}\n"):
        faults.append(f"board: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
    r = by_copy(home, "status", stdin="{}")
    if (r.returncode, r.stdout) != (0, unread_line(home)):
        faults.append(f"status: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
    log = pb / "logs" / "pitboard.log"
    r = by_copy(home, "hook", "session-start", stdin='{"session_id": "s", "cwd": "/"}')
    new = log.read_text().splitlines() if log.exists() else []
    if (r.returncode, r.stdout, r.stderr) != (0, "", ""):
        faults.append(f"the hook: exit {r.returncode}, out {r.stdout!r}, error stream {r.stderr!r}")
    if len(new) != 1 or not new[0].endswith(f" session-start - launcher {could}"):
        faults.append(f"the hook's log line: {new!r}")
    if any(REMOVED in t for t in (r.stdout, r.stderr, "\n".join(new))):
        faults.append("said as Claude Code's own uninstall")
    if launch._registry(str(home / ".claude")) is not None:
        faults.append(f"the list's reader answers {launch._registry(str(home / '.claude'))!r}, wanted None (not read)")
    check(faults)


def test_P64_control_a_list_read_with_no_key_for_pit_board_is_still_said_as_removed_and_as_none(world):
    home, pb, ver, reg = world
    listed(reg, [{"scope": "user", "installPath": "/x", "version": "1.0.0"}], key="other@mk")
    shutil.rmtree(ver)                                      # nothing left that could run by the cache alone
    r = by_copy(home, "board")
    want = (W.removed_stderr(home / ".pitboard") if os.name == "nt" else          # P200: the builder's whole step
            "pitboard: no installed version found\n"                   # P247: never "removed" while the folder is there
            f"{W.still_in(home / '.pitboard')} · run ~/.pitboard/bin/pitboard uninstall\n")
    assert (r.returncode, r.stderr) == (1, want), r
    r = by_copy(home, "status", stdin="{}")
    want = (W.status_line(REMOVED, home / ".pitboard", "uninstall", cols=100) if os.name == "nt"
            else f"{REMOVED} · run ~/.pitboard/bin/pitboard uninstall")
    assert (r.returncode, r.stdout) == (0, want), r
    code, out, _ = by_code("version")
    assert code == 0 and first(out) == f"{V} (installed none{gen_part(first(out))}", out
    assert launch._registry(str(home / ".claude")) == []


def test_P64_the_json_says_read_when_the_list_was_read(world):
    home, pb, ver, reg = world
    faults = []
    d = data("version")
    if (d.get("installed"), d.get("plugin_list")) != (V, "read"):
        faults.append(f"the list whole: installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    listed(reg, [{"scope": "user", "installPath": "/x", "version": "1.0.0"}], key="other@mk")
    d = data("version")
    if (d.get("installed"), d.get("plugin_list")) != (None, "read"):
        faults.append(f"no key for Pit Board: installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    check(faults)


# ---------------------------------------------------------------- the list is not there

def test_P64_a_list_that_is_not_there_is_said_as_no_plugin_list_never_as_none(world):
    home, pb, ver, reg = world
    os.rename(reg, home / "the-list-moved-away.json")
    code, out, err = by_code("version")
    faults = []
    want = f"{V} (installed not known: no plugin list{gen_part(first(out))}"
    if code != 0 or err:
        faults.append(f"exit {code}, error stream {err!r}")
    if first(out) != want:
        faults.append(f"the first line is {first(out)!r}, wanted {want!r}")
    if "installed none" in out:
        faults.append('"installed none" is said of a list that is not there')
    d = data("version")
    if d.get("installed") is not None or d.get("plugin_list") != "not there":
        faults.append(f"the JSON says installed={d.get('installed')!r}, plugin_list={d.get('plugin_list')!r}")
    check(faults)


# ---------------------------------------------------------------- what must not move

FORMS = [("the list whole", lambda home, ver, reg: None),
         ("the folder gone", lambda home, ver, reg: os.rename(ver, home / "moved-away")),
         ("the list not JSON", lambda home, ver, reg: reg.write_text("{not json")),
         ("an empty list under the key", lambda home, ver, reg: listed(reg, [])),
         ("the list not there", lambda home, ver, reg: os.remove(reg)),
         ("no key for Pit Board", lambda home, ver, reg: listed(reg, [{"scope": "user", "installPath": "/x",
                                                                      "version": "1.0.0"}], key="other@mk"))]


@pytest.mark.parametrize("form,change", FORMS, ids=[f[0] for f in FORMS])
def test_P64_control_every_form_of_the_first_line_is_read_by_the_refreshs_check_and_none_is_cut(world, form, change):
    home, pb, ver, reg = world
    listed(reg, [{"scope": "user", "installPath": str(ver), "version": "98.76.54"}])   # the longest a version gets
    (pb / "update").mkdir()
    (pb / "update" / "pin").write_text("98.76.54\n")
    change(home, ver, reg)
    code, out, _ = by_code("version")
    line = first(out)
    faults = []
    if code != 0 or not stablecopy.VERSION_LINE.match(line):
        faults.append(f"exit {code}; the refresh's check does not read {line!r}")
    if not re.search(r", pinned 98\.76\.54, hooks gen (\d+|\?)\)$", line):
        faults.append(f"the first line is cut or lost its end: {line!r}")
    if stablecopy.VERSION_LINE.pattern != r"^\d+\.\d+\.\d+ \(installed ":
        faults.append(f"the check's own pattern moved: {stablecopy.VERSION_LINE.pattern!r}")
    check(faults)


def test_P64_control_one_row_with_a_folder_beside_a_row_without_is_read_by_the_row_with(world):
    home, pb, ver, reg = world
    listed(reg, [{"scope": "local", "version": V}, {"scope": "user", "installPath": str(ver), "version": V}])
    assert launch._registry(str(home / ".claude")) == [(str(ver), V)]
    r = by_copy(home, "version")
    assert r.returncode == 0 and first(r.stdout) == f"{V} (installed {V}{gen_part(first(r.stdout))}", r


def test_P64_control_the_lists_reader_keeps_its_answer_of_path_and_version_the_user_row_first(world):
    home, pb, ver, reg = world
    listed(reg, [{"scope": "local", "installPath": "/a", "version": "0.1.0", "projectPath": "/p"},
                 {"scope": "user", "installPath": "/b", "version": "0.1.1"}])
    assert launch._registry(str(home / ".claude")) == [("/b", "0.1.1"), ("/a", "0.1.0")]
    os.remove(reg)
    assert launch._registry(str(home / ".claude")) == []


def test_P64_control_no_list_and_nothing_in_the_cache_the_launcher_copy_finds_no_version(world):
    home, pb, ver, reg = world
    os.remove(reg)
    shutil.rmtree(ver)
    r = by_copy(home, "version")
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "pitboard: no installed version found\n"), r
