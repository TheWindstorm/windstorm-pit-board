"""P344 (G21.4): after an update, and after a way back, a session that was open runs the version Claude Code's own list
names, whether the mark `.orphaned_at` stands on its folder or not.

Seen 2026-12-22 on Claude Code 2.1.355 (Linux, open sessions, auto-update on), and in a made home on Windows. Up from
0.1.5 to 0.1.6: the mark on 0.1.5's folder was there and 52 seconds later gone, and the session opened on 0.1.5 went
from 0.1.6 back to 0.1.5. Back from 0.1.6 to 0.1.5: the mark on 0.1.6's folder went away after 2 and 7 minutes, and
4 of 4 sessions opened on 0.1.6 ran 0.1.6 again. The launcher judged its own folder by the mark alone."""
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import launch as L
from test_g21_launch import LAUNCH, LEAVE, pick, world  # noqa: F401 - the made home of the launcher's own tests


def mark(folder, on):
    p = os.path.join(folder, ".orphaned_at")
    if on:
        with open(p, "w") as f:
            f.write("1")
    elif os.path.exists(p):
        os.unlink(p)


@pytest.mark.parametrize("opened, installed", [("0.1.5", "0.1.6"), ("0.1.6", "0.1.5")], ids=["an update", "a way back"])
def test_G21_4_P344_an_open_session_runs_the_installed_version_with_the_mark_and_without_it(world, opened, installed):  # noqa: F811
    own, now = world.version(opened), world.version(installed)
    world.install(now, installed)
    for on in (True, False, True, False):                  # the mark comes and goes, as it was seen to
        mark(own, on)
        assert pick(world, own=own) == (now, 6), f"the mark {'on' if on else 'gone'}"
    assert pick(world, own=now) == (now, 5)                # a session opened since


def test_G21_4_P344_no_session_moves_to_a_version_that_is_not_installed(world):  # noqa: F811
    own, _ = world.version("0.1.5"), world.version("0.1.6")
    assert pick(world, own=own) == (own, 5)                # a newer folder in the cache moves nobody
    world.install(own, "0.1.5")
    assert pick(world, own=own) == (own, 5)


@pytest.mark.parametrize("pinned, listed", [("0.1.5", "0.1.6"), ("0.1.6", "0.1.5")])
def test_G21_4_P344_a_pin_holds_with_the_mark_and_without_it(world, pinned, listed):  # noqa: F811
    """`self-update --pin`: the pinned folder is no longer the installed one, so Claude Code marks it; the pin wins."""
    keep, now = world.version(pinned), world.version(listed)
    world.install(now, listed)
    world.lines("pin", pinned)
    for on in (True, False, True):
        mark(keep, on)
        for own in (keep, now):                            # opened before the pin or after it
            assert pick(world, own=own) == (keep, 1), f"the mark {'on' if on else 'gone'}"
    world.lines("bad-versions", pinned)
    assert pick(world, own=now) == (now, 5)                # a known bad version is not run for a pin either
    assert L.choose(home=str(world.pb), claude_dir=str(world.claude), own_root=now, skip_pin=True)[0] == now


def test_G21_4_P344_a_pin_takes_the_copy_without_the_mark_where_two_catalogs_hold_the_version(world):  # noqa: F811
    old, new = world.version("0.1.5", market="a-former-catalog"), world.version("0.1.5", market="z-catalog")
    now = world.version("0.1.6", market="z-catalog")
    world.install(now, "0.1.6")
    world.lines("pin", "0.1.5")
    for marked, kept in ((old, new), (new, old)):
        mark(old, marked == old), mark(new, marked == new)
        assert pick(world, own=now) == (kept, 1)


@pytest.mark.parametrize("own_v, user, project, runs", [
    ("0.1.5", "0.1.5", "0.1.6", "0.1.5"), ("0.1.6", "0.1.5", "0.1.6", "0.1.6"),      # an entry names it: it stays
    ("0.1.4", "0.1.5", "0.1.6", "0.1.5"), ("0.1.7", "0.1.6", "0.1.5", "0.1.6"),      # none names it: the account's
    ("0.1.4", None, "0.1.6", "0.1.6"),                                               # only a project's: that one
    ("0.1.5", "0.1.6", "0.1.7", "0.1.6")])        # its project's version was updated: the account's until a restart
def test_G21_4_P344_with_two_entries_one_rule_says_which_counts(world, own_v, user, project, runs):  # noqa: F811
    """A session's own folder counts while any entry of the list names it; else the account's entry (user scope); else a
    project's. A session opened in a project runs the project's version from its start: Claude Code starts it there."""
    at = {v: world.version(v) for v in ("0.1.4", "0.1.5", "0.1.6", "0.1.7")}
    world.install(at[project], project, scope="project")
    if user:
        world.install(at[user], user)
    for on in (True, False, True):
        mark(at[own_v], on)
        assert pick(world, own=at[own_v]) == (at[runs], 5 if runs == own_v else 6), f"the mark {'on' if on else 'gone'}"


def test_G21_4_P344_another_catalogs_or_a_checkouts_folder_stays_with_its_session(world):  # noqa: F811
    world.install(world.version("0.1.6"), "0.1.6")
    dev = world.version("0.1.5", market="dev")
    assert pick(world, own=dev) == (dev, 5)
    checkout = world.tmp / "checkout"
    (checkout / "pitboard").mkdir(parents=True)
    (checkout / "pitboard" / "__init__.py").write_text("")
    (checkout / "pitboard" / "cli.py").write_text("")
    assert pick(world, own=str(checkout)) == (str(checkout), 5)


@pytest.mark.parametrize("how", ["not whole", "known bad"])
def test_G21_4_P344_an_installed_version_that_cannot_run_moves_nobody(world, how):  # noqa: F811
    own, now = world.version("0.1.5"), world.version("0.1.6", runnable=how != "not whole")
    world.install(now, "0.1.6")
    if how == "known bad":
        world.lines("bad-versions", "0.1.6")
    assert pick(world, own=own) == (own, 5)


def hook(world, own):  # noqa: F811
    """A hook as the session runs it, from its own folder's launcher: (exit code, what it printed, its errors)."""
    shutil.copy(LAUNCH, os.path.join(own, "pitboard", "launch.py"))
    shutil.copy(LEAVE, os.path.join(own, "pitboard", "leave.py"))
    r = subprocess.run([sys.executable, "-I", os.path.join(own, "pitboard", "launch.py"), "hook", "stop"], text=True,
                       capture_output=True, stdin=subprocess.DEVNULL, env=dict(os.environ, USERPROFILE=str(world.home)))
    return r.returncode, r.stdout.split(" [")[0].strip(), r.stderr


@pytest.mark.parametrize("how", ["missing", "half written", "a folder in its place"])
def test_G21_4_P344_a_list_that_could_not_be_read_moves_nobody(world, how):  # noqa: F811
    own, now = world.version("0.1.5"), world.version("0.1.6")
    world.install(now, "0.1.6")
    assert hook(world, own) == (0, "ran 0.1.6", "")
    listed = world.claude / "plugins" / "installed_plugins.json"
    text = listed.read_text()
    listed.unlink()
    if how == "half written":
        listed.write_text(text[:len(text) // 2])
    elif how != "missing":
        listed.mkdir()                                     # could not be opened, on every system and for every account
    assert pick(world, own=own) == (own, 5) and bool(L.UNREAD) == (how != "missing")
    assert hook(world, own) == (0, "ran 0.1.5", "")
    mark(own, True)                                        # and its own folder is marked just then: this one call does
    assert hook(world, own) == (0, "", "")                 # nothing, for no list says that Pit Board is still installed


def test_G21_4_P344_a_folder_that_goes_between_the_look_and_the_start_stops_no_hook(world, monkeypatch, capsys):  # noqa: F811
    own, now = world.version("0.1.5"), world.version("0.1.6")
    world.install(now, "0.1.6")
    real, choose, path = L.load, L.choose, list(sys.path)
    where = dict(home=str(world.pb), claude_dir=str(world.claude), own_root=own)
    kept = {n: m for n, m in sys.modules.items() if n == "pitboard" or n.startswith("pitboard.")}
    monkeypatch.setattr(L, "choose", lambda **how: choose(**where))

    def load(root, *hook):
        shutil.rmtree(root)
        return real(root, *hook)
    monkeypatch.setattr(L, "load", load)
    try:
        assert L.main(["hook", "stop"]) == 0
    finally:                                               # load() took this run's own modules out: put back
        sys.path[:] = path
        for n in [n for n in sys.modules if n == "pitboard" or n.startswith("pitboard.")]:
            del sys.modules[n]
        sys.modules.update(kept)
    assert capsys.readouterr() == ("", "")
    assert not os.path.exists(now) and choose(**where) == (own, 5)           # its next call: its own version


def test_G21_4_P344_the_folder_may_be_spelled_another_way(world, tmp_path):  # noqa: F811
    """The list says where the folder is by one way, the session came to it by another: a config folder that is a link,
    or on Windows the same path in other letters. It is the same folder, so the same answer."""
    own, now = world.version("0.1.5"), world.version("0.1.6")
    world.install(now, "0.1.6")
    base = os.path.dirname(own)
    if os.name == "nt":
        other = base.swapcase()
    else:
        other = str(tmp_path / "another-way")
        os.symlink(base, other)
    assert pick(world, own=os.path.join(other, "0.1.5")) == (now, 6)
