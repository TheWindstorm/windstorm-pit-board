"""G18.3 `pitboard uninstall` (plan 1.28, P17): one way of leaving; what is the person's stays and is counted."""
import ast
try:
    import fcntl
except ImportError:             # Windows: no flock (its lock is msvcrt's); the tests that hold one say so
    fcntl = None
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import threading

import pytest

from conftest import (IS_ROOT, NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE, NOT_ON_WINDOWS_SH, SH_WRAPPER_ONLY,
                      claude_code_shell, native, shut, stand_in_claude, typed_in_the_shell, with_python)
from scratch import scratch_env
from claude_list import CLAUDE, LIST, found_only, listed_for_the_account, taken_off_by_claude_code
import winform as W
from told import PASTE
from pitboard import cli, leave as L, setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINE = {"statusLine": {"type": "command", "command": "echo mine", "padding": 1}, "model": "x"}
MINE_TEXT = json.dumps(MINE, indent=4) + "\n"          # the person's own layout: byte for byte means this
NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root reads a file with mode 000")


class Tty(io.StringIO):
    def isatty(self):
        return True


NOTHING = native("nothing of Pit Board is here in ~/.pitboard; a home PITBOARD_HOME named is found only with that "
                 "variable set\n")                                  # P133: which home it looked at


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake HOME: the person's own status line, Pit Board set up by `setup --minimal --apply`, and one lane log
    with two asks (one open), as a session would leave it."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    st.write_bytes(MINE_TEXT.encode())                # its bytes, with no line end of the system's own
    os.chmod(st, 0o644)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", found_only(tmp_path) + os.pathsep + NO_CLAUDE_PATH)   # P56: a claude to be found;
    # the run is the test's own stand-in, and a test that wants no claude at all sets NO_CLAUDE_PATH
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    pb = home / ".pitboard"
    (pb / "lanes").mkdir(exist_ok=True)
    (pb / "lanes" / "api.jsonl").write_text("".join(json.dumps(e) + "\n" for e in (
        {"type": "asked", "uid": "u1"}, {"type": "asked", "uid": "u2"}, {"type": "done", "uid": "u2"})))
    (pb / "lanes" / "api.lock").write_text("")
    (pb / "logs").mkdir(exist_ok=True)
    (pb / "logs" / "pitboard.log").write_text("2026-11-23T00:00:00.000Z session-start api started v=0.1.3 step=5\n")
    return home, pb, st


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def row_off(args):
    """What Claude Code's own `plugin uninstall` does to its plugin list: the row of that scope goes (P105)."""
    p = os.path.join(os.environ["HOME"], ".claude", "plugins", "installed_plugins.json")
    if args[1:3] != ["plugin", "uninstall"] or not os.path.exists(p):
        return
    with open(p) as f:
        d = json.load(f)
    scope = args[args.index("--scope") + 1] if "--scope" in args else "user"
    rows = [e for e in d.get("plugins", {}).get(args[3], []) if (e.get("scope") or "user") != scope]
    d["plugins"].pop(args[3], None)
    if rows:
        d["plugins"][args[3]] = rows
    with open(p, "w") as f:
        json.dump(d, f)


def run(*argv, stdin=None, stdout=None, calls=None, fail=False, effect=None):
    """leave.main with a stand-in for `claude`: records each call; fail=True answers exit 1; effect(args) is what
    the stand-in does to the home before it answers (by default what Claude Code's own does: the row goes)."""
    out, err = stdout or io.StringIO(), io.StringIO()

    def fake(args, **kw):
        if calls is not None:
            calls.append((args, kw.get("cwd")))
        if not fail:
            (effect or row_off)(args)
        return subprocess.CompletedProcess(args, 1 if fail else 0, "", "stand-in: failed on purpose\n" if fail else "")
    code = L.main(list(argv), stdin=stdin or io.StringIO(""), stdout=out, stderr=err, run=fake)
    return code, out.getvalue(), err.getvalue()


def tree(path):
    out = {}
    for d, _, files in os.walk(path):
        for n in files:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, path)] = (hashlib.sha256(f.read()).hexdigest(), os.stat(p).st_mode)
    return out


def registry(home, rows):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": rows} if rows is not None
                             else {}}))
    for e in rows or []:                      # a repository's own install switches the plugin on in its shared settings
        repo = e.get("projectPath") if isinstance(e, dict) and e.get("scope") == "project" else None
        if repo and os.path.isdir(repo):      # P404: that, not the list, is what makes a session there load it
            os.makedirs(os.path.join(repo, ".claude"), exist_ok=True)
            with open(os.path.join(repo, ".claude", "settings.json"), "w") as f:
                json.dump({"enabledPlugins": {"windstorm-pit-board@thewindstorm": True}}, f)
    return p


DELETE = re.compile(r"(^|[\s;&|`(])(rm|rmdir|unlink|shred)\s|rmtree|\s-delete(\s|$)")   # P48: a printed delete




def above(out):
    """The lines above the must-hear block: with no terminal that block is the last thing printed (P28; its own
    tests are in test_g18_1_p28_own_eyes.py)."""
    lines = out.splitlines()
    return lines[:next((i for i, ln in enumerate(lines) if PASTE.fullmatch(ln)), len(lines))]


def census(out):
    """The census of the run itself: at a terminal the plan's census is shown first, before the key (P28)."""
    return above(out.rsplit("census:\n", 1)[1])          # the count prompt has no newline: the person's Enter


# ---------------------------------------------------------------- the plan, the apply, the census

def test_G18_3_plan_changes_nothing(world):
    home, pb, st = world
    before = tree(home)
    code, out, _ = run()
    assert code == 0 and tree(home) == before
    assert "pitboard uninstall: the plan (nothing changes without --apply)" in out
    assert native("  would go: status line setting in ~/.claude/settings.json (put back byte for byte)") in out
    assert native("  would go: ~/.pitboard/bin") in out and out.endswith("Nothing changed. Run again with --apply to do it.\n")


def test_G18_3_apply_puts_the_setting_back_byte_for_byte_and_keeps_the_persons_things(world):
    home, pb, st = world
    taken_off_by_claude_code(home / ".claude")       # P63 (c): then Claude Code's own uninstall took the plugin off
    backups = sorted(n for n in os.listdir(home / ".claude") if n.startswith("settings.json.bak-"))
    code, out, _ = run("--apply")
    assert code == 0, out
    assert st.read_text() == MINE_TEXT
    assert sorted(os.listdir(pb)) == ["lanes", "logs"]
    assert os.listdir(pb / "lanes") == ["api.jsonl"]                                  # its lock file went
    assert sorted(n for n in os.listdir(home / ".claude") if ".bak-" in n) == backups and backups   # yours
    rows = census(out)
    assert native("  gone: status line setting in ~/.claude/settings.json (put back byte for byte)") in rows
    assert native("  gone: ~/.pitboard/bin") in rows and native(f"  gone: ~/.pitboard/{L.wrapper_name()}") in rows
    assert native(f"  kept: 1 backup setup made of ~/.claude/settings.json (yours: ~/.claude/{backups[0]})") in rows
    assert native("  kept: 2 asks (1 open) in 1 lane log (lanes/), and the log of what Pit Board did (logs/) in ~/.pitboard (yours)") in rows
    assert [r for r in rows if "the log of what Pit Board did" in r] == [
        native("  kept: 2 asks (1 open) in 1 lane log (lanes/), and the log of what Pit Board did (logs/) in ~/.pitboard (yours)")]  # one row
    gone = [r for r in rows if r.startswith(native("  gone: ~/.pitboard/"))]
    assert gone[-1] == native("  gone: ~/.pitboard/setup-record.json (setup's record; last, once every step above was done)")
    assert above(out)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look at them; "
                                    "no Pit Board command is left that deletes them."))   # P48: no `rm -r`


def test_G18_3_run_twice_says_nothing_of_pit_board_is_here(world):
    home, pb, st = world
    assert run("--apply")[0] == 0
    before = tree(home)
    code, out, _ = run("--apply")
    assert code == 0 and out.startswith(NOTHING + "census:\n") and tree(home) == before
    assert not [r for r in census(out) if r.startswith("  gone")]
    assert native("  kept: 2 asks (1 open) in 1 lane log (lanes/), and the log of what Pit Board did (logs/) in ~/.pitboard (yours)") in census(out)
    assert above(out)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look at them; "
                                    "no Pit Board command is left that deletes them."))


def test_G18_3_changed_since_takes_out_only_pit_boards_entry(world):
    home, pb, st = world
    taken_off_by_claude_code(home / ".claude")       # P63 (c): then Claude Code's own uninstall took the plugin off
    d = json.loads(st.read_text())
    d["theme"] = "dark"                                  # the person changed something after setup
    st.write_text(json.dumps(d))
    code, out, _ = run("--apply")
    assert code == 0, out
    assert json.loads(st.read_text()) == dict(MINE, theme="dark")
    assert (native("  gone: status line setting in ~/.claude/settings.json (Pit Board's entry taken out; the rest kept; "
            "your own status line is back)")) in census(out)


def test_G18_3_a_home_from_before_the_record_uses_the_wrappers_line(world):
    home, pb, st = world
    os.remove(pb / "setup-record.json")                  # set up by 0.1.2: no record
    d = json.loads(st.read_text())
    d["theme"] = "dark"
    st.write_text(json.dumps(d))
    assert run("--apply")[0] == 0
    got = json.loads(st.read_text())
    assert got["statusLine"]["command"] == "echo mine" and got["theme"] == "dark" and got["model"] == "x"


def test_G18_3_no_status_line_before_removes_only_the_key(world, tmp_path, monkeypatch):
    home, pb, st = world
    shutil.rmtree(pb)
    st.write_text('{"model": "x"}')
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    st.write_text(json.dumps(dict(json.loads(st.read_text()), theme="dark")))
    assert run("--apply")[0] == 0
    assert json.loads(st.read_text()) == {"model": "x", "theme": "dark"}


# ---------------------------------------------------------------- three answers: each read failing in turn

def _broken_settings(home, pb, st):
    st.write_text("{not json")


def _broken_registry(home, pb, st):
    registry(home, []).write_text("{not json")


def _broken_record(home, pb, st):
    (pb / "setup-record.json").write_text("[1, 2]")


def _broken_wrapper_line(home, pb, st):
    if sys.platform == "win32":
        pytest.skip(SH_WRAPPER_ONLY)
    os.remove(pb / "setup-record.json")
    st.write_text(json.dumps(dict(json.loads(st.read_text()), theme="dark")))
    w = (pb / "statusline.sh").read_text().replace(L.MARK, L.MARK + "{", 1)
    (pb / "statusline.sh").write_text(w)


def _unreadable_lane_log(home, pb, st):
    return shut(pb / "lanes" / "api.jsonl")                              # what opens it again


def _unreadable_settings(home, pb, st):
    st.write_text(json.dumps(dict(json.loads(st.read_text()), theme="dark")))
    return shut(st)


@NOT_ROOT
@pytest.mark.parametrize("breaks", [_broken_settings, _broken_registry, _broken_record, _broken_wrapper_line,
                                    _unreadable_lane_log, _unreadable_settings])
def test_G18_3_could_not_be_read_deletes_nothing(world, breaks):
    home, pb, st = world
    opened = breaks(home, pb, st)
    if breaks is _unreadable_settings:                                   # opened for the test's own read, and shut again
        opened()
    settings_before = st.read_bytes()
    if breaks is _unreadable_settings:
        opened = shut(st)
    plan_code, plan_out, _ = run()
    code, out, _ = run("--apply")
    assert plan_code == code == L.INCOMPLETE, out
    assert (pb / "bin" / "pitboard").exists() and (pb / "pitboard" / "leave.py").exists()   # to run it again
    assert (pb / "lanes" / "api.jsonl").exists() and (pb / "logs" / "pitboard.log").exists()
    assert any("could not be read" in r or "has no recorded command" in r or "is not a JSON object" in r
               for r in census(out)), out
    if opened:
        opened()
    if breaks in (_broken_settings, _broken_wrapper_line, _unreadable_settings):
        assert st.read_bytes() == settings_before                        # never written when it could not be read


# ---------------------------------------------------------------- deleting what is kept

def test_G18_3_delete_is_refused_without_a_terminal(world):
    home, pb, st = world
    before = tree(home)
    for argv, stdin, stdout in ((["--apply", "--delete-asks-and-log"], io.StringIO("2\n"), None),
                                (["--apply", "--delete-asks-and-log"], Tty("2\n"), io.StringIO()),
                                (["--delete-asks-and-log"], Tty("2\n"), Tty())):
        code, out, err = run(*argv, stdin=stdin, stdout=stdout)
        assert code == L.USAGE and "runs only at your own terminal" in err and tree(home) == before


@pytest.mark.skipif(os.name == "nt", reason="on Windows the line is Python on a launch.py: read in P171's own file")
@pytest.mark.parametrize("copy", ["the home's copy there", "no copy in the home"])
def test_G18_3_P171_the_refused_delete_names_a_line_a_plain_terminal_runs_and_it_keeps_the_asks(world, copy):
    """P171 with P162: the refused delete line's own next step is never the bare word `pitboard`, which a plain
    terminal does not know: the home's own copy where it is there, else the running copy by its full path. Run exactly
    as printed, in a shell with no `pitboard` on its PATH, it takes Pit Board off and keeps the asks and the log."""
    home, pb, st = world
    taken_off_by_claude_code(home / ".claude")       # P63 (c): then Claude Code's own uninstall took the plugin off
    if copy == "no copy in the home":
        (pb / "bin" / "pitboard").unlink()
    code, out, err = run("--apply", "--delete-asks-and-log", stdin=io.StringIO("2\n"))
    lines = err.splitlines()
    assert code == L.USAGE and "Nothing changed." in lines, err
    assert " ".join(err.split()).endswith("keep your asks and the log, run: " + lines[-1].strip()), err
    line = lines[-1][4:]
    assert lines[-1].startswith("    ") and line.split()[0] != "pitboard" and line.endswith(" uninstall --apply"), err
    if copy == "the home's copy there":
        assert line == "~/.pitboard/bin/pitboard uninstall --apply", line
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}               # the world's: its stand-in claude, no pitboard
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(env), capture_output=True, text=True,
                       encoding="utf-8", timeout=60)
    assert r.returncode == 0, (line, r.returncode, r.stdout, r.stderr)
    assert (pb / "lanes" / "api.jsonl").exists() and (pb / "logs" / "pitboard.log").exists()
    assert not (pb / "bin" / "pitboard").exists() and st.read_text() == MINE_TEXT, (line, r.stdout)


def test_G18_3_delete_at_a_terminal_only_when_the_count_is_typed(world):
    home, pb, st = world
    before = tree(home)
    code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("1\n"), stdout=Tty())
    assert code == 0 and tree(home) == before                            # a wrong count changes nothing at all
    assert "Type 2 to do both, or anything else to change nothing: " in out
    assert out.endswith("You did not type the count. Nothing changed.\n")
    code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("2\n"), stdout=Tty())
    assert code == 0 and not pb.exists() and st.read_text() == MINE_TEXT
    assert native("  gone: your asks and the log of what Pit Board did, in ~/.pitboard (you typed the count)") in census(out)
    assert not [r for r in census(out) if r.startswith("  kept:") and "the log of what Pit Board did" in r]


def test_G18_3_delete_keeps_them_when_the_count_changed_since_it_was_typed(world, monkeypatch):
    home, pb, st = world
    real = L.uninstall

    def a_hook_adds_an_ask(**kw):
        if kw.get("apply"):                                # not while the plan is shown before the count (P28)
            with open(pb / "lanes" / "api.jsonl", "a") as f:
                f.write(json.dumps({"type": "asked", "uid": "u3"}) + "\n")
        return real(**kw)
    monkeypatch.setattr(L, "uninstall", a_hook_adds_an_ask)
    code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("2\n"), stdout=Tty())
    assert code == 0 and (pb / "lanes" / "api.jsonl").exists() and not (pb / "bin").exists()
    assert (native("  kept: your asks and the log of what Pit Board did, in ~/.pitboard (there are 3 asks now, not the 2 "
            "you typed; nothing deleted)")) in census(out)


# ---------------------------------------------------------------- a held lock is a wait

def _hold(path):
    if fcntl is None:
        pytest.skip("Windows: this test holds a lane lock with fcntl.flock, which Windows does not have; uninstall's "
                    "lock wait on Windows is not built yet")
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT)
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def test_G18_3_a_lock_held_past_the_wait_names_the_lane_and_changes_nothing_there(world, monkeypatch):
    home, pb, st = world
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    fd = _hold(pb / "lanes" / "api.lock")
    try:
        before = tree(pb)
        code, out, _ = run("--apply")
    finally:
        os.close(fd)
    assert code == L.BUSY and tree(pb) == before
    assert (native("  kept: Pit Board's files in ~/.pitboard (a session is writing to lane api now; run uninstall again in "
            "a moment. If this same line comes back, running it again changes nothing: that lane's session must "
            "finish writing or end first)")) in census(out)
    assert run("--apply")[0] == 0 and not (pb / "bin").exists()


def test_G18_3_a_lock_let_go_within_the_wait_is_only_a_wait(world, monkeypatch):
    home, pb, st = world
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 3)
    fd = _hold(pb / "lanes" / "api.lock")
    threading.Timer(0.3, os.close, (fd,)).start()
    code, out, _ = run("--apply")
    assert code == 0 and not (pb / "bin").exists(), out


# ---------------------------------------------------------------- the plugin installs

def test_G18_3_the_user_scope_install_is_uninstalled_after_the_settings(world):
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    calls = []
    code, out, _ = run("--apply", calls=calls)
    argv, cwd = calls[0]
    assert code == 0 and len(calls) == 1 and cwd == str(home) and argv[1:] == [
        "plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "user"], (out, calls)
    assert os.path.normcase(argv[0]) == os.path.normcase(os.path.join(found_only(home.parent), CLAUDE))   # P56
    rows = census(out)
    assert rows.index("  gone: plugin windstorm-pit-board@thewindstorm (user scope)") > rows.index(
        native("  gone: status line setting in ~/.claude/settings.json (put back byte for byte; then Claude Code's own "
        "uninstall changed its entries in that file)"))


def test_G18_3_when_claude_fails_the_install_and_the_stable_copy_stay_with_the_one_command(world):
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    code, out, _ = run("--apply", fail=True)
    assert code == L.INCOMPLETE and (pb / "bin" / "pitboard").exists()
    assert ("  kept: plugin windstorm-pit-board@thewindstorm (user scope) (Claude Code's own uninstall of it ended "
            "with an error, as said above; its step is in the numbered block below)") in census(out)
    assert out.count("claude plugin uninstall windstorm-pit-board@thewindstorm --scope user") == 1, out   # P251: once,
    assert "stand-in: failed on purpose" in out                                                   # in the block


def test_G18_3_a_project_scope_install_is_kept_and_named(world):
    home, pb, st = world
    registry(home, [{"scope": "project", "version": "0.1.3", "installPath": "/x", "projectPath": "/repo"}])
    calls = []
    code, out, _ = run("--apply", calls=calls)
    assert code == 0 and calls == []
    assert any(r.startswith("  kept: plugin windstorm-pit-board@thewindstorm in /repo (project scope)") and
               r.endswith("to take it off there:)") for r in census(out)), out
    off = ["claude", "plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "project"]
    step = W.said([["pushd", os.path.abspath("/repo")], off]).split("\n") if os.name == "nt" else [
        "cd /repo && " + " ".join(off)]                      # P395: a line of its own; on Windows one for each shell
    rows = [r.strip() for r in census(out)]
    at = next(n for n, r in enumerate(rows) if r.endswith("to take it off there:)")) + 1
    assert rows[at:at + len(step)] == step, out


# ---------------------------------------------------------------- folders, and the old spelling

STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''with open(os.environ["STAND_IN_LOG"], "a") as f:
    f.write(" ".join(sys.argv[1:]) + " in " + os.getcwd() + "\n")
as_claude_code_does()                     # P56: its list, as Claude Code's own does; a refusal ends here, with exit 1
ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
if sys.argv[2] == "uninstall" and not os.path.exists(ls): sys.exit(0)    # P404: it makes none (seen with 2.1.356)
d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
ep = d.setdefault("enabledPlugins", {})
if sys.argv[2] == "install":
    ep[sys.argv[3]] = True
else:
    ep.pop(sys.argv[3], None)
    if not ep: d.pop("enabledPlugins")
os.makedirs(os.path.dirname(ls), exist_ok=True)
json.dump(d, open(ls, "w"), indent=2)
'''


@pytest.fixture
def folder(world, tmp_path, monkeypatch):
    home, pb, st = world
    lane = tmp_path / "work" / "lane"
    (lane / ".claude").mkdir(parents=True)
    (lane / ".claude" / "settings.local.json").write_text('{"model": "y"}\n')
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
    from pitboard import folder as F
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    assert run_cli("setup", "--folder", str(lane), "--apply")[0] == 0
    return lane, tmp_path / "calls.log"


def test_G18_3_uninstall_finds_each_folder_and_puts_it_back(world, folder):
    home, pb, st = world
    lane, log = folder
    assert str(lane) in json.loads((pb / "setup-record.json").read_text())["folders"]
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 0, out
    assert (lane / ".claude" / "settings.local.json").read_text() == '{"model": "y"}\n'
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists() and st.read_text() == MINE_TEXT
    assert f"plugin uninstall windstorm-pit-board@thewindstorm --scope local in {lane}" in log.read_text()


def test_G18_3_P163_the_old_spelling_says_what_it_does_and_still_takes_the_folder_out(world, folder):
    """P163 (issue 237), ruled by the skill's owner 2026-12-07: the old spelling is kept, so its words say what it
    does and promise nothing about when it goes; and it still takes the folder out, as its new spelling does."""
    lane, log = folder
    code, out, err = run_cli("setup", "--folder", str(lane), "--undo")
    home = os.environ.get("PITBOARD_HOME") or L.default_home()
    line = (L.home_steps(home, "uninstall", "--folder", str(lane), "--apply") if os.name == "nt"     # P216
            else L.copy_line(home, "uninstall", "--folder", shlex.quote(str(lane)), "--apply"))
    assert err.startswith("pitboard: setup --folder DIR --undo is the old spelling of this command. It does the same "
                          "as:\n" + L.indented(line, "  ") + "\n"), err
    first = err.splitlines()[1].split()                 # a line a plain terminal runs: never a bare `pitboard` (P162)
    assert first[0] != "pitboard", err
    if os.name != "nt":
        prog = shlex.split(err.splitlines()[1])
        prog = prog[1] if prog[0].startswith("PITBOARD_HOME=") else prog[0]
        prog = os.path.expanduser(prog)
        assert os.path.isabs(prog) and os.path.isfile(prog), err
    assert "goes after" not in err and "0.1.3" not in err, err
    assert code == 0 and (lane / ".claude" / "settings.local.json").read_text() == '{"model": "y"}\n'
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists()
    assert "census:" in out and f"Pit Board is off in {lane}." in out
    assert f"plugin uninstall windstorm-pit-board@thewindstorm --scope local in {lane}" in log.read_text()


def test_G18_3_folder_alone_leaves_the_rest(world, folder):
    home, pb, st = world
    lane, _ = folder
    code, out, _ = run_cli("uninstall", "--folder", str(lane), "--apply")
    assert code == 0 and (pb / "bin" / "pitboard").exists() and st.read_text() != MINE_TEXT


# ---------------------------------------------------------------- the stable copy alone (point 9)

def _scrubbed(home):
    """A clean environment: no PITBOARD_HOME, no `claude` on the PATH. A shifted-clock run (the family's rule 25)
    hands on its two variables, so the programs started here read the shifted clock too."""
    env = scratch_env({"HOME": str(home), "PATH": NO_CLAUDE_PATH})                                  # P233
    env.update({k: os.environ[k] for k in ("LD_PRELOAD", "SHIFT_SECONDS") if k in os.environ})
    return env


def _launch(home, script, *args, stdin=""):
    env = _scrubbed(home)
    return subprocess.run([sys.executable, "-I", str(script), *args], input=stdin, capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=60)


def _orphan(home):
    """Claude Code's own uninstall: the registry has no row; the version folder stays, marked .orphaned_at,
    and its code (if it ran) would leave a mark."""
    registry(home, None)
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.3"
    shutil.copytree(os.path.join(ROOT, "pitboard"), ver / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), ver / "bin")
    shutil.copytree(os.path.join(ROOT, "hooks"), ver / "hooks")
    (ver / ".orphaned_at").write_text("1763856000000")
    cli_py = ver / "pitboard" / "cli.py"
    cli_py.write_text(f"open({str(home / 'ORPHAN-RAN')!r}, 'a').write('x')\n" + cli_py.read_text())
    return ver


def test_G18_3_the_stable_copy_alone_takes_itself_off(world):
    home, pb, st = world
    _orphan(home)
    r = _launch(home, pb / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 0, r.stdout + r.stderr
    assert st.read_text() == MINE_TEXT and sorted(os.listdir(pb)) == ["lanes", "logs"]
    assert not (home / "ORPHAN-RAN").exists()                            # no orphaned code ran
    assert native("  kept: 2 asks (1 open) in 1 lane log (lanes/), and the log of what Pit Board did (logs/) in ~/.pitboard (yours)") in r.stdout
    assert above(r.stdout)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look at them; "
                                    "no Pit Board command is left that deletes them."))


def test_G18_3_the_stable_copy_alone_with_no_plugin_folder_and_no_registry_row(world):
    home, pb, st = world
    registry(home, None)
    assert not (home / ".claude" / "plugins" / "cache").exists()
    r = _launch(home, pb / "pitboard" / "launch.py", "uninstall", "--apply")
    assert r.returncode == 0 and st.read_text() == MINE_TEXT and not (pb / "bin").exists(), r.stdout + r.stderr


def test_G18_3_after_claude_codes_own_uninstall_status_hook_and_commands(world):
    home, pb, st = world
    ver = _orphan(home)
    line = "Pit Board was removed by Claude Code · run ~/.pitboard/bin/pitboard uninstall"
    said = "pitboard: no installed version found\n" + W.still_in(pb) + " · run ~/.pitboard/bin/pitboard uninstall\n"  # P247
    if os.name == "nt":                         # P200: the status line by ruling B (no COLUMNS here), the board's word
        line = W.status_line("Pit Board was removed by Claude Code", pb, "uninstall", cols=100)    # with the whole step
        said = W.removed_stderr(pb)
    r = _launch(home, pb / "pitboard" / "launch.py", "status", stdin='{"session_id": "s"}')
    assert (r.returncode, r.stdout, r.stderr) == (0, line, "")
    log = pb / "logs" / "pitboard.log"
    n = len(log.read_text().splitlines())
    for launcher in (pb / "pitboard" / "launch.py", ver / "pitboard" / "launch.py"):   # a session still running
        r = _launch(home, launcher, "hook", "session-start", stdin='{"session_id": "s", "cwd": "/"}')
        assert (r.returncode, r.stdout, r.stderr) == (0, "", ""), r
    new = log.read_text().splitlines()[n:]
    assert len(new) == 2 and all(ln.endswith(" session-start - Pit Board was removed by Claude Code; nothing done")
                                 for ln in new)
    r = _launch(home, pb / "pitboard" / "launch.py", "board")
    assert r.returncode == 1 and r.stderr == said, r.stderr
    assert not (home / "ORPHAN-RAN").exists()


def test_G18_3_an_unreadable_registry_is_not_removed(world):
    home, pb, st = world
    registry(home, None).write_text("{not json")
    r = _launch(home, pb / "pitboard" / "launch.py", "status", stdin='{"session_id": "s"}')
    assert r.returncode == 0 and "removed" not in r.stdout


def test_G18_3_setup_copies_leave_and_writes_the_record(world):
    home, pb, st = world
    assert (pb / "pitboard" / "leave.py").read_bytes() == open(os.path.join(ROOT, "pitboard", "leave.py"), "rb").read()
    rec = json.loads((pb / "setup-record.json").read_text())
    (entry,) = rec["files"]
    assert entry["path"] == str(st) and entry["before"] == MINE_TEXT
    assert entry["after_sha256"] == hashlib.sha256(st.read_bytes()).hexdigest()
    assert run_cli("setup", "--minimal", "--apply")[0] == 0                # again: the first before stays
    assert json.loads((pb / "setup-record.json").read_text())["files"][0]["before"] == MINE_TEXT


@NOT_ON_WINDOWS_MODE
def test_G18_3_apply_puts_the_setting_back_byte_for_byte_and_keeps_the_persons_things_mode(world):
    home, pb, st = world
    (entry,) = json.loads((pb / "setup-record.json").read_text())["files"]
    assert entry["before_mode"] == 0o644
    assert run("--apply")[0] == 0 and oct(os.stat(st).st_mode & 0o777) == oct(0o644)


def test_G18_3_the_census_counts_only_the_backups_setups_record_lists(world):
    """P29 (plan 1.32): other tools name their backups the same way; only the record says which are setup's."""
    home, pb, st = world
    mine = [n for n in os.listdir(home / ".claude") if n.startswith("settings.json.bak-")]
    assert json.loads((pb / "setup-record.json").read_text())["files"][0]["backups"] == mine and len(mine) == 1
    (home / ".claude" / "settings.json.bak-20261114-statusline").write_text("{}")     # a stranger's, same form
    (home / ".claude" / "settings.json.bak-20991231-235959").write_text("{}")         # even setup's own stamp form
    code, out, _ = run("--apply")
    assert code == 0, out
    rows = census(out)
    assert [r for r in rows if ".bak-" in r] == [
        native(f"  kept: 1 backup setup made of ~/.claude/settings.json (yours: ~/.claude/{mine[0]})")]
    assert (home / ".claude" / "settings.json.bak-20261114-statusline").exists()       # never touched


def test_G18_3_a_home_from_before_the_list_says_it_cannot_tell_which_backups_are_setups(world):
    """P29: set up before the record listed backups (0.1.2 wrote no record): no count is called setup's."""
    home, pb, st = world
    os.remove(pb / "setup-record.json")
    (home / ".claude" / "settings.json.bak-20261114-statusline").write_text("{}")
    code, out, _ = run("--apply")
    assert code == 0, out
    assert [r for r in census(out) if ".bak-" in r] == [
        native("  kept: 2 files named ~/.claude/settings.json.bak-* (setup kept no list of its backups then, so Pit Board "
        "cannot tell which are its own; yours to keep or delete)")]


def test_G18_3_an_unreadable_record_gives_no_backup_count(world):
    """P29 and rule 6: a record that could not be read is not "no backups": it says so and counts nothing."""
    home, pb, st = world
    (pb / "setup-record.json").write_text("[1, 2]")
    code, out, _ = run("--apply")
    rows = census(out)
    assert not [r for r in rows if ".bak-" in r]
    assert any(r.startswith(native("  kept: the setup record in ~/.pitboard")) for r in rows), rows


def test_G18_3_leave_is_standard_library_only_and_imports_no_pit_board_code():
    with open(os.path.join(ROOT, "pitboard", "leave.py"), encoding="utf-8") as f:
        tree_ = ast.parse(f.read())
    names = set()
    for node in ast.walk(tree_):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import"
            names.add(node.module.split(".")[0])
    assert names <= {"fcntl", "hashlib", "json", "os", "re", "shlex", "shutil", "stat", "subprocess", "sys", "textwrap",
                     "time", "ntpath", "ctypes", "msvcrt", "errno",
                     "threading"}, names  # threading (P417): a hook's input left open is not waited for; ntpath (W-SEGMENT): Windows' own path
    # rules, on every system; ctypes (P217): Windows' long form of a path, imported on Windows only; msvcrt and errno
    # (P336): the lane lock read as Pit Board's writers take it on Windows, and what its try answers


def test_G18_3_json_is_one_object(world):
    code, out, _ = run("--json")
    d = json.loads(out)
    assert code == 0 and set(d) == {"ok", "exit", "message", "ids", "asks", "data"} and d["data"]["applied"] is False
    assert {"state": "would go", "what": native("~/.pitboard/bin"), "why": ""} in d["data"]["census"]


def _by_hand_lines():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    part = text[text.index("**A home set up before 0.1.3**"):]
    return part[part.index("```\n") + 4:part.index("\n```", part.index("```\n") + 4)].splitlines()


@pytest.mark.parametrize("own", ["echo mine", None])
@NOT_ON_WINDOWS_SH       # a home from before 0.1.3 is the sh wrapper's; the README's by-hand line takes off its setting
def test_G18_3_the_readmes_by_hand_lines_for_a_home_from_before_0_1_3(world, own):
    home, pb, st = world
    if own is None:                                         # no status line of the person's own before setup
        shutil.rmtree(pb)
        st.write_text('{"model": "x"}')
        assert run_cli("setup", "--minimal", "--apply")[0] == 0
        (pb / "lanes").mkdir(exist_ok=True)
        (pb / "lanes" / "api.jsonl").write_text('{"type": "asked", "uid": "u1"}\n')
    os.remove(pb / "pitboard" / "leave.py")                 # what a 0.1.2 home has: no leave.py, no record
    os.remove(pb / "setup-record.json")
    lines = _by_hand_lines()
    assert len(lines) == 1                                  # the maintainer's ruling: no removal line on the front page
    assert not re.search(r"\b(rm|rmdir|find|unlink|shutil|remove|delete)\b", lines[0]), lines[0]
    home_before = tree(pb)
    r = subprocess.run([claude_code_shell("bash"), "-c", lines[0]], env=with_python(_scrubbed(home)), capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    want = dict(MINE) if own else {"model": "x"}
    assert json.loads(st.read_text()) == want
    assert tree(pb) == home_before                          # Pit Board's home is the person's to delete
    r = subprocess.run([claude_code_shell("bash"), "-c", lines[0]], env=with_python(_scrubbed(home)),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0 and json.loads(st.read_text()) == want                 # run again: nothing changes


def test_G18_3_an_orphaned_folders_own_launcher_never_runs_its_leave(world):
    home, pb, st = world
    ver = _orphan(home)
    (ver / "pitboard" / "leave.py").write_text(f"open({str(home / 'ORPHAN-RAN')!r}, 'a').write('x')\n"
                                               "def main(argv):\n    return 0\n")
    r = _launch(home, ver / "pitboard" / "launch.py", "uninstall", "--apply")        # the home's leave.py runs
    assert r.returncode == 0 and st.read_text() == MINE_TEXT and not (home / "ORPHAN-RAN").exists(), r.stderr
    r = _launch(home, ver / "pitboard" / "launch.py", "uninstall")                    # no home copy left: none runs
    assert r.returncode == 1 and not (home / "ORPHAN-RAN").exists()
    assert r.stderr == ("pitboard: no installed version found\n" + W.still_in(pb) + ", with what is not Pit Board's "
                        "own: lanes, logs. Nothing of Pit Board is left to take its own files off, and Pit Board "
                        "deletes nothing there: look inside, and keep or delete what is yours.\n"), r.stderr   # P247


def delete_step(plan, pb):
    """(the plan's sentence that names the delete line, the line as Claude Code's shell takes it), the step standing
    just before the plan's last line, and once. On Linux and macOS on the sentence's own line; on Windows (P216) under
    it, in each shell's own form."""
    lines, words = plan.splitlines(), ["uninstall", "--apply", "--delete-asks-and-log"]
    if os.name == "nt":
        step = W.said([W.own_argv(pb, *words)])
        n = len(step.split("\n"))
        assert lines[-1 - n:-1] == step.split("\n") and plan.count("--delete-asks-and-log") == step.count(
            "--delete-asks-and-log"), plan
        return lines[-2 - n], typed_in_the_shell(step)
    said, line = lines[-2].rsplit(" at your own terminal: ", 1)
    assert line == "~/.pitboard/bin/pitboard " + " ".join(words) and plan.count("--delete-asks-and-log") == 1, plan
    return said + " at your own terminal:", line


def test_G18_3_the_kept_line_names_a_command_that_runs_here(world):
    home, pb, st = world
    said, line = delete_step(run()[1], pb)                                  # the copy is there while it is a plan
    assert said.endswith("They are yours. To delete them too, run this in place of the plain --apply, not after it "
                         "(the plain one takes this command away), at your own terminal:"), said
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(_scrubbed(home)),
                       capture_output=True, text=True, encoding="utf-8", timeout=60)         # run exactly as printed, here with no
    assert r.returncode == 2 and (pb / "bin" / "pitboard").exists()      # terminal: it refuses, changes nothing
    assert "--delete-asks-and-log runs only at your own terminal" in r.stderr
    out = run("--apply")[1]
    assert not DELETE.search(out) and (pb / "lanes").exists()   # P48: no line is a recursive delete
    assert above(out)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look at them; "
                                    "no Pit Board command is left that deletes them."))


def test_G18_3_a_path_with_a_space_is_quoted(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    # Windows: no "~" form with "\\" is a shell's own, so the whole path, quoted for Git Bash
    assert L._shell(str(tmp_path / ".pitboard")) == (
        "~/.pitboard" if os.name != "nt" else "'" + str(tmp_path / ".pitboard") + "'")
    assert L._shell(str(tmp_path / "my home")) == "'" + str(tmp_path / "my home") + "'"


def test_G18_3_byte_for_byte_is_said_only_while_nothing_else_wrote_the_file(world):
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    code, out, _ = run("--apply")
    assert code == 0 and (native("  gone: status line setting in ~/.claude/settings.json (put back byte for byte; then Claude "
                          "Code's own uninstall changed its entries in that file)")) in census(out)


# ---------------------------------------------------------------- P30: what Claude Code's own uninstall did

def _as_seen_on_2_1_331(home, catalog_listed=True):
    """The home as Claude Code 2.1.331 left it in the rule 23 round: its uninstall dropped the registry row, rewrote
    ~/.claude.json and kept the version folder marked .orphaned_at; the catalog stayed listed."""
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.3"
    (ver / "bin").mkdir(parents=True)
    (home / ".claude.json").write_text('{"numStartups": 1}\n')
    known = home / ".claude" / "plugins" / "known_marketplaces.json"
    known.write_text(json.dumps({"thewindstorm": {"source": {"source": "github"}}} if catalog_listed else {}))

    def effect(args):
        registry(home, None)
        (home / ".claude.json").write_text('{"numStartups": 1, "changed": true}\n')
        (ver / ".orphaned_at").write_text("1763952000000")
    return ver, effect


P30_FILES = native("  kept: Claude Code's own files: ~/.claude/plugins/installed_plugins.json, ~/.claude.json "
                   "(changed by Claude Code's own uninstall, which Pit Board ran; they are Claude Code's)")
P30_FOLDER = native("  kept: ~/.claude/plugins/cache/thewindstorm/windstorm-pit-board/0.1.3 (Pit Board's code, a "
                    "version folder Claude Code keeps in its plugin cache after its own uninstall (it marked "
                    "it .orphaned_at); Claude Code's to clean up, so Pit Board leaves it)")
P30_CATALOG = ("  kept: the plugin catalog thewindstorm in Claude Code's list (other plugins install and update from it; "
               "removing that catalog from Claude Code also uninstalls every plugin installed from it, so Pit Board "
               "leaves it)")


def test_G18_3_the_census_names_what_claude_codes_own_uninstall_changed_and_kept(world):
    """P30: each line is read after the call, never assumed: the files it changed, the version folder it kept (with
    its mark), and the catalog, with what its removal does to every other plugin from it. Pit Board removes none."""
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    ver, effect = _as_seen_on_2_1_331(home)
    code, out, _ = run("--apply", effect=effect)
    rows = census(out)
    assert code == 0 and P30_FILES in rows and P30_FOLDER in rows and P30_CATALOG in rows, rows
    assert rows.index(P30_FILES) > rows.index("  gone: plugin windstorm-pit-board@thewindstorm (user scope)")
    assert ver.is_dir() and (home / ".claude" / "plugins" / "known_marketplaces.json").exists()


def test_G18_3_the_census_claims_only_what_it_read(world):
    """Only the plugin list changed (its row went, P105), no mark, the catalog gone: no line says otherwise. The plan,
    before any call, says none."""
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    ver, _ = _as_seen_on_2_1_331(home, catalog_listed=False)
    assert [r for r in census(run()[1]) if "Claude Code's own" in r or "catalog" in r] == []
    rows = census(run("--apply")[1])
    assert [r for r in rows if "Claude Code's own files" in r or "catalog" in r] == [
        native("  kept: Claude Code's own files: ~/.claude/plugins/installed_plugins.json (changed by Claude Code's own "
        "uninstall, which Pit Board ran; they are Claude Code's)")], rows
    assert P30_FOLDER.replace(" (it marked it .orphaned_at)", "") in rows


@NOT_ROOT
def test_G18_3_an_unreadable_catalog_list_is_said_not_guessed(world):
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    ver, effect = _as_seen_on_2_1_331(home)
    known = home / ".claude" / "plugins" / "known_marketplaces.json"
    opened = shut(known)
    try:
        rows = census(run("--apply", effect=effect)[1])
    finally:
        opened()
    assert (native("  kept: the plugin catalog thewindstorm (~/.claude/plugins/known_marketplaces.json could not be read "
            "(PermissionError), so Pit Board cannot say whether Claude Code still lists it)")) in rows
    assert P30_CATALOG not in rows


# ---------------------------------------------------------------- P40: a home that is not Pit Board's alone

def _put(folder, rels):
    for rel in rels:
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_text("mine\n")
    return {rel: "mine\n" for rel in rels}


def _still(folder, mine):
    return {rel: (folder / rel).read_text() for rel in mine if (folder / rel).exists()} == mine


@pytest.mark.parametrize("where", ["your home folder", "a folder with your things", "the folder option"])
def test_G18_1_setup_refuses_a_home_that_is_not_pit_boards_alone(tmp_path, monkeypatch, where):
    """P40: before any write, plan or --apply, --minimal or --folder."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    if where == "your home folder":
        target, mine = home, _put(home, ["Documents/letter.txt"])
    else:
        target = tmp_path / "mine"
        mine = _put(target, ["notes.txt", "bin/my-script.sh"])
    monkeypatch.setenv("PITBOARD_HOME", str(target))
    before = tree(tmp_path)
    argv = [["setup", "--minimal"], ["setup", "--minimal", "--apply"]]
    if where == "the folder option":
        (tmp_path / "proj").mkdir()
        before = tree(tmp_path)
        argv = [["setup", "--folder", str(tmp_path / "proj"), "--apply"]]
    for a in argv:
        code, out, err = run_cli(*a)
        assert code == 2 and "setup refused" in err and "not a folder for Pit Board alone" in err, (code, out, err)
        assert ("it is your home folder" if where == "your home folder" else "notes.txt") in err
        assert "\nNothing changed.\n" in err and "tell the person 1 of " in err      # P20: then the block
    assert tree(tmp_path) == before and _still(target, mine)


def test_G18_3_a_file_of_yours_put_in_the_home_after_setup_never_stops_the_leave(world):
    """P40 and rule 8: the default home gained a file of the person's after setup. Uninstall still takes Pit Board off:
    the status line is theirs again, what carries Pit Board's mark or setup's record is gone, Pit Board's folders that
    hold only its own files are gone; the person's file stays, named, with no command offered; exit 0."""
    home, pb, st = world
    mine = _put(pb, ["notes.txt"])
    code, out, _ = run("--apply")
    rows = census(out)
    assert code == 0, out
    assert st.read_text() == MINE_TEXT                                            # the status line is theirs again
    for gone in ("bin", "pitboard", "statusline.sh", "config.json", "state"):
        assert not (pb / gone).exists(), gone
    assert _still(pb, mine) and native("  kept: ~/.pitboard/notes.txt (not made by Pit Board; yours)") in rows
    assert (pb / "lanes" / "api.jsonl").exists() and (pb / "logs" / "pitboard.log").exists()
    assert above(out)[-1] == (native("Pit Board is off this computer. What it left in ~/.pitboard, and why, is named "
                                    "above; it is yours, to keep or delete after you look at it."))
    assert "rm -r" not in out and "--delete-asks-and-log" not in out


def test_G18_3_a_file_of_yours_in_pit_boards_own_folder_stays_with_its_folder(world):
    """Inside a folder of Pit Board's own name only what Pit Board wrote goes: bin/pitboard carries its mark and goes;
    the person's script beside it stays, and so does the folder, named with the reason."""
    home, pb, st = world
    mine = _put(pb, ["bin/my-script.sh", "state/my-state"])
    code, out, _ = run("--apply")
    rows = census(out)
    assert code == 0 and _still(pb, mine), out
    assert not (pb / "bin" / "pitboard").exists() and not (pb / "pitboard").exists()
    assert (native("  kept: ~/.pitboard/bin (Pit Board's, left because ") + L._one_form("bin/my-script.sh") + " in it is "
            "not; yours to delete after looking inside)") in rows, [r for r in rows if "/bin" in r or "\\bin" in r]
    assert sorted(p.name for p in (pb / "state").iterdir()) == ["my-state"]      # Pit Board's own state files went


def test_G18_3_pit_board_in_your_home_folder_takes_only_what_carries_its_mark_or_record(world, monkeypatch):
    """PITBOARD_HOME set to the person's home folder (setup refuses that now; a home from before 0.1.3 may be so):
    only marked and recorded files go; nothing else in the home folder is touched, and the home folder stays."""
    home, pb, st = world
    shutil.rmtree(pb)                                       # a home set up in the home folder, before 0.1.3's refusal
    st.write_text(MINE_TEXT)                                # the person's own settings, as before any setup
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    monkeypatch.setattr(L, "is_home_folder", lambda h: False)
    monkeypatch.setattr(L, "home_folder_answer", lambda h: ("no", None))   # P312: setup's own read of it
    monkeypatch.setattr(L, "foreign", lambda h: [])
    monkeypatch.setattr(L, "home_read", lambda h: ([], []))         # P283: setup reads its home here
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    taken_off_by_claude_code(home / ".claude")       # P63 (c): then Claude Code's own uninstall took the plugin off
    (home / "lanes").mkdir(exist_ok=True)
    (home / "lanes" / "api.jsonl").write_text('{"type": "asked", "uid": "u1"}\n')
    monkeypatch.undo()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    mine = _put(home, ["Documents/letter.txt", "state/my-state", "logs/my.log"])
    code, out, _ = run("--apply")
    assert code == 0, out
    assert st.read_text() == MINE_TEXT and _still(home, mine)
    assert not (home / "bin" / "pitboard").exists() and not (home / "statusline.sh").exists()
    assert not (home / "pitboard" / "launch.py").exists() and not (home / "config.json").exists()   # mark, record
    assert (home / "state").is_dir() and (home / "lanes" / "api.jsonl").exists() and home.is_dir()
    assert "rm -r" not in out


def test_G18_3_asks_and_log_are_never_deleted_from_a_home_that_is_not_pit_boards_alone(world):
    home, pb, st = world
    mine = _put(pb, ["logs/my.log", "notes.txt"])
    code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("\n"), stdout=Tty())   # no count is asked for:
    assert _still(pb, mine) and (pb / "lanes" / "api.jsonl").exists() and st.read_text() == MINE_TEXT, out   # Enter (P28)
    assert "This deletes" not in out and "rm -r" not in out and "deleted too" not in out
    assert "Your asks and the log of what Pit Board did stay where they are" in " ".join(ln.strip() for ln in out.splitlines())
    assert (native("  kept: your asks and the log of what Pit Board did, in ~/.pitboard (you asked to delete them, but it holds ")
            + L._one_form("logs/my.log") + ", notes.txt, which Pit Board did not make; so nothing there was deleted. Yours to "
            "delete after you look inside)") in census(out), [r for r in census(out) if "your asks and the log" in r]


def test_G18_3_a_home_of_pit_boards_alone_still_goes_whole_file_by_file(world):
    """The copies a long-lived home holds (.prev, a bytecode folder) are Pit Board's; the home goes but the asks."""
    home, pb, st = world
    (pb / "pitboard" / "launch.py.prev").write_text((pb / "pitboard" / "launch.py").read_text())
    (pb / "pitboard" / "__pycache__").mkdir()
    (pb / "pitboard" / "__pycache__" / "leave.cpython-312.pyc").write_bytes(b"\0")
    code, out, _ = run("--apply")
    assert code == 0 and sorted(os.listdir(pb)) == ["lanes", "logs"], out
    assert above(out)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look at them; "
                                    "no Pit Board command is left that deletes them."))


def test_G18_3_the_kept_line_names_only_what_is_there_and_an_empty_logs_folder_goes(world):
    """P43 (seen on a stock machine 2026-11-24): a home whose hooks never wrote a log line has an empty logs/. Before,
    the census said it kept "the log of what Pit Board did" when there was none, and the empty logs/ stayed."""
    home, pb, st = world
    for n in os.listdir(pb / "logs"):
        os.remove(pb / "logs" / n)
    code, out, _ = run()
    assert code == 0 and (pb / "logs").is_dir()                                   # the plan changes nothing
    assert native("  would go: ~/.pitboard/logs") in census(out)
    code, out, _ = run("--apply")
    rows = census(out)
    assert code == 0 and not (pb / "logs").exists() and native("  gone: ~/.pitboard/logs") in rows
    assert native("  kept: 2 asks (1 open) in 1 lane log (lanes/) in ~/.pitboard (yours)") in rows
    assert not [r for r in rows if "the log of what Pit Board did" in r]


def _no_claude_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    # P63 (c): no Claude Code here, so setup applies its steps and says its commands will not run yet
    assert run_cli("setup", "--minimal", "--apply")[0] == 6
    assert (home / ".claude" / "settings.json").exists()
    return home


def test_G18_3_a_folder_setup_made_for_the_settings_file_goes_when_empty(tmp_path, monkeypatch):
    """P46 (seen on a real Mac, 2026-11-24, an account with no Claude Code): setup made ~/.claude for the settings
    file; uninstall removed the file ("there was none before") and left the empty ~/.claude, named nowhere. Empty
    lanes/ and logs/ go too. P48: then setup's record goes last, and the home with it."""
    home = _no_claude_home(tmp_path, monkeypatch)
    code, out, _ = run()
    assert code == 0 and native("  would go: ~/.claude (made by setup when there was none; empty)") in census(out)
    assert (home / ".claude").is_dir()
    code, out, _ = run("--apply")
    rows = census(out)
    assert code == 0 and native("  gone: ~/.claude (made by setup when there was none; empty)") in rows
    assert not (home / ".claude").exists()
    assert os.listdir(home) == [] and above(out)[-1] == native("  gone: ~/.pitboard (Pit Board's home, empty)")
    assert not [r for r in rows if "asks" in r or "the log of" in r]


def test_G18_3_a_folder_setup_made_that_holds_the_persons_file_is_named_and_kept(tmp_path, monkeypatch):
    home = _no_claude_home(tmp_path, monkeypatch)
    (home / ".claude" / "mine.txt").write_text("mine")
    code, out, _ = run()
    assert native("  kept: ~/.claude (made by setup when there was none; left because mine.txt in it is not Pit Board's; yours)") in census(out)
    code, out, _ = run("--apply")
    assert code == 0 and (home / ".claude" / "mine.txt").read_text() == "mine"
    assert native("  kept: ~/.claude (made by setup when there was none; left because mine.txt in it is not Pit Board's; yours)") in census(out)


def listing(path):
    """Every entry under path, folders too: kind, mode, and the bytes of a file (the family's whole-home listing)."""
    out = {}
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.lstat(p)
            body = None
            if os.path.isfile(p) and not os.path.islink(p):
                with open(p, "rb") as f:
                    body = hashlib.sha256(f.read()).hexdigest()
            out[os.path.relpath(p, path)] = (oct(st.st_mode), body, os.readlink(p) if os.path.islink(p) else None)
    return out


def test_G18_3_P48_the_leave_leaves_the_home_as_found_with_no_step_by_hand(tmp_path, monkeypatch):
    """P48 (the family's rule 8, read on a real Mac 2026-11-24): the leave kept setup's record and then printed
    `rm -r ~/.pitboard` for the person to run, so the account was as found only after that line was run by hand.
    Setup's record is Pit Board's: it goes last, then the empty home. The listing after equals the listing before
    setup, and no line printed is a delete."""
    home = tmp_path / "home"
    (home / "Documents").mkdir(parents=True)
    (home / "Documents" / "letter.txt").write_text("mine\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    before = listing(home)
    # P63 (c): no Claude Code here, so setup applies its steps and says its commands will not run yet
    assert run_cli("setup", "--minimal", "--apply")[0] == 6 and (home / ".pitboard" / "setup-record.json").exists()
    code, plan, _ = run()
    assert code == 0 and native("  would go: ~/.pitboard/setup-record.json (setup's record; last, once every step above was done)") in census(plan)
    assert native("  would go: ~/.pitboard (Pit Board's home, empty by then)") in census(plan) and listing(home) != before
    code, out, _ = run("--apply")
    assert code == 0, out
    assert listing(home) == before                                     # identical, no clean-up by hand
    assert not DELETE.search(out) and "They are yours" not in out
    assert census(out)[-2:] == [native("  gone: ~/.pitboard/setup-record.json (setup's record; last, once every step above was done)"),
                                native("  gone: ~/.pitboard (Pit Board's home, empty)")]
    code, again, _ = run("--apply")
    assert code == 0 and again == NOTHING and listing(home) == before   # a second run


def test_G18_3_P48_with_the_persons_own_settings_every_difference_is_a_named_line(world):
    """P48: with a settings file of the person's, the one difference left is setup's backup of it, kept and named."""
    home, pb, st = world
    for n in os.listdir(pb / "lanes"):
        os.remove(pb / "lanes" / n)
    os.remove(pb / "lanes.json") if (pb / "lanes.json").exists() else None
    shutil.rmtree(pb / "logs")
    shutil.rmtree(pb / "lanes")
    code, out, _ = run("--apply")
    assert code == 0 and not pb.exists() and st.read_text() == MINE_TEXT, out
    baks = sorted(n for n in os.listdir(home / ".claude") if ".bak-" in n)
    assert baks and native(f"  kept: 1 backup setup made of ~/.claude/settings.json (yours: ~/.claude/{baks[0]})") in census(out)
    assert not DELETE.search(out)


def test_G18_3_P48_a_leave_that_did_not_finish_keeps_setups_record(world):
    """P48: the record goes only once every step before it was done; else the next run needs it."""
    home, pb, st = world
    registry(home, [{"scope": "user", "installPath": str(home), "version": "0.1.2"}])
    code, out, _ = run("--apply", fail=True)                           # Claude Code's own uninstall failed
    assert code == 11 and (pb / "setup-record.json").exists() and "setup-record.json" not in "".join(
        r for r in census(out) if r.startswith("  gone"))
    assert not DELETE.search(out)


def test_G18_3_P48_a_home_not_pit_boards_alone_keeps_setups_record_named(world):
    """P48 and rule 23: in a home holding another's things, the record stays and is named, with no command."""
    home, pb, st = world
    (pb / "notes.txt").write_text("not Pit Board's\n")
    code, out, _ = run("--apply")
    assert code == 0 and (pb / "setup-record.json").exists() and (pb / "notes.txt").exists()
    assert any("setup's record (setup-record.json)" in r for r in census(out)) and not DELETE.search(out)


UNKNOWN = ("empty; Pit Board does not know who made it, for setup's record is not there: it can be deleted by hand if "
           "nothing else uses it")


@pytest.mark.parametrize("there_before", [False, True])
def test_G18_3_P48_a_home_a_setting_names_goes_only_when_setup_made_it(tmp_path, monkeypatch, there_before):
    """P48 and the family's rule 23 (A FOLDER A SETTING CAN NAME IS NOT OURS UNTIL WE MADE IT): with PITBOARD_HOME
    naming a folder, setup records that it made it; the leave removes that folder only then. A folder the person made
    before setup stays, empty, and is named as theirs."""
    home, pbh = tmp_path / "home", tmp_path / "their-place" / "pb"
    home.mkdir()
    (tmp_path / "their-place").mkdir()
    if there_before:
        pbh.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pbh))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    before = listing(tmp_path)
    # P63 (c): no Claude Code here, so setup applies its steps and says its commands will not run yet
    assert run_cli("setup", "--minimal", "--apply")[0] == 6
    assert (json.loads((pbh / "setup-record.json").read_text()).get("made_home") is True) is (not there_before)
    code, out, _ = run("--apply")
    assert code == 0 and not DELETE.search(out), out
    if there_before:
        assert pbh.is_dir() and os.listdir(pbh) == []
        assert census(out)[-1] == f"  kept: {pbh} (empty; it was there before the last setup, so it stays)"
    else:
        assert listing(tmp_path) == before and census(out)[-1] == f"  gone: {pbh} (Pit Board's home, empty)"


@pytest.mark.parametrize("road", ["the asks deleted by hand after an uninstall", "setup's record deleted"])
def test_G18_3_P48_an_empty_home_with_no_record_is_never_said_to_be_there_before_setup(tmp_path, monkeypatch, road):
    """Setup made this folder. Its record, which said so, is gone (an uninstall that keeps asks takes it): then Pit
    Board does not know who made the folder, and says that; it stays, as before, with exit 0."""
    home, pbh = tmp_path / "home", tmp_path / "pb"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pbh))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    assert run_cli("setup", "--minimal", "--apply")[0] == 6
    if road == "setup's record deleted":
        (pbh / "setup-record.json").unlink()
    else:
        assert run_cli("add", "--lane", "lane-1", "--title", "Merge it?", "--suggested", "yes")[0] == 0
        assert run("--apply")[0] == 0 and (pbh / "lanes").is_dir() and not (pbh / "setup-record.json").exists()
        for p in list(pbh.iterdir()):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    for argv in ([], ["--apply"]):
        code, out, _ = run(*argv)
        assert code == 0 and pbh.is_dir() and "before setup" not in out and not DELETE.search(out), out
        assert census(out).count(f"  kept: {pbh} ({UNKNOWN})") == 1, out
    assert os.listdir(pbh) == []


@NOT_ON_WINDOWS_SH       # the by-hand line is for the sh wrapper's setting of a home from before 0.1.3
@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_G18_3_P50_the_readmes_by_hand_line_runs_as_printed_and_keeps_the_mode(tmp_path, monkeypatch, mode):
    """P50 (seen with a real Claude Code on a real Mac, 2026-11-24): the README's by-hand line for a home set up before
    0.1.3 wrote the settings file anew with the default mode, so a settings file of mode 600 (the shape of a real
    account: a status line of four keys, ten keys in all) came back 644. Run exactly as printed it now puts the person's
    own status line back with its other keys, changes no other key, and keeps the file's mode."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    own = {"type": "command", "command": str(home / ".claude" / "my-status.sh"), "padding": 0, "refreshInterval": 5}
    mine = {"env": {"MY_SETTING": "1"}, "model": "opus", "statusLine": own, "theme": "dark"}
    st.write_text(json.dumps(mine, indent=2) + "\n")
    os.chmod(st, mode)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    listed_for_the_account(home / ".claude")                 # P63 (c): Pit Board installed, as on the README's road
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    os.chmod(st, mode)                                         # as the file was left: 600 by setup, or the person's
    line, = _by_hand_lines()
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(_scrubbed(home)), capture_output=True, text=True, encoding="utf-8", timeout=60,
                       cwd=str(home), stdin=subprocess.DEVNULL)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == "", r
    now = json.loads(st.read_text())
    assert now["statusLine"] == own and {k: v for k, v in now.items() if k != "statusLine"} == {
        k: v for k, v in mine.items() if k != "statusLine"}
    assert stat.S_IMODE(os.stat(st).st_mode) == mode, oct(os.stat(st).st_mode)
    assert not (home / ".claude" / "settings.json.tmp").exists()
    (home / ".claude" / "settings.json.tmp").write_text("left by something else")       # a leftover: never written
    before = st.read_bytes()                                                               # through, never widened
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    os.chmod(st, mode)
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(_scrubbed(home)), capture_output=True, text=True, encoding="utf-8", timeout=60,
                       cwd=str(home), stdin=subprocess.DEVNULL)
    assert r.returncode != 0 and (home / ".claude" / "settings.json.tmp").read_text() == "left by something else"
    assert json.loads(st.read_text())["statusLine"]["command"].endswith("statusline.sh") and before != st.read_bytes()


@pytest.mark.parametrize("umask", [0o002, 0o022, 0o027, 0o077])
@pytest.mark.parametrize("mode", [0o600, 0o644, 0o664])
def test_G18_3_P117_the_readmes_by_hand_line_keeps_the_mode_whatever_the_shells_umask(tmp_path, monkeypatch, mode, umask):
    """P117 (seen 2026-11-25 on the 0.1.3 release head): the by-hand line opened its temporary file at the settings
    file's mode, and the umask of the shell that ran the line took its own bits from it: a file of mode 644 came back
    600 under umask 077 and 640 under 027, and one of mode 664 came back 644 under the plain 022. Run exactly as
    printed, the line leaves the mode as it was under each."""
    if os.name == "nt":
        pytest.skip("umask has no meaning on Windows (no mode bits for a shell to take away): held on Linux and macOS")
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    mine = {"model": "opus", "statusLine": {"type": "command", "command": "echo mine", "padding": 0}}
    st.write_text(json.dumps(mine, indent=2) + "\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    listed_for_the_account(home / ".claude")                 # P63 (c): Pit Board installed, as on the README's road
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    os.chmod(st, mode)                                         # as the person keeps it
    line, = _by_hand_lines()
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(_scrubbed(home)), capture_output=True, text=True, timeout=60,
                       cwd=str(home), stdin=subprocess.DEVNULL, preexec_fn=lambda: os.umask(umask))
    assert r.returncode == 0 and r.stdout == "" and r.stderr == "", r
    assert json.loads(st.read_text()) == mine
    assert stat.S_IMODE(os.stat(st).st_mode) == mode, (oct(umask), oct(os.stat(st).st_mode))


@NOT_ON_WINDOWS_SH       # as P50's
def test_G18_3_P118_the_readme_says_what_its_by_hand_line_does_to_the_settings_file(tmp_path, monkeypatch):
    """P118 (seen 2026-11-25 on the 0.1.3 release head): the README said the by-hand line "touches nothing else in the
    file". The line writes the file anew: every other setting keeps its value, the layout does not stay (four spaces
    came back two, the last line break went, a letter outside ASCII came back as an escape). The sentence beside the
    line says both halves, and the values are read here after the line ran exactly as printed."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    mine = {"model": "opus", "name": "Zo\u00eb", "statusLine": {"type": "command", "command": "echo mine"},
            "env": {"MY_SETTING": "1"}}
    st.write_text(json.dumps(mine) + "\n", encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    listed_for_the_account(home / ".claude")                 # P63 (c): Pit Board installed, as on the README's road
    assert run_cli("setup", "--minimal", "--apply")[0] == 0
    planted = json.dumps(json.loads(st.read_text(encoding="utf-8")), indent=4, ensure_ascii=False) + "\n"
    st.write_text(planted, encoding="utf-8")                   # the person's own layout, with Pit Board's setting in it
    assert '\n    "name": "Zo\u00eb"' in planted
    line, = _by_hand_lines()
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(_scrubbed(home)), capture_output=True, text=True, timeout=60,
                       cwd=str(home), stdin=subprocess.DEVNULL)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == "", r
    assert json.loads(st.read_text(encoding="utf-8")) == mine              # every value, the status line back
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        text = f.read()
    part = text[text.index("**A home set up before 0.1.3**"):]
    said = " ".join(part[:part.index("```\n")].split())
    assert "touches nothing else" not in said, said
    for half in ("keeps the value of every other setting", "writes the file anew", "layout may change"):
        assert half in said, (half, said)


def not_at_first(m):
    """P400: a start that failed is no longer "not on the PATH", so the PATH here holds no claude at the first look, and
    one at the second: never "not here", P58's middle answer."""
    m.setenv("PATH", NO_CLAUDE_PATH)
    m.setattr(L, "claude_place", lambda: (os.path.join(NO_CLAUDE_PATH.split(os.pathsep)[0], "claude"), None))


def test_G18_3_P58_with_no_claude_on_the_path_the_census_names_a_step_the_person_can_take(world, monkeypatch):
    """P58, its 0.1.3 half (seen on a real Mac's test account: the stop said "run yourself: claude plugin uninstall",
    which a person who took Claude Code off first cannot do). With no `claude`, the line says so, says the status line
    is back, says Pit Board's files stay, and names the step there is."""
    home, pb, st = world
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    not_at_first(monkeypatch)

    def no_claude(args, **kw):
        raise FileNotFoundError("claude")
    out, err = io.StringIO(), io.StringIO()
    code = L.main(["--apply"], stdin=io.StringIO(""), stdout=out, stderr=err, run=no_claude)
    rows = census(out.getvalue())
    assert code == L.INCOMPLETE and st.read_text() == MINE_TEXT                       # the status line is back
    assert native("  gone: status line setting in ~/.claude/settings.json (put back byte for byte)") in rows
    line = [r for r in rows if r.startswith("  kept: plugin windstorm-pit-board@thewindstorm (user scope)")]
    # the copy to run again, inside the sentence: its launcher under ~ on Linux and macOS; on Windows (P184) the step
    # itself where one line runs in every shell, else Python and the copy's launch.py said in words, each by its full
    # path (a line for two shells does not fit in a sentence)
    again = "~/.pitboard/bin/pitboard"
    if os.name == "nt":
        argv = [sys.executable, "-I", str(home / ".pitboard" / "pitboard" / "launch.py")]
        one = W.said([argv])
        again = one if "\n" not in one else f"Python ({argv[0]}) on {argv[2]}, with"
    assert line == ["  kept: plugin windstorm-pit-board@thewindstorm (user scope) (The claude command was not found on the "
                    "PATH, so Claude Code's own entry for the plugin stays; your status line is already back, and Pit "
                    "Board's files stay where the line below says. If Claude Code is still on this account, put its "
                    f"claude command on the PATH and run {again} uninstall --apply again. If Claude Code "
                    "is gone, nothing of Pit Board runs any more)"], rows
    assert "run yourself: claude plugin uninstall" not in out.getvalue()
    assert any(r.startswith(native("  kept: Pit Board's files in ~/.pitboard (a step above was not finished")) for r in rows)
    assert not DELETE.search(out.getvalue())                                         # P48: no printed delete


def test_G18_3_P54_the_status_lines_kept_files_go_with_the_rest(world):
    """P54: `status` keeps one file per session in state/ (and, if it was stopped mid-write, one temporary file of its
    process). Both are Pit Board's own names, so the leave takes them with the rest and the home ends as before."""
    home, pb, st = world
    (pb / "state").mkdir(exist_ok=True)
    sid = "491fc210-0721-4fac-a44f-4ddaab42d465"
    (pb / "state" / f"{sid}.seg").write_text(f"{cli.SEG_MARK} 0.1.3 9999999999 1 0 7\n\n\n")
    (pb / "state" / f"{sid}.seg.4242.tmp").write_text("cut short")
    code, out, _ = run("--apply")
    assert code == 0, out
    assert sorted(os.listdir(pb)) == ["lanes", "logs"]


# ---------------------------------------------------------------- the way back in (the family's rule 8)

def _no_claude(args, **kw):
    raise FileNotFoundError(args[0])                                     # `claude` is on no PATH: the leave is cut


@pytest.mark.parametrize("leaving", ["keep", "delete", "cut"])
def test_G18_3_the_way_back_in_setup_leave_setup_again_and_an_ask_is_added_and_shown(world, leaving):
    """The family's rule 8 (THE WAY BACK IN IS WALKED TOO): setup, an ask, a leave in each form (keeping the asks,
    deleting them at the person's own terminal, and one cut half way because `claude` cannot be run), then setup
    again: it answers 0, and the commands after it work: the kept ask is shown where it was kept, a new ask is added
    and shown with it."""
    home, pb, st = world
    assert run_cli("add", "--lane", "circle", "--title", "first?", "--suggested", "yes")[0] == 0
    if leaving == "keep":
        code, out, _ = run("--apply")
        assert code == 0 and set(os.listdir(pb)) <= {"lanes", "lanes.json", "logs"}, out   # only the person's things
    elif leaving == "delete":
        _, ask, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("\n"), stdout=Tty())   # changes nothing: the count
        n = re.search(r"Type (\d+) to do both", ask).group(1)
        code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty(n + "\n"), stdout=Tty())
        assert code == 0 and not pb.exists(), out
    else:
        registry(home, [{"scope": "user", "installPath": str(home / "cache" / "x"), "version": "0.1.3"}])
        out, err = io.StringIO(), io.StringIO()
        code = L.main(["--apply"], stdin=io.StringIO(""), stdout=out, stderr=err, run=_no_claude)
        assert code == L.INCOMPLETE and "a step above was not finished" in out.getvalue(), out.getvalue()
        assert (pb / "setup-record.json").exists() and (pb / L.wrapper_name()).exists()   # kept for the next run
        assert st.read_text() == MINE_TEXT                                   # the person's status line is back
    listed_for_the_account(home / ".claude")       # P63 (c): the way back in installs Pit Board again, then setup
    code, out, err = run_cli("setup", "--minimal", "--apply")
    assert code == 0, out + err
    assert json.loads(st.read_text())["statusLine"]["command"] == (
        S.speaker_word(str(pb))[0] if os.name == "nt" else str(pb / "statusline.sh"))       # P217
    kept = 0 if leaving == "delete" else 1
    code, out, _ = run_cli("status", "--lane", "circle", "--plain")
    assert code == 0 and (out == "Pit Board: no lane circle on this computer" if kept == 0 else out.startswith("🔴 RED 1 ask")), out
    code, out, _ = run_cli("add", "--lane", "circle", "--title", "second?", "--suggested", "yes")
    assert code == 0 and out.startswith(f"A{kept + 1} recorded"), out
    code, out, _ = run_cli("status", "--lane", "circle", "--plain")
    assert code == 0 and out.startswith(f"🔴 RED {kept + 1} ask"), out
    code, out, _ = run_cli("board", "--lane", "circle", "--plain")
    assert code == 0 and ("first?" in out) == bool(kept) and "second?" in out, out


# ---------------------------------------------------------------- P72: no printed line a shell would run (rule 31)

SHELL_RUNS = re.compile(r"`|\$\(")       # inside double quotes a shell runs what a backtick pair or $( ) holds


def _uninstall_worlds(name, home, pb, st, monkeypatch):
    """Every road of `pitboard uninstall` this file sets up, by name; returns what each run printed."""
    if name == "plan, then apply twice":
        return [run(), run("--apply"), run("--apply")]
    if name == "delete refused away from a terminal":
        return [run("--apply", "--delete-asks-and-log", stdin=io.StringIO("2\n")),
                run("--delete-asks-and-log", stdin=Tty("2\n"), stdout=Tty())]
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    if name == "the catalog still listed":
        _, effect = _as_seen_on_2_1_331(home)
        return [run("--apply", effect=effect)]
    if name == "claude fails":
        return [run("--apply", fail=True)]
    if name == "no claude on the PATH":
        out, err = io.StringIO(), io.StringIO()
        code = L.main(["--apply"], stdin=io.StringIO(""), stdout=out, stderr=err, run=_no_claude)
        return [(code, out.getvalue(), err.getvalue())]
    if name == "a lane busy":
        monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
        fd = _hold(pb / "lanes" / "api.lock")
        try:
            return [run("--apply")]
        finally:
            os.close(fd)
    if name == "the list cannot be read":
        _broken_registry(home, pb, st)
        return [run(), run("--apply")]
    raise AssertionError(name)


@pytest.mark.parametrize("name", ["plan, then apply twice", "delete refused away from a terminal",
                                  "the catalog still listed", "claude fails", "no claude on the PATH", "a lane busy",
                                  "the list cannot be read"])
def test_G18_3_P72_no_line_uninstall_prints_is_run_by_a_shell(world, monkeypatch, name):
    """P72 (the family's rule 31): an agent relays what Pit Board printed, and inside double quotes a shell runs what
    a backtick pair or $( ) holds, before the program it was meant for starts. Seen 2026-11-24 with a stand-in
    `claude`: uninstall's kept line about the catalog, relayed in double quotes, ran `claude plugin marketplace
    remove thewindstorm`. So no line uninstall prints, on any road, carries a backtick or $(; a command stands alone."""
    home, pb, st = world
    printed = _uninstall_worlds(name, home, pb, st, monkeypatch)
    hits = [ln for _, out, err in printed for ln in (out + err).splitlines() if SHELL_RUNS.search(ln)]
    assert hits == [], hits


def test_G18_3_P72_no_line_setup_prints_is_run_by_a_shell(world, folder, tmp_path, monkeypatch):
    """P72: the same for every road of `pitboard setup`: a plan, the apply twice, its refusals, the folder mode with
    its own refusal, and the old spelling of the folder undo."""
    home, pb, st = world
    lane, _ = folder
    other = tmp_path / "other"
    other.mkdir()
    fresh = tmp_path / "fresh"
    (fresh / ".claude").mkdir(parents=True)
    listed_for_the_account(fresh / ".claude")      # P63 (c): Pit Board installed, as on the README's road
    printed = [run_cli("setup", "--folder", str(lane)), run_cli("setup", "--folder", str(home)),
               run_cli("setup", "--folder", str(other)), run_cli("setup", "--folder", str(other), "--apply"),
               run_cli("setup", "--folder", str(lane), "--undo"), run_cli("setup"), run_cli("setup", "--undo")]
    monkeypatch.setenv("HOME", str(fresh))
    printed += [run_cli("setup", "--minimal"), run_cli("setup", "--minimal", "--apply"),
                run_cli("setup", "--minimal", "--apply")]
    assert any("Done:" in out for _, out, _ in printed) and any(code != 0 for code, _, _ in printed)
    hits = [ln for _, out, err in printed for ln in (out + err).splitlines() if SHELL_RUNS.search(ln)]
    assert hits == [], hits


# ---------------------------------------------------------------- the census says what it keeps (P59, P110, P115)

def test_G18_3_P110_every_entry_the_way_out_leaves_in_pit_boards_home_is_named_in_a_kept_line(world):
    """P110: after an uninstall that kept asks, every entry left in Pit Board's home is named in the kept line by its
    own name, the lane map too, in the plan and at --apply."""
    home, pb, st = world
    (pb / "lanes.json").write_text(json.dumps({"s-1": {"lane": "api"}}))
    code, plan, _ = run()
    assert code == 0, plan
    code, out, _ = run("--apply")
    assert code == 0, out
    left = sorted(os.listdir(pb))
    assert left == ["lanes", "lanes.json", "logs"]
    for text in (plan, out):
        kept = [r for r in census(text) if r.startswith("  kept:") and r.endswith(native("in ~/.pitboard (yours)"))]
        assert len(kept) == 1, census(text)
        for name in left:
            shown = name + "/" if (pb / name).is_dir() else name
            assert f"({shown})" in kept[0], (name, kept[0])
    assert (native("  kept: 2 asks (1 open) in 1 lane log (lanes/), the lane map (lanes.json), and the log of what Pit Board did "
            "(logs/) in ~/.pitboard (yours)")) in census(out)


def test_G18_3_P59_with_no_ask_the_kept_line_names_what_it_keeps_and_counts_no_asks(world):
    """P59: a count of asks is printed only when there is an ask. With none, the line names the lane map and the log
    by what they are; a lane log that holds no ask is called that."""
    home, pb, st = world
    (pb / "lanes.json").write_text(json.dumps({"s-1": {"lane": "api"}}))
    (pb / "lanes" / "api.jsonl").write_text(json.dumps({"type": "lane-started"}) + "\n")
    code, plan, _ = run()
    assert code == 0, plan
    line = native("  kept: 1 lane log with no ask in it (lanes/), the lane map (lanes.json), and the log of what Pit "
                  "Board did (logs/) in ~/.pitboard (yours)")
    assert line in census(plan)
    os.remove(pb / "lanes" / "api.jsonl")
    code, out, _ = run("--apply")
    assert code == 0, out
    rows = census(out)
    assert native("  kept: the lane map (lanes.json), and the log of what Pit Board did (logs/) in ~/.pitboard (yours)") in rows
    assert not [r for r in census(plan) + rows if re.search(r"\b\d+ asks?\b", r)], (census(plan), rows)
    assert sorted(os.listdir(pb)) == ["lanes.json", "logs"]
    assert native("  gone: ~/.pitboard/lanes") in rows                 # it held only a lock file of Pit Board's: named as gone


def test_G18_3_P115_the_census_names_a_kept_thing_once_however_many_installs_led_to_it(world, folder):
    """P115: Pit Board installed for every project and for one folder as well; both installs keep their code in one
    version folder of Claude Code's plugin cache. After the uninstall no two census lines are alike."""
    home, pb, st = world
    lane, log = folder
    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])
    ver = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.3"
    (ver / "bin").mkdir(parents=True)
    code, out, _ = run_cli("uninstall", "--apply")
    assert code == 0, out
    rows = census(out)
    assert log.read_text().count("plugin uninstall windstorm-pit-board@thewindstorm") == 2     # both installs came off
    assert [r for r in rows if "/plugins/cache/thewindstorm/windstorm-pit-board/0.1.3 (".replace("/", os.sep)
            in r], rows                                                                          # and it is named
    assert len(rows) == len(set(rows)), [r for r in rows if rows.count(r) > 1]


P105_CMD = "claude plugin uninstall windstorm-pit-board@thewindstorm --scope user"


@pytest.mark.parametrize("after", ["the row taken off", "the row left", "a list that cannot be read"])
def test_G18_3_P105_a_plugin_is_said_gone_only_when_the_list_read_after_no_longer_names_it(world, after):
    """P105: Claude Code's own uninstall ends with exit code 0 in all three. Gone is said only when its plugin list,
    read after, no longer names the install. Still named: kept, with what Claude Code answered and the one command
    to run by hand, and the run is not complete. A list that cannot be read after: said so, never gone."""
    home, pb, st = world
    reg = registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])

    def stand_in(args, **kw):
        if after == "the row taken off":
            registry(home, None)
        elif after == "a list that cannot be read":
            reg.write_text("{ not json")
        return subprocess.CompletedProcess(args, 0, "stand-in: done, it says\n", "")
    out, err = io.StringIO(), io.StringIO()
    code = L.main(["--apply"], stdin=io.StringIO(""), stdout=out, stderr=err, run=stand_in)
    text = out.getvalue()
    rows = census(text)
    name = "plugin windstorm-pit-board@thewindstorm (user scope)"
    if after == "the row taken off":
        assert code == 0 and f"  gone: {name}" in rows, text
        return
    assert code == L.INCOMPLETE, text
    assert not [r for r in rows if r.startswith(f"  gone: {name}")], rows
    assert (pb / "bin" / "pitboard").exists()                 # the way to run uninstall again stays
    if after == "the row left":
        row = (f"  kept: {name} (Claude Code's uninstall ended without an error, and its plugin list still names it; "
               "its step is in the numbered block below)")
        assert row in rows and text.count(P105_CMD) == 1, text        # P251: the command once, in the block, on a
        assert P105_CMD in [ln.strip() for ln in text.split("tell the person 1 of ", 1)[1].splitlines()], text   # line
        assert f"{name}: Claude Code's uninstall ended without an error and said:\nstand-in: done, it says\n" in text
    else:
        assert [r for r in rows if r.startswith(f"  kept: {name} (Claude Code's uninstall ended without an error, but its "
                                                "plugin list could not be read after, so Pit Board cannot say that it is "
                                                "gone: ")], rows


@pytest.mark.parametrize("first", ["the plain line", "the delete line"])
def test_G18_3_P104_the_plans_delete_line_says_it_stands_in_place_of_the_plain_apply(world, first):
    """P104: the plan ends with two lines to act on. The delete line says, in its own words, that it is run in place
    of the plain --apply, not after it. Taken in either order, no run prints a command that is gone by the time the
    person reaches it: after the plain one, the closing words say where the asks are and that no Pit Board command
    is left to delete them."""
    home, pb, st = world
    code, plan, _ = run()
    assert code == 0, plan
    assert "in place of the plain --apply, not after it" in delete_step(plan, pb)[0]     # the one line, as printed
    assert plan.endswith("Nothing changed. Run again with --apply to do it.\n")
    if first == "the plain line":
        code, out, _ = run("--apply")
        assert code == 0 and not (pb / "bin").exists() and sorted(os.listdir(pb)) == ["lanes", "logs"]
        assert "--delete-asks-and-log" not in out and "pitboard uninstall" not in out    # no command this run removed
        assert above(out)[-1] == (native("They are yours, in ~/.pitboard: keep them, or delete them yourself after you look "
                                        "at them; no Pit Board command is left that deletes them."))
    else:
        code, out, _ = run("--apply", "--delete-asks-and-log", stdin=Tty("2\n"), stdout=Tty())
        assert code == 0 and not pb.exists(), out
        assert "pitboard uninstall" not in out.split("census:\n", 1)[1]                  # nor after the delete



# P70: every text Pit Board prints that holds the word "again", by a few words of it, and what kind it is. "wait": the
# stop names what the next run waits for. "change first": it names a change the person makes before the next run.
# "other command": the next run is a different command line. "no stop": the word is there and no rerun is asked.
AGAIN = {
    ("cli.py", "it waits for the other command again"): "wait",
    ("cli.py", "Give the same command again"): "other command",
    ("cli.py", "take it out of that folder again"): "no stop",
    ("cli.py", "Run again with --apply"): "other command",
    ("setup.py", "Run again with --apply"): "other command",
    ("render.py", "Do not ask again in chat"): "no stop",
    ("leave.py", "then run the same command again."): "change first",
    ("leave.py", "to put it right, update Pit Board or install it again"): "change first",   # P253: another copy of the code first
    ("cli.py", "to put it right, update Pit Board or install it again"): "change first",     # P396: the same, without leave.py
    ("leave.py", "uninstall the plugin and install it again. The folder"): "change first",     # P396: a missing file, on the screen
    ("launch.py", "uninstall the plugin and install it again. The folder"): "change first",    # P396: the same, without leave.py
    ("leave.py", "again, give it to your agent in other words"): "change first",       # P417: another way to say it
    ("leave.py", "put that right, then run the command again"): "change first",   # P253: the file the system refused first
    ("leave.py", "then run uninstall again"): "change first",
    ("leave.py", "uninstall can run again"): "no stop",
    ("leave.py", "run uninstall again in a moment"): "wait",
    ("leave.py", "uninstall --apply again"): "change first",
    ("leave.py", "Run again with --apply"): "other command",
    ("leave.py", "loads Pit Board again in its sessions"): "no stop",       # P236: what an install still listed does
    ("leave.py", "make Pit Board's home again"): "no stop",                 # P236: what its sessions' hooks do
    ("hooks.py", "ask them to type it again"): "wait",
    ("setup.py", "then start Claude Code again"): "change first",
    ("leave.py", "fetches it again at its next plugin list"): "no stop",       # P232: what Claude Code does, as seen
    ("leave.py", "taken off {1}, {0} runs again"): "change first",          # P232: the line off update/bad-versions first
    ("launch.py", "its hooks write the copy again"): "change first",        # P232: claude plugin list, a new session
    ("launch.py", "then run the same uninstall command again"): "change first",   # P247: Pit Board installed again first
    ("from_powershell.py", "then run the same command again. If it says this again"): "change first",   # P303: a new session
    ("setup.py", "if that Python is moved or removed, run setup again"): "change first",   # P260: the fallback's Python
    ("hooks.py", "the session's next message tries to save it again"): "no stop",   # P287: the lane goes on
    ("hooks.py", "can be typed again once Pit Board's home can be written"): "change first",   # P287: the home first
    ("cli.py", "Encoding: UTF-8 with BOM), then run it again."): "change first",   # P305: the file saved with a BOM
    ("cli.py", "also save that file as UTF-8 with BOM; then run the same command again:"): "change first",   # P305
    ("updated.py", "type /reload-plugins or start it again"): "no stop",   # P409: a session open before the update
    ("leave.py", "once it opens, run the same uninstall command again"): "change first",   # P325: the home readable
    ("stablecopy.py", "no session start tries again until it can be replaced"): "no stop",       # P317: a log line
    ("stablecopy.py", "the next session start tries again"): "no stop",      # P317: the same line, the other case
    ("stablecopy.py", "a later session start tries again"): "no stop",       # P327: the folder a refused refresh left
    ("setup.py", "Then run setup again."): "change first",           # P63 (c): Pit Board installed, or the read put right
    ("cli.py", "then run setup again."): "change first",             # P63 (c): the same, in the block
    ("setup.py", ", then run setup again"): "change first",           # P130: the command put back first
    ("cli.py", "give your user read and write on that file, then run the same command again"): "change first",  # P126
    ("cli.py", "make room on that disk, then run the same command again"): "change first",   # P126: room made first
    ("cli.py", "put that right, then run the same command again"): "change first",   # P126: the cause it names first
    ("cli.py", "before you run the same command again"): "change first",   # P126: pitboard list looked at first
    ("cli.py", "and the folder it is in, then run the same command again"): "change first",   # P126: read given first
    ("alarm.py", "then it is in the notice again"): "no stop",       # P340: what the alarm does when later is over
    ("alarm.py", "sign out and in again, then run setup again"): "change first",   # P340: the old launch agent let go first
    ("alarm.py", "this lets it in again: launchctl enable"): "other command",    # P340: the Mac's own command, then on
    ("alarm.py", "To start it again: "): "other command",            # P340: alarm.py on, where the timer went quiet
    ("alarm.py", "The alarm is off. On again: "): "other command",   # P340: alarm.py on
    ("hooks.py", "typed again once there is room"): "change first",          # P126 (a): room made on that disk first
    ("updates.py", "out, then run pitboard version again"): "change first",  # P348: the name taken out first
    ("hooks.py", "answer that is not there can be typed again"): "change first",   # P282: pitboard board looked at first
}


def _again_texts():
    """Every string the code holds with the word in it, docstrings left out: (file, text)."""
    found = []
    for name in sorted(os.listdir(os.path.join(ROOT, "pitboard"))):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(ROOT, "pitboard", name), encoding="utf-8") as f:
            tree_ = ast.parse(f.read())
        docs = {id(n.body[0].value) for n in ast.walk(tree_)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
        found += [(name, n.value) for n in ast.walk(tree_) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                  and id(n) not in docs and re.search(r"\bagain\b", n.value)]
    return found


def test_G2_3_P70_a_stop_that_says_to_run_again_names_what_is_different_at_the_next_run(world, monkeypatch):
    """P70 (the family's rule on a stop that must not come back): "lane busy: X (try again)" did not say what would be
    different at the next run. Every text with "again" in the code is one of the kinds above, and none is left out.
    Each stop's step is taken twice in the unchanged world: the same stop comes back, and it is a wait that says what
    it waits for or it named a change the person makes first. The two waits have a second world: the lock let go
    between the runs, and the second run goes on."""
    from pitboard import store
    home, pb, st = world
    taken_off_by_claude_code(home / ".claude")         # P63 (c): the plugin's own step is not what P70 reads
    texts = _again_texts()
    for name, text in texts:
        hits = [k for k in AGAIN if k[0] == name and k[1] in text]
        assert len(hits) == 1, (name, text, hits)
    assert {k for k in AGAIN if any(n == k[0] and k[1] in t for n, t in texts)} == set(AGAIN)

    add = ("add", "--lane", "web", "--title", "x", "--suggested", "y")           # the lane-busy stop of a command
    said = ("pitboard: lane busy: web\n"
            "NOT recorded: your ask.\nRun the same command again: it waits for the other command again.\n")
    with store.LaneLock("web", timeout=0.1):
        first, second = run_cli(*add), run_cli(*add)
    assert first == second == (7, "", said), (first, second)
    assert run_cli(*add)[0] == 0                                                  # let go: the next run goes on

    raw = json.loads(st.read_text())                                              # a change the person makes first
    raw["statusLine"]["command"] += " --mine"
    st.write_text(json.dumps(raw))
    first, second = run("--apply"), run("--apply")
    assert first[0] == second[0] == L.INCOMPLETE and first[1] == second[1]
    assert "Take the wrapper out of statusLine.command there, then run uninstall again" in " ".join(first[1].split())
    raw["statusLine"]["command"] = raw["statusLine"]["command"][:-len(" --mine")]
    st.write_text(json.dumps(raw))                                                # the change made: it goes on

    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)                              # uninstall's busy line
    busy = ("  kept: Pit Board's files in ~/.pitboard (a session is writing to lane api now; run uninstall again in a "
            "moment. If this same line comes back, running it again changes nothing: that lane's session must finish "
            "writing or end first)")
    fd = _hold(pb / "lanes" / "api.lock")
    try:
        before = tree(pb)
        first, second = run("--apply"), run("--apply")
    finally:
        os.close(fd)
    assert first[0] == second[0] == L.BUSY and tree(pb) == before
    assert busy in census(first[1]) and busy in census(second[1]), (first[1], second[1])

    registry(home, [{"scope": "user", "version": "0.1.3", "installPath": "/x"}])   # a plugin row: claude is needed

    def cut(*argv):
        out, err = io.StringIO(), io.StringIO()
        with monkeypatch.context() as m:
            not_at_first(m)
            return L.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err, run=_no_claude), out.getvalue()
    first, second = cut("--apply"), cut("--apply")                                # no claude on the PATH
    step = "put its claude command on the PATH and run ~/.pitboard/bin/pitboard uninstall --apply again"
    assert first[0] == second[0] == L.INCOMPLETE
    assert step in " ".join(first[1].split()) and step in " ".join(second[1].split()), (first[1], second[1])
    assert run("--apply")[0] == 0 and not (pb / "bin").exists()                   # claude there: the leave is whole


def test_G7_P33_uninstall_counts_the_rotated_files_with_the_log(world):
    """P33: the log is rotated, and the files before it stay with it. The census counts them with the log, in the
    plan and after --apply, and they are still there after it."""
    home, pb, st = world
    for n in (1, 2, 3):
        (pb / "logs" / f"pitboard.log.{n}").write_text("2026-11-22T00:00:00.000Z stop api idle v=0.1.4 step=5\n")
    want = native("2 asks (1 open) in 1 lane log (lanes/), and the log of what Pit Board did, 4 files (logs/) "
                  "in ~/.pitboard (yours)")
    code, out, _ = run()
    assert code == 0 and f"  kept: {want}" in out, out
    code, out, _ = run("--apply")
    assert code == 0 and f"  kept: {want}" in census(out), out
    assert sorted(os.listdir(pb / "logs")) == ["pitboard.log", "pitboard.log.1", "pitboard.log.2", "pitboard.log.3"]
