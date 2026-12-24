"""G21.4: the launcher picks the version folder; every step in the plan's order."""
import ast
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, as_agent
from pitboard import launch as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH = os.path.join(ROOT, "pitboard", "launch.py")
LEAVE = os.path.join(ROOT, "pitboard", "leave.py")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A fake HOME with ~/.claude and $PITBOARD_HOME."""
    home = tmp_path / "home"
    claude = home / ".claude"
    pb = tmp_path / "pb"
    (claude / "plugins" / "cache").mkdir(parents=True)
    (pb / "update").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.delenv("PITBOARD_SELF_UPDATE", raising=False)

    class W:
        pass
    w = W()
    w.home, w.claude, w.pb, w.tmp = home, claude, pb, tmp_path
    w.installed = []

    def version(v, market="thewindstorm", orphaned=False, runnable=True):
        f = claude / "plugins" / "cache" / market / L.PLUGIN / v
        (f / "pitboard").mkdir(parents=True)
        (f / "pitboard" / "__init__.py").write_text("")
        if runnable:
            (f / "pitboard" / "cli.py").write_text(
                "import sys\ndef main():\n    print('ran %s', sys.argv[1:])\n    return 0\n" % v)
        if orphaned:
            (f / ".orphaned_at").write_text("1")
        return str(f)

    def install(path, v, scope="user", market="thewindstorm"):
        w.installed.append((f"{L.PLUGIN}@{market}", {"scope": scope, "installPath": path, "version": v}))
        plugins = {}
        for k, e in w.installed:
            plugins.setdefault(k, []).append(e)
        (claude / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": plugins}))

    def lines(name, *vs):
        (pb / "update" / name).write_text("".join(v + "\n" for v in vs))

    w.version, w.install, w.lines = version, install, lines
    return w


def pick(w, own=None):
    return L.choose(home=str(w.pb), claude_dir=str(w.claude), own_root=own)


def test_G21_4_step1_pin_wins_unless_bad_or_missing(world):
    a, b = world.version("0.1.0"), world.version("0.2.0")
    world.install(b, "0.2.0")
    world.lines("good-versions", "0.1.0", "0.2.0")
    world.lines("pin", "0.1.0")
    assert pick(world) == (a, 1)
    world.lines("bad-versions", "0.1.0")
    assert pick(world) == (b, 3)
    world.lines("pin", "9.9.9")
    assert pick(world) == (b, 3)


def test_G21_4_step2_self_update_off_runs_the_install(world, monkeypatch):
    world.version("0.3.0")
    old = world.version("0.1.0")
    world.install(old, "0.1.0")
    world.lines("good-versions", "0.3.0")
    world.lines("bad-versions", "0.1.0")
    (world.pb / "config.json").write_text(json.dumps({"self_update": False}))
    assert pick(world) == (old, 2)          # G21.12: whatever its version
    monkeypatch.setenv("PITBOARD_SELF_UPDATE", "1")
    assert pick(world)[1] == 4
    monkeypatch.setenv("PITBOARD_SELF_UPDATE", "0")
    assert pick(world) == (old, 2)


def test_G21_4_step3_install_if_good_user_scope_first(world):
    proj, user = world.version("0.2.0", market="other"), world.version("0.2.1")
    world.install(proj, "0.2.0", scope="project", market="other")
    world.install(user, "0.2.1")
    world.lines("good-versions", "0.2.0", "0.2.1")
    assert pick(world) == (user, 3)


def test_G21_4_step4_highest_good_cached_not_orphaned(world):
    world.version("0.9.0")                                   # not good yet
    world.version("0.4.0", orphaned=True)
    world.version("0.3.0", runnable=False)
    two, ten = world.version("0.2.0"), world.version("0.10.0")
    world.lines("good-versions", "0.2.0", "0.3.0", "0.4.0", "0.10.0")
    assert pick(world) == (ten, 4)                           # 0.10.0 > 0.2.0 (numbers, not text)
    world.lines("bad-versions", "0.10.0")
    assert pick(world) == (two, 4)


def test_G21_4_step5_own_folder_before_unchecked_install(world):
    inst = world.version("0.2.0")
    world.install(inst, "0.2.0")
    own = world.version("0.1.0", market="dev")
    assert pick(world, own=own) == (own, 5)
    assert pick(world, own=str(world.pb)) == (inst, 6)       # the stable copy has no cli.py beside it


def test_G21_4_step6_and_7(world):
    assert pick(world) == (None, 7)
    inst = world.version("0.2.0")
    world.install(inst, "0.2.0")
    assert pick(world) == (inst, 6)
    world.lines("bad-versions", "0.2.0")
    assert pick(world) == (None, 7)


def test_G21_4_step6_runs_the_highest_install_not_the_first(world):
    """P8: folders with different versions; installed_plugins.json lists the oldest first."""
    old, new = world.version("0.1.0"), world.version("0.1.1")
    world.install(old, "0.1.0", scope="local")
    world.install(new, "0.1.1", scope="local")
    assert pick(world) == (new, 6)
    world.install(old, "0.1.0")                              # a user-scope install of the older one too
    assert pick(world) == (new, 6)
    world.lines("bad-versions", "0.1.1")
    assert pick(world) == (old, 6)


def test_G21_4_step6_an_install_with_no_version_comes_last(world):
    odd, new = world.version("0.0.9"), world.version("0.1.1")
    world.install(odd, "", scope="local")
    world.install(new, "0.1.1", scope="local")
    assert pick(world) == (new, 6)
    shutil.rmtree(os.path.join(new, "pitboard"))
    assert pick(world) == (odd, 6)


def test_G21_4_launcher_runs_the_newest_install_before_any_self_check(world):
    """P8 as seen: the status line wrapper calls the stable copy; no version is in good-versions yet."""
    stable = world.pb / "pitboard"
    stable.mkdir()
    shutil.copy(LAUNCH, stable / "launch.py")
    world.install(world.version("0.1.0"), "0.1.0", scope="local")
    world.install(world.version("0.1.1"), "0.1.1", scope="local")
    r = _run(world, str(stable / "launch.py"), "status")
    assert r.returncode == 0 and r.stdout.strip() == "ran 0.1.1 ['status']", r.stderr


def test_G21_4_broken_files_do_not_crash(world):
    (world.claude / "plugins" / "installed_plugins.json").write_text("{not json")
    (world.pb / "config.json").write_text("[1, 2]")
    assert pick(world) == (None, 7)


def _run(w, script, *args):
    env = dict(os.environ, HOME=str(w.home), PITBOARD_HOME=str(w.pb))
    return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=60)


def test_G21_4_stable_copy_runs_the_newest_good_version(world):
    """The stable copy is launch.py alone; it calls the chosen version's cli.main() with the arguments."""
    stable = world.pb / "pitboard"
    stable.mkdir()
    shutil.copy(LAUNCH, stable / "launch.py")
    world.version("0.1.0")
    world.version("0.2.0")
    world.lines("good-versions", "0.1.0", "0.2.0")
    r = _run(world, str(stable / "launch.py"), "board", "--plain")
    assert r.returncode == 0 and r.stdout.strip() == "ran 0.2.0 ['board', '--plain']", r.stderr


def test_G21_4_step7_message_and_hooks_exit_0(world):
    stable = world.pb / "pitboard"
    stable.mkdir()
    shutil.copy(LAUNCH, stable / "launch.py")
    shutil.copy(LEAVE, stable / "leave.py")                 # as setup leaves it: the words for no version are in it (P232)
    r = _run(world, str(stable / "launch.py"), "board")
    assert r.returncode == 1 and r.stderr == "pitboard: no installed version found\n" and r.stdout == ""
    r = _run(world, str(stable / "launch.py"), "hook", "stop")
    assert r.returncode == 0 and r.stderr == "" and r.stdout == ""


def test_G21_4_launcher_stays_tiny_and_imports_no_pit_board_code():
    with open(LAUNCH, encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    top = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            top |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            top.add(node.module.split(".")[0])
    assert top <= {"json", "os", "re", "sys", "time", "pitboard"}        # time: P19's log line when no folder runs
    # the only Pit Board import is the chosen version's cli, inside main()
    assert src.count("from pitboard import cli") == 1 and "from ." not in src
    # 200 until plan 1.29: the floor check (P16) and three answers (P19); P54: its start time; P64: the folder that
    # is gone and the key with no folder are said by the copy that runs alone (+21 lines); P23: a version folder that
    # could not be looked at is noted, and no other version starts (+25 lines); P63: setup's own words where nothing
    # is installed, with the two install lines (+7 lines); P134: a home's own copy names the home it sits in for
    # the call, and stops where its marker could not be looked at (+27 lines); P56: the names of the environment kept,
    # each with its reader, and the first act that keeps them (+32 lines); P195: the launcher writes paths itself
    # before cli or leave runs, so it carries its own copy of the stream rule, held the same as cli's and leave's by
    # P195's same-source test (+18 lines); P206: a line into a reader that already stopped still ends with its own
    # code, so the launcher wraps its two streams before the floor line, with the class leave.py carries, held the
    # same by P206's own test, and it takes only a reader that stopped, by errno's numbers (+76 lines), and a stream
    # closed before the run gets a writer on os.devnull (rule 55 (g), +6 lines).
    # P234 (2026-12-07, raised by the skill's owner's word): a read of the version's code refused at its import is
    # said with P19's words, so the import moved before the words and catches that refusal (+4 lines, 509 to 513;
    # the line 510 to 515, for P234 alone). The room was first to come from moving the "no installed version found"
    # words into leave.py; that could not hold: after uninstall the home's leave.py is gone, and the version folder
    # Claude Code keeps never runs its own (plan 1.28), so those words stay in the launcher. The cost, by
    # test_G21_4_the_launchers_compile_time_is_said_on_each_leg's measure: on the pilot machine (Python 3.12.3)
    # 2.44 to 2.49 ms of CPU; CI's Windows legs, 509 lines (run 47866880857) to 513 (run 47873105585): 3.12 to
    # 2.97 ms (Python 3.9.13), 3.28 to 4.38 ms (3.13.17). CI's machines are shared, so one run's number moves more
    # than four lines cost (Linux, same runs: 3.10 went 2.84 to 2.36 ms, 3.13 went 3.18 to 4.90 ms); the pilot's
    # alternating runs are the measure, CI's the size per system. The highest, 4.90 ms, is under 10% of the 50 ms.
    # P232 (2026-12-08, the skill's owner's word): the words of every road where no version runs moved into leave.py,
    # loaded only on that road; the launcher keeps one fixed line for a leave.py it cannot load, and the bare line
    # P234 named for a home with no copy at all (after uninstall). 514 lines before and after; the 515 is not spent.
    # Why 510 is the line (fixed 2026-12-06 by the skill's owner): the stable copy keeps no bytecode (P37), so every
    # hook call and every status line redraw compiles this file anew. On the pilot machine, a desktop Linux machine
    # with Python 3.12, that compile took about 7 microseconds of CPU per line (CPU time, median of 300: 3.44 ms at 499
    # lines), so 510 lines is about 3.5 ms, about 7% of Part 9's 50 ms target for the status segment. That share is
    # the pilot's, not everyone's: a slower laptop, or Python 3.9's slower compiler, pays more per line. On the
    # Windows test laptop: not yet timed (owed before 0.1.6's tag). Reaching the line means the next launcher code
    # either moves something out of the launcher into code that loads only when it is needed (cli, leave), or comes
    # with the skill's owner's word to raise the line, with the new compile time, measured the same way, and its new
    # share of the 50 ms in the same commit. The line never moves to follow the file.
    # +80 for the uninstall words where no leave.py loads (P247), by the maintainer's word, 2026-12-09: 515 to 600.
    # On the pilot machine (Python 3.12.3, one core, 60 alternating compiles each): 2.07 to 2.38 ms median, about 5%
    # of the 50 ms. The words run only where no version runs and no leave.py loads; never on the status line's road.
    # CI before (1203936, 514 lines) and after (594), runs 48205973676 and 48225592615, ms: Windows 3.13 2.50 to 4.84
    # (5.00 on the run before: it holds), 3.9 1.88 to 2.81; Linux 3.13 3.31 to 5.28, 3.10 2.36 to 2.64, 3.9 3.07 to
    # 4.06; Mac 3.13 3.13 to 4.10, 3.10 2.39 to 2.77, 3.9 3.01 to 3.58. Python 3.13 pays the most per line on every
    # system; the highest, 5.28 ms, is about 11% of the 50 ms.
    # +30 for setup's record on the road where no leave.py loads (P247, the false that called it the person's), by the
    # maintainer's word, 2026-12-09: 600 to 630. On the pilot machine (Python 3.12.3, one core, 60 alternating
    # compiles each, under load): 594 lines 2.32 ms, 627 lines 2.57 ms median, about 5% of the 50 ms. The Windows
    # legs' before and after: read from CI on the push (test below).
    # P252 (2026-12-09, the skill's owner's condition): the launcher's import check moved into load(), which version's
    # last line calls in a Python of its own; _copy_cmd moved to leave.py to keep the line: 625 to 629, the 630 not
    # spent. On the pilot machine (Python 3.12.3, one core, before and after alternating, two runs, under load):
    # compile 2.44 and 2.46 ms before, 2.42 and 2.43 ms after (CPU, median of 60); one status line call by the home's
    # launcher copy 58.5 and 60.7 ms before, 59.3 and 59.6 ms after (wall, median of 30). The Windows legs' before
    # and after: read from CI (this test's neighbour below, and the P252 test that says the status line's time).
    # CI's read of P252 (2026-12-09, 7e962f9 before, d9a7516 after; GitHub's shared runners, one run per leg). The
    # status line's time is one status line call by the home's launcher copy: a new `python -I launch.py status`
    # process, stdin {}, wall time from start to exit, median of 9, Python's own start-up within it. The compile is
    # launch.py's, CPU, as this test's neighbour below measures it. Before / after, ms:
    #   leg             status line      compile
    #   linux 3.9        86.2 /  69.6    3.54 / 2.79
    #   linux 3.10      101.1 /  72.0    4.40 / 2.86
    #   linux 3.13       93.6 /  80.1    4.78 / 3.96
    #   macos 3.9       137.0 / 151.7    5.39 / 4.70
    #   macos 3.10       94.0 / 117.5    2.84 / 3.48
    #   macos 3.13       98.2 / 113.2    3.14 / 3.77
    #   windows 3.9      75.6 / 134.1    2.19 / 3.75
    #   windows 3.13    121.2 / 113.9    4.38 / 4.53
    # The status line's road starts no child: launch.py runs no subprocess, and the child P252 adds starts only in
    # cli.py's version (_status_line). So these moves are the runners' noise, not P252's cost: they go both ways (the
    # three Linux legs lower, the three macOS legs higher, Windows 3.13 lower while 3.9 higher), each one median of 9
    # on a shared machine. They are a range per system, not a slowdown or a speed-up.
    # +20 for P263 (2026-12-12, the skill's owner's word): `uninstall --apply` where Pit Board is already off says so
    # and ends 0. The road is the one where no copy of Pit Board is left in the home, so no leave.py loads, and its
    # words stay in the launcher, as P234's and P247's did: 630 to 650. On the pilot machine (Python 3.12.3, one core,
    # 60 alternating compiles each, two runs, under load): 629 lines 2.41 and 2.39 ms, 647 lines 2.47 and 2.47 ms
    # median, about 5% of the 50 ms. The Windows legs' before and after: read from CI on the push (test below).
    # +4 for P310 alone (2026-12-15, the skill's owner's word): where the real path of the folder or the home cannot be
    # read, _nowhere's third answer (not known) takes the plain try, so the fixed line names no folder to take away:
    # 649 to 653, the line 650 to 654. On a Linux desktop (Python 3.12.3, one core, 400 alternating compiles each):
    # 649 lines 2.486 ms, 653 lines 2.504 ms median, about 5% of the 50 ms. The Windows legs' before and after: read
    # from CI on the push (test below).
    # +4 for P310 alone (2026-12-18, the skill's owner's word): _seat's compare of the copy's home with the default home
    # by real path takes a handler; not known means the copy acts for the home it sits in: 653 to 657, the line 654 to
    # 658. On a Linux desktop (Python 3.12.3, 400 alternating compiles each, under load): 653 lines 2.588 ms, 657 lines
    # 2.599 ms median, about 5% of the 50 ms. The Windows legs' before and after: read from CI on the push.
    # +5 for P325 alone (2026-12-18, the skill's owner's word): _off reads whether the home is there by os.lstat, so a
    # home that could not be read is never said off (only FileNotFoundError is not there): 657 to 662, the line 658 to
    # 663. On a Linux desktop (Python 3.12.3, 400 alternating compiles each, under load): 657 lines 2.465 ms, 662 lines
    # 2.472 ms median, about 5% of the 50 ms. The Windows legs' before and after: read from CI on the push.
    # +36 for P129 (2026-12-20, the skill's owner's word): a damaged leave.py in the home, before it began, is as not
    # there; after it began, one line and the installed version's own uninstall by its full path (three answers), and
    # 13; the file's own last line, which the home's sh launcher reads before it runs this file: 662 to 698, the line
    # 663 to 699. On a Linux desktop (Python 3.12.3, 400 alternating compiles each, under load 20 to 24): 662 lines
    # 2.563 ms, 698 lines 2.799 ms median, about 6% of the 50 ms. The home's sh launcher now also compiles its own
    # 63-line check before this file on every road through it, the status line's included: 0.382 ms more. The Windows
    # legs' before and after: read from CI on the push.
    # +7 for P344 (2026-12-22): an open session runs the version Claude Code's own list names, not what the mark on its
    # folder says: 698 to 705, the line 699 to 706. On a Linux desktop (Python 3.12.3, 400 alternating compiles each,
    # processor time, under load 24): 698 lines 2.61 ms, 705 lines 2.74 ms at best (medians 2.71 and 2.84), about 6% of
    # the 50 ms. The Windows legs' before and after: read from CI on the push.
    assert len(src.splitlines()) < 706


def test_G21_4_the_launchers_compile_time_is_said_on_each_leg():
    """P232, P234, P247: the launcher's line (630) is a compile cost, so each leg says what compiling the launcher costs
    there, as a warning in the run's log (the Windows legs among them: owed before 0.1.6's tag). The measure: CPU time
    of 100 compiles in a row, divided by 100, the median of 3 such runs. A run of 100 and not one compile at a time,
    because Windows' CPU clock moves in steps of about 15.6 ms, more than one compile takes."""
    import platform
    import statistics
    import time
    import warnings
    with open(L.__file__, encoding="utf-8") as f:
        src = f.read()
    per = []
    for _ in range(3):
        t = time.process_time()
        for _ in range(100):
            compile(src, L.__file__, "exec")
        per.append((time.process_time() - t) / 100)
    ms = statistics.median(per) * 1000
    warnings.warn(f"launch.py compile: {ms:.2f} ms of CPU at {len(src.splitlines())} lines "
                  f"(Python {platform.python_version()}, {sys.platform})")
    assert ms > 0


def test_G21_4_the_launcher_writes_no_bytecode_beside_the_code(tmp_path):
    """P37 (the family's rule 23): the version folder is Claude Code's. A command, a hook and the status line run
    through the launcher, as Claude Code and the person run them, leave no __pycache__ in it or in the home."""
    plug = tmp_path / "plug"
    for d in ("bin", "pitboard", "hooks"):
        shutil.copytree(os.path.join(ROOT, d), plug / d, ignore=shutil.ignore_patterns("__pycache__"))
    env = {"HOME": str(tmp_path / "home"), "PITBOARD_HOME": str(tmp_path / "pb"), "PATH": NO_CLAUDE_PATH}
    env.update({k: os.environ[k] for k in ("LD_PRELOAD", "SHIFT_SECONDS") if k in os.environ})
    (tmp_path / "home").mkdir()
    for argv, stdin in [(["version"], ""), (["hook", "session-start"], '{"session_id":"s1","source":"startup"}'),
                        (["status"], '{"session_id":"s1"}')]:
        line, with_env = as_agent([plug / "bin" / "pitboard"] + argv, env)            # on Windows by Git Bash
        subprocess.run(line, input=stdin, env=with_env, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert (tmp_path / "pb" / "lanes.json").exists()                 # the hook ran, so its imports happened
    assert [str(p.relative_to(tmp_path)) for p in tmp_path.rglob("__pycache__")] == []
