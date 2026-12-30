"""G18.1 folder mode: pitboard setup --folder (one folder's own settings, never the user's; promises P5 and P6)."""
import hashlib
import importlib
import io
import json
import os
import pathlib
import shutil
import stat
import subprocess
import tempfile

import modes
import pytest
import winform
from conftest import (IS_ROOT, SETTING_NAMES, SHORT_TMP, _short_root, claude_code_shell, shut,
                      stand_in_claude)
from claude_list import LIST          # P56: the stand-in's plugin list, as Claude Code's

from pitboard import cli, folder as F, launch as L, setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = F.PLUGIN

# A stand-in for `claude plugin install|uninstall --scope local`: like the real one, it writes (or
# removes) the plugin's key under enabledPlugins in the folder's .claude/settings.local.json.
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''log = os.environ["STAND_IN_LOG"]
with open(log, "a") as f:
    f.write(" ".join(sys.argv[1:]) + " in " + os.getcwd() + "\n")
if os.environ.get("STAND_IN_FAIL"):
    print("stand-in: install failed on purpose"); sys.exit(1)
if os.environ.get("STAND_IN_REPLAY"):   # a real failed run, recorded: its stdout and stderr, exit 1
    b = os.environ["STAND_IN_REPLAY"]
    for s in (sys.stdout, sys.stderr):    # Claude Code writes UTF-8 on every system
        s.reconfigure(encoding="utf-8")
    sys.stdout.write(open(b + ".stdout", encoding="utf-8").read()); sys.stderr.write(open(b + ".stderr", encoding="utf-8").read())
    sys.exit(1)
if sys.argv[1:3] in (["plugin", "install"], ["plugin", "uninstall"]):
    ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
    d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
    ep = d.setdefault("enabledPlugins", {})
    if sys.argv[2] == "install":
        ep[sys.argv[3]] = True
    else:
        ep.pop(sys.argv[3], None)
        if not ep: d.pop("enabledPlugins")
    os.makedirs(os.path.dirname(ls), exist_ok=True)
    json.dump(d, open(ls, "w"), indent=2)
    as_claude_code_does()                 # P56: and its plugin list, as Claude Code does
'''


@pytest.fixture
def short_tmp():
    """A short folder at any --basetemp, so a plan line with a path in it is not cut at the CLI's width (P106: the gate
    runs a named test under a longer folder than the suite's own). On Windows the temp folder is inside the home the
    suite's guard watches: there, this run's own folder (SHORT_TMP), as the width-bound tests take."""
    d = tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP if os.name == "nt" else _short_root())
    yield pathlib.Path(d)
    modes.chmod_folders(d, 0o700)                                # P79: real folders only, never through a link
    shutil.rmtree(d)


@pytest.fixture
def world(tmp_path, monkeypatch):
    return _world(tmp_path, monkeypatch)


@pytest.fixture
def short_world(short_tmp, monkeypatch):
    return _world(short_tmp, monkeypatch)


def _world(tmp_path, monkeypatch):
    home, pb, lane = tmp_path / "home", tmp_path / "home" / ".pitboard", tmp_path / "work" / "lane"
    (home / ".claude").mkdir(parents=True)
    lane.mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text('{"statusLine": {"type": "command", "command": "my-line"}}')
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.delenv("STAND_IN_FAIL", raising=False)
    monkeypatch.delenv("STAND_IN_REPLAY", raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    return home, pb, lane


def ls_of(lane):
    return lane / ".claude" / "settings.local.json"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def names_the_wrapper_of(command, pb):
    """The folder's setting is setup's own for that home: on Linux and macOS the wrapper's path as it stands, on Windows
    the .cmd beside the wrapper (P217), by forward slashes, its folder in Windows' short form where it needs one."""
    if os.name != "nt":
        return command == S.wrapper_path(str(pb))
    at, name = os.path.split(command)
    return "\\" not in command and name == SETTING_NAMES and os.path.realpath(at) == os.path.realpath(pb)


def test_G18_1_folder_refuses_the_home_folder(world):
    home, pb, lane = world
    with pytest.raises(F.Refused, match="home folder"):
        F.apply(str(home), root=ROOT)
    assert not (home / ".claude" / F.RECORD).exists()


def test_G18_1_folder_refuses_a_folder_where_two_sessions_run(world):
    home, pb, lane = world
    with pytest.raises(F.Refused, match="2 Claude Code sessions"):
        F.apply(str(lane), root=ROOT, sessions=[101, 102])
    assert not (lane / ".claude").exists()


def test_G18_1_P285_setup_folder_opens_on_windows_only_together_with_p285s_tests(tmp_path, monkeypatch):
    """P285: on Windows setup --folder refuses, because it cannot count the folder's sessions. The change that opens it
    needs P285's tests there and run: this one is red where the refusal is gone while they are gone, or marked to be
    skipped. (A link this account cannot make or follow skips its case by name; the file at .claude needs none.)"""
    with monkeypatch.context() as m:
        m.setattr(F.sys, "platform", "win32")
        try:
            F.sessions_in(str(tmp_path))
            opened = True
        except F.Uncounted:
            opened = False
        except Exception:                                     # it went to count: another system's calls fail here
            opened = True
    try:
        rows = vars(importlib.import_module("test_g18_1_p285_a_file_or_a_folder_in_the_way_is_never_no_settings_file"))
    except (ImportError, pytest.skip.Exception):
        rows = {}
    main = rows.get("test_G18_1_P285_setup_for_one_folder_names_what_is_in_the_way_and_makes_nothing")
    marks = list(getattr(main, "pytestmark", [])) + [x for x in [rows.get("pytestmark")] if x]
    runs = main is not None and "skip" not in repr(marks)
    assert runs or not opened, "setup --folder is open on Windows, and P285's tests are gone or skipped"


def test_G18_1_folder_counts_sessions_by_their_command_on_macos(tmp_path):
    """P6: on macOS a session's process name is its version file (2.1.330); its command is still claude."""
    lane = tmp_path / "lane"
    lane.mkdir()
    ps = ["  101 claude --model claude-haiku-5-5 -n one",            # macOS: comm is 2.1.330, args say claude
          "  102 /Users/a/.local/bin/claude --resume 5f0c",          # started by its full path
          "  103 /bin/zsh -l",                                        # the shell around it: not a session
          "  104 python3 claude-helper.py",                           # a word that only starts with claude
          "  105 claude --name elsewhere"]                            # a session in another folder
    cwd = {101: str(lane), 102: str(lane), 103: str(lane), 104: str(lane), 105: str(tmp_path)}
    found = F.sessions_in(str(lane), ps_lines=ps, cwd_of=lambda pid: os.path.realpath(cwd[pid]))
    assert found == [101, 102]
    with pytest.raises(F.Refused, match="2 Claude Code sessions"):
        F.check(str(lane), sessions=found)


@pytest.mark.parametrize("before, why", [
    ('{"statusLine": {"type": "command", "command": "x"}}', "its own statusLine"),
    ('{"env": {"PITBOARD_HOME": "/elsewhere"}}', "another PITBOARD_HOME"),
    ('["not", "an", "object"]', "not a JSON object"),
    ('{"enabledPlugins": {"%s": false}}' % PLUGIN, "already set"),
])
def test_G18_1_folder_refuses_settings_it_must_not_change(world, before, why):
    home, pb, lane = world
    (lane / ".claude").mkdir()
    ls_of(lane).write_text(before)
    with pytest.raises(F.Refused, match=why):
        F.apply(str(lane), root=ROOT)
    assert ls_of(lane).read_text() == before and not (lane / ".claude" / F.RECORD).exists()


def test_G18_1_folder_plan_changes_nothing(world):
    home, pb, lane = world
    rc, out, err = run("setup", "--folder", str(lane))
    assert rc == 0, err
    assert "local scope" in out and "Nothing changed" in out
    assert not (lane / ".claude").exists() and not pb.exists()


def test_G18_1_folder_undo_puts_the_folder_back_byte_for_byte(world):
    """P5: the home is made without the user's settings; the folder's file comes back byte for byte."""
    home, pb, lane = world
    (lane / ".claude").mkdir()
    ls_of(lane).write_text('{"env":{"X":"1"},  "permissions": {"allow": []}}')   # odd spacing on purpose
    before, user_before = sha(ls_of(lane)), sha(home / ".claude" / "settings.json")
    F.apply(str(lane), root=ROOT)
    d = json.loads(ls_of(lane).read_text())
    assert names_the_wrapper_of(d["statusLine"]["command"], pb) and d["enabledPlugins"] == {PLUGIN: True}, d
    assert d["env"] == {"X": "1"}                       # the default home: no PITBOARD_HOME written
    assert (pb / "bin" / "pitboard").exists() and os.path.isfile(S.wrapper_path(str(pb)))
    assert sha(home / ".claude" / "settings.json") == user_before   # never the user's settings
    F.undo(str(lane))
    assert sha(ls_of(lane)) == before and not (lane / ".claude" / F.RECORD).exists()
    assert sha(home / ".claude" / "settings.json") == user_before


def test_G18_1_folder_undo_of_a_folder_with_no_settings_leaves_nothing(world):
    home, pb, lane = world
    F.apply(str(lane), root=ROOT)
    assert ls_of(lane).exists()
    F.undo(str(lane))
    assert not (lane / ".claude").exists()


def test_G18_1_folder_undo_keeps_what_another_tool_added_since(world):
    home, pb, lane = world
    F.apply(str(lane), root=ROOT)
    d = json.loads(ls_of(lane).read_text())
    d["env"] = {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "150000"}    # another skill's tuner, after us
    ls_of(lane).write_text(json.dumps(d))
    (lane / ".claude" / "settings.local.json.bak-other").write_text("{}")
    F.undo(str(lane))
    assert json.loads(ls_of(lane).read_text()) == {"env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "150000"}}
    assert (lane / ".claude" / "settings.local.json.bak-other").exists()


def test_G18_1_folder_another_home_rides_in_the_folder_env(world, tmp_path, monkeypatch):
    """A home other than the default is written into the folder's env, so a session brought back keeps it."""
    home, pb, lane = world
    other = str(tmp_path / "home-two")
    monkeypatch.setenv("PITBOARD_HOME", other)
    F.apply(str(lane), root=ROOT)
    d = json.loads(ls_of(lane).read_text())
    assert d["env"] == {"PITBOARD_HOME": other} and names_the_wrapper_of(d["statusLine"]["command"], other), d
    monkeypatch.delenv("PITBOARD_HOME")                 # the undo reads the home from the record
    F.undo(str(lane))
    assert not (lane / ".claude").exists()


def test_G18_1_folder_undo_keeps_a_home_the_person_set_before(world, tmp_path, monkeypatch):
    home, pb, lane = world
    other = str(tmp_path / "home-two")
    monkeypatch.setenv("PITBOARD_HOME", other)
    (lane / ".claude").mkdir()
    ls_of(lane).write_text(json.dumps({"env": {"PITBOARD_HOME": other}}))
    before = sha(ls_of(lane))
    F.apply(str(lane), root=ROOT)
    F.undo(str(lane))
    assert sha(ls_of(lane)) == before


def test_G18_1_folder_a_failed_install_is_undone(world, monkeypatch):
    home, pb, lane = world
    (lane / ".claude").mkdir()
    ls_of(lane).write_text('{"env": {"X": "1"}}')
    before = sha(ls_of(lane))
    monkeypatch.setenv("STAND_IN_FAIL", "1")
    with pytest.raises(RuntimeError, match="install failed.*undone"):
        F.apply(str(lane), root=ROOT)
    assert sha(ls_of(lane)) == before and not (lane / ".claude" / F.RECORD).exists()


def test_G18_1_folder_cli_undo_needs_a_folder(world):
    rc, out, err = run("setup", "--undo")
    assert rc == 2 and "--folder" in err


def test_G18_1_folder_a_plugin_already_installed_here_is_not_installed_again(world, tmp_path):
    """An install of that folder that Claude Code loads there already (P412: a settings file switches it on): step 3 is
    skipped."""
    home, pb, lane = world
    (home / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {PLUGIN: True}}))
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    reg.parent.mkdir(parents=True)
    reg.write_text(json.dumps({"version": 2, "plugins": {PLUGIN: [
        {"scope": "local", "projectPath": str(lane), "installPath": "/x/0.1.1", "version": "0.1.1"}]}}))
    F.apply(str(lane), root=ROOT)
    calls = (tmp_path / "calls.log").read_text() if (tmp_path / "calls.log").exists() else ""
    assert "plugin install" not in calls
    assert names_the_wrapper_of(json.loads(ls_of(lane).read_text())["statusLine"]["command"], pb)


# P9: Claude Code's real output for a failed clone, recorded in test accounts with no GitHub key and run as setup runs
# it (stdin closed, no terminal): 2.1.280 clones a github entry over SSH only; 2.1.330 tried HTTPS first (a repository
# that does not exist), then SSH, and prints its progress lines last. Paths name a test account.
ERRS = os.path.join(ROOT, "tests", "fixtures", "claude_plugin_errors")
SSH_ONLY = f"Claude Code could not clone the plugin from GitHub over SSH; {F.NOT_SET_UP}."
AFTER_HTTPS = f"Claude Code could not clone the plugin from GitHub over HTTPS, and the retry over SSH failed: {F.NOT_SET_UP}."


def unwrapped(lines):
    """The message as written: every line fits 100 columns and none is cut; a line that starts with two spaces
    continues the one before it."""
    assert all(len(l) <= 100 and not l.endswith("…") for l in lines), [l for l in lines if len(l) > 100]
    out = []
    for l in lines:
        if l.startswith("  ") and out:
            out[-1] += " " + l.strip()
        else:
            out.append(l)
    return out


@pytest.mark.parametrize("capture, plain, last", [
    ("2.1.280-ssh-only", SSH_ONLY, "and the repository exists."),
    ("2.1.330-https-then-ssh", AFTER_HTTPS, "Check the repository and ref in the marketplace entry"),
])
def test_G18_1_folder_shows_claude_codes_whole_error(world, monkeypatch, capture, plain, last):
    home, pb, lane = world
    monkeypatch.setenv("STAND_IN_REPLAY", os.path.join(ERRS, capture))
    rc, out, err = run("setup", "--folder", str(lane), "--apply")
    lines = unwrapped(err.rstrip("\n").splitlines())
    assert rc == 6 and lines[0] == "pitboard: setup --folder: claude plugin install failed; undone", lines[:2]
    assert lines[1] == plain and lines[2].endswith("then run the same command again.")
    body = lines[3:]
    assert body[0].startswith("✘ Failed to install plugin") and "Host key verification failed." in body
    assert body[-1].startswith(last) and 0 < len(body) <= F.ERROR_LINES
    assert not any(l.startswith(F.PROGRESS) or not l.strip() for l in lines)
    assert not (lane / ".claude").exists()   # undone: setup made .claude, so it is gone again


def test_G2_3_P70_the_clone_stop_comes_back_until_the_change_it_names_is_made(world, monkeypatch):
    """P70, the stop of a failed clone ("... or add a GitHub key to this account, then run the same command again."):
    taken twice in the unchanged world the same stop comes back, word for word, and the folder is as it was; with the
    change made (here: the clone works), the same command goes through."""
    home, pb, lane = world
    monkeypatch.setenv("STAND_IN_REPLAY", os.path.join(ERRS, "2.1.280-ssh-only"))
    first, second = (run("setup", "--folder", str(lane), "--apply") for _ in range(2))
    assert first == second and first[0] == 6 and "then run the same command again." in " ".join(first[2].split())
    assert not (lane / ".claude").exists()
    monkeypatch.delenv("STAND_IN_REPLAY")
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0


def test_G18_1_folder_undo_shows_claude_codes_whole_error(world, monkeypatch):
    home, pb, lane = world
    assert run("setup", "--folder", str(lane), "--apply")[0] == 0
    monkeypatch.setenv("STAND_IN_REPLAY", os.path.join(ERRS, "2.1.280-ssh-only"))
    rc, out, err = run("setup", "--folder", str(lane), "--undo")
    raw = out.splitlines()
    i = raw.index(f"plugin {PLUGIN}: uninstall said:")
    j = next(k for k in range(i + 1, len(raw)) if raw[k].startswith("Its asks stay in")) - 1   # the settings line
    error = unwrapped(raw[i + 1:j])
    assert error[0] == SSH_ONLY and error[2].startswith("✘ Failed to install plugin") and error[-1] == "and the repository exists."


def test_G18_1_folder_names_a_key_github_refused():
    # A constructed line: git prints it when GitHub refuses the account's key. The form follows what the error says.
    text = F.error_text("", "✘ Failed to install plugin \"x@y\": Failed to clone repository: Cloning into 'z'...\n"
                            "git@github.com: Permission denied (publickey).\nfatal: Could not read from remote repository.\n")
    assert unwrapped(text.splitlines())[0] == SSH_ONLY and unwrapped(text.splitlines())[2].startswith("✘")
    assert F.error_text("stand-in: install failed on purpose\n", "") == "stand-in: install failed on purpose"


@pytest.mark.parametrize("name", ["pb home", "pb%home%s", "pb$HOME$x", 'pb"home', "pb\\home", "pb'home"])
def test_G18_1_P99_the_one_folder_road_writes_the_setting_as_one_word(world, tmp_path, monkeypatch, name):
    """P99 on the one-folder road: with a Pit Board home whose path holds a space, a percent sign, a dollar sign, a
    quote of either kind or a backslash, the folder's statusLine.command is one shell word. Run the way Claude Code
    runs it (/bin/sh -c, the setting as one string), it is the wrapper that runs: the person's own line comes out.
    In this world the plugin list names a version whose folder is gone (P64), so Pit Board's part says so, with its
    step to the home's own copy, quoted as one word (P231, G10.4): a cause it can name, never nothing and never the
    wrapper's general mark. On Windows a dollar sign (both shells read it) and a double quote (no path holds one) are
    refused in words before anything is made; the rest is run in Git Bash, as Claude Code runs it there."""
    home, pb, lane = world
    # P64's world: Claude Code's list names the folder's install at a folder that is not there
    stand_in_claude(tmp_path / "bin", STAND_IN.replace(repr(ROOT), repr("/not-a-folder-of-pit-board")))
    (home / ".claude" / "settings.json").write_text('{"statusLine": {"type": "command", "command": "printf mine"}}')
    other = str(tmp_path / name)
    monkeypatch.setenv("PITBOARD_HOME", other)
    odd = next((c for c in '$"' if c in name), None) if os.name == "nt" else None
    if odd:
        for more in ((), ("--apply",)):
            rc, out, err = run("setup", "--folder", str(lane), *more)
            assert rc != 0 and f"holds {odd!r}, a character this version cannot write" in err, (rc, out, err)
            assert "Nothing changed." in err and not (lane / ".claude").exists(), err
            assert [p.name for p in tmp_path.iterdir() if p.name.startswith("pb")] == [], err
        return
    rc, out, err = run("setup", "--folder", str(lane))
    assert rc == 0, err
    assert not (lane / ".claude").exists()
    F.apply(str(lane), root=ROOT)
    cmd = json.loads(ls_of(lane).read_text())["statusLine"]["command"]
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "PITBOARD_HOME": other}
    if os.name == "nt":                                 # every Windows process has them, and a .cmd starts by them
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "COMSPEC") if k in os.environ})
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", cmd], input=b'{"session_id":"s-p99","cwd":"/"}',
                       capture_output=True, timeout=30, cwd=str(lane), env=env)
    assert "   set statusLine.command to the wrapper, as one word\n   the wrapper: " in out
    assert S.leave.reads_as(cmd, S.wrapper_path(other)) is True
    monkeypatch.delenv("PITBOARD_HOME")                 # the undo reads the home from the record
    F.undo(str(lane))
    assert not (lane / ".claude").exists()
    said = L.GONE + " · run '" + os.path.join(other, "bin", "pitboard").replace("'", "'\\''") + "' version"
    if os.name == "nt":                                 # P200: PowerShell's line where it fits, else the README's place
        said = winform.status_line(L.GONE, other, "version", cols=100)
    assert (r.returncode, r.stdout, r.stderr) == (0, (said + " · mine").encode(), b""), cmd


def test_G18_1_P99_the_one_folder_road_says_done_only_after_it_read_the_setting_back(world, tmp_path, monkeypatch):
    """Two faults planted. The path written as it stands (what 0.1.3 did): refused before the folder is touched. A
    setting that is not read back as the wrapper's path after the write: the step fails, the folder is put back. On
    Windows the setting is written another way, so there the first is a home whose path its shells do not read alike."""
    home, pb, lane = world
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb home"))
    with monkeypatch.context() as m:
        m.setattr(S.leave, "one_word", lambda path: path)
        if os.name == "nt":
            m.setenv("PITBOARD_HOME", str(tmp_path / "pb$home"))
        where = "in the status line setting on Windows" if os.name == "nt" else "as one word"
        with pytest.raises(F.Refused, match=f"cannot write\n  {where}[.]"):
            F.apply(str(lane), root=ROOT)
        assert not (lane / ".claude").exists()
    with monkeypatch.context() as m:
        m.setattr(S, "read_back", lambda settings_path, wpath: False)
        with pytest.raises(RuntimeError, match="was not read back as the path of Pit Board's wrapper; undone"):
            F.apply(str(lane), root=ROOT)
        assert not (lane / ".claude").exists()
    F.apply(str(lane), root=ROOT)                       # and with neither fault it goes through
    assert S.read_back(str(ls_of(lane)), S.wrapper_path(str(tmp_path / "pb home"))) is True


@pytest.mark.parametrize("fault", ["not JSON", "no read permission"])
def test_G18_1_P106_a_plugin_list_that_cannot_be_read_is_said_and_nothing_changes(short_world, short_tmp, fault):
    """P106: "already installed here" and the offer to install are said only when Claude Code's plugin list was read.
    A list that is there and cannot be read is said in a line of its own, in the plan and at --apply, and --apply
    then changes nothing: not the folder, not Pit Board's home, and `claude` is not run. A list that is not there is
    still "not installed"."""
    if fault == "no read permission" and IS_ROOT:
        pytest.skip("root reads a file with mode 000")
    home, pb, lane = short_world
    tmp_path = short_tmp
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    reg.parent.mkdir(parents=True)
    reg.write_text('{"version": 2, "plugins": {' if fault == "not JSON" else json.dumps({"version": 2, "plugins": {}}))
    give_back = shut(reg) if fault == "no read permission" else None
    (lane / ".claude").mkdir()
    ls_of(lane).write_text('{"env": {"X": "1"}}')
    before = {q.name: sha(q) for q in (lane / ".claude").iterdir()}
    said = "Claude Code's plugin list could not be read"
    try:
        rc, out, err = run("setup", "--folder", str(lane))
        assert rc == 0, err
        assert [ln for ln in out.splitlines() if ln.strip().startswith(said)], out
        assert "claude plugin install --scope local" not in out and "already installed here" not in out
        rc, out, err = run("setup", "--folder", str(lane), "--apply")
        assert rc == 2 and said in err and err.rstrip().endswith("Nothing changed."), (rc, out, err)
    finally:
        if give_back:
            give_back()
    assert {q.name: sha(q) for q in (lane / ".claude").iterdir()} == before
    assert not pb.exists() and not (tmp_path / "calls.log").exists()
    reg.unlink()                                                  # a list that is not there: still "not installed"
    rc, out, err = run("setup", "--folder", str(lane))
    assert rc == 0 and said not in out and any(      # P56: by the claude it runs (a long path is cut, as any line)
        ln.startswith(("   '" if os.name == "nt" else "   ") + str(tmp_path / "bin")) and " plugin install " in ln
        for ln in out.splitlines()), out

