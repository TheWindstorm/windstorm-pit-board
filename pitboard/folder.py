"""pitboard setup --folder (plan G18.1, folder mode): Pit Board for the sessions of one folder only.

The plugin with local scope, the Pit Board home if it is missing, and the status line wrapper set in
that folder's .claude/settings.local.json. Never the user's own settings. A record in the folder keeps
the settings file exactly as it was, so the undo can put it back byte for byte. Standard library only.
"""
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import time

from . import launch, leave, oldwrapper
from . import setup as setup_mod
from . import __version__, store

PLUGIN = "windstorm-pit-board@thewindstorm"
RECORD = "pitboard-folder.json"
CLAUDE_LIMIT_SECONDS = 120   # as G21.3
WRAPPER = "status line wrapper"
MINE = "   that file was changed by hand: yours, left as it is"
OLDER = "an older setup wrote the one there; this version's is put in its place"       # P394


class Refused(Exception):
    """The folder is not one setup --folder may change; nothing was changed. `tell`: the person's step, for the
    numbered block printed last (P20), when the step is theirs."""

    def __init__(self, text, tell=()):
        super().__init__(text)
        self.tell = list(tell)


class NotUndone(RuntimeError):
    """P23: a setup for one folder that stopped, and whose undo could not put the folder back; its record stays.
    `tell`: the person's step, for the numbered block printed last (P20)."""

    def __init__(self, text, tell=(), code=6):
        super().__init__(text)
        self.tell, self.code = list(tell), code


class Unusable(RuntimeError):
    """P23: a read that setup --folder hangs a step on gave the third answer: there, and it could not be read or
    looked at. That is never taken for "not there". The text: what, then where, then why, each on a line of its own."""

    def __init__(self, said, where, why=None, to=None):
        super().__init__(f"{said}\n  where: {leave._short(where)}" + (f"\n  why: {why}" if why else "")
                         + (f"\n  the file it leads to: {leave._short(to)}" if to else ""))


NO_READ = 'this folder\'s settings file could not be read; that is never taken for "no settings file".'
NO_LINK = 'this folder\'s settings file is a link to nothing; that is never taken for "no settings file".'
NO_JSON = "this folder's settings file is not JSON text; Pit Board changes no file it cannot read."
NO_FOLDER = 'the folder could not be looked at; that is never taken for "no such folder".'
NO_RECORD = 'this folder\'s own .claude could not be looked into; that is never taken for "not set up here".'
NO_HOME = 'Pit Board\'s own home could not be looked into; that is never taken for "no home yet".'
NO_UNDO = 'this folder\'s record could not be read; that is never taken for "not set up here".'


class NoUndo(Refused):
    """P23: the undo could not read the folder's record: the third answer. Nothing was undone and the record stays."""


def _there(path, link=True):
    """P23: is something at this path? True, or False when nothing is. An OSError of any other kind is the third
    answer and is the caller's to say. With link, a link counts as there wherever it points."""
    try:
        (os.lstat if link else os.stat)(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def _looked(path, said, link=True):
    """_there, with the third answer said: Unusable, naming the path and what it is never taken for."""
    try:
        return _there(path, link)
    except OSError as e:
        raise Unusable(said, path, setup_mod.why(e))


def _home_made(home):
    """Are the launcher's copy and the wrapper both in Pit Board's home? P23: Unusable when one cannot be looked at."""
    return (_looked(os.path.join(home, "bin", "pitboard"), NO_HOME, link=False)
            and _looked(setup_mod.wrapper_path(home), NO_HOME, link=False))


def no_speaker(home):
    """P285: on Windows the setting names statusline.cmd where its path can be named so (P217): "missing" when it is not
    in Pit Board's home, so the home is not whole; "odd" when it cannot be named, which setup says; "" for neither."""
    if sys.platform != "win32" or not setup_mod.CMD_RUNS:
        return ""
    word, odd = setup_mod.speaker_word(home)
    if odd:
        return "odd"
    return "missing" if word and not _looked(setup_mod.speaker_path(home), NO_HOME, link=False) else ""


def older(home):
    """P394: did an older setup write the wrapper in this home? A file a person changed, one that is no wrapper of Pit
    Board's, one that cannot be read, and one from a newer version's setup (by its record) are never written over."""
    try:
        last = (leave.read_object(os.path.join(home, leave.SETUP_RECORD)) or {}).get("version")
        mine, last = launch._vkey(__version__), launch._vkey(last if isinstance(last, str) else "")
        return oldwrapper.read(home) == "other" and not (mine and last and last > mine)
    except leave.Unread:
        return False


def _by_hand(home, newer=False):
    """P394: a wrapper that setup for one folder leaves: changed by hand; with `newer`, a newer version's setup's too."""
    try:
        what = oldwrapper.read(home)
        return what == "hand" or newer and what == "other" and not older(home)
    except leave.Unread:                                  # plan_minimal has said it, and stopped
        return False


def again(folder, home=None, plugin=PLUGIN):
    """P394: is this folder set up already for this home, with a wrapper of an older setup's? Then setup for it writes
    that file anew and nothing else. P285: so too where the home has no statusline.cmd, which the setting names. P408:
    and where the home was deleted, or its launcher copy or wrapper: setup makes them there."""
    home = home or store.home()
    try:
        _, ls, rec = _paths(os.path.realpath(folder))
        d = leave.read_object(rec)                        # P398: with no status line set there, its setup was cut off
        return bool(d) and d.get("plugin") == plugin and (d.get("home") or default_home()) == home \
            and not leave.other_config() and setup_mod.read_back(ls, setup_mod.wrapper_path(home)) is True \
            and (not _home_made(home) or older(home) or no_speaker(home) == "missing")
    except (leave.Unread, OSError, ValueError, Unusable):
        return False


def _bytes(path):
    try:
        return leave.read_bytes(path)
    except leave.Unread:
        return False                                          # never what the plan read


def _write(items, home):
    """P394: the home's steps, written; but where the wrapper there is not the file that the plan read, somebody changed
    it since: nothing is written, and the stop says to run setup once more."""
    it = next((it for it in items if it.name == WRAPPER and not it.action.startswith("keep")), None)
    if it is not None and os.path.lexists(it.path) and _bytes(it.path) != it.was:
        stop = setup_mod.Stopped(items, it, [], setup_mod.Moved("it is not the file that the plan read"))
        stop.tell = [f"Pit Board's setup for one folder stopped, and its steps were taken back: "
                     f"{leave.path_in(it.path)} changed since its plan was read. {setup_mod.PLAN_ANEW}"]
        raise stop
    setup_mod.apply(items, home=home)


def _anew(folder, home, root, make=None):
    """P394, P408: again()'s one step, done; a stop leaves the home as it was (P391)."""
    whole, items = _home_made(home), _home_items(home, root)
    before = setup_mod.HomeBefore(home, items)
    if make:                                              # P398: the command's own call
        setup_mod.hold()
    try:
        if make and not whole:                            # P408, as apply() does it
            make()
            if any(it.action == setup_mod.SPEAKER_LATER for it in items):
                items = _home_items(home, root)
                before.watch(items)
        setup_mod.note(home, folder=folder)
        _write(items, home)                               # last: no later stop calls it undone
    except (OSError, setup_mod.Stopped, Refused) as e:    # P20: with its one step
        left = before.take_back()
        if isinstance(e, Refused):                        # the second plan's own words
            raise
        if not whole:                                     # P408: its many steps are taken back, never "left on disk"
            text, tell = _said(e) + "\n" + ("\n".join(["Left on disk:"] + [f"  {leave._short(p)}" for p in left])
                                            if left else "Nothing changed."), _late(e, folder, _said(e), "")
        elif isinstance(e, OSError):
            text, tell = setup_mod.home_stop_text(e, home, left)
        else:
            e.kept = e.kept or left
            if isinstance(e.error, setup_mod.CtrlC) and not left:
                e.done = []
            text, tell = setup_mod.stopped_text(e, home)
        stop = RuntimeError(text)
        stop.tell, stop.code = tell, _code(e)
        raise stop from e
    if not whole:
        return [f"made the Pit Board home {home}; the user's own status line setting is not touched"] + [
            ln for it in _speaks(items) if it.name_only for ln in _step(it)] + [
            f"{folder} was set up already; nothing in that folder changed."]
    return _written(items) + [f"{folder} was set up already; nothing else changed."]


def _written(items):
    return [ln for it in items for ln in (_step(it) if it.name_only else [
        f"{it.name}: written{' anew' if it.name == WRAPPER else ''}, {leave.told(it.path)}"] + (
        [f"  the one before is kept: {leave._short(it.bak)}"] if it.bak else []))]


def _step(it, pad=""):
    """P285: one step of the home's plan, as setup --minimal says it."""
    return [f"{pad}{it.name}: {leave.told(it.path)}"] + ([f"{pad}   {OLDER}"] if it.name == WRAPPER else []) + [
        f"{pad}   {ln}" for ln in it.action.split("\n")]


def _speaks(items):
    """P285: of a new home's steps, statusline.cmd or the line that says why it cannot be named; none off Windows."""
    return [it for it in items if it.name in (setup_mod.SPEAKER, setup_mod.NO_SPEAKER)]


def default_home():
    return os.path.join(os.path.expanduser("~"), ".pitboard")


def _paths(folder):
    d = os.path.join(folder, ".claude")
    return d, os.path.join(d, "settings.local.json"), os.path.join(d, RECORD)


class Uncounted(Exception):
    """P60: the sessions in a folder could not be counted: the program that would tell did not answer. That is never
    "no sessions" (an exit code, or an empty list, can say "no" for "could not ask")."""


def _asked(argv, name):
    """Run `ps` or `lsof` (20 seconds at most); Uncounted when it could not be started or did not answer in time."""
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except subprocess.TimeoutExpired:
        raise Uncounted(f"{name} did not answer in 20 seconds")
    except (OSError, subprocess.SubprocessError) as e:
        raise Uncounted(f"{name} could not be started ({type(e).__name__})")


def _ps_lines():
    """`pid args` for this user's processes (Linux and macOS both have ps -U -o). P60: its exit code is read.
    Windows has no ps and no os.getuid (W-KILL (c)): said as uncounted, never as "no sessions"."""
    if sys.platform == "win32":
        raise Uncounted("on Windows this version of Pit Board does not count them (Windows has no ps)")
    r = _asked(["ps", "-U", str(os.getuid()), "-o", "pid=,args="], "ps")
    if r.returncode != 0:
        raise Uncounted(f"ps ended with exit {r.returncode}")
    return r.stdout.split("\n")            # P75: a line ends at a line feed only (args can hold U+2028)


def _proc():
    return os.path.isdir("/proc/self")     # Linux; a Mac has no /proc


# Windows' own answer to "is process pid there" (W-KILL (b)): OpenProcess, then a wait of no time. Never os.kill there:
# signal 0 is CTRL_C_EVENT on Windows, sent to every process on the console, so it would interrupt the person's own
# Claude Code session (the family's rule 52 (g)).
_SYNCHRONIZE, _QUERY_LIMITED = 0x00100000, 0x1000
_ERROR_INVALID_PARAMETER = 87          # OpenProcess's answer for a process id that names no process
_WAIT_OBJECT_0 = 0                     # the process has ended (its handle is signalled)


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.OpenProcess.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    k.WaitForSingleObject.restype = wintypes.DWORD
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.CloseHandle.restype = wintypes.BOOL
    return k, ctypes.get_last_error


def _lives_on_windows(pid, kernel32=None):
    """True when process `pid` is there or its state could not be read (the safe side, as an EPERM is on Linux and
    macOS); False only when Windows says no process has that id, or that it has ended."""
    k, last_error = kernel32 or _kernel32()
    h = k.OpenProcess(_SYNCHRONIZE | _QUERY_LIMITED, False, pid)
    if not h:
        return last_error() != _ERROR_INVALID_PARAMETER     # access denied and the rest: there, not ours to read
    try:
        return k.WaitForSingleObject(h, 0) != _WAIT_OBJECT_0
    finally:
        k.CloseHandle(h)


def _lives(pid):
    if sys.platform == "win32":
        return _lives_on_windows(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass                               # it is there, and not ours to signal
    return True


def _ended(pid):
    """P365: whether a process whose folder was not given has ended: its id is gone, or it is held only until its
    parent collects it (a zombie: signal 0 still finds it, and it has no folder any more). Never for one that lives."""
    if not _lives(pid):
        return True
    if _proc():                            # only an ended or ending process has a line here and no folder
        return os.path.isdir(f"/proc/{pid}")
    r = _asked(["ps", "-o", "stat=", "-p", str(pid)], "ps")
    return r.stdout.strip().startswith("Z")


def _cwd_of(pid):
    """The folder process `pid` runs in; None when the process has ended since `ps` listed it. P60: Uncounted when
    it lives and its folder could not be read. On a Mac `lsof` says it; seen on macOS 13 and 27 (2026-11-25): exit 0
    and a line n<folder> for a live process of this account (its warnings on stderr say nothing about this); exit 1
    and nothing for a process that ended, and the same for one it may not read, so that answer says "ended" only
    when the process is really gone."""
    if _proc():
        try:
            return os.path.realpath(os.readlink(f"/proc/{pid}/cwd"))
        except OSError as e:
            if not _lives(pid) or isinstance(e, (FileNotFoundError, ProcessLookupError)) and _ended(pid):
                return None
            raise Uncounted(f"the folder of process {pid} could not be read ({type(e).__name__})")
    r = _asked(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"], "lsof")
    if r.returncode == 0:
        for line in r.stdout.split("\n"):    # P75: a folder's name can hold U+2028
            if line.startswith("n/"):
                return os.path.realpath(line[1:])
    if _ended(pid):
        return None
    raise Uncounted(f"lsof did not give the folder of process {pid} (exit {r.returncode})")


def same_folder(a, b):
    """P186, P187: whether two names, each made real, name one folder. The same name does. Where they differ, the disk
    in the folder itself is asked: on a disk that matches names in any case (a Mac's APFS, Windows), or by a short
    name (Windows' 8.3), two names of one folder are one file there. Never by the name of the system. A name that
    is not there is not the same folder; any other OSError or ValueError is raised for the caller to stop on: "could
    not be read" is never "not the same folder"."""
    if a == b:
        return True
    try:
        return os.path.samefile(a, b)
    except FileNotFoundError:              # one of them is not there (a process ended, a name typed wrong)
        return False


def sessions_in(folder, ps_lines=None, cwd_of=None):
    """Claude Code sessions whose folder is `folder` (P6).

    Counted by the command each process was started as (the first word of its arguments), never by
    the process name: on macOS the process name of a session is its version file (e.g. 2.1.330).
    """
    folder = os.path.realpath(folder)
    found = []
    for line in (ps_lines if ps_lines is not None else _ps_lines()):
        parts = line.split(None, 2)
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        if os.path.basename(parts[1]) != "claude":
            continue
        there = (cwd_of or _cwd_of)(int(parts[0]))
        try:
            same = there is not None and same_folder(there, folder)
        except (OSError, ValueError) as e:  # never counted as elsewhere: that would under-count the folder (P6)
            raise Uncounted(f"the folder of process {parts[0]} could not be compared with this one ({type(e).__name__})")
        if same:
            found.append(int(parts[0]))
    return found


def _load(ls):
    """The folder's settings file: (its text, its object), and (None, {}) when it is not there. P23: Unusable when
    it is there and cannot be opened, is a link to nothing, or is not JSON text; never "no settings file"."""
    try:
        with leave.opened(ls) as f:                          # P285
            raw = f.read()
    except FileNotFoundError:
        if _looked(ls, NO_READ):
            raise Unusable(NO_LINK, ls, to=leave.link_target(ls))
        return None, {}
    except OSError as e:
        raise Unusable(NO_READ, ls, setup_mod.why(e))
    try:
        text = raw.decode("utf-8")
        d = json.loads(leave.bare(text)) if leave.bare(text).strip() else {}
    except ValueError as e:
        raise Unusable(NO_JSON, ls, type(e).__name__)
    if not isinstance(d, dict):
        raise Refused(f"not a JSON object: {ls}\nNothing changed.")
    return text, d


_drop = leave._drop   # one implementation: uninstall's (G18.3)


def _write_atomic(path, text, mode=0o600):
    leave.write_atomic(path, text, mode)                 # P41: opened new at its mode


error_text = leave.error_text   # G18.1 step 6 (P9), shared with uninstall
NOT_SET_UP, ERROR_LINES, WRAP, PROGRESS = leave.NOT_SET_UP, leave.ERROR_LINES, leave.WRAP, leave.PROGRESS


def _claude(args, folder, run=None):
    """Run `claude plugin ...` in the folder; (ok, Claude Code's error when it failed, G18.1 step 6). P56: as
    leave.claude, by the full path found once, in the person's own environment, never under another config folder."""
    run = run or subprocess.run
    named = leave.other_config()
    if named:
        return False, leave.other_config_line(named)
    exe = leave.claude_path()
    if exe is None:
        return False, leave.NO_CLAUDE
    try:
        r, not_run = leave.start_claude(exe, args, run, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True,
                                        text=True, encoding="utf-8", errors="replace",   # P195: UTF-8 on every system
                                        timeout=CLAUDE_LIMIT_SECONDS, env=leave.person_env())   # P56: theirs
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    if r is None:                                            # P290: never started, said as that
        return False, not_run
    return r.returncode == 0, ("" if r.returncode == 0 else error_text(r.stdout, r.stderr))


def _registry_path():
    return os.path.join(leave.claude_dir(), "plugins", "installed_plugins.json")


def installed_here(folder, plugin=PLUGIN, registry=None):
    """True when Claude Code's plugin list has the plugin with local scope for this folder; False when it has not, or
    when there is no list. P106: leave.Unread when the list is there and cannot be read, never "not installed". P412:
    an entry whose path leads through a link now is not this folder's: Claude Code compares that path, letter for
    letter, with the real path of the folder it runs in (seen on Linux). Another spelling with no link is taken for it."""
    registry = registry or _registry_path()
    try:
        with leave.opened(registry, "r", encoding="utf-8-sig") as f:   # P302, P285
            d = json.load(f)
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        raise leave.Unread(f"Claude Code's plugin list could not be read ({type(e).__name__}):\n  {leave._short(registry)}")
    plugins = d.get("plugins", {}) if isinstance(d, dict) else None
    if not isinstance(plugins, dict):
        raise leave.Unread(f"Claude Code's plugin list could not be read (no object of plugins):\n  {leave._short(registry)}")
    entries = plugins.get(plugin) or []
    if not isinstance(entries, list):
        raise leave.Unread(f"Claude Code's plugin list could not be read (no list for {plugin}):\n  {leave._short(registry)}")
    return any(isinstance(e, dict) and e.get("scope") == "local"
               and os.path.realpath(str(e.get("projectPath", ""))) == os.path.realpath(folder)
               and not leave.linked_since([(plugin, "local", str(e.get("projectPath", "")))]) for e in entries)


def _kept(folder, plugin):
    """P412: does Claude Code load this folder's install already, so that setup keeps it? Its list names the folder, and
    a settings file switches the plugin on. Else its own install runs: it does both, also over an entry that is there.
    A settings file that cannot be read is never "on"."""
    if not installed_here(folder, plugin):
        return False
    try:
        return bool(leave.switched_on(leave.Census(), plugin, folder))
    except leave.Unread:
        return False


def unloaded(folder):
    """P413: for a folder that setup set up: (what a person must hear where Claude Code loads nothing of Pit Board's
    there, or None; why that is not known, or None). It loads there by an entry of its list for the account, or for this
    folder as it is now; after a move the entry has the old path."""
    folder = os.path.realpath(folder)
    try:
        rec = leave.read_object(_paths(folder)[2])
        if not rec or any(scope == "user" or os.path.realpath(at) == folder and not leave.linked_since(
                [(name, "local", at)]) for name, scope, at in leave.registry(leave.claude_dir())):
            return None, None
    except leave.Unread as e:
        return None, f"Whether Pit Board's reminders run in this folder is not known: {e}"
    plugin = rec.get("plugin")
    plugin = plugin if isinstance(plugin, str) and not leave.unusual(plugin) else PLUGIN
    return (f"In {leave.path_in(folder)} Pit Board's reminders do not run: Claude Code's plugin list does not name "
            "that folder. That happens when a folder is moved after setup. To put it right, run this, then start a new "
            f"session there:{leave._install_off_step(plugin, 'local', folder, 'install')}"), None


def check(folder, home=None, plugin=PLUGIN, sessions=None):
    """The refusals of the folder mode, step 1. Returns (folder, settings text or None, settings dict)."""
    if leave.unusual(plugin):                             # P96: never into the record, a command or a printed line
        raise Refused("--plugin takes a plugin as Claude Code names it: name@catalog, of letters, digits, '.', '_'\n"
                      "and '-'. That is not what was given.\nNothing changed.")
    try:
        is_folder = stat.S_ISDIR(os.stat(folder).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        is_folder = False
    except OSError as e:                                  # P23: there, and out of reach: never "no such folder"
        raise Refused(f"{Unusable(NO_FOLDER, folder, setup_mod.why(e))}\nNothing changed.")
    if not is_folder:
        raise Refused(f"no such folder: {folder}")
    folder = os.path.realpath(folder)
    home = home or store.home()
    try:
        home_here = same_folder(folder, os.path.realpath(os.path.expanduser("~")))
    except (OSError, ValueError) as e:     # P186: a guard that could not be read is never passed
        raise Refused(f"Pit Board could not tell whether {folder} is the home folder ({type(e).__name__}).\n"
                      "Nothing changed.")
    if home_here:
        raise Refused(f"{folder} is the home folder.\nLocal scope there reaches every session started from it.\n"
                      "Nothing changed.", tell=[            # P20: a folder for the lane is the person's to give
                          f"Pit Board's setup for one folder changed nothing: {leave.path_in(folder)} is your home "
                          "folder, and the plugin set up there would reach every Claude Code session started from "
                          "it. Give the lane its own folder first."])
    try:
        n = len(sessions if sessions is not None else sessions_in(folder))
    except Uncounted as e:                                # P60: said, and a stop; short lines, none is cut
        raise Refused(f"the Claude Code sessions in this folder could not be counted.\n  why: {e}\n"
                      "That is never taken for \"no sessions\": local scope reaches every session in the folder.\n"
                      "Nothing changed.")
    if n > 1:
        raise Refused(f"{n} Claude Code sessions run in {folder}.\nLocal scope would reach all of them. "
                      "Nothing changed.", tell=[            # P20: as above
                          f"Pit Board's setup for one folder changed nothing: {n} Claude Code sessions run in "
                          f"{leave.path_in(folder)}, and the plugin set up there would reach all of them. Give this "
                          "lane its own folder first."])
    cd, ls, rec = _paths(folder)
    try:                                                  # P391: before anything is made
        setup_mod.folder_there(cd, "setup for this folder")
    except setup_mod.Stop as e:
        raise Refused(str(e), tell=e.tell) from None
    try:                                                  # P23: each read has its third answer, said as that
        if _looked(rec, NO_RECORD, link=False):
            line = str(leave.keeps_step(folder, home)).replace("\n", "\n  ")               # P408
            told, why = unloaded(folder)                  # P413
            raise Refused(f"already set up here: {rec}" + (f"\n{why}" if why else "") + (
                "" if told else f"\nUndo it first (the asks stay):\n  {line}"), tell=[told] if told else ())
        try:
            to = leave.through_link(ls)                   # P144: a link's file, before the first write anywhere
        except leave.LinkStop as e:
            if e.found != leave.LINK_FOUND["absent"][0]:
                raise
        else:
            if to != ls:                                  # P144: Claude Code's own install for one folder was seen
                raise leave.LinkStop(ls, to, *leave.LINK_FOUND["folder"])   # not to write through a link
        text, d = _load(ls)                               # P23's own refusal for a link to nothing stands
    except Unusable as e:
        raise Refused(f"{e}\nNothing changed.")
    except leave.LinkStop as e:
        raise Refused(f"{e}\nNothing changed.", tell=[leave.link_told(e, "setup for this folder")]
                      + (leave.hide_steps(e.target, "setup done") if e.cmd else [])) from None      # P376
    near = setup_mod._nearest(cd)[0]                    # P391
    if os.path.isdir(near) and setup_mod._can_write(near) is False:
        raise Refused(f"no write permission in {leave._short(near)}{setup_mod._mode(near)}.\nNothing changed.", tell=[
            setup_mod.told(f"changed nothing: it cannot write to {leave.path_in(near)}",
                           "Give yourself write permission there")])
    if "statusLine" in d:
        raise Refused("this folder sets its own statusLine; the wrapper wraps only the shared one.\nNothing changed.")
    if (d.get("enabledPlugins") or {}).get(plugin) is not None:
        raise Refused(f"{plugin} is already set here.\nNothing changed.")
    if (d.get("env") or {}).get("PITBOARD_HOME") not in (None, home):
        raise Refused("this folder's settings set another PITBOARD_HOME.\nNothing changed.")
    try:
        setup_mod.wrapper_word(home)                    # P99 (a): refused here, before the record is written
    except ValueError as e:
        raise Refused(str(e))
    try:
        _home_made(home)                                  # P23: asked here, before the first write anywhere
    except Unusable as e:
        raise Refused(f"{e}\nNothing changed.")
    named = leave.other_config()
    if named:                                             # P56: claude plugin acts only on the list Pit Board reads
        raise Refused(f"Claude Code here runs under another config folder: {leave._short(named)} "
                      "(CLAUDE_CONFIG_DIR).\nPit Board does not work there in this version: it works with Claude "
                      f"Code's default one,\n{leave._short(leave.claude_dir())}.\nNothing changed.",
                      tell=["Pit Board's setup for one folder changed nothing: Claude Code here runs under "    # P171
                            f"another config folder, {leave.path_in(named)}, and Pit Board works only with Claude "
                            "Code's default one in this version. There is no step for Pit Board to name."])
    return folder, text, d


def _code(e):
    """P398: 130 for a stop by Ctrl-C, as a shell reports one; 6 for any other."""
    return leave.INTERRUPTED if isinstance(getattr(e, "error", e), setup_mod.CtrlC) else 6


def _said(e):
    """P391: an error in words: never a bare system error with its number."""
    if _code(e) == leave.INTERRUPTED:
        return "stopped by Ctrl-C"
    return (f"{setup_mod.why(e)}: {leave._short(_TMP.sub('', e.filename))}" if isinstance(e, OSError)
            and isinstance(e.filename, str) else str(e))


_TMP = re.compile(r"\.\d+\.tmp$")                            # leave.write_atomic's name for a file not whole yet
ONCE_MORE = "then run setup for that folder once more."


def _late(e, folder, first, rest):
    """P391, P393: the one step of a setup that stopped after a write and was undone, where the stop names none."""
    if _code(e) == leave.INTERRUPTED or leave.NOT_SET_UP in " ".join(rest.split()):     # P398: nothing to put right;
        # its own lines hold the step already
        return None
    if isinstance(getattr(e, "error", None), setup_mod.Moved):
        first, step = f"{leave.path_in(e.at.path)} changed since its plan was read", setup_mod.PLAN_ANEW
    else:
        step = getattr(e, "step", None) or "Put that right, " + ONCE_MORE
    return [f"Pit Board's setup for {leave.path_in(folder)} was undone: {first.partition(';')[0]}. {step}"]


def _stop(text, step):
    e = RuntimeError(text)
    e.step = step
    return e


def _home_items(home, root=None):
    """P391: the plan of Pit Board's home for one folder, asked before the first write anywhere: what the account's
    settings file or the home itself would refuse later is a refusal here. Every step where the home is not made yet,
    but for a wrapper a person changed; else [], or the wrapper alone where an older setup wrote it (P394), with
    statusline.cmd where the home has none, or the line that says why it cannot be named (P285)."""
    try:
        setup_mod.folder_there(leave.claude_dir(), "setup for this folder")
        setup_mod.home_there(home, "setup for this folder")  # P406
        made, old, lacks = _home_made(home), older(home), no_speaker(home)
        wanted = [WRAPPER] * old + [setup_mod.SPEAKER] * (lacks == "missing")          # of a home that is made
        items = [] if made and not wanted else setup_mod.plan_minimal(home=home, root=root, setting=False)
        items = [it for it in items if (it.name in wanted if made else it.name != WRAPPER or not _by_hand(home, True))]
        items += [setup_mod.speaker_item(home, None)] if made and lacks == "odd" else []
        rec = setup_mod.Item("", os.path.join(home, leave.SETUP_RECORD), "write")
        setup_mod.ask_first([setup_mod.Item("", os.path.abspath(i.path), i.action, close=i.close, name_only=i.name_only)
                             for i in items + [rec]])         # by its full path: PITBOARD_HOME can be a relative one
        return items
    except (Unusable, ValueError, OSError) as e:
        raise Refused(_said(e).replace("\nNothing changed.", "") + "\nNothing changed.",
                      tell=getattr(e, "tell", ())) from None


def precheck(folder, home=None, plugin=PLUGIN, sessions=None, root=None):
    """Every refusal of --apply, before the first write anywhere (Pit Board's home too): check()'s, and P106: a plugin
    list that is there and cannot be read. Returns (the folder, whether the plugin is installed for it)."""
    if again(folder, home, plugin):                       # P394: nothing in the folder changes
        _home_items(home or store.home(), root)
        return os.path.realpath(folder), True
    folder = check(folder, home, plugin, sessions)[0]
    try:
        here = installed_here(folder, plugin)
    except leave.Unread as e:
        raise Refused(f"{e}\nSetup cannot tell whether the plugin is installed for this folder.\nNothing changed.")
    _home_items(home or store.home(), root)
    return folder, here


def _makes(n, home, items):
    return [f"{n}. Pit Board home: {home}", "   create: config file, stable launcher copy, status line wrapper "
            "(the user's own status line setting is not touched)"] + [
            ln for it in _speaks(items) for ln in _step(it, "   ")]                                         # P285


def plan(folder, home=None, plugin=PLUGIN, sessions=None, root=None):
    """The numbered plan for one folder (nothing changes). Raises Refused."""
    home = home or store.home()
    if again(folder, home, plugin):                       # P394
        items = _home_items(home, root)
        lines = [f"already set up here: {_paths(os.path.realpath(folder))[2]}",
                 "One step is left:" if len(items) == 1 or not _home_made(home) else f"{len(items)} steps are left:"]
        if not _home_made(home):                          # P408
            return lines + _makes(1, home, items) + ([f"   the wrapper: {setup_mod.wrapper_path(home)}", MINE]
                                                     if _by_hand(home) else [])
        for n, it in enumerate(items, 1):
            head, *rest = _step(it)
            lines += [f"{n}. {head}"] + rest
        return lines
    folder, text, d = check(folder, home, plugin, sessions)
    items = _home_items(home, root)                          # P391
    cd, ls, rec = _paths(folder)
    lines = [f"1. record: {rec}", "   create (the folder's settings as they are now, for the undo)",
             f"2. plugin {plugin}, local scope, this folder only"]
    try:
        if _kept(folder, plugin):
            lines.append("   already installed here: kept")
        else:                                                # P109: what that install leaves outside the folder
            gi = leave._short(leave.git_ignore())
            exe = leave.claude_path()                        # P56: the claude it runs, named
            lines += [leave.kept(f"   {leave._shell(exe)} plugin install --scope local") if exe else   # P157
                      f"   claude plugin install --scope local: {leave.NO_CLAUDE}, so --apply stops at this step",
                      f"   Claude Code's own install for one folder makes {gi}, or adds a line to it,",
                      "   so that git does not list .claude/settings.local.json. That is Claude Code's doing:",
                      "   Pit Board never edits or removes that file, and uninstall names it as kept."]
    except leave.Unread as e:                                # P106: said in a line of its own, never "not installed"
        lines += [f"   {ln}" for ln in str(e).split("\n")] + [   # P56: the path on a line of its own (G6.8)
                  "   so setup cannot tell whether the plugin is installed here;",
                  "   --apply changes nothing in this folder until that list can be read"]
    n = 3
    if not _home_made(home):
        lines += _makes(n, home, items)
        n += 1
    lines += [f"{n}. folder status line: {ls}",
              "   set statusLine.command to the wrapper, as one word" + ("" if text is None else " (the rest of the file is kept)")]
    lines += [f"   the wrapper: {setup_mod.wrapper_path(home)}"]
    lines += [MINE] if _by_hand(home) else []                # P394, P362
    if home != default_home():
        lines.append(f"   and env.PITBOARD_HOME = {home}")
    for it in items if _home_made(home) else []:             # P394, P285
        n += 1
        head, *rest = _step(it)
        lines += [f"{n}. {head}"] + rest
    return lines


def must_hear(folder, home=None, plugin=PLUGIN):
    """P28: what a person must hear before setup for one folder changes anything, each line a fact that stands by
    itself; the last names the way back for that folder, its command alone on a line of its own."""
    home = home or store.home()
    folder = os.path.realpath(folder)
    anew = [f"Pit Board's setup writes its status line file, {leave.path_in(setup_mod.wrapper_path(home))}, anew: an "
            "older setup wrote the one there, which is kept beside it as a backup. Every status line that runs that "
            "file then runs the new one; no settings file changes for it."] if older(home) else []       # P394
    if _home_made(home) and no_speaker(home) == "missing":   # P285
        anew.append(f"Pit Board's setup makes {leave.path_in(setup_mod.speaker_path(home))}, the file that a status "
                    "line setting of this Pit Board home names on Windows. It is not there now.")
    files = [] if _home_made(home) else [f"Pit Board's own files go in {leave.path_in(home)}; your account's own "
                                         "status line setting is not touched."]
    if again(folder, home, plugin):
        told = unloaded(folder)[0]                           # P413
        return files + anew + ([told] if told else []) + [_way_back(folder, home)]
    here = _kept(folder, plugin)
    lines = [f"Pit Board's setup for one folder sets Pit Board up in {leave.path_in(folder)} only: "
             + ("the plugin is already installed for that folder, and" if here else
                "Claude Code installs the plugin for that folder, and")
             + " the folder's own settings file gets Pit Board's status line."]
    if not here:                                             # P109
        lines.append(f"Claude Code's own install makes {leave.path_in(leave.git_ignore())}, or adds a line to it, so "
                     "that git does not list the folder's settings file. Pit Board never edits or removes that file.")
    return lines + files + anew + [_way_back(folder, home)]


def _way_back(folder, home):
    words = ["uninstall", "--folder", folder, "--apply"]     # P20: on Windows in each shell's own form (P216)
    step = leave.person_step(f"{leave._shell(os.path.join(home, 'bin', 'pitboard'))} {shlex.join(words)}",
                             [leave._python_argv(os.path.join(home, "pitboard", "launch.py")) + words])
    return leave.way_back(step, "it takes Pit Board off that folder and keeps your asks.")


def apply(folder, home=None, plugin=PLUGIN, sessions=None, root=None, run=None, make=None):
    """G18.1 folder mode, steps 1 to 6. Returns the lines to print. Raises Refused (nothing changed) or RuntimeError
    (undone). P391: every refusal comes before the first write, which is `make`: Pit Board's home."""
    home = home or store.home()
    folder, here = precheck(folder, home, plugin, sessions, root)
    if again(folder, home, plugin):                          # P394
        return _anew(folder, home, root, make)
    _, text, d = check(folder, home, plugin, sessions)
    made, items = _home_made(home), _home_items(home, root)
    before = setup_mod.HomeBefore(home, items)
    cd, ls, rec = _paths(folder)
    had = os.path.isdir(cd)
    mode = None if text is None or os.name == "nt" else leave.mode_of(ls) & 0o777   # P347: for uninstall's words
    gi = leave.git_ignore()                                  # P109: whether it was there before, kept in the record
    try:
        gi_before = _there(gi)
    except OSError:                                          # P23: it could not be seen: null, never "was not there"
        gi_before = None
    record = json.dumps({"plugin": plugin, "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                         "settings_local_before": text, "settings_local_mode": mode, "claude_dir_existed": had,
                         "home": home, "git_ignore": {"path": gi, "was_there": gi_before},
                         "installed_before": bool(here)}, indent=1) + "\n"             # setup's own undo leaves it
    out, run, begun = [], setup_mod.at_once(run or subprocess.run), False
    try:
        if make:
            make()
        if any(it.action == setup_mod.SPEAKER_LATER for it in items):   # P217, P285: named now that the home is made
            store.own_dir(home)
            items = _home_items(home, root)
            before.watch(items)
        setup_mod.between()                                  # P398
        setup_mod.note(home, folder=folder)                  # P398: before the folder's record, so that `pitboard
        os.makedirs(cd, exist_ok=True)                       # uninstall` finds this folder from then on (G18.3)
        _write_atomic(rec, record)
        begun = True
        if here and _kept(folder, plugin):                   # P412
            out.append(f"plugin {plugin}: already installed for {folder}; kept")
        else:
            ok, tail = _claude(["plugin", "install", plugin, "--scope", "local"], folder, run)
            if not ok:                                       # P290: a program never started is not "failed"
                never = tail.startswith(leave.CMD_NOT_RUN)
                raise _stop("claude plugin install " + (tail if never else f"failed\n{tail}"),
                            "Put right what stopped it, as named above, " + ONCE_MORE)
            try:                                             # P56: read what it did (C13); go on only on "as set"
                listed = installed_here(folder, plugin)
            except leave.Unread as e:                        # P106's own stop for that list, and undone
                raise _stop(f"claude plugin install ended without an error\n{e}\n"
                            "Setup cannot tell whether the plugin is installed for this folder.",
                            f"Claude Code's plugin list, {leave.path_in(_registry_path())}, could not be read after it. "
                            "Put right what stops that, " + ONCE_MORE)
            if not listed:                                   # the person's own read is the one step
                e = RuntimeError("claude plugin install ended without an error\n"
                                 "  Claude Code's plugin list, read after, does not name it for this folder\n"
                                 f"  the list: {leave._short(_registry_path())}")
                e.tell = ["Pit Board's setup for this folder was undone and the folder's settings were put back. "
                          "Claude Code's install ended without an error, but its plugin list, read after, does not "
                          "name Pit Board for this folder, so what Claude Code did with the install is not known to "
                          "Pit Board. To see what Claude Code has installed, run this in that folder:\n"
                          "claude plugin list"]
                raise e
            out.append(f"plugin {plugin}: installed for {folder} only")
            if gi_before is False and os.path.lexists(gi):   # P109: said when it is true, as Claude Code's doing
                out += [f"{leave._short(gi)} is new since this setup began: Claude Code's own install for one",
                        "folder makes it, so that git does not list .claude/settings.local.json. It is Claude",
                        "Code's and yours; Pit Board never edits or removes it."]
        if not made and items:                               # P391: planned before the first write
            _write(items, home)
            out.append(f"made the Pit Board home {home}; the user's own status line setting is not touched")
            out += [ln for it in _speaks(items) if it.name_only for ln in _step(it)]                      # P285
        try:
            then, now = _load(ls)
        except Unusable as e:                                # P23: a file that cannot be read is never written over
            raise RuntimeError("the folder's settings could not be read after the install\n" + str(e).split("\n", 1)[1])
        lost = ("is not there any more" if then is None and text is not None else        # P381: another program's
                "is empty now" if then is not None and not then.strip() and (text is None or text.strip()) else None)
        if lost:                                             # write that is not at its end is never written over
            raise _stop(f"this folder's settings file {lost}; setup wrote nothing over it", setup_mod.PLAN_ANEW)
        if "statusLine" in now:                              # P381: none was there when this setup began
            raise _stop("this folder got a statusLine of its own while setup ran; setup wrote nothing over it",
                        f"If you want Pit Board's there, take that one out of {leave.path_in(ls)}, " + ONCE_MORE)
        now["statusLine"] = {"type": "command", "command": setup_mod.wrapper_word(home),   # P99: one shell word
                             "padding": 0, "refreshInterval": 5}
        if home != default_home():   # the home rides in the folder's settings, so any restart keeps it
            now.setdefault("env", {})["PITBOARD_HOME"] = home
        leave.write_settings(ls, json.dumps(now, indent=2) + "\n", leave.mode_of(ls))   # P26: its mode kept
        if setup_mod.read_back(ls, setup_mod.wrapper_path(home)) is not True:   # P99 (b): said only after the read
            raise RuntimeError("the folder's status line setting was not read back as the path of Pit Board's wrapper")
        if not _home_made(home):                             # P407: an uninstall in another window, say
            raise _stop("Pit Board's own files were taken out of its home while setup ran",
                        "Run setup for that folder once more: it makes them anew.")
        out.append(f"folder status line: {ls}")
        if made:                                             # P394: last, so that no later stop calls it undone
            _write(items, home)
            out += _written(items)
        setup_mod.between()                                  # P398
    except Exception as e:
        try:
            if begun and not _there(rec):              # P398, P407: an uninstall in another window took it with it
                os.makedirs(cd, exist_ok=True)
                _write_atomic(rec, record)
            undo(folder, run=run, by_setup=True)       # an install that was there before this setup is left as it was
            failed = None
        except NoUndo:                             # P23: said below as NOT undone, with the one next step
            failed = None
        except Exception as u:  # noqa: BLE001     # P379: the undo's own error never takes the first one's place
            failed = u
        first, _, rest = _said(e).replace("\nNothing changed.", "").partition("\n")   # "; undone" on the first line,
        try:                                       # the error below it
            left = _there(rec)
        except OSError:
            left = True
        if left and before.new:                    # P391: the next run needs it
            rest += ("\n" if rest else "") + f"Pit Board's home, which this run wrote in, stays: {leave._short(home)}"
        if left and failed is not None:            # P379: both are said, and what is left
            raise _both(first, rest, failed, folder, ls, rec, text, home) from None
        if left:                                   # P23: "undone" is said only when the folder was put back
            raise NotUndone(f"{first}; NOT undone" + (f"\n{rest}" if rest else "") + "\n" + "\n".join([
                "The undo stopped before this folder's settings were put back. Its record stays for the next run.",
                f"  the settings: {leave._short(ls)}", f"  the record: {leave._short(rec)}"]), tell=[
                f"Pit Board's setup for {leave.path_in(folder)} stopped ({first}), and its undo could not put "
                f"that folder's settings back. Put right what stops {leave.path_in(ls)} or its record, "
                f"{leave.path_in(rec)}, being read, then run:\n"
                f"{leave.keeps_step(folder, home)}"], code=_code(e))     # P20: the person's step, printed last
        if not had and os.path.isdir(cd) and not os.listdir(cd):        # P391: no record in it yet
            os.rmdir(cd)
        more = [f"Pit Board's home stays, with what this run made in it: another program uses it by now, or it could\n"
                f"not be taken away.\n  home: {leave._short(home)}"] if before.take_back() else []
        if gi_before is False and os.path.lexists(gi):
            more.append(f"Claude Code's own install made {leave._short(gi)}; it is Claude Code's, and it stays.")
        if _code(e) == leave.INTERRUPTED and _settings_now(ls, text) == AS_BEFORE:             # P398
            rest = f"This folder's settings{'' if more else ' and Pit Board' + chr(39) + 's home'} are as they were."
        undone = RuntimeError("\n".join([f"{first}; undone"] + ([rest] if rest else []) + more))
        undone.code = _code(e)
        undone.tell = getattr(e, "tell", None) or _late(e, folder, first, rest)    # P56: cli prints the step last
        raise undone
    try:                                                     # P400: "only" where Claude Code's list holds no other
        alone = all(scope == "local" and os.path.realpath(at) == folder
                    for _, scope, at in leave.registry(leave.claude_dir()))
    except leave.Unread:
        alone = False
    out += [f"Pit Board is on in {folder}{' only' if alone else ''}.", "A session started (or resumed) there picks it up."]
    return out


AS_BEFORE = "as they were before"


def _settings_now(ls, before):
    try:
        same = leave.read_bytes(ls) == (None if before is None else before.encode("utf-8"))
    except leave.Unread:
        return "could not be read"
    return AS_BEFORE if same else "not put back"


def _both(first, rest, failed, folder, ls, rec, before, home):
    """P379: a setup for one folder that stopped, and whose undo stopped too: what failed first, that it is NOT
    undone and why, what is left, and the one next step."""
    at = failed.filename if isinstance(getattr(failed, "filename", None), str) else None
    why = (setup_mod.why(failed) if isinstance(failed, OSError)
           else str(failed).split("\n", 1)[0] or type(failed).__name__)
    state = _settings_now(ls, before)
    if _code(failed) == leave.INTERRUPTED:                   # P398
        return NotUndone(f"{first}; NOT undone" + (f"\n{rest}" if rest else "") + "\n" + "\n".join([
            "A second Ctrl-C stopped the undo. This folder's record stays for the next run.",
            f"  the settings, {state}: {leave._short(ls)}", f"  the record: {leave._short(rec)}"]), tell=[
            f"Pit Board's setup for {leave.path_in(folder)} was stopped by Ctrl-C, and so was its undo. To take Pit "
            f"Board off that folder, run:\n{leave.keeps_step(folder, home)}"], code=leave.INTERRUPTED)
    return NotUndone(f"{first}; NOT undone" + (f"\n{rest}" if rest else "") + "\n" + "\n".join([
        "The undo stopped too. This folder's record stays for the next run."] + (
        [f"  where: {leave._short(at)}"] if at else []) + [
        f"  why: {why}", f"  the settings, {state}: {leave._short(ls)}", f"  the record: {leave._short(rec)}"]), tell=[
        f"Pit Board's setup for {leave.path_in(folder)} stopped ({first}), and its undo stopped too ({why}"
        + (f", at {leave.path_in(at)}" if at else "") + "). Put that right, then run:\n"
        + leave.keeps_step(folder, home)])


def undo(folder, run=None, envhome=None, by_setup=False):
    """Uninstall the plugin from the folder and put its settings back: G18.3's `uninstall --folder DIR`, which
    is leave.folder_undo. Returns the lines to print; raises Refused when the folder has no record, and NoUndo (a
    Refused) when its record is there and could not be read (P23)."""
    rec = _paths(os.path.realpath(folder))[2]
    try:
        lines, _ = leave.folder_undo(folder, run=run, envhome=envhome or store.home(), by_setup=by_setup)
    except leave.NoRecord as e:
        raise Refused(f"no readable record at {rec}: setup --folder did not set up here ({e})")
    except leave.Unread as e:
        why = str(e)
        raise NoUndo(str(Unusable(NO_UNDO, rec, why[len(rec) + 1:] if why.startswith(rec + " ") else why)))
    return lines
# P417: the last line of folder.py.
