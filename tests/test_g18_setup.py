"""G18.1: pitboard setup --minimal (config, stable launcher copy, status line wrapper)."""
import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys

import pytest

import modes
import winform
from capped import again_while_cut
from conftest import (NOT_ON_WINDOWS_MODE, NOT_ON_WINDOWS_OWNER, NOT_ON_WINDOWS_SH, NO_CLAUDE_PATH, SHORT_TMP, as_agent,
                      unreadable, claude_code_shell, stand_in_claude, with_python, make_link)
from claude_list import LIST, listed_for_the_account
from hookline import sh_of
from scratch import scratch_env
from pitboard import __version__, cli, leave, setup as S

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def world(tmp_path, monkeypatch):
    home, pb = tmp_path / "home", tmp_path / "pb"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    os.chmod(home / ".claude", 0o755)                 # P41: the fixture's own folder, not the runner's umask
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    old = os.umask(0)                                 # P116: put back what was found, not 0
    os.umask(old | 0o022)                             # what the launcher does first (P41): these tests skip it
    yield home, pb
    os.umask(old)


def settings(home, obj=None):
    p = home / ".claude" / "settings.json"
    if obj is not None:
        p.write_text(json.dumps(obj))
    return json.loads(p.read_text()) if p.exists() else None


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def test_G18_1_plan_changes_nothing(world):
    home, pb = world
    settings(home, {"statusLine": {"type": "command", "command": "echo mine"}})
    before = (home / ".claude" / "settings.json").read_bytes()
    code, out, _ = run("setup", "--minimal")
    assert code == 0 and out.startswith("1. config file: ") and "Nothing changed. Run again with --apply" in out
    names = ["config file", "stable launcher copy", "stable launcher copy", "stable launcher copy",
             "stable launcher copy", "status line wrapper", "status line setting",              # 4: leave.py (G18.3)
             "Claude Code's automatic update", "the count as a link"]              # P349; P88 (c): only said, both here
    if os.name == "nt":                                            # P217: the .cmd; P329: what is said of access lists
        names[6:6], names[len(names):] = ["status line speaker"], ["who else can write, on Windows"]
    said = [ln for ln in out.splitlines() if ln[:1].isdigit()]
    if os.name == "nt" and " a folder on the way, not Pit Board's: " in said[-1] and str(home) not in said[-1]:
        said.pop()                    # a folder above this checkout that another account owns, said last (CI's D:\\)
    assert [ln.split(":")[0] for ln in said] == [
        f"{n}. {name}" for n, name in enumerate(names, 1)]
    assert not pb.exists() and (home / ".claude" / "settings.json").read_bytes() == before


@NOT_ON_WINDOWS_MODE
def test_G2_1_setup_makes_the_home_700_under_a_loose_umask(world):
    """P34, the half that holds since the first release: a home that setup makes is 700, whatever the umask.
    The code folders under it are only the process's default mode."""
    home, pb = world
    old = os.umask(0o002)
    try:
        code, _, _ = run("setup", "--minimal", "--apply")
    finally:
        os.umask(old)
    assert code == 0
    assert stat.S_IMODE(pb.stat().st_mode) == 0o700
    assert {d: stat.S_IMODE((pb / d).stat().st_mode) for d in ("lanes", "state", "logs")} == dict.fromkeys(
        ("lanes", "state", "logs"), 0o700)
    assert stat.S_IMODE((pb / "config.json").stat().st_mode) == 0o600


def test_G18_1_full_setup_waits_for_0_2_0(world):
    code, _, err = run("setup")
    assert code == 2 and "--minimal" in err


def test_G18_1_apply_writes_everything_with_backups(world):
    home, pb = world
    settings(home, {"statusLine": {"type": "command", "command": "echo mine", "padding": 1}, "model": "x"})
    code, out, _ = run("setup", "--minimal", "--apply")
    done = 8 if os.name == "nt" else 7                                          # P217: the .cmd is one more there
    head = "everything below, word for word, with its" if os.name == "nt" else "the 3 numbered lines below whole"
    assert code == 0 and f"\nDone: {done} change(s).\nGive the person {head}" in out and "tell the person 3 of 3" in out
    if os.name == "nt":                                                       # P28: the must-hear block is printed last
        assert winform.ends_with_step(out, winform.said([winform.own_argv(pb, "uninstall", "--apply")])), out
    else:
        assert out.endswith("/bin/pitboard uninstall --apply\n")
    assert (pb / "pitboard" / "copied-from").read_text() == __version__ + "\n"     # plan 1.16
    cfg = json.loads((pb / "config.json").read_text())
    assert cfg["self_update"] is True                                        # its mode: the sibling test below (P267)
    assert (pb / "bin" / "pitboard").read_bytes() == open(os.path.join(ROOT, "bin", "pitboard"), "rb").read()
    assert os.access(pb / "bin" / "pitboard", os.X_OK)
    assert (pb / "pitboard" / "launch.py").read_bytes() == open(os.path.join(ROOT, "pitboard", "launch.py"), "rb").read()
    st = settings(home)
    names = S.speaker_word(str(pb))[0] if os.name == "nt" else str(pb / "statusline.sh")                          # P217
    assert names and st["statusLine"] == {"type": "command", "command": names, "padding": 1}
    assert st["model"] == "x"
    backups = [n for n in os.listdir(home / ".claude") if n.startswith("settings.json.bak-")]
    assert len(backups) == 1
    assert json.loads((home / ".claude" / backups[0]).read_text())["statusLine"]["command"] == "echo mine"
    assert S.original_from_wrapper(S.wrapper_path(str(pb))) == "echo mine"


@NOT_ON_WINDOWS_MODE
def test_G18_1_apply_writes_everything_with_backups_mode(world):
    """The mode half of the test above: the config file setup makes is 600."""
    home, pb = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert stat.S_IMODE(os.stat(pb / "config.json").st_mode) == 0o600


def test_G18_1_second_apply_changes_nothing_and_keeps_the_original(world):
    home, pb = world
    settings(home, {"statusLine": {"type": "command", "command": "echo mine"}})
    run("setup", "--minimal", "--apply")
    code, out, _ = run("setup", "--minimal", "--apply")
    assert code == 0 and out.endswith("Nothing to change.\n")
    assert S.original_from_wrapper(S.wrapper_path(str(pb))) == "echo mine"      # never wraps itself
    assert len([n for n in os.listdir(home / ".claude") if ".bak-" in n]) == 1


def test_G18_1_existing_config_is_kept(world):
    home, pb = world
    pb.mkdir(mode=0o700)
    (pb / "config.json").write_text('{"operator_name": "Sam"}')
    run("setup", "--minimal", "--apply")
    assert json.loads((pb / "config.json").read_text()) == {"operator_name": "Sam"}


@NOT_ON_WINDOWS_SH                                         # on Windows P65's not_json and not_an_object hold the rest
def test_G18_1_no_settings_file_and_bad_settings(world):
    home, pb = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert settings(home)["statusLine"]["command"] == str(pb / "statusline.sh")
    (home / ".claude" / "settings.json").write_text("[1]")
    code, _, err = run("setup", "--minimal")
    assert code == 6 and "not a JSON object" in err


def _install_fake_version(home):
    """A plugin version folder that is this checkout, recorded in installed_plugins.json."""
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.0"
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard",
                    ignore=shutil.ignore_patterns("__pycache__"))
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": "0.1.0"}]}}))


def status_line(pb):
    """What Claude Code's status line setting runs: statusline.sh on Linux and macOS; on Windows statusline.cmd, which
    runs statusline.py beside it (P191, P217), the same claims in Python."""
    return [str(pb / ("statusline.cmd" if os.name == "nt" else "statusline.sh"))]


@pytest.mark.parametrize("own", ["printf 'MINE'", "printf 'L1\\nL2'", None])
def test_G10_5_wrapper_joins_the_operator_line_and_the_segment(world, own):
    home, pb = world
    if own:
        settings(home, {"statusLine": {"type": "command", "command": own}})
    run("setup", "--minimal", "--apply")
    _install_fake_version(home)
    env = dict(os.environ, HOME=str(home), PITBOARD_LANE="api")
    env.pop("PITBOARD_HOME")                                     # the wrapper sets it itself
    wrap = status_line(pb)

    def line():
        return subprocess.run(wrap, input='{"session_id": "x"}', capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=30).stdout

    mine = {"printf 'MINE'": "MINE", "printf 'L1\\nL2'": "L1\nL2"}.get(own, "")
    run("add", "--lane", "api", "--title", "Old?", "--suggested", "yes")      # P337: a lane this computer knows
    run("withdraw", "A1", "--lane", "api", "--reason", "planted")
    assert again_while_cut(line, lambda o: o == mine) == mine    # nothing waits: no segment (P142: a cut, again)
    run("add", "--lane", "api", "--title", "Go?", "--suggested", "yes")
    seg = "🔴 1 ask (word) · oldest under 1 min"
    out = again_while_cut(line, lambda o: seg in o)               # P142: a run cut at the cap is made again
    assert re.sub("\x1b\\]8;;[^\x07]*\x07", "", out).startswith("\x1b[31m") and seg in out   # the segment comes first (P88: as a link)
    if mine == "MINE":
        assert out.endswith(" · MINE") and "\n" not in out        # before a one-line status line
    elif mine:
        first, rest = out.split("\n", 1)                         # its own line above several lines
        assert seg in first and rest == "L1\nL2"


def _bare_path(tmp_path):
    """P52: a PATH with what the wrapper and its stand-ins use and no timeout program, as on macOS 13 as it comes."""
    bare = tmp_path / "bare-bin"
    bare.mkdir()
    for name in ("sh", "bash", "cat", "sleep", "python3"):
        found = shutil.which(name)
        if found:
            make_link(found, bare / name)
    assert not shutil.which("timeout", path=str(bare)) and not shutil.which("gtimeout", path=str(bare))
    return str(bare)


NO_TIMEOUT_PROGRAM_IS_SH_ONLY = ("P52's world, a machine with no timeout program (macOS 13 as it comes), is the sh "
                                 "wrapper's: on Windows the cap is Pit Board's own (winline.capped, a job object) and "
                                 "needs no program on the PATH; P191's cap tests hold it there")
# On Windows the planted Pit Board part is launch.py in Python (statusline.py starts it, P191): each fault as there.
WINDOWS_FAULTS = {
    "sleep 5; printf 'LATE'": "import sys, time\nsys.stdin.read()\ntime.sleep(5)\nsys.stdout.write('LATE')\n",
    "printf 'HALF'; exit 1": "import sys\nsys.stdin.read()\nsys.stdout.write('HALF')\nsys.exit(1)\n",
    "(sleep 5; echo LATER) &": "import subprocess, sys\nsys.stdin.read()\nsubprocess.Popen([sys.executable, '-c', "
                               "'import time; time.sleep(5); print(\"LATER\")'], stdout=sys.stdout)\n"}


@pytest.mark.parametrize("bare", [False, pytest.param(True, marks=pytest.mark.skipif(
    # with this machine's PATH, and with no timeout program
    sys.platform == "win32", reason=NO_TIMEOUT_PROGRAM_IS_SH_ONLY))])
@pytest.mark.parametrize("fault", ["sleep 5; printf 'LATE'", "printf 'HALF'; exit 1", "(sleep 5; echo LATER) &"])
def test_G10_5_wrapper_fails_soft_slow_or_broken_segment(world, fault, bare, tmp_path):
    """G10.5 and P52 (seen on a real Mac with neither timeout nor gtimeout: an 8 s hang held the status line 8.1 s):
    a slow, broken or half-detached Pit Board part is cut at the cap whether or not the machine has a timeout
    program; the operator's own line prints whole, after the wrapper's mark in the part's place (P231, G10.4)."""
    home, pb = world
    settings(home, {"statusLine": {"type": "command", "command": "printf 'MINE'"}})
    run("setup", "--minimal", "--apply")
    if os.name == "nt":
        # a hung or broken Pit Board, as Windows runs it
        (pb / "pitboard" / "launch.py").write_text(WINDOWS_FAULTS[fault])
    else:
        launcher = pb / "bin" / "pitboard"
        launcher.write_text("#!/bin/sh\ncat >/dev/null\n" + fault + "\n")     # a hung or broken Pit Board
    env = dict(os.environ, HOME=str(home), **({"PATH": _bare_path(tmp_path)} if bare else {}))
    import time
    t = time.monotonic()
    out = subprocess.run(status_line(pb), input='{"session_id": "x"}', capture_output=True,
                         text=True, encoding="utf-8", env=env, timeout=30).stdout   # one try on purpose: the
    assert out == S.NOT_READ + " · MINE"                         # planted part is the cut; P231: the mark, then the
    assert time.monotonic() - t < S.STATUS_CAP_SECONDS + 2       # operator's line; the cap held (the slow one sleeps 5 s)


@pytest.mark.parametrize("before, words", [
    (0o664, ["set statusLine.command to the wrapper (no status line before; backup kept)"]
     + ([] if os.name == "nt" else ["the file keeps its mode (664); its backup is made 600"])),
    (0o600, ["set statusLine.command to the wrapper (no status line before; backup kept)"]),
    (None, ["set statusLine.command to the wrapper (no status line before; no settings file before)"]
     + (["the file is made new; Windows gives it its folder's access list"] if os.name == "nt" else     # P267: no mode
        ["the file is made 600; there is nothing to back up",                                           # is said there
         "600: your account and this computer's administrators can read and change it"])),
], ids=["436-words0", "384-words1", "None-words2"])
def test_G18_1_the_plan_says_what_happens_to_the_settings_files_mode(world, before, words):
    """P25: seen on two machines and a stock virtual machine, a settings file went from 664 to 600 and the plan said only
    that statusLine.command would be set. The plan says what happens to the mode first, whole (no line cut at the
    width), and a missing file is not said to be backed up. From P26 on the file keeps the mode it had."""
    home, pb = world
    p = home / ".claude" / "settings.json"
    if before is not None:
        settings(home, {"model": "x"})
        os.chmod(p, before)
    code, out, _ = run("setup", "--minimal")
    lines = [ln.strip() for ln in out.splitlines()]
    at = lines.index(words[0])
    assert code == 0 and lines[at:at + len(words)] == words, out     # whole lines: none cut at the width
    nxt = lines[at + len(words)] if at + len(words) < len(lines) else ""
    assert not nxt.startswith(("the file is", "the file keeps", "uninstall puts")), out   # nothing more for this item
    assert run("setup", "--minimal", "--apply")[0] == 0                 # the modes it leaves: the sibling test below
    assert len(list((home / ".claude").glob("settings.json.bak-*"))) == (0 if before is None else 1)


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("before", [0o664, 0o600, None], ids=["664", "600", "no file"])
def test_G18_1_the_plan_says_what_happens_to_the_settings_files_mode_mode(world, before):
    """The mode half of the test above: after --apply the settings file has the mode the plan said, its backup 600."""
    home, pb = world
    p = home / ".claude" / "settings.json"
    if before is not None:
        settings(home, {"model": "x"})
        os.chmod(p, before)
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert stat.S_IMODE(p.stat().st_mode) == (before or 0o600)          # P26: kept; a file made new is 600
    baks = sorted((home / ".claude").glob("settings.json.bak-*"))
    assert [stat.S_IMODE(b.stat().st_mode) for b in baks] == ([] if before is None else [0o600])   # P347


def test_G2_nothing_pit_board_makes_is_writable_by_another_account_whatever_the_umask(tmp_path):
    """The family's rule 28 (seen 2026-11-23: a wrapper started a skill under umask 000). Pit Board started under umask
    000: setup twice, a session's hooks, one ask, the status line. Every entry it made is read back: none writable by
    group or others (bin/ and pitboard/ were 777 and state/*.activity 666 before). The second setup is not refused,
    nor is a third in a home an older start left with 777 folders (P40's guard counts names, never modes)."""
    if os.name == "nt":
        pytest.skip("umask and mode bits have no meaning on Windows (another account's access is by ACL): held on "
                    "Linux and macOS")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")                     # P63 (c): Pit Board installed, as on the README's road
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PITBOARD_MACHINE": "studio-1"}
    launcher = os.path.join(root, "bin", "pitboard")

    def go(*argv, stdin="", script=None):
        return subprocess.run(["sh", script or launcher, *argv], input=stdin, env=env, capture_output=True, text=True, encoding="utf-8",
                              timeout=60, preexec_fn=lambda: os.umask(0))

    for n in (1, 2):
        r = go("setup", "--minimal", "--apply")
        assert r.returncode == 0 and "refused" not in r.stdout + r.stderr, (n, r.stdout, r.stderr)
    pb = home / ".pitboard"
    hook_in = json.dumps({"session_id": "s1", "cwd": str(tmp_path), "transcript_path": "", "source": "startup",
                          "prompt": "go on"})
    assert go("hook", "session-start", stdin=hook_in).returncode == 0
    r = go("add", "--lane", "umask", "--title", "Umask?", "--suggested", "yes")
    assert r.returncode == 0, r.stderr
    for ev in ("user-prompt-submit", "stop"):
        assert go("hook", ev, stdin=hook_in).returncode == 0
    subprocess.run([str(pb / "statusline.sh")], input=json.dumps({"session_id": "s1", "cwd": str(tmp_path)}), env=env,
                   capture_output=True, text=True, encoding="utf-8", timeout=60, preexec_fn=lambda: os.umask(0))
    made = [p for p in home.rglob("*") if p != home / ".claude"]
    assert len(made) > 15 and (pb / "state").is_dir() and any((pb / "state").glob("*.activity"))
    loose = sorted(f"{stat.S_IMODE(p.lstat().st_mode):o} {p.relative_to(home)}" for p in made
                   if stat.S_IMODE(p.lstat().st_mode) & 0o022)
    assert loose == []
    modes.chmod_folders(pb, 0o777)                               # what an older start under umask 000 left
    r = go("setup", "--minimal", "--apply")
    assert r.returncode == 0 and "refused" not in r.stdout + r.stderr, (r.stdout, r.stderr)


def test_G2_a_private_file_is_opened_new_never_written_into_a_temp_file_left_before(world, monkeypatch):
    """P41 (the family's rule 28): a temp file an earlier run left (here 666, under both names Pit Board has used) is
    never written into: before, the lane map came out 666 that way and the settings file was written and then
    narrowed to 600. A backup is opened new at 600 (P347) and never over an earlier backup."""
    from pitboard import leave, store
    home, pb = world
    pb.mkdir(mode=0o700)
    target = pb / "lanes.json"
    for leftover in (f"{target}.tmp", f"{target}.{os.getpid()}.tmp"):
        with open(leftover, "w") as f:
            f.write("old")
        os.chmod(leftover, 0o666)
    store.write_json_atomic(str(target), {"a": 1})
    assert json.loads(target.read_text()) == {"a": 1}             # its mode: the sibling test below (P267)
    assert not os.path.exists(f"{target}.{os.getpid()}.tmp")
    with pytest.raises(FileExistsError):                          # write_new never writes over a file that is there
        leave.write_new(str(target), b"x", 0o600)
    assert json.loads(target.read_text()) == {"a": 1}
    p = settings(home, {"model": "x"}) and home / ".claude" / "settings.json"
    left = home / ".claude" / f"settings.json.{os.getpid()}.tmp"
    left.write_text("old")
    code, _, _ = run("setup", "--minimal", "--apply")
    assert code == 0 and "statusLine" in settings(home) and not left.exists()
    baks = sorted((home / ".claude").glob("settings.json.bak-*"))
    assert len(baks) == 1 and json.loads(baks[0].read_text()) == {"model": "x"}
    earlier, stamp = baks[0].read_bytes(), baks[0].name.split(".bak-")[1]
    monkeypatch.setattr(S, "_stamp", lambda: stamp)              # a second write in the same second
    S.apply([S.Item("again", str(p), "set", b"{}\n", 0o600)])
    assert baks[0].read_bytes() == earlier                       # an earlier backup is never written over
    assert (home / ".claude" / f"settings.json.bak-{stamp}-2").exists()


@NOT_ON_WINDOWS_MODE
def test_G2_a_private_file_is_opened_new_never_written_into_a_temp_file_left_before_mode(world):
    """The mode half of the test above: a file of Pit Board's own written where an earlier run left a temp file of
    mode 666, under either name, is 600, never the leftover's 666; the settings file keeps its own mode and its backup
    is 600."""
    from pitboard import store
    home, pb = world
    pb.mkdir(mode=0o700)
    target = pb / "lanes.json"
    for leftover in (f"{target}.tmp", f"{target}.{os.getpid()}.tmp"):
        with open(leftover, "w") as f:
            f.write("old")
        os.chmod(leftover, 0o666)
    store.write_json_atomic(str(target), {"a": 1})
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
    p = settings(home, {"model": "x"}) and home / ".claude" / "settings.json"
    os.chmod(p, 0o664)
    left = home / ".claude" / f"settings.json.{os.getpid()}.tmp"
    left.write_text("old"); os.chmod(left, 0o666)
    code, _, _ = run("setup", "--minimal", "--apply")
    assert code == 0 and stat.S_IMODE(p.stat().st_mode) == 0o664 and not left.exists()   # P26: its own mode, not
                                                                                          # the leftover's 666
    baks = sorted((home / ".claude").glob("settings.json.bak-*"))
    assert [stat.S_IMODE(b.stat().st_mode) for b in baks] == [0o600] and json.loads(baks[0].read_text()) == {"model": "x"}


@pytest.fixture
def short_tmp():
    """A short folder, so a plan line with a path is not cut at the CLI's width (pytest's own paths are long)."""
    import tempfile
    d = tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP)
    yield __import__("pathlib").Path(d)
    modes.chmod_folders(d, 0o700)                                # P79: real folders only, never through a link
    shutil.rmtree(d)


@NOT_ON_WINDOWS_MODE
def test_G2_setup_closes_its_own_and_names_the_folders_on_the_way(short_tmp):
    """P41 (the family's rule 28, a file is only as closed as the folders above it): a home as 0.1.2 left it under
    umask 000 (bin/ and pitboard/ 777, an activity file 666). The plan says it would close them and changes nothing;
    --apply closes them. ~/.claude above the settings file, and the folder above a home that is not the default, are
    the person's: named with the one command when another account can reach and write them, never changed, and
    `pitboard version` says it again while it stays open. Nothing of the person's changes."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home = short_tmp / "home"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    (claude / "mine.txt").write_text("mine")
    listed_for_the_account(claude)                               # P63 (c): Pit Board installed, as on the README's road
    os.chmod(claude / "mine.txt", 0o666)
    os.chmod(claude, 0o777)                                      # any account can write it...
    os.chmod(home, 0o755)
    os.chmod(short_tmp, 0o755)                                   # ...and reach it
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PITBOARD_MACHINE": "studio-1"}

    def go(*argv, **extra):
        return subprocess.run(["sh", os.path.join(root, "bin", "pitboard"), *argv], env={**env, **extra},
                              capture_output=True, text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)

    assert go("setup", "--minimal", "--apply").returncode == 0
    pb = home / ".pitboard"
    (pb / "state").mkdir(exist_ok=True)
    (pb / "state" / "s1.activity").write_text("idle 2026-11-24T00:00:00Z\n")
    for rel, m in (("bin", 0o777), ("pitboard", 0o777), ("state/s1.activity", 0o666)):
        os.chmod(pb / rel, m)                                    # what 0.1.2 left under umask 000

    def modes():
        return {str(p.relative_to(home)): stat.S_IMODE(p.lstat().st_mode) for p in [home] + list(home.rglob("*"))}

    before = modes()
    r = go("setup", "--minimal")
    assert r.returncode == 0 and modes() == before, r.stdout
    out = r.stdout
    assert "would close: group and other write taken off" in out
    assert "bin (777)" in out and "pitboard (777)" in out and "state/s1.activity (666)" in out
    assert "a folder on the way, not Pit Board's: " + str(claude) in out
    assert "777: any account can reach and write it; setup does not change it" in out and f"chmod go-w {claude}" in out
    r = go("setup", "--minimal", "--apply")
    assert r.returncode == 0 and "closed: group and other write taken off" in r.stdout, r.stdout
    after = modes()
    assert [k for k, m in after.items() if k.startswith(".pitboard") and m & 0o022] == []
    assert after[".claude"] == 0o777 and after[".claude/mine.txt"] == 0o666     # the person's: never changed
    assert after["."] == before["."]
    v = go("version").stdout.splitlines()
    at = v.index(f"open to other accounts: {claude} (777)")
    assert v[at + 1:at + 3] == ["  any account can reach and write it", f"  to close it: chmod go-w {claude}"]
    assert v[-1].startswith("status line runs")                           # P15: still the last line
    os.chmod(claude, 0o755)
    shared = short_tmp / "shared"
    shared.mkdir(mode=0o700)
    os.chmod(shared, 0o777)
    r = go("setup", "--minimal", PITBOARD_HOME=str(shared / "pb"))
    assert r.returncode == 0 and f"a folder on the way, not Pit Board's: {shared}" in r.stdout, r.stdout
    assert f"{claude}" not in r.stdout.split("a folder on the way")[-1]  # closed now: not named
    assert stat.S_IMODE(shared.stat().st_mode) == 0o777


@NOT_ON_WINDOWS_OWNER
def test_G2_a_folder_of_the_persons_is_named_only_when_another_account_can_reach_and_write_it(short_tmp, monkeypatch):
    """P41, the family's rule 28 (WHEN A PERSON'S FOLDER IS NAMED): a 775 folder in the person's own group with
    nobody else in it is the ordinary state on a Linux desktop and is not named; with a second member it is named
    when every folder above lets that member pass, and not when the home above is 700; a membership that cannot be
    read is said so."""
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    os.chmod(short_tmp, 0o755)                                   # every folder above lets any account pass
    settings_path = str(claude / "settings.json")
    os.chmod(claude, 0o775)
    os.chmod(home, 0o755)
    gid = claude.stat().st_gid
    monkeypatch.setattr(S, "_other_members", lambda g, owner: set())
    assert str(claude) not in {w for w, _, _, _ in S.way_open(str(pb), settings_path)}     # a group of one
    monkeypatch.setattr(S, "_other_members", lambda g, owner: {4242} if g == gid else set())
    monkeypatch.setattr(S, "_groups", lambda uid: {gid})
    named = {w: why for w, _, why, _ in S.way_open(str(pb), settings_path)}
    assert named.get(str(claude)) == "account 4242 of its group can reach and write it"
    os.chmod(home, 0o700)                                        # a home at 700 keeps everyone out
    assert str(claude) not in {w for w, _, _, _ in S.way_open(str(pb), settings_path)}
    os.chmod(home, 0o755)
    monkeypatch.setattr(S, "_other_members", lambda g, owner: None)
    named = {w: why for w, _, why, _ in S.way_open(str(pb), settings_path)}
    assert named.get(str(claude)) == "its group's members could not be read"


@NOT_ON_WINDOWS_OWNER
def test_G2_an_account_is_its_number_not_its_name(short_tmp, monkeypatch):
    """The family's rule 28 (AN ACCOUNT IS ITS NUMBER, NOT ITS NAME): a second name with the person's own user number,
    in the folder's group, is the person, not another account: a group-writable folder under a passable home is not
    named. Seen on a fleet machine: two names with one user number, one primary group, one home."""
    import grp
    import pwd
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    os.chmod(short_tmp, 0o755)
    os.chmod(home, 0o755)
    os.chmod(claude, 0o775)
    me, gid = os.getuid(), claude.stat().st_gid
    Pw = type("Pw", (), {})
    def pw(name, uid, g):
        e = Pw(); e.pw_name, e.pw_uid, e.pw_gid = name, uid, g; return e
    people = [pw("person", me, gid), pw("person-alias", me, gid)]
    monkeypatch.setattr(pwd, "getpwall", lambda: people)
    monkeypatch.setattr(pwd, "getpwnam", lambda n: next(p for p in people if p.pw_name == n))
    monkeypatch.setattr(grp, "getgrgid", lambda g: type("G", (), {"gr_mem": ["person-alias"], "gr_name": "person"})())
    settings_path = str(claude / "settings.json")
    assert S._other_members(gid, me) == set()
    assert str(claude) not in {w for w, _, _, _ in S.way_open(str(pb), settings_path)}
    people.append(pw("someone-else", me + 1, gid))                # control: a second NUMBER in the group is named
    monkeypatch.setattr(S, "_groups", lambda uid: {gid})
    assert str(claude) in {w for w, _, _, _ in S.way_open(str(pb), settings_path)}


@NOT_ON_WINDOWS_OWNER
def test_G2_a_folder_another_account_owns_on_the_way_is_named_with_no_command(short_tmp, monkeypatch):
    """P42 (the family's rule 28): a folder on the way that another account (not root) owns and can reach is named
    with who owns it and that only an administrator can hand it back, and with no chmod: the person cannot change it.
    Here the person is made a different number than the one that owns the folders."""
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    for d in (short_tmp, home, claude):
        os.chmod(d, 0o755)
    owner = os.getuid()
    monkeypatch.setattr(S.os, "getuid", lambda: owner + 1)        # the person runs as another number
    out = S.way_open(str(pb), str(claude / "settings.json"))
    named = {w: (why, fix) for w, _, why, fix in out}
    who = S._name(owner)
    for d in (claude, home, short_tmp):
        assert named[str(d)] == (f"owned by account {who}; only an administrator can hand it back", None), named
    assert "/" not in named and "/tmp" not in named                     # root's: never named
    items = S.closing_items(str(pb), str(claude / "settings.json"))
    text = S.describe(items)
    assert "chmod" not in text and "only an administrator can hand it back" in text
    assert "access lists (ACLs) are not read" in text


@NOT_ON_WINDOWS_OWNER
def test_G2_a_folder_root_owns_that_another_account_can_write_is_named_as_roots_with_no_command(short_tmp, monkeypatch):
    """P42 (the family's rule 28, 12:03 AM ET clause): a folder on the way that is root's and that another account can
    write never falls into the person's branch: its line names root as the owner and gives no command. A sticky
    folder (as /tmp) is not named: no other account can remove or replace what the person owns in it."""
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    for d in (short_tmp, home):
        os.chmod(d, 0o755)
    os.chmod(claude, 0o777)
    real = os.lstat

    def as_roots(p, *a, **k):
        st = real(p, *a, **k)
        if os.path.abspath(p) == str(claude):
            t = list(st)
            t[4] = 0                                             # st_uid: root
            return os.stat_result(t)
        return st
    monkeypatch.setattr(S.os, "lstat", as_roots)
    named = {w: (why, fix) for w, _, why, fix in S.way_open(str(pb), str(claude / "settings.json"))}
    assert named[str(claude)] == ("owned by root, and any account can reach and write it; only an administrator can "
                                  "close it", None)
    assert "chmod" not in S.describe(S.closing_items(str(pb), str(claude / "settings.json")))
    os.chmod(claude, 0o1777)
    assert str(claude) not in {w for w, _, _, _ in S.way_open(str(pb), str(claude / "settings.json"))}


@NOT_ON_WINDOWS_OWNER
def test_G2_an_account_with_the_macs_nobody_group_number_is_read_never_a_traceback(short_tmp, monkeypatch):
    """P44 (the family's rule 28, read on two Macs 2026-11-24): accounts there carry group 4294967294 ("nobody", -2
    without its sign) and Apple's Python 3.9 raises OverflowError from os.getgrouplist on it, while the signed number
    answers. The walk asks again signed; an account whose groups still cannot be read is said so, and the walk goes
    on. os.getgrouplist is stood in, as the Mac answers."""
    import pwd
    calls = []

    def mac_getgrouplist(name, gid):
        calls.append(gid)
        if gid > 2 ** 31 - 1:
            raise OverflowError("signed integer is greater than maximum")
        return [gid, 12]
    monkeypatch.setattr(S.os, "getgrouplist", mac_getgrouplist)
    e = type("Pw", (), {"pw_name": "macuser", "pw_uid": 501, "pw_gid": 4294967294})()
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: e)
    assert S._groups(501) == {4294967294, 12} and calls == [4294967294, -2]
    monkeypatch.setattr(S.os, "getgrouplist", lambda n, g: (_ for _ in ()).throw(OverflowError("no")))
    assert S._groups(501) is None                                # unreadable: None, never a traceback
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    for d in (short_tmp, home):
        os.chmod(d, 0o755)
    os.chmod(claude, 0o775)
    monkeypatch.setattr(S, "_other_members", lambda g, owner: {501})
    named = {w: why for w, _, why, _ in S.way_open(str(pb), str(claude / "settings.json"))}
    assert named[str(claude)] == "the groups of account macuser in its group could not be read"


@NOT_ON_WINDOWS_OWNER
def test_G2_root_in_the_folders_group_is_never_another_account(short_tmp, monkeypatch):
    """P45 (seen on a real Mac, 2026-11-24): a new folder under /tmp takes the group wheel, whose other member is root,
    and the walk named it "account root of its group can reach and write it". Root (number 0) is the administrator,
    who can write anything: never "another account". A second member that is not root is still named."""
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    claude.mkdir(parents=True)
    for d in (short_tmp, home):
        os.chmod(d, 0o755)
    os.chmod(claude, 0o775)
    gid = claude.stat().st_gid
    import grp
    import pwd
    root = type("Pw", (), {"pw_name": "root", "pw_uid": 0, "pw_gid": 0})()
    monkeypatch.setattr(pwd, "getpwall", lambda: [root])
    monkeypatch.setattr(pwd, "getpwnam", lambda n: root)
    monkeypatch.setattr(grp, "getgrgid", lambda g: type("G", (), {"gr_mem": ["root"]})())
    monkeypatch.setattr(S, "_groups", lambda uid: {gid})
    assert S._other_members(gid, os.getuid()) == set()
    assert str(claude) not in {w for w, _, _, _ in S.way_open(str(pb), str(claude / "settings.json"))}
    other = type("Pw", (), {"pw_name": "other", "pw_uid": os.getuid() + 1, "pw_gid": gid})()
    monkeypatch.setattr(pwd, "getpwall", lambda: [root, other])
    assert str(claude) in {w for w, _, _, _ in S.way_open(str(pb), str(claude / "settings.json"))}


@NOT_ON_WINDOWS_MODE
def test_G2_the_walk_covers_what_decides_what_runs(short_tmp, monkeypatch):
    """P47 (the family's rule 28, WHAT RUNS INCLUDES WHAT DECIDES WHAT RUNS): the hooks run from the installed version
    folder in Claude Code's plugin cache, and the settings file's status line entry names what runs. Both, with every
    folder from the person's home folder down to them, are walked: a cache folder or a file there that another
    account can write is named (never changed), as is a settings file another account can write. A registry that
    cannot be read is said so."""
    home, pb = short_tmp / "home", short_tmp / "pb"
    claude = home / ".claude"
    ver = claude / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.3"
    (ver / "bin").mkdir(parents=True)
    (ver / "hooks").mkdir()
    (ver / "bin" / "pitboard").write_text("#!/bin/sh\n")
    reg = claude / "plugins" / "installed_plugins.json"
    reg.write_text(json.dumps({"plugins": {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "version": "0.1.3", "installPath": str(ver)}]}}))
    settings_file = claude / "settings.json"
    settings_file.write_text("{}")
    os.chmod(short_tmp, 0o755)
    modes.chmod_folders(home, 0o755)                             # P79: real folders only, never through a link
    for f in (reg, settings_file, ver / "bin" / "pitboard"):
        os.chmod(f, 0o644)
    monkeypatch.setenv("HOME", str(home))
    assert S.way_open(str(home / ".pitboard"), str(settings_file)) == []             # all closed: nothing named
    os.chmod(ver / "hooks", 0o777)
    os.chmod(ver / "bin" / "pitboard", 0o666)
    os.chmod(settings_file, 0o666)
    named = {w: (why, fix) for w, _, why, fix in S.way_open(str(home / ".pitboard"), str(settings_file))}
    assert set(named) == {str(ver / "hooks"), str(ver / "bin" / "pitboard"), str(settings_file)}, named
    assert named[str(ver / "hooks")] == ("any account can reach and write it", f"chmod go-w {ver / 'hooks'}")
    text = S.describe(S.closing_items(str(home / ".pitboard"), str(settings_file)))
    assert f"a file that decides what runs, not Pit Board's: {settings_file}\n" in text
    assert f"a folder on the way, not Pit Board's: {ver / 'hooks'}\n" in text
    os.chmod(home, 0o700)                                                             # a 700 home keeps everyone out
    assert S.way_open(str(home / ".pitboard"), str(settings_file)) == []
    os.chmod(home, 0o755)
    give_back = unreadable(reg)
    try:
        out = S.way_open(str(home / ".pitboard"), str(settings_file))
    finally:
        give_back()
    assert out[0][2] == ("Claude Code's plugin registry could not be read, so the installed copy's folders were not "
                         "walked") and out[0][3] is None


def the_readmes_setup_lines_run(short_tmp):
    """The README's setup lines for the user road, each run exactly as printed in a home of its own. Gives the home and
    the runner of a line as a session's bash runs it."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    home = short_tmp / "home"
    home.mkdir()
    os.chmod(short_tmp, 0o755)
    bindir = os.path.join(root, "bin")                            # `pitboard` on the PATH, as a session has it
    env = {"HOME": str(home), "PATH": f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}", "PITBOARD_MACHINE": "studio-1"}
    reg = home / ".claude" / "plugins" / "installed_plugins.json"   # the install, as Claude Code records it
    reg.parent.mkdir(parents=True)
    reg.write_text(json.dumps({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "version": __version__, "installPath": root}]}}))

    def sh(line):
        return subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(env), capture_output=True, text=True, encoding="utf-8", timeout=60,
                              stdin=subprocess.DEVNULL, cwd=str(home))

    readme = open(os.path.join(root, "README.md"), encoding="utf-8").read()
    lines = [m for m in re.findall(r"`(pitboard setup[^`]*)`", readme) if "--folder" not in m]
    assert lines == ["pitboard setup --minimal", "pitboard setup --minimal --apply"], lines
    for line in lines:
        r = sh(line)
        assert r.returncode == 0 and "has setup --minimal only" not in r.stdout + r.stderr, (line, r.stdout, r.stderr)
    assert (home / ".pitboard" / "bin" / "pitboard").exists()
    return home, sh


def test_G18_1_every_setup_line_pit_board_prints_runs_as_printed(short_tmp):
    """P49 (the family's rule 7, seen running the v0.1.2 tag on a real Mac 2026-11-24): the README said `pitboard setup`
    and `pitboard setup --apply`, and setup refuses both (exit 2, "this release has setup --minimal only"); `pitboard
    version` said "run pitboard setup --apply to close". Every setup line the README prints for the user road runs
    exactly as printed and does what it says. The line `version` prints to close an entry by its mode is the sibling
    test below (P267)."""
    the_readmes_setup_lines_run(short_tmp)


@NOT_ON_WINDOWS_MODE
def test_G18_1_every_setup_line_pit_board_prints_runs_as_printed_mode(short_tmp):
    """The line `version` prints for an entry of Pit Board's own that its mode leaves open runs exactly as printed and
    closes it."""
    home, sh = the_readmes_setup_lines_run(short_tmp)
    os.chmod(home / ".pitboard" / "pitboard", 0o777)              # what 0.1.2 left under umask 000
    v = sh("pitboard version").stdout.splitlines()
    at = v.index("Pit Board's own, group or everyone may write by mode: 1")    # P113: inside a home of mode 700
    assert v[at + 2] == "  to close them: ~/.pitboard/bin/pitboard setup --minimal --apply", v
    r = sh(v[at + 2].split(": ", 1)[1])                                     # run exactly as printed
    assert r.returncode == 0, r.stdout + r.stderr
    assert stat.S_IMODE(os.stat(home / ".pitboard" / "pitboard").st_mode) & 0o022 == 0
    assert not [ln for ln in sh("pitboard version").stdout.splitlines() if ln.startswith("Pit Board's own")]


@pytest.mark.parametrize("tail", ["", "\n", "\n\n"])
def test_G10_5_P53_the_wrapper_hands_on_the_same_bytes(world, tail):
    """P53 (seen on a real Mac: 163 bytes in, 162 to the person's script): the wrapper hands the person's own status
    line command exactly the bytes Claude Code gave it, trailing newlines included."""
    home, pb = world
    count = "python3 -I -c 'import sys; print(len(sys.stdin.buffer.read()), end=\"\")'"
    # Git Bash runs the person's own command there; this run's Python by its path
    if os.name == "nt":
        count = shlex.quote(sys.executable.replace("\\", "/")) + count[len("python3"):]
    settings(home, {"statusLine": {"type": "command", "command": count}})
    run("setup", "--minimal", "--apply")
    given = json.dumps({"session_id": "s-bytes", "cwd": str(home), "model": {"display_name": "Opus"}}) + tail
    out = subprocess.run(status_line(pb), input=given.encode(), capture_output=True,
                         env=dict(os.environ, HOME=str(home)), timeout=30).stdout.decode()
    assert out.rsplit(" · ", 1)[-1] == str(len(given.encode())), (out, len(given.encode()))


def test_G18_1_P68_nothing_setup_writes_names_the_plugin_cache_version_folder(tmp_path):
    """P68 (the family's rule 29 (a)): Claude Code removes a replaced version folder of its plugin cache 14 days
    after the update, so nothing Pit Board writes or prints may name one. A copy of the plugin sits in a made-up
    <home>/.claude/plugins/cache/thewindstorm/windstorm-pit-board/<version>/ folder, recorded in Claude Code's list
    as a real install is, and everything runs from there as a session runs it: `setup --minimal --apply` twice in a
    row, `setup --folder DIR --apply`, a SessionStart hook line exactly as hooks.json holds it, `pitboard add` and
    the status line. Then every byte of every file in the home and the folder (all but Claude Code's own cache and
    list) and every printed line are read for the version folder, the plugin's cache folder and "plugins/cache", and
    (rule 29 (f)) for the real path of the Python running the suite and the folders other updaters own. On Windows
    two things differ, both by design: setup for one folder is refused to a real run, so that leg is not run there,
    and the wrapper names the Python that ran setup by its full path, so that path is not looked for."""
    home, proj, own = tmp_path / "home", tmp_path / "proj", tmp_path / "own"
    claude = home / ".claude"
    plug = claude / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board"
    ver = plug / __version__
    shutil.copytree(ROOT, ver, ignore=shutil.ignore_patterns(".git", "tests", "__pycache__", "report.xml"))
    reg = claude / "plugins" / "installed_plugins.json"
    reg.write_text(json.dumps({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "version": __version__, "installPath": str(ver)}]}}))
    (claude / "settings.json").write_text("{}")
    proj.mkdir()
    own.mkdir()
    stand_in_claude(own, f"#!{sys.executable} -I\n" + LIST + "as_claude_code_does()\n")   # `claude plugin
    # install` for the folder mode; P56: it puts its row in the list (left out of the read below), as Claude Code does
    env = {"HOME": str(home), "CLAUDE_PLUGIN_ROOT": str(ver), "PITBOARD_MACHINE": "studio-1",
           "PATH": os.pathsep.join([str(ver / "bin"), str(own), NO_CLAUDE_PATH])}
    printed = []

    def sh(argv, cwd=home, given=None, **more):
        # the sh launcher: on Windows by Git Bash
        argv, e = (as_agent(argv, dict(env, **more)) if argv[0] == pb
                   else (argv, with_python(scratch_env(dict(env, **more)))))
        r = subprocess.run(argv, env=e, cwd=str(cwd), input=given, capture_output=True, text=True, encoding="utf-8",
                           timeout=60)
        printed.append(r.stdout + r.stderr)
        assert r.returncode == 0, (argv, r.stdout, r.stderr)
        return r.stdout

    pb = str(ver / "bin" / "pitboard")
    sh([pb, "setup", "--minimal"])                                 # P378: the plan before there is a home, too
    sh([pb, "setup", "--minimal", "--apply"])
    sh([pb, "setup", "--minimal", "--apply"])
    if os.name != "nt":
        sh([pb, "setup", "--folder", str(proj), "--apply"])
    hook = json.loads((ver / "hooks" / "hooks.json").read_text())["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    event = {"session_id": "s-p68", "cwd": str(proj), "hook_event_name": "SessionStart", "source": "startup"}
    sh([claude_code_shell("bash"), "-c", hook], cwd=proj, given=json.dumps(event))
    sh([pb, "add", "--title", "Pick a name", "--suggested", "api"], cwd=proj, PITBOARD_LANE="api")
    sh(status_line(home / ".pitboard"), cwd=proj,
       given=json.dumps({"session_id": "s-p68", "cwd": str(proj), "session_name": "api"}))

    needles = {str(ver), os.path.realpath(ver), str(plug), os.path.realpath(plug), "plugins/cache",
               # rule 29 (f): no stored program under a folder another updater owns; python3 is named, never resolved
               "/Cellar/", "/.pyenv/", "/mise/", "/miniconda", "/anaconda", "Xcode.app", "/claude/versions/"}
    if os.name == "nt":                                            # a path as Windows, JSON and a shell each write it
        needles |= {x.replace("/", "\\") for x in needles}
        needles |= {x.replace("\\", form) for x in needles for form in ("/", "\\\\")}
    else:
        needles.add(os.path.realpath(sys.executable))
    hits, read = [], set()
    for top in (home, proj):
        for d, dirs, files in os.walk(top):
            dirs[:] = [n for n in dirs if os.path.join(d, n) != str(claude / "plugins" / "cache")]
            for n in files:
                p = os.path.join(d, n)
                if p == str(reg):
                    continue
                if os.path.islink(p):                              # a link is read for where it points
                    data = os.readlink(p).encode()
                else:
                    with open(p, "rb") as f:
                        data = f.read()
                read.add(os.path.relpath(p, tmp_path))
                hits += [(os.path.relpath(p, tmp_path), x) for x in needles if x.encode() in data]
    hits += [("printed", x) for x in needles for text in printed if x in text]
    assert hits == [], hits
    folders = () if os.name == "nt" else ("proj/.claude/settings.local.json", "proj/.claude/pitboard-folder.json")
    wrappers = [f"home/.pitboard/{os.path.basename(x)}" for x in status_line(home) + [leave.wrapper_name()]]
    for must in ("home/.claude/settings.json", *folders, *wrappers, "home/.pitboard/setup-record.json",
                 "home/.pitboard/config.json", "home/.pitboard/lanes.json", "home/.pitboard/bin/pitboard"):
        assert must.replace("/", os.sep) in read, (must, sorted(read))
    for event_hooks in json.loads((ver / "hooks" / "hooks.json").read_text())["hooks"].values():
        for h in event_hooks[0]["hooks"]:                          # Claude Code names the folder at each run
            assert sh_of(h["command"]).startswith(
                'export PYTHON_MANAGER_AUTOMATIC_INSTALL=0; R="${CLAUDE_PLUGIN_ROOT}"; '), h["command"]                                       # P260: the variable first, then the folder
