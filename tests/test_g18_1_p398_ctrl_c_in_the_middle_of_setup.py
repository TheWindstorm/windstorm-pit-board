"""P398 (G18.1): Ctrl-C in the middle of setup gets the undo a failure gets, and is said in plain lines.

It ended in a Python traceback, and what was written by then stayed: for one folder the next setup was refused, and
the refusal named no command.

The Ctrl-C comes at each write in turn, by a hook in the write itself, never by timing: a real SIGINT raised in this
process, so it runs on Windows too. The stand-in for Claude Code writes the folder's settings, as Claude Code does."""
import builtins
import json
import os
import shlex
import shutil
import signal
import subprocess

import pytest

from claude_list import LIST
from conftest import stand_in_claude
from pitboard import leave, setup
from test_g10_4_p362_an_older_setups_wrapper_is_said import text_of
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import done, flat, run, w  # noqa: F401
from test_g18_1_p391_a_setup_that_stops_leaves_everything_as_it_was import CLAUDES, NOTHING, differs, whole

ALL, OFF = ("setup", "--minimal", "--apply"), ("uninstall", "--apply")
WRITES = ("replace", "rename", "mkdir", "unlink", "remove", "rmdir", "chmod", "utime")


@pytest.fixture
def world(w, tmp_path_factory, monkeypatch):  # noqa: F811
    """P389's made account, and w.anew(), which puts it back as it was at first, or at the last w.as_it_is()."""
    monkeypatch.setenv("COLUMNS", "400")
    stand_in_claude(w.top / "bin", "#!/usr/bin/env python3\nimport json, os, sys\n" + LIST + f"""
open({str(w.log)!r}, 'a').write(' '.join(sys.argv[1:]) + ';')
if sys.argv[-2:] == ["--scope", "local"]:
    p = os.path.join(os.getcwd(), ".claude", "settings.local.json")
    d = json.load(open(p)) if os.path.exists(p) else dict()
    on = d.setdefault("enabledPlugins", dict())
    on.update({{sys.argv[3]: True}}) if sys.argv[2] == "install" else on.pop(sys.argv[3], None)
    if not on:
        d.pop("enabledPlugins")
    json.dump(d, open(p, "w"))
as_claude_code_does()
""")
    first = tmp_path_factory.mktemp("first") / "world"

    def as_it_is():
        if first.exists():
            shutil.rmtree(first)
        shutil.copytree(w.top, first, symlinks=True)

    def anew():
        for n in os.listdir(w.top):
            shutil.rmtree(w.top / n) if (w.top / n).is_dir() else os.unlink(w.top / n)
        shutil.copytree(first, w.top, symlinks=True, dirs_exist_ok=True)
        return whole(w, CLAUDES)
    as_it_is()
    w.as_it_is, w.anew, w.one = as_it_is, anew, ("setup", "--folder", str(w.lane), "--apply")
    w.rec = w.lane / ".claude" / "pitboard-folder.json"
    return w


def ctrl_c():
    signal.raise_signal(signal.SIGINT)


def ended(*argv):
    """run(), and what a KeyboardInterrupt that leaves it would print."""
    try:
        return run(*argv)
    except KeyboardInterrupt:
        return "a Python traceback", ""


def at_each_write(m, w, do):  # noqa: F811
    """do(n, what) right before this process's n-th write in the made account; and do(what, "") right before and right
    after Claude Code's own command does its work."""
    count, top = [0], os.path.realpath(w.top) + os.sep

    def hooked(f, name):
        def g(*a, **k):
            p = os.fspath(a[-1] if name in ("replace", "rename") else a[0]) if not isinstance(a[0], int) else ""
            makes = name not in ("os.open", "open") or (
                a[1] & os.O_CREAT if name == "os.open" else set(str((a + ("r",))[1])) & set("wxa"))
            if makes and os.path.realpath(os.path.dirname(p) or ".").startswith(top[:-1]):
                count[0] += 1
                do(count[0], f"{name} {os.path.basename(p)}")
            return f(*a, **k)
        return g
    for name in WRITES:
        m.setattr(os, name, hooked(getattr(os, name), name))
    m.setattr(os, "open", hooked(os.open, "os.open"))
    m.setattr(builtins, "open", hooked(open, "open"))
    real = subprocess.run

    def claudes(argv, *a, **k):
        what = argv[2] if list(argv[1:2]) == ["plugin"] else None
        if what:
            do(f"before Claude Code's {what}", "")
        r = real(argv, *a, **k)
        if what:
            do(f"after Claude Code's {what}", "")
        return r
    m.setattr(subprocess, "run", claudes)


def cut(monkeypatch, w, argv, at, then=None):  # noqa: F811
    """One setup, with a Ctrl-C at `at`, and a second one at `then`: n is the n-th write after the first. (exit code,
    what it printed, how many came)."""
    came = []

    def do(n, what):
        if not came and n == at:
            came.append(n)
            ctrl_c()
        elif len(came) == 1 and then is not None and n == (came[0] + then if isinstance(then, int) and isinstance(
                came[0], int) else then):
            came.append(n)
            ctrl_c()
    with monkeypatch.context() as m:
        at_each_write(m, w, do)
        code, said = ended(*argv)
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler, "the next Ctrl-C would not be heard"
    return code, said, len(came)


def points(monkeypatch, w, argv, least=15):  # noqa: F811
    """Every point of a setup that is not cut, in order."""
    seen = []
    w.anew()
    with monkeypatch.context() as m:
        at_each_write(m, w, lambda n, what: seen.append(n))
        done(*argv)
    assert len(seen) > least, seen
    return seen


def local_rows(w):  # noqa: F811
    with open(w.user / ".claude" / "plugins" / "installed_plugins.json") as f:
        return [e["projectPath"] for es in json.load(f)["plugins"].values() for e in es if e.get("scope") == "local"]


def the_step(said):
    """The arguments of the one command it names, as they are printed there."""
    lines = [ln.strip() for ln in said.splitlines()]
    if os.name == "nt":                                       # each shell's own lines: P216's tests run them
        assert any("uninstall" in ln for ln in lines), said
        return None
    found = [shlex.split(ln) for ln in lines if " uninstall " in ln and ln.endswith("--apply")]
    assert len(found) == 1, said
    return found[0][found[0].index("uninstall"):]


def nothing_yet(w):  # noqa: F811
    pass


def the_account(w):  # noqa: F811
    done(*ALL)


def an_older_wrapper(w):  # noqa: F811
    (w.top / "work" / "other").mkdir()
    done("setup", "--folder", w.top / "work" / "other", "--apply")
    (w.pb / "statusline.sh").write_bytes(text_of("0.1.6.sh", str(w.pb), "echo mine").encode("utf-8"))


def an_older_wrapper_and_this_folder(w):  # noqa: F811
    done(*w.one)
    an_older_wrapper(w)


@pytest.mark.parametrize("there", [nothing_yet, the_account] + [pytest.param(f, marks=pytest.mark.skipif(
    os.name == "nt", reason="the older wrapper in this test is the shell one")) for f in (
        an_older_wrapper, an_older_wrapper_and_this_folder)])
def test_G18_1_P398_a_ctrl_c_in_one_folders_setup_puts_everything_back_and_the_next_run_goes_through(
        world, monkeypatch, there):
    there(world)
    world.as_it_is()
    rows, bad = local_rows(world), []
    words = "stopped by Ctrl-C; undone This folder's settings and Pit Board's home are as they were."
    if there is an_older_wrapper_and_this_folder:             # P394: only the wrapper is written, and the home's record
        words = "stopped by Ctrl-C. " + NOTHING
    for at in points(monkeypatch, world, world.one, least=5):
        before = world.anew()
        code, said, _ = cut(monkeypatch, world, world.one, at)
        left = differs(before, whole(world, CLAUDES))
        text = flat(said)
        ok = (code, left, local_rows(world), text) == (130, [], rows, "pitboard: setup --folder: " + words)
        again = run(*world.one)
        if not ok or again[0]:
            bad.append((at, code, left, said, "the next run:", again[0], again[1][:300] if again[0] else ""))
    assert not bad, (len(bad), bad[:3])


def test_G18_1_P398_a_ctrl_c_in_the_accounts_setup_says_what_is_left_and_the_next_run_goes_through(world, monkeypatch):
    bad = []
    for at in points(monkeypatch, world, ALL):
        before = world.anew()
        code, said, _ = cut(monkeypatch, world, ALL, at)
        after, text = whole(world, CLAUDES), flat(said)
        left = differs(before, after)
        ok = code == 130 and "stopped by Ctrl-C" in text and "rror" not in text and "refused" not in text
        ok = ok and flat(said).count("tell the person ") == (0 if NOTHING in text else 1)
        if NOTHING in text:
            ok = ok and not left
        else:
            step = the_step(said) if ok else None
            ok = ok and "Written before the stop, and left on disk:" in text and "run setup once more" in text
            same = os.path.join("user", ".claude", "settings.json") not in left
            ok = ok and same == ("Your settings file is as it was" in text)
            if step:
                off = run(*step)
                stays = [p for p in differs(before, whole(world, CLAUDES)) if "settings.json.bak-" not in p]
                ok = ok and off[0] == 0 and not stays         # the backup is the person's, and uninstall names it
                world.anew()
                cut(monkeypatch, world, ALL, at)
        again = run(*ALL)
        if not ok or again[0]:
            bad.append((at, code, left, said, "the next run:", again[0], again[1][:300] if again[0] else ""))
    assert not bad, (len(bad), bad[:3])


def test_G18_1_P398_a_ctrl_c_where_only_the_plan_was_read_changes_nothing(world, monkeypatch):
    for argv in (ALL, ALL[:-1], world.one, world.one[:-1]):
        before = world.anew()
        with monkeypatch.context() as m:
            m.setattr(leave, "claude_dir", lambda *a, real=leave.claude_dir, **k: ctrl_c() or real(*a, **k))
            code, said = ended(*argv)
        assert (code, flat(said)) == (130, "pitboard: setup: stopped by Ctrl-C. " + NOTHING), argv
        assert not differs(before, whole(world, CLAUDES))


@pytest.mark.parametrize("when", ["before", "after"])
def test_G18_1_P398_a_second_ctrl_c_in_the_undo_is_said_with_the_one_step_and_the_step_works(world, monkeypatch, when):
    last = points(monkeypatch, world, world.one)[-1]
    world.anew()
    code, said, came = cut(monkeypatch, world, world.one, last, f"{when} Claude Code's uninstall")
    text = flat(said)
    assert (code, came) == (130, 2), (code, came, said)
    assert "stopped by Ctrl-C; NOT undone" in text and "A second Ctrl-C stopped the undo." in text, said
    assert text.count("tell the person ") == 1, said
    assert str(world.rec) in text.replace("~", str(world.user)) and "Put that right" not in text, said
    step = the_step(said) or ["uninstall", "--folder", str(world.lane), "--apply"]
    assert step == ["uninstall", "--folder", str(world.lane), "--apply"], said
    done(*step)
    assert not world.rec.exists() and not local_rows(world)
    done(*world.one)


def test_G18_1_P398_a_second_ctrl_c_between_the_undos_own_writes_lets_it_end(world, monkeypatch):
    last = [n for n in points(monkeypatch, world, world.one) if isinstance(n, int)][-1]
    then = 1
    while True:
        before = world.anew()
        code, said, came = cut(monkeypatch, world, world.one, last, then)
        if came < 2:
            break
        assert code == 130 and ("stopped by Ctrl-C; undone" in said or the_step(said) or os.name == "nt"), (then, said)
        assert ("; undone" in said) == (not differs(before, whole(world, CLAUDES))), (then, said)
        then += 1
    assert then > 5, "the undo's writes were not seen"


@pytest.mark.parametrize("left", ["the whole setup", "only the folder's record", "the record, and no home",
                                  "the whole setup, for a home of its own"])
def test_G18_1_P398_the_refusal_for_a_folder_set_up_already_names_its_command_and_then_setup_goes_through(
        world, monkeypatch, left):
    """What a setup before this version left behind when Ctrl-C ended it, by its files. P408 makes a deleted home anew
    for a folder that is set up: a folder whose setup was cut off is not, and is never said to be."""
    own = left.endswith("a home of its own")
    if own:
        monkeypatch.setenv("PITBOARD_HOME", str(world.other))
    done(*world.one)
    if own:
        monkeypatch.delenv("PITBOARD_HOME")
    record = world.rec.read_bytes()
    if not left.startswith("the whole setup"):
        world.anew()
        world.rec.write_bytes(record)
        if left == "only the folder's record":
            world.pb.mkdir()
            (world.pb / leave.SETUP_RECORD).write_text('{"version": "0.1.7", "made_home": true}\n')
    before = whole(world, CLAUDES)
    code, said = run(*world.one)
    assert code == 2 and "already set up here" in said and not differs(before, whole(world, CLAUDES)), said
    step = the_step(said) or ["uninstall", "--folder", str(world.lane), "--apply"]
    assert step == ["uninstall", "--folder", str(world.lane), "--apply"], said
    done(*step)
    assert not world.rec.exists()
    done(*world.one)


def test_G18_1_P398_pit_boards_home_names_the_folder_before_the_folder_holds_a_record(world, monkeypatch):
    """So that `pitboard uninstall` finds the folder wherever setup was ended, also by what nothing can catch."""
    bad = []

    def look(n, what):
        if os.path.lexists(world.rec):
            try:
                known = json.loads(leave.read_bytes(str(world.pb / leave.SETUP_RECORD))).get("folders") or []
            except (TypeError, ValueError):
                known = []
            if os.path.realpath(world.lane) not in known:
                bad.append((n, what))
    with monkeypatch.context() as m:
        at_each_write(m, world, look)
        done(*world.one)
    assert not bad, bad


@pytest.mark.parametrize("at", ["before Claude Code's install", "after Claude Code's install"])
def test_G18_1_P398_the_whole_uninstall_clears_a_folder_whose_setup_was_killed(world, monkeypatch, at):
    class Killed(BaseException):
        """Nothing of setup runs after it, as after a kill or a power cut."""

    def die(n, what):
        if n == at:
            raise Killed()
    before = world.anew()
    with monkeypatch.context() as m:
        at_each_write(m, world, die)
        with pytest.raises(Killed):
            run(*world.one)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    assert world.rec.exists()
    done(*OFF)
    assert not differs(before, whole(world, CLAUDES)) and not local_rows(world)


def test_G18_1_P398_a_ctrl_c_after_the_last_step_lets_setup_say_what_it_did(world, monkeypatch):
    for argv in (ALL, world.one):
        world.anew()
        with monkeypatch.context() as m:
            m.setattr(setup, "commands_run", lambda h, real=setup.commands_run: ctrl_c() or real(h))
            code, said = ended(*argv)
        assert code == 0 and ("Done: " in said or "Pit Board is on in " in said) and "Ctrl-C" not in said, said
        assert signal.getsignal(signal.SIGINT) is signal.default_int_handler
