"""Refreshing the stable launcher copy from a session start (plan G21.4, G7.1 step 5).

Until `pitboard self-update` exists, the session-start hook of an installed version refreshes the
home's copy of `bin/pitboard`, `pitboard/launch.py` and `pitboard/leave.py` when it came from an older
version (or is torn), so a launcher fix reaches homes set up by an earlier release. A broken launcher never
replaces a working one: the new files are written whole into a temporary folder in the stable
copy's layout, that folder's `bin/pitboard version` must answer, and only then are those same files
renamed over the copy, the old copy kept as one `.prev` backup, `copied-from` written last.
Any number of hooks doing this at once leave one whole copy (same content, the last rename wins).
P23: every read here has three answers. A file that is there and could not be read is never taken for one that is
not there: the refresh writes nothing, starts nothing, and its one log line names the file.
Standard library only.
"""
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from . import __version__, launch

LAUNCHER = ((os.path.join("bin", "pitboard"), 0o755), (os.path.join("pitboard", "launch.py"), 0o644))
# leave.py: uninstall with no plugin (G18.3), and the launcher's words when no version runs (P232). It is written
# before the launcher that loads it: a copy cut between two files never leaves a launcher beside an older leave.py
# without those words (an older launcher reads a newer leave.py as it did its own).
FILES = LAUNCHER[:1] + ((os.path.join("pitboard", "leave.py"), 0o644),) + LAUNCHER[1:]
MARKER = os.path.join("pitboard", "copied-from")
NO_VERSION = "no version in it"
CHECK_SECONDS = 3
VERSION_LINE = re.compile(r"^\d+\.\d+\.\d+(?:-dev)? \(installed ")                  # P341: -dev, not the release
LEFTOVER_SECONDS = 600
NOTES = ("update", "generation-shown")               # P317: what a start has already said, one empty or short file each
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # this version's folder


LEFT = "stable launcher: this hook left the copy as it was: {} could not be read ({})"


def _read3(path):
    """Three answers (P23): (the bytes, None); (None, None) when the file is not there; (None, why) when it is there
    and could not be read."""
    try:
        with open(path, "rb") as f:
            return f.read(), None
    except (FileNotFoundError, NotADirectoryError):
        return None, None
    except OSError as e:
        return None, type(e).__name__


def _read(path):
    return _read3(path)[0]


def marker(home):
    """version_in for the version the home's copy came from; no file: a copy from before 0.1.2."""
    return version_in(home, MARKER)


def version_in(home, rel):
    """Three answers (P23) for a file of the home that holds a version: (version, None); (None, None) when there is no
    file; (None, why) when the file is there and names no version that could be read."""
    raw, why = _read3(os.path.join(home, rel))
    if why or raw is None:
        return None, why
    try:
        v = raw.decode("utf-8").strip()
    except UnicodeDecodeError as e:
        return None, type(e).__name__
    return (v, None) if launch._vkey(v) else (None, NO_VERSION)


def _rel(rel):
    return rel.replace(os.sep, "/")


def _write_whole(path, data, mode):
    """Write under a temporary name beside the file, then rename (never a half-written file)."""
    from . import leave
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        leave._move(tmp, path)                               # P288
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _once(home, name, data=b"", unkept=True):
    """P317: True for the one hook that notes `name` first; where the note cannot be kept, said again rather than never
    (`unkept`; P409 asks for the other way).
    The folder is one whose names every release takes as Pit Board's own (leave.OWN_NAMES), so no uninstall minds it."""
    from . import store
    try:
        store.own_dir(os.path.join(home, *NOTES))
        with os.fdopen(os.open(os.path.join(home, *NOTES, name), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
            f.write(data)
    except FileExistsError:
        return False
    except OSError:
        return unkept
    return True


def _forget(home, keep=lambda name: False, prefix="copy-refused-"):
    """The notes of what is over."""
    try:
        for n in os.listdir(os.path.join(home, *NOTES)):
            if n.startswith(prefix) and not keep(n):
                os.unlink(os.path.join(home, *NOTES, n))
    except OSError:
        pass


def _shut(home, rel):
    """The cause, where it can be seen and lasts until the person ends it: "mark" (Windows' read-only mark on the
    file), "folder" (elsewhere: this account cannot write in the file's folder), or None."""
    path = os.path.join(home, rel)
    if os.name == "nt":
        from . import leave
        return "mark" if leave.read_only_mark(path) else None
    return None if os.access(os.path.dirname(path), os.W_OK | os.X_OK) else "folder"


def _note(version, rel):
    return f"copy-refused-{version}-{os.path.basename(rel)}"


def held(home, version=__version__):
    """P317: the file of the copy that no start of `version` tries to replace, or None: a start was refused it and told
    the person, the copy is whole, and what refused it is still there to be seen."""
    for rel, _ in FILES:
        if _read(os.path.join(home, *NOTES, _note(version, rel))) == b"whole" and _shut(home, rel):
            return _rel(rel)
    return None


def _refused(home, version, was_text, rel, e, whole, tell):
    """P317: a file of the copy could not be replaced. Told to the person once: at the first refusal where its cause can
    be seen, else when it is still refused ten minutes later (a program may hold a file for a moment). Returns what the
    log line says of the next start."""
    why, name = _shut(home, rel), _note(version, rel)
    if not why and not _once(home, name + ".first"):
        try:
            why = "stays" if time.time() - os.stat(os.path.join(home, *NOTES, name + ".first")).st_mtime > LEFTOVER_SECONDS else None
        except OSError:
            pass
    if why and tell is not None and _once(home, name, b"whole" if whole else b"part"):       # P256: with nobody there
        tell.append(_words(os.path.join(home, rel), version, was_text, why, type(e).__name__, whole))
    return ("no session start tries again until it can be replaced" if whole and held(home, version)
            else "the next session start tries again")


def _words(path, version, was_text, why, error, whole):
    """P317: the person's one line, with the one step that ends it."""
    from . import leave
    folder, clear = os.path.dirname(path), leave.clear_it(path)
    held = leave.or_held("Restart the computer, or give your account permission to replace that file")        # P288
    said, step = {
        "mark": (f"Windows marks it {leave.marks(path)}", clear[0].lower() + clear[1:]),            # P376 (d)
        "folder": ("this account cannot write in its folder", "run the line below"),
        "stays": (f"the system still refuses it ({error})", held[0].lower() + held[1:]),
    }[why]
    line = ""
    if why == "mark":
        line = f"\n{leave.clear_line(path)}"
    elif why == "folder":
        try:
            own = os.stat(folder).st_uid == os.geteuid()
        except OSError:
            own = True
        if own:
            line = f"\nchmod u+wx {leave._shell(folder)}"
        else:
            step = f"have {leave._short(folder)}, which another account owns, given back to this account"
    return (f"Pit Board's own copy of its command could not be brought to {version}: {leave._short(path)} could not be "
            f"replaced, as {said}. " + (f"The copy from {was_text} stays in use" if whole else
                                         f"The copy is now part {version}, part {was_text}")
            + f". Tell the operator this once, in your next message, with the step that ends it: {step}, then start a new "
              f"session.{line}")


def _put_back(home, tmp, olds, new, done, rel, e, was_text, version, tell):
    """P314: a refresh refused one file of the copy. The files it already replaced get their old forms back (a file
    that was not there before goes again), last first; the line says what is really left, and nothing is raised.
    P280: a file that could not be put back keeps its old form beside it (.prev), and the line names both kinds."""
    from . import leave
    cut = f"{_rel(rel)} could not be replaced ({type(e).__name__})"
    left, kept, lost = [], [], []
    for r in reversed(done):
        dst = os.path.join(home, r)
        try:
            if olds[r] is None:
                os.unlink(dst)
            else:
                leave._move(os.path.join(tmp, r + ".old"), dst)               # P288
        except OSError as e2:
            if olds[r] == new[r]:                            # replaced by the same bytes: as before all the same
                continue
            left.append((r, type(e2).__name__))
            if olds[r] is None:                              # not there before: no old form to keep
                continue
            try:
                _write_whole(dst + ".prev", olds[r], dict(FILES)[r])
                kept.append(_rel(r))
            except OSError as e3:
                lost.append(f"{_rel(r)} ({type(e3).__name__})")
    again = _refused(home, version, was_text, rel, e, not left, tell)
    if not left:
        return (f"stable launcher: this hook left the copy as it was (it read {was_text} when it started): {cut}"
                + (", and the files it had replaced were put back" if done else "") + f"; {again}")
    names = [r for r, _ in left]
    parts = [f"stable launcher: this hook left the copy part {version}, part {was_text}: {cut}",
             f"now {version}'s, as they could not be put back: " + ", ".join(f"{_rel(r)} ({n})" for r, n in left),
             "not replaced: " + ", ".join(_rel(r) for r, _ in FILES if r not in names)]
    if kept:
        parts.append("the old form is kept beside it as .prev: " + ", ".join(kept) if lost
                     else "the old form of each replaced file is kept beside it as .prev")
    if lost:
        parts.append("the old form could not be kept: " + ", ".join(lost))
    return "; ".join(parts + [again])


def copied_from(home):
    """The version the home's copy came from, or None (a copy from before 0.1.2, or unreadable). Two answers: the
    refresh decides on marker(), never on this."""
    return marker(home)[0]


def write_marker(home, version=__version__):
    _write_whole(os.path.join(home, MARKER), f"{version}\n".encode("utf-8"), 0o644)


def misplaced(root, claude_dir, version):
    """Why no start of `version` from the folder `root` refreshes a copy (P390), or None: only a version Claude Code
    installed does, from the folder of its name in the plugin cache."""
    cache = os.path.realpath(os.path.join(claude_dir, "plugins", "cache"))
    r = os.path.realpath(root)
    if not r.startswith(cache + os.sep):
        return "not in the plugin cache"
    return None if os.path.basename(r) == version else f"not named {version}"


def _writable(path):
    """P327: on Windows a read-only file cannot be removed: the mark off each plain file in the refresh's own folder
    `path` and its two; never through a link."""
    from . import leave
    for d in (path, os.path.join(path, "bin"), os.path.join(path, "pitboard")):
        try:
            for n in [] if leave._linked(d) else os.listdir(d):
                st = os.lstat(os.path.join(d, n))
                if stat.S_ISREG(st.st_mode) and not st.st_mode & stat.S_IWRITE:
                    os.chmod(os.path.join(d, n), stat.S_IMODE(st.st_mode) | stat.S_IWRITE)
        except OSError:
            pass


def _remove(home, name):
    """P327: a refresh's folder away with all that is in it. The words for the log where it could not be, once for each
    folder; else None."""
    path = os.path.join(home, name)
    shutil.rmtree(path, ignore_errors=True)
    if not os.path.lexists(path):
        return None
    _writable(path)
    try:
        shutil.rmtree(path)
    except OSError as e:
        if os.path.lexists(path) and _once(home, "kept" + name):
            return f"{name} in Pit Board's home could not be removed ({type(e).__name__}); a later session start tries again"
    return None


def _clear_leftovers(home):
    """Temporary folders left by a hook that was killed mid-refresh, or by a release that could not remove them. P327:
    the words for each that stays, not said before."""
    from . import leave
    now, said = time.time(), []
    try:
        names = os.listdir(home)
    except OSError:
        return []
    for n in names:
        p = os.path.join(home, n)
        if n.startswith(".refresh-") and os.path.isdir(p) and not leave._linked(p):       # P324: never through a link
            try:
                if now - os.stat(p).st_mtime > LEFTOVER_SECONDS:
                    said.append(_remove(home, n))
            except OSError:
                pass
    _forget(home, lambda note: os.path.lexists(os.path.join(home, note[len("kept"):])), "kept.refresh-")
    return [s for s in said if s]


def _staging_folder(home):
    """The refresh's own folder in the home. P329: on Windows it is made with no mode asked, so it takes the home's
    access list, and so do the launcher's files moved from it into the home (a move within one volume keeps a file's
    list): tempfile.mkdtemp asks for 700, which Python with the CVE-2024-4030 fix turns into a protected list there."""
    if os.name != "nt":
        return tempfile.mkdtemp(prefix=".refresh-", dir=home)
    for _ in range(100):
        path = os.path.join(home, ".refresh-" + os.urandom(6).hex())
        try:
            os.mkdir(path)
        except FileExistsError:
            continue
        return path
    raise FileExistsError(f"no free name for the refresh's folder in {home}")


def check_argv(folder):
    """P222: the launcher in `folder`, run as this system starts it. bin/pitboard is a #!/bin/sh file that runs
    launch.py with Python; Windows cannot start such a file (WinError 193), so there launch.py is run by this Python
    itself, as the hooks run it."""
    if os.name == "nt":
        return [sys.executable, "-I", os.path.join(folder, "pitboard", "launch.py"), "version"]
    return [os.path.join(folder, "bin", "pitboard"), "version"]


def _answers(folder, home):
    """(ok, why): does the launcher in `folder` answer its version line against this home?"""
    env = dict(os.environ, PITBOARD_HOME=home)
    try:
        r = subprocess.run(check_argv(folder), stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=CHECK_SECONDS, env=env)
    except subprocess.TimeoutExpired:
        return False, f"did not answer in {CHECK_SECONDS} s"
    except OSError as e:
        return False, f"could not start ({type(e).__name__})"
    first = (r.stdout.splitlines() or [""])[0]
    if r.returncode != 0 or not VERSION_LINE.match(first):
        return False, f"answered exit {r.returncode}"
    return True, ""


def looked(home, root, version):
    """P390: every read a refresh to `version` makes before it writes, in its order, for the refresh and for `pitboard
    version`: ((new, cur, was), None); (None, None) where there is nothing to do (a bad version, no copy); (None, (file,
    why, own)) at the file that stops it: `why` it could not be read, or None where the version's folder does not have
    it; `own` is True for a file of that folder."""
    raw, why = _read3(os.path.join(home, "update", "bad-versions"))
    try:
        bad = [ln.strip() for ln in (raw or b"").decode("utf-8").splitlines()]
    except UnicodeDecodeError as e:
        why = type(e).__name__
    if why:                                                  # P23: could not be read is not an empty list
        return None, ("update/bad-versions", why, False)
    if version in bad:
        return None, None
    new, cur = {}, {}
    for rel, _ in FILES:
        new[rel], why = _read3(os.path.join(root, rel))
        if why:
            return None, (_rel(rel), why, True)
    for rel, _ in FILES:
        cur[rel], why = _read3(os.path.join(home, rel))
        if why:                                              # P23: never replaced unseen, never "new here"
            return None, (_rel(rel), why, False)
    for rel, _ in FILES if launch._vkey(version) >= (0, 1, 3) else LAUNCHER:          # leave.py came with 0.1.3
        if new[rel] is None:
            return None, (_rel(rel), None, True)
    if any(cur[rel] is None for rel, _ in LAUNCHER):
        return None, None                                    # never makes a copy; setup does (leave.py may be new)
    was, why = marker(home)
    if why:                                                  # P23: never "before 0.1.2": no older over a newer copy
        return None, (_rel(MARKER), why, False)
    return (new, cur, was), None


def refresh(home, cfg, root=ROOT, claude_dir=None, version=__version__, tell=None):
    """Refresh the stable copy if plan 1.16 says so. Returns one log text, or None when nothing was done. P317: `tell`,
    a list, gets the line for the person, if there is one; P256: None where no person is there to be told. P327: a
    folder of a refresh that could not be removed is in the log text."""
    kept = []
    said = _refresh(home, cfg, root, claude_dir, version, tell, kept)
    return "; ".join([said or "stable launcher: " + kept.pop(0)] + kept) if said or kept else None


def _refresh(home, cfg, root, claude_dir, version, tell, kept):
    from . import leave
    claude_dir = claude_dir or launch._claude_dir()
    if cfg.get("self_update") is False or misplaced(root, claude_dir, version):
        return None
    found, stop = looked(home, root, version)
    if stop and stop[1]:
        return LEFT.format("this version's " * stop[2] + stop[0], stop[1])
    if not found:
        return None
    new, cur, was = found
    if was is not None and launch._vkey(was) > launch._vkey(version):
        return None                                          # never older over newer
    same = cur == new
    kept += _clear_leftovers(home)
    if same:
        _forget(home)                                        # P317: whoever wrote the files, the refusal is over
    if was == version and same:
        return None                                          # up to date
    was_text = was or "before-0.1.2"
    if same:                                                 # the files are already ours: the marker only
        write_marker(home, version)
        return None
    if held(home, version):                                  # P317: told; not tried again until it can be replaced
        return None
    closed = next((_rel(rel) for rel, _ in FILES if _shut(home, rel)), None) if tell is None else None
    if closed:                                               # P256: not tried at each such start, and still to be told
        return (f"stable launcher: this hook left the copy as it was (it read {was_text} when it started): {closed} "
                "cannot be replaced; the next session start with a person in it tells them")
    tmp = _staging_folder(home)
    try:
        for rel, mode in FILES:
            os.makedirs(os.path.join(tmp, os.path.dirname(rel)), exist_ok=True)
            _write_whole(os.path.join(tmp, rel), new[rel], mode)
        ok, why = _answers(tmp, home)
        if not ok:
            # plan 1.19: what this hook did and what it read; another hook may already have refreshed the copy
            return f"stable launcher: this hook left the copy as it was (it read {was_text} when it started): the {version} launcher {why}"
        olds = {}
        for rel, _ in FILES:                                 # P23: each read again, all before the first write
            olds[rel], why = _read3(os.path.join(home, rel))
            if why:
                return LEFT.format(rel.replace(os.sep, "/"), why)
        for rel, _ in FILES:                                 # P314: each old file staged whole, its own mode kept,
            if olds[rel] is not None:                        # before the first replace, so a cut can be put back
                keep = stat.S_IWRITE if os.name == "nt" else 0       # P327: never read-only on Windows, where a file
                _write_whole(os.path.join(tmp, rel + ".old"), olds[rel],      # so marked is never replaced, so never
                             os.stat(os.path.join(home, rel)).st_mode & 0o7777 | keep)                    # put back
        done = []
        for rel, _ in FILES:
            try:
                leave._move(os.path.join(tmp, rel), os.path.join(home, rel))                             # P288
            except OSError as e:                             # P314: refused (on Windows a read-only file): the copy is
                return _put_back(home, tmp, olds, new, done, rel, e, was_text, version, tell)   # never left half
            done.append(rel)
        try:
            for rel, mode in FILES:                          # all replaced: back up each replaced copy, never our own
                old = olds[rel]
                if old is not None and old != new[rel]:
                    _write_whole(os.path.join(home, rel) + ".prev", old, mode)
            write_marker(home, version)
        except OSError as e:                                 # P314: the copy is new now; never "left as it was"
            return (f"stable launcher {was_text} -> {version}: every file of the copy is {version}'s, but its backup "
                    f"or its version mark could not be written ({type(e).__name__})")
        _forget(home)
        return f"stable launcher {was_text} -> {version}, backup kept"
    finally:
        kept += [w for w in [_remove(home, os.path.basename(tmp))] if w]
# P417: the last line of stablecopy.py.
