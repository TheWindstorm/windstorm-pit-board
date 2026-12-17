"""P23 (G21.4), third layer: the reads that the session start's refresh of the stable copy, and the launcher's choice
of a version, hang a decision on have three answers.

Each read below was seen with two answers in a made home (2026-11-26, on the 0.1.3 release head and on the tree before
this layer), and the answer "could not be read" was taken for "not there":
  - `pitboard/copied-from` that could not be read was "a copy from before 0.1.2": the launcher of an OLDER version was
    written over a newer copy, and the file was written anew. A write on a failed read;
  - `update/bad-versions` that could not be read was an empty list: the refresh went on to its check (which then
    failed for that same file, and the log line named the launcher as the cause);
  - the home's own `pitboard/leave.py` that could not be read was "new here": it was replaced with no copy kept, and
    the line said "backup kept";
  - a launcher copy that could not be read, or one of this version's own three files, ended the refresh with no line;
  - a version folder whose `pitboard/` could not be entered was "not runnable": the home's command started an OLDER
    version, exit 0, with no word.
Each test fails one read and asks: nothing written, nothing started, and the third answer said as that.
"""
import json
import os
import re
import shutil
import stat
import subprocess

import pytest

from conftest import FOLDER_AS_FILE, IS_ROOT, NO_POSIX_MODES, as_person

from pitboard import __version__, launch, stablecopy as SC

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and searches any folder")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = __version__
OLD_LAUNCH = b"# a launcher from an earlier release\n" + open(os.path.join(ROOT, "pitboard", "launch.py"), "rb").read()
OLD_BIN = open(os.path.join(ROOT, "bin", "pitboard"), "rb").read()
OLD_LEAVE = b"# the leave.py of an earlier release\n"
DONE = "stable launcher {} -> " + V + ", backup kept"


def left(what, why):
    return f"stable launcher: this hook left the copy as it was: {what} could not be read ({why})"


class World:
    def __init__(self, tmp_path, monkeypatch, win=None):
        self.win = win                                  # on Windows, its own failures (conftest WinWorld) for deny_read
        self.home, self.pb = tmp_path / "home", tmp_path / "pb"
        self.claude = self.home / ".claude"
        self.ver = self.claude / "plugins" / "cache" / "mk" / "windstorm-pit-board" / V
        shutil.copytree(os.path.join(ROOT, "pitboard"), self.ver / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(os.path.join(ROOT, "bin"), self.ver / "bin")
        self.list([{"scope": "user", "installPath": str(self.ver), "version": V}])
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("PITBOARD_HOME", str(self.pb))
        monkeypatch.delenv("PITBOARD_SELF_UPDATE", raising=False)
        self.started, self.shut, self.during = [], [], None
        real = SC._answers

        def answers(folder, home):
            """The refresh's own check of the new launcher: counted, and a test may do one thing while it runs."""
            self.started.append(folder)
            if self.during:
                self.during()
            return real(folder, home)
        monkeypatch.setattr(SC, "_answers", answers)
        monkeypatch.setattr(SC, "CHECK_SECONDS", 120)   # the check's limit is the test's own, not 3 s of a loaded machine's time
        self.fresh()

    def list(self, rows):
        (self.claude / "plugins").mkdir(parents=True, exist_ok=True)
        (self.claude / "plugins" / "installed_plugins.json").write_text(json.dumps(
            {"version": 2, "plugins": {"windstorm-pit-board@mk": rows}}))

    def fresh(self, leave=None, marker=None):
        """Pit Board's home as an earlier release set it up: an older launcher, no copied-from."""
        self.reopen()
        shutil.rmtree(self.pb, ignore_errors=True)
        for d in ("bin", "pitboard", "update", "logs"):
            (self.pb / d).mkdir(parents=True)
        (self.pb / "bin" / "pitboard").write_bytes(OLD_BIN)
        os.chmod(self.pb / "bin" / "pitboard", 0o755)
        (self.pb / "pitboard" / "launch.py").write_bytes(OLD_LAUNCH)
        if leave is not None:
            (self.pb / "pitboard" / "leave.py").write_bytes(leave)
        if marker is not None:
            (self.pb / "pitboard" / "copied-from").write_bytes(marker)
        del self.started[:]
        self.during = None
        return self.pb

    def close(self, path, mode=0):
        self.shut.append((str(path), os.stat(path).st_mode & 0o7777))
        os.chmod(path, mode)

    def deny_read(self, path):
        """A file that cannot be opened for reading: mode 000 on Linux and macOS; on Windows a deny of reading its
        data (WinWorld.shut_file), proven made before it counts."""
        if self.win is not None:
            self.win.shut_file(path)
        else:
            self.close(path)

    def reopen(self):
        if getattr(self, "win", None) is not None:
            self.win.reopen()
        while getattr(self, "shut", None):
            path, mode = self.shut.pop()
            try:
                os.chmod(path, mode)
            except OSError:
                pass

    def go(self):
        return SC.refresh(str(self.pb), {"self_update": True}, root=str(self.ver), claude_dir=str(self.claude))

    def snap(self, top=None):
        """Every name under the home and each file's bytes (every mode put back first)."""
        self.reopen()
        out, top = {}, top or self.pb
        for dp, dn, fn in os.walk(top):
            for n in dn:
                out[os.path.relpath(os.path.join(dp, n), top) + "/"] = None
            for n in fn:
                with open(os.path.join(dp, n), "rb") as f:
                    out[os.path.relpath(os.path.join(dp, n), top)] = f.read()
        return out


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    w = World(tmp_path, monkeypatch, request.getfixturevalue("win_world") if NO_POSIX_MODES else None)
    yield w
    w.reopen()


def stopped(w, faults, label, want, before):
    """The third answer, said as that: the line, no check started, and the home as it was, byte for byte."""
    try:
        got = w.go()
    except Exception as e:  # noqa: BLE001 - a fault of its own, not the test's end
        got = f"RAISED {type(e).__name__}: {e}"
    started = list(w.started)
    after = w.snap()
    if got != want:
        faults.append(f"{label}: the line was {got!r}, wanted {want!r}")
    if started:
        faults.append(f"{label}: the check of the new launcher was started ({len(started)} time(s))")
    if after != before:
        changed = sorted(k for k in set(before) | set(after) if before.get(k, 0) != after.get(k, 0))
        faults.append(f"{label}: the home was changed: {changed}")


# ---------------------------------------------------------------- update/bad-versions

@NOT_ROOT
def test_G21_4_P23_bad_versions_that_cannot_be_read_is_never_an_empty_list(world):
    w, faults = world, []
    bv = w.fresh() / "update" / "bad-versions"
    bv.write_text("0.0.1\n")                                    # the controls: read, and this version is not in it
    assert w.go() == DONE.format("before-0.1.2") and len(w.started) == 1
    bv = w.fresh() / "update" / "bad-versions"
    bv.write_text(V + "\n")                                     # read, and this version is in it: nothing, and no line
    assert w.go() is None and w.started == []
    ways = [("denied its reading", lambda p: p.write_text(V + "\n"), "PermissionError"),   # mode 000; Windows: deny_read
            ("not UTF-8", lambda p: p.write_bytes(V.encode() + b"\n\xff\xfe\n"), "UnicodeDecodeError"),
            ("a folder of that name", lambda p: p.mkdir(), FOLDER_AS_FILE)]
    for label, make, why in ways:
        bv = w.fresh() / "update" / "bad-versions"
        make(bv)
        before = w.snap()
        if label == "denied its reading":
            w.deny_read(bv)
        stopped(w, faults, f"update/bad-versions, {label}", left("update/bad-versions", why), before)
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---------------------------------------------------------------- pitboard/copied-from

@NOT_ROOT
def test_G21_4_P23_copied_from_that_cannot_be_read_never_lets_an_older_launcher_over_a_newer_copy(world):
    w, faults = world, []
    w.fresh()                                                   # the controls: no file is "before 0.1.2";
    assert w.go() == DONE.format("before-0.1.2")
    w.fresh(marker=b"0.1.1\n")                                  # an older version, read, is refreshed;
    assert w.go() == DONE.format("0.1.1")
    w.fresh(marker=b"9.9.9\n")                                  # a newer one, read, is left alone with no line
    before = w.snap()
    assert w.go() is None and w.started == [] and w.snap() == before
    ways = [("denied its reading", b"9.9.9\n", True, "PermissionError"),                # mode 000; Windows: deny_read
            ("not UTF-8", b"9.9.9\xff\xfe\n", False, "UnicodeDecodeError"),
            ("0 bytes", b"", False, "no version in it"),
            ("cut short", b"9.9", False, "no version in it"),
            ("a word", b"newer\n", False, "no version in it"),
            ("a folder of that name", None, False, FOLDER_AS_FILE)]
    for label, marker, shut, why in ways:
        pb = w.fresh(marker=marker)
        if marker is None:
            (pb / "pitboard" / "copied-from").mkdir()
        before = w.snap()
        if shut:
            w.deny_read(pb / "pitboard" / "copied-from")
        stopped(w, faults, f"copied-from, {label}", left("pitboard/copied-from", why), before)
    # the copy's files are this version's already: the file that could not be read is still not written anew
    for how, why in (("denied its reading", "PermissionError"), ("a folder in its place", FOLDER_AS_FILE)):
        pb = w.fresh(marker=b"9.9.9\n")
        for rel in ("bin/pitboard", "pitboard/launch.py", "pitboard/leave.py"):
            (pb / rel).write_bytes((w.ver / rel).read_bytes())
        if how == "a folder in its place":
            (pb / "pitboard" / "copied-from").unlink()
            (pb / "pitboard" / "copied-from").mkdir()
        before = w.snap()
        if how == "denied its reading":
            w.deny_read(pb / "pitboard" / "copied-from")
        stopped(w, faults, f"copied-from {how}, the files this version's", left("pitboard/copied-from", why), before)
    pb = w.fresh()                                              # its control: no file, the same files: the marker only
    for rel in ("bin/pitboard", "pitboard/launch.py", "pitboard/leave.py"):
        (pb / rel).write_bytes((w.ver / rel).read_bytes())
    assert w.go() is None and (pb / "pitboard" / "copied-from").read_text() == V + "\n" and w.started == []
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---------------------------------------------------------------- the copy's own files, and this version's

@NOT_ROOT
def test_G21_4_P23_a_file_of_the_copy_that_cannot_be_read_is_never_replaced_unseen(world):
    w, faults = world, []
    pb = w.fresh()                                              # the controls: no leave.py in the home is "new here";
    assert w.go() == DONE.format("before-0.1.2")
    assert (pb / "pitboard" / "leave.py").read_bytes() == (w.ver / "pitboard" / "leave.py").read_bytes()
    assert not (pb / "pitboard" / "leave.py.prev").exists()
    pb = w.fresh(leave=OLD_LEAVE)                               # an older one, read, is kept beside the new one;
    assert w.go() == DONE.format("before-0.1.2") and (pb / "pitboard" / "leave.py.prev").read_bytes() == OLD_LEAVE
    pb = w.fresh()
    os.remove(pb / "pitboard" / "launch.py")                    # and no launcher copy is "never makes a copy": no line
    before = w.snap()
    assert w.go() is None and w.started == [] and w.snap() == before
    # A file that cannot be opened for reading: mode 000, and on Windows a deny of reading its data (deny_read).
    shut = [("denied its reading", "PermissionError")]
    # Each world is chosen by its name, never by its error's name: on Windows a folder in a file's place is also
    # PermissionError (FOLDER_AS_FILE), and a world chosen by that word was the read-only mark, a file still read.
    shut.append(("a folder in its place", FOLDER_AS_FILE))
    for rel in ("pitboard/leave.py", "pitboard/launch.py", "bin/pitboard"):
        for how, why in shut:
            pb = w.fresh(leave=OLD_LEAVE)
            if how == "a folder in its place":
                (pb / rel).unlink()
                (pb / rel).mkdir()
            before = w.snap()
            if how == "denied its reading":
                w.deny_read(pb / rel)
            stopped(w, faults, f"the home's {rel} {how}", left(rel, why), before)
    for rel in ("pitboard/leave.py", "pitboard/launch.py", "bin/pitboard"):
        for how, why in shut:
            pb = w.fresh(leave=OLD_LEAVE)
            before = w.snap()
            mine, aside = w.ver / rel, w.ver / (rel + ".aside")
            if how == "denied its reading":
                w.deny_read(mine)
            else:
                os.rename(mine, aside)
                mine.mkdir()
            try:
                stopped(w, faults, f"this version's {rel} {how}", left(f"this version's {rel}", why), before)
            finally:
                w.reopen()
                if how != "denied its reading":
                    mine.rmdir()
                    os.rename(aside, mine)
    pb = w.fresh()                                              # its control: one of this version's files is not there
    os.rename(w.ver / "pitboard" / "leave.py", w.ver / "pitboard" / "leave.py.aside")
    before = w.snap()
    try:
        assert w.go() is None and w.started == [] and w.snap() == before
    finally:
        os.rename(w.ver / "pitboard" / "leave.py.aside", w.ver / "pitboard" / "leave.py")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


@NOT_ROOT
def test_G21_4_P23_a_file_that_cannot_be_read_when_its_turn_comes_stops_the_refresh_before_its_first_write(world):
    """The refresh reads each file of the copy a second time, after its check of the new launcher, to keep a copy of
    what it replaces. Here a file can be read the first time and not the second."""
    w, faults = world, []
    for rel in ("pitboard/leave.py", "pitboard/launch.py", "bin/pitboard"):
        pb = w.fresh(leave=OLD_LEAVE)
        before = w.snap()
        w.during = lambda p=pb / rel: w.close(p)
        try:
            got = w.go()
        except Exception as e:  # noqa: BLE001
            got = f"RAISED {type(e).__name__}: {e}"
        after, label = w.snap(), f"{rel} closed while the check ran"
        if got != left(rel, "PermissionError"):
            faults.append(f"{label}: the line was {got!r}")
        if len(w.started) != 1:
            faults.append(f"{label}: the check ran {len(w.started)} time(s), wanted 1 (the control of this world)")
        if after != before:
            changed = sorted(k for k in set(before) | set(after) if before.get(k, 0) != after.get(k, 0))
            faults.append(f"{label}: the home was changed: {changed}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


READ_ONLY_RELS = ("bin/pitboard", "pitboard/leave.py", "pitboard/launch.py")   # FILES' own order: a cut after each


def refused_partway(w, refuse, undo):
    """The faults of a refresh that cannot replace one file of the copy, for each file in turn (FILES' order, so a cut
    after bin/pitboard and one after leave.py are both met): the refresh says a line and raises nothing; the copy is
    whole after it (nothing of it replaced, or all of it); the home's own command still runs."""
    faults = []
    for rel in READ_ONLY_RELS:
        pb = w.fresh(leave=OLD_LEAVE)
        with open(pb / "bin" / "pitboard", "ab") as f:                    # an earlier release's launcher: one more
            f.write(b"# an earlier release's launcher\n")                 # line, so a cut after it can be seen
        new = {r: (w.ver / r).read_bytes() for r in READ_ONLY_RELS}
        refuse(pb / rel)
        try:
            before = w.snap()
            k = {r: r.replace("/", os.sep) for r in READ_ONLY_RELS}       # snap() names a file by os.path.relpath
            assert all(before.get(k[r]) is not None for r in READ_ONLY_RELS), sorted(before)[:8]   # the control
            assert all(before[k[r]] != new[r] for r in READ_ONLY_RELS)   # the control: each file has a new form
            try:
                got = w.go()
            except Exception as e:  # noqa: BLE001
                got = f"RAISED {type(e).__name__}: {e}"
            after, label = w.snap(), f"{rel} refused"
            if not got or got.startswith("RAISED"):
                faults.append(f"{label}: the line was {got!r}")
            if not (all(after.get(k[r]) == before[k[r]] for r in READ_ONLY_RELS)
                    or all(after.get(k[r]) == new[r] for r in READ_ONLY_RELS)):
                mixed = {r: "as before" if after.get(k[r]) == before[k[r]] else "new" if after.get(k[r]) == new[r]
                         else "other" for r in READ_ONLY_RELS}
                faults.append(f"{label}: the copy is half refreshed: {mixed} (the line: {got!r})")
            code, out, err = typed(w, "version")                          # a run of the copy after
            if code != 0:
                faults.append(f"{label}: the home's own command after the refresh: exit {code}: {(out + err)[-400:]!r}")
        finally:
            undo(pb / rel)
    return faults


@pytest.mark.skipif(os.name != "nt", reason="the read-only flag is Windows' own state (elsewhere a stand-in below)")
def test_G21_4_P23_on_windows_a_read_only_file_of_the_copy_never_leaves_it_half_refreshed(world):
    """A file of the copy with Windows' read-only flag set before the refresh, an ordinary Windows state (files from a
    zip, a synced folder, a tool): Windows refuses to replace it."""
    def refuse(path):
        os.chmod(path, stat.S_IREAD)                                       # Windows: the read-only flag
        if os.access(path, os.W_OK):                                       # on Windows os.access reads this flag
            pytest.fail(f"the world was not made: {path} is not read-only")
    faults = refused_partway(world, refuse, lambda path: os.chmod(path, stat.S_IREAD | stat.S_IWRITE))
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


def test_G21_4_P23_a_refresh_refused_one_file_never_leaves_the_copy_half_refreshed(world, monkeypatch):
    """The same on every system, by a stand-in for Windows' read-only flag: os.replace refused onto that one file of
    the copy, as Windows refuses it (PermissionError, WinError 5). The Windows test above holds the belief."""
    real, refused = os.replace, []

    def replace(src, dst, *a, **k):
        if refused and os.path.abspath(dst) == refused[0]:
            raise PermissionError(13, "Access is denied (a stand-in for Windows' read-only flag)", str(dst))
        return real(src, dst, *a, **k)
    monkeypatch.setattr(os, "replace", replace)
    faults = refused_partway(world, lambda path: refused.append(os.path.abspath(path)), lambda path: refused.clear())
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)


# ---------------------------------------------------------------- the launcher's choice
def two_versions(w):
    """Claude Code's list names this version (user scope) and an older one (0.0.9, for one folder)."""
    old = w.ver.parent / "0.0.9"
    shutil.copytree(w.ver, old)
    init = old / "pitboard" / "__init__.py"
    text = re.sub(r'__version__ = "[^"]+"', '__version__ = "0.0.9"', init.read_text())
    assert '"0.0.9"' in text
    init.write_text(text)
    w.list([{"scope": "user", "installPath": str(w.ver), "version": V},
            {"scope": "local", "projectPath": "/x", "installPath": str(old), "version": "0.0.9"}])
    return old


def typed(w, *argv):
    """The home's own command, as a person types it."""
    argv, env = as_person(w.pb, argv, dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))   # Windows: the README's line
    r = subprocess.run(argv, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, env=env)
    return r.returncode, r.stdout, r.stderr


@NOT_ROOT
def test_G21_4_P23_a_version_folder_that_cannot_be_looked_into_never_starts_another_version(world):
    w, faults = world, []
    pb, old = w.fresh(), two_versions(w)
    shutil.copyfile(w.ver / "pitboard" / "leave.py", pb / "pitboard" / "leave.py")   # beside the launcher, as the copy
    #                                                    that brought it left it: the words for no version (P232)

    def pick(own):
        return launch.choose(home=str(pb), claude_dir=str(w.claude), own_root=str(own))
    said = f"Pit Board {V} in Claude Code's plugin cache"
    assert pick(pb) == (str(w.ver), 6) and launch.UNREAD == []          # the controls: both can be read: the newest;
    os.rename(w.ver / "pitboard", w.ver / "pitboard.aside")             # its code is not there: the older one, no word
    assert pick(pb) == (str(old), 6) and launch.UNREAD == []
    os.rename(w.ver / "pitboard.aside", w.ver / "pitboard")
    code, out, err = typed(w, "version")
    assert code == 0 and out.startswith(f"{V} (installed {V}, "), (code, out, err)

    w.close(w.ver / "pitboard")
    got = pick(pb)
    if got != (None, 7):
        faults.append(f"the home's launcher chose {got!r}, wanted (None, 7): no other version on this pass")
    if [e for _, e in launch.UNREAD] != ["PermissionError"] or [p for p, _ in launch.UNREAD] != [said]:
        faults.append(f"the read that failed was noted as {launch.UNREAD!r}, wanted [({said!r}, 'PermissionError')]")
    if any(str(w.home) in p for p, _ in launch.UNREAD):
        faults.append(f"the note names the version folder by its path: {launch.UNREAD!r}")
    got = pick(old)                                                     # a session of the older version goes on with its own
    if got != (str(old), 5):
        faults.append(f"the older version's own launcher chose {got!r}, wanted its own folder at step 5")
    # each step of the choice that looks at a version folder, in turn (the one above was the last, the highest listed)
    (pb / "update" / "good-versions").write_text(f"{V}\n0.0.9\n")       # a listed version that is known good
    got = pick(pb)
    if got != (None, 7):
        faults.append(f"known good, and it could not be looked at: the launcher chose {got!r}, wanted (None, 7)")
    (pb / "update" / "good-versions").write_text(V + "\n")              # and from there a session of the older version
    got = pick(old)                                                     # still goes on with its own, never with nothing
    if got != (str(old), 5):
        faults.append(f"known good, not looked at, asked by the older version's launcher: chose {got!r}, wanted its own at step 5")
    os.remove(pb / "update" / "good-versions")
    os.environ["PITBOARD_SELF_UPDATE"] = "0"                            # self-update off: the person's own install
    got = pick(pb)
    del os.environ["PITBOARD_SELF_UPDATE"]
    if got != (None, 7):
        faults.append(f"self-update off, the first listed could not be looked at: the launcher chose {got!r}, wanted (None, 7)")
    w.reopen()
    third = w.ver.parent / "0.0.8"                                      # a version in the cache that the list does not name
    shutil.copytree(old, third)
    w.close(third / "pitboard")
    for name, text in (("pin", "0.0.8\n"), ("good-versions", "0.0.8\n")):
        (pb / "update" / name).write_text(text)
        got = pick(pb)
        if got != (None, 7) or launch.UNREAD != [("Pit Board 0.0.8 in Claude Code's plugin cache", "PermissionError")]:
            faults.append(f"update/{name} names 0.0.8, whose folder could not be looked at: the launcher chose {got!r}, "
                          f"wanted (None, 7); noted {launch.UNREAD!r}")
        os.remove(pb / "update" / name)
    assert pick(pb) == (str(w.ver), 6) and launch.UNREAD == []          # a control: not on the way, not looked at
    w.reopen()
    shutil.rmtree(third)
    w.close(w.ver / "pitboard")

    code, out, err = typed(w, "version")
    if (code, out, err) != (1, "", f"pitboard: could not read {said} (PermissionError); nothing run\n"):
        faults.append(f"`pitboard version`, typed: exit {code}, out {out!r}, err {err!r}")
    code, out, err = typed(w, "status")
    if code != 0 or not out.startswith("Pit Board cannot read its files") or err:
        faults.append(f"`pitboard status`: exit {code}, out {out!r}, err {err!r}")
    code, out, err = typed(w, "hook", "session-start")
    log = (pb / "logs" / "pitboard.log").read_text() if (pb / "logs" / "pitboard.log").exists() else ""
    if (code, out, err) != (0, "", "") or f"launcher could not read {said} (PermissionError); nothing run" not in log:
        faults.append(f"a hook through the home's launcher: exit {code}, out {out!r}, err {err!r}, the log {log!r}")
    assert not faults, f"{len(faults)} fault(s):\n" + "\n".join(faults)
