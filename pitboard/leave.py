"""pitboard uninstall (plan G18.3, P17): take Pit Board, and everything it made, off this computer.

One way of leaving for the plugin and for the stable copy: this file uses the standard library only and imports
nothing else of Pit Board, so `$PITBOARD_HOME/pitboard/leave.py` runs it to the end with no plugin folder anywhere
(after Claude Code's own `plugin uninstall`, and after Claude Code removed the orphaned folder too). The launcher
runs it for `uninstall`; `cli.main()` does too, for a launcher copy from before 0.1.3.

Plan first; `--apply` does it. Every read a step hangs on answers yes, no or could not be read; on the third
nothing is deleted, emptied or reported gone (exit 11). What is the person's stays and is counted: their asks
(lanes/, lanes.json) and the record of what Pit Board did (logs/, setup's backups of their settings files). Setup's
own record (setup-record.json) is Pit Board's: it goes last, once every step before it was done, and then the home
too when it is empty (P48). `--delete-asks-and-log` deletes the asks and the log, only at a terminal, when the person
types the count. No line printed is a recursive delete. The last thing printed is a census; a second run is safe.
"""
import errno
import json
import ntpath
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import time

try:
    import fcntl
except ImportError:            # not POSIX: Windows, where Pit Board's writers lock one byte with msvcrt (P336)
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

PLUGIN = "windstorm-pit-board"
FOLDER_RECORD = "pitboard-folder.json"
SETUP_RECORD = "setup-record.json"
WRAPPER = "statusline.sh"
WRAPPER_WIN = "statusline.py"    # W-SEGMENT: the wrapper on Windows, in Python (pitboard/winline.py)
WRAPPER_CMD = "statusline.cmd"   # P217: beside it on Windows, what the setting names; says so when no Python starts
MARK = "# pitboard-original-command: "
CLAUDE_LIMIT_SECONDS = 120     # as G21.3
LOCK_WAIT_SECONDS = 3          # as G2.3 for commands
VIEWS = "views"                # P88: the folder of the pages Pit Board writes for a person to read (the page of the asks)
PAGE_MARK = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="generator" content="Windstorm Pit Board">'
TOOL = ("bin", "pitboard", WRAPPER, WRAPPER_WIN, WRAPPER_CMD, "config.json", "update", "state", VIEWS)   # what Pit Board made in a home, to go
PERSON = ("lanes", "lanes.json", "logs", SETUP_RECORD)                   # the person's, to keep and count
INCOMPLETE, BUSY, USAGE = 11, 7, 2
# P40 (the family's rule 23): what Pit Board makes in its home, by name, one level into its own folders. A home that
# holds anything else, or is the person's home folder, is not Pit Board's alone: setup refuses it and uninstall
# removes nothing from it.
_S = r"(\.prev|\.bak-[0-9-]+|\.tmp|\.[0-9]+\.tmp)?"
OWN_NAMES = {
    "": re.compile(r"(bin|pitboard|state|update|views|lanes|logs|statusline\.(sh|py|cmd)|config\.json|lanes\.json|lanes\.json\.lock|"
                   r"setup-record\.json)" + _S + r"|\.refresh-.+"),
    "bin": re.compile(r"pitboard" + _S),
    "pitboard": re.compile(r"(launch\.py|leave\.py|copied-from|__pycache__)" + _S),
    "state": re.compile(r"[a-z0-9][a-z0-9-]*\.(json|activity|wake|page-told|reminded|seg)" + _S + r"|permission-open"),
    "update": re.compile(r"(last-check\.json|good-versions|bad-versions|pin|minute|last-seen-version|generation-shown)"
                         + _S),
    "lanes": re.compile(r"[a-z0-9][a-z0-9-]*\.(jsonl|lock)" + _S),
    "logs": re.compile(r"pitboard\.log(\.[0-9]+)?" + _S),
    "pitboard/__pycache__": re.compile(r"[A-Za-z0-9_.-]+\.pyc"),
    "update/generation-shown": re.compile(r"[A-Za-z0-9_.-]+"),
    VIEWS: re.compile(r"[A-Za-z0-9_.-]+"),                  # P88: and only a file page_file() shows to be a page
}


def page_file(path):
    """P88, P120 (the maintainer's limit): in views/ a copy takes as Pit Board's only what it can show to be Pit
    Board's: a plain file, never a link and never a folder, that begins with the first line Pit Board gives every
    page it writes. Read, never assumed; a file that cannot be read is not shown to be Pit Board's. Nothing behind a
    link is opened."""
    return page_read(path)[0]


def page_read(path):
    """P375: page_file's answer and, where it is no because what lies there could not be read, the error: (answer,
    error or None). A link and a folder are told by their kind, with no error (Windows opens no folder as a file)."""
    try:
        if link_entry(path) or stat.S_ISDIR(os.lstat(path).st_mode):          # P326: Windows has no O_NOFOLLOW
            return False, None
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as e:
        return False, e
    try:
        want = (PAGE_MARK + "\n").encode("utf-8")
        return stat.S_ISREG(os.fstat(fd).st_mode) and os.read(fd, len(want)) == want, None
    except OSError as e:
        return False, e
    finally:
        os.close(fd)


def entry_word(path):
    """What lies at `path` itself, in a word or two for a person; nothing behind a link is asked."""
    try:
        st = os.lstat(path)
        if link_entry(path):                                  # P326: a junction too, whose mode says a folder
            return "a link"
    except OSError:
        return "an entry that cannot be read"
    if stat.S_ISDIR(st.st_mode):
        return "a folder"
    if stat.S_ISREG(st.st_mode):
        return "an empty file" if st.st_size == 0 else "a file"
    return "not a plain file"


def home_folder_answer(home):
    """P312: is `home` the person's home folder: ("yes", None), ("no", None), or ("could not tell", the error) where
    the real path of either could not be read (on Windows over ssh, a link the account made: Windows error 448)."""
    try:
        return ("yes" if os.path.realpath(home) == os.path.realpath(_home_dir()) else "no"), None
    except OSError as e:
        return "could not tell", e


def is_home_folder(home):
    return home_folder_answer(home)[0] != "no"                # could not tell: acted on as the person's (refuse, keep)


def cannot_tell_text(home, e, told=False):
    """P312: the words for "could not tell", never "it is your home folder": the path (marked in a tell line) and
    Windows' error number, or the system's words elsewhere."""
    return f"Pit Board could not read whether {path_in(home) if told else _short(home)} is your home folder ({_err_words(e)})"


def _err_words(e):
    """P312: Windows' error number, or the system's words where there is none."""
    w = getattr(e, "winerror", None)
    return f"Windows error {w}" if w else (getattr(e, "strerror", None) or type(e).__name__)


def link_entry(path):
    """P324: an entry Pit Board never goes into nor deletes through: True for a symbolic link, or on Windows a
    name-surrogate reparse point (a junction, a mount point), which os.path.islink does not see; False for any other
    entry (a cloud placeholder and a deduplicated file are not links), and for none. Read by os.lstat, which does not go
    through the entry; where it cannot read it, its OSError is raised, for the caller to say as could not be read."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_reparse_tag", 0) & 0x20000000)   # IO_REPARSE_TAG_*: name
                                                                                             # surrogate bit


def _links_in(home, rel, out):
    """P324: inside a `.refresh-` folder, which is Pit Board's own whatever its names: each link there, named as not
    Pit Board's, and each folder that could not be read; never gone into."""
    def unread(e):
        out.append((_slashed(os.path.relpath(e.filename, home)) if e.filename else rel, e))
    for d, dirs, files in os.walk(os.path.join(home, rel), onerror=unread):
        for n in sorted(dirs) + sorted(files):
            full = os.path.join(d, n)
            try:
                if link_entry(full):
                    out.append((_slashed(os.path.relpath(full, home)), None))
            except OSError as e:
                out.append((_slashed(os.path.relpath(full, home)), e))
        dirs[:] = [n for n in dirs if not _linked(os.path.join(d, n))]


def _linked(path):
    """link_entry, where an entry that could not be read counts as one: never gone into."""
    try:
        return link_entry(path)
    except OSError:
        return True


def _home_walk(home):
    """P40's read of `home`, in its order: (name, None) for a path Pit Board does not make, (name, the error) for a
    folder that could not be listed. Names are relative to the home, with "/" whatever the system (P204)."""
    out = []

    def walk(rel):
        here = os.path.join(home, rel) if rel else home
        try:
            names = sorted(os.listdir(here))
        except FileNotFoundError:
            return
        except OSError as e:
            out.append((rel or ".", e))
            return
        pat = OWN_NAMES.get(rel)
        for n in names:
            sub = f"{rel}/{n}" if rel else n
            full = os.path.join(here, n)
            try:
                linked = link_entry(full)                     # P324: a junction too, which islink does not see
            except OSError:                                   # its kind unread: as before, the read that needs it says
                linked = False                                # so (P23); every road that deletes takes it for a link
            if pat is None or not pat.fullmatch(n) or linked:
                out.append((sub, None))
            elif rel == VIEWS and not page_file(full):        # a folder there, or a file without the page's line
                out.append((sub + ("/" if os.path.isdir(full) else ""), None))
            elif os.path.isdir(full):
                if sub in OWN_NAMES:
                    walk(sub)
                elif sub.startswith(".refresh-"):
                    _links_in(home, sub, out)                  # P324: its own, but a link in it is not
                else:
                    out.append((sub + "/", None))
    walk("")
    return out


def foreign(home):
    """P40: the paths in `home`, relative to it, that Pit Board does not make, read one level into its own folders.
    A folder that cannot be listed is named as could not be read: never taken for empty, so nothing there is deleted
    (P283 keeps this list whole for every road that deletes)."""
    return [n if e is None else f"{n} (could not be read: {type(e).__name__})" for n, e in _home_walk(home)]


def home_read(home):
    """P283: the home's read in two parts, for the words said to the person: (the paths that are not Pit Board's, the
    folders that could not be read, as [(name, error)]). A path that could not be read is never said to be not Pit
    Board's."""
    walked = _home_walk(home)
    return [n for n, e in walked if e is None], [(n, e) for n, e in walked if e is not None]


def not_deleted_why(home):
    """P40: why a home's asks and log were not offered for deleting, or "" when nothing stands in the way. P283: a
    folder that could not be read is said as such, never as not Pit Board's, and its step is to make it readable."""
    answer, err = home_folder_answer(home)
    if answer != "no":
        why = "it is your home folder" if answer == "yes" else cannot_tell_text(home, err)      # P312
        unread = []
    else:
        theirs, unread = home_read(home)
        why = "; and ".join(([f"it holds {foreign_text(theirs)}, which Pit Board did not make"] if theirs else [])
                            + ([f"Pit Board could not read {unread_text(home, unread)} there"] if unread else []))
    if not why:
        return ""
    return (f"you asked to delete them, but {why}; so nothing there was deleted. Yours to delete "
            + ("after you make that folder readable by this user and look inside" if unread else "after you look inside"))


def _opens(path):
    """P313: whether a path can be read, by reading it (a folder by listing it), never by os.access: on Windows
    os.access does not read an access list, so a path whose reading was denied passed as readable."""
    try:
        if os.path.isdir(path):
            os.listdir(path)
        else:
            with open(path, "rb"):
                pass
        return True
    except OSError:
        return False


def record_step(home):
    """P283: the one next step for a setup record that could not be read, fit to the cause: a home this user cannot
    open is made readable (nobody can move a file out of a folder they cannot open); else the file is moved out."""
    if not os.access(home, os.X_OK) or not _opens(home):      # P313: read by listing it, never by os.access alone
        return f"Make {_short(home)} readable by this user (do not delete anything in it)"
    return "Move that file out of Pit Board's home (do not delete it)"


def unread_text(home, unread, most=3):
    """P283: the folders the home's read could not read, each by its path as _short says it and the system's words."""
    def why(n, e):                                            # a home that is a file is said so, in plain words
        if n == "." and isinstance(e, NotADirectoryError):
            return "it is a file, not a folder"
        return getattr(e, "strerror", None) or type(e).__name__
    said = [f"{_short(home if n == '.' else os.path.join(home, *n.split('/')))} ({why(n, e)})" for n, e in unread]
    return ", ".join(said[:most]) + (f" and {len(said) - most} more" if len(said) > most else "")


MARKS = {"bin/pitboard": "# Windstorm Pit Board", "pitboard/launch.py": '"""Pit Board launcher',
         "pitboard/leave.py": '"""pitboard uninstall', "statusline.sh": "# Written by pitboard setup",
         "statusline.py": "# Written by pitboard setup", "statusline.cmd": "rem Written by pitboard setup"}
_SUFFIX = re.compile(_S + "$")


def wrapper_name():
    """The status line wrapper's file name here: a Python file on Windows (W-SEGMENT), a sh file elsewhere."""
    return WRAPPER_WIN if sys.platform == "win32" else WRAPPER


def marked(home, rel):
    """P40: the file carries Pit Board's own first lines (its copies .prev, .bak- and .tmp too). Read, never assumed.
    P88: directly in views/, a page by its first line, whatever its name. P204: the marks are named in _slashed's form,
    so the name is looked up in that form, whatever separator the system spells."""
    rel = _slashed(rel)
    if os.path.dirname(rel) == VIEWS:
        return page_file(os.path.join(home, rel))
    want = MARKS.get(_SUFFIX.sub("", rel, count=1))
    if not want:
        return False
    try:
        with open(os.path.join(home, rel), "rb") as f:
            return want.encode() in f.read(400)
    except OSError:
        return False


def recorded(home, rel):
    """P40: setup's record lists this file as one setup made (from 0.1.3)."""
    try:
        rec = read_object(os.path.join(home, SETUP_RECORD)) or {}
    except Unread:
        return False
    return rel in [m for m in rec.get("made") or [] if isinstance(m, str)]


# P393: what setup writes in a new config.json, one text in every release from 0.1.0 on (this file runs alone in a home)
CONFIG_DEFAULTS = {"machine": None, "operator_name": "you", "display_tz": None, "escalate_after_hours": 24,
                   "urgent_deadline_hours": 24, "stop_catch": True, "hub_url": None, "wake": "off",
                   "reminder_max_items": 20, "self_update": True, "update_check_hours": 6}


def not_our_config(home, name):
    """P393: why a config.json that setup did not record as its own, or a backup of one, stays: "" for any other file,
    and for one that says no more than Pit Board's defaults."""
    if name != "config.json" and not re.fullmatch(r"config\.json" + BACKUP_STAMP, name) or recorded(home, name):
        return ""
    try:
        raw = read_bytes(os.path.join(home, name)) or b""
        if raw.strip() and dict(CONFIG_DEFAULTS, **_object_of(raw, name)) == CONFIG_DEFAULTS:
            return ""
        how = "does not hold Pit Board's defaults" if raw.strip() else "is empty"
    except Unread:
        how = "could not be read as Pit Board's settings"
    return ("setup did not make it" if name == "config.json" else
            "the config.json that stood there before a setup wrote its own") + f", and it {how}; yours"


def foreign_text(found, most=5):
    """The names foreign() gives, as said to the person: P189, in Windows' own separator there (the names themselves
    keep "/", since other code compares them)."""
    more = f" and {len(found) - most} more" if len(found) > most else ""
    return ", ".join(_one_form(f) for f in found[:most]) + more


# ------------------------------------------------------------------ three answers

class Unread(Exception):
    """A read a step hangs on could not be made: not "absent" (family rule 6)."""


def opened(path, mode="rb", **how):
    """P285: open() to read, with one answer on every system for what stands in the way. Windows says "not found" for a
    path under a plain file and "permission denied" for a folder: here the first is "not a directory" and the second
    "is a directory", as Linux and macOS say it, so neither is taken for no file or for a permission."""
    try:
        return open(path, mode, **how)
    except PermissionError:
        if os.path.isdir(os.path.realpath(path)):             # a link's own name is refused there too
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), path) from None
        raise
    except FileNotFoundError:
        above = os.path.dirname(os.path.abspath(path))
        while not os.path.exists(above) and os.path.dirname(above) != above:
            above = os.path.dirname(above)
        if os.path.isfile(above):
            raise NotADirectoryError(errno.ENOTDIR, os.strerror(errno.ENOTDIR), path) from None
        raise


def read_bytes(path):
    """The file's bytes; None when it is missing; Unread when it is there and cannot be read."""
    try:
        with opened(path) as f:
            return f.read()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise Unread(f"{told(path)} could not be read ({type(e).__name__})")


def read_object(path):
    """A JSON object; None when the file is missing; Unread when it cannot be read or is not an object."""
    return _object_of(read_bytes(path), path)


def bare(text):
    """P302: a text another program wrote, without the byte order mark some editors and shells on Windows put first (so
    does Windows PowerShell): the mark is no part of it. Only for reading: what is put back is the text as it was."""
    return text.removeprefix("\ufeff") if isinstance(text, str) else text     # json reads bytes with the mark itself


def _object_of(raw, path):
    """read_object's answer for bytes already in hand (P139: a plan reads what an earlier step would have written)."""
    if raw is None:
        return None
    try:
        text = bare(raw.decode("utf-8"))
        d = json.loads(text) if text.strip() else {}
    except ValueError as e:
        raise Unread(f"{told(path)} could not be read ({type(e).__name__})")
    if not isinstance(d, dict):
        raise Unread(f"{told(path)} is not a JSON object")
    return d


def write_new(path, data, mode=0o600, sync=True):
    """P41 (the family's rule 28): a file is OPENED NEW at its final mode (O_EXCL, never a file that was already there:
    a leftover is removed first), so it is never written at a wider mode and narrowed after. The mode is set on the open
    file before any byte goes in (the umask may have taken bits the mode keeps, as a settings file's 664). A file already
    at `path` is never removed or written here: the open fails (FileExistsError). sync=False: not waited for until the
    disk has it, for a file that is only a copy of what can be read once more and whose reader checks its shape."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        # Windows has no POSIX mode bits (a new file reads back 666), and os.fchmod only from Python 3.13: not narrowed
        if os.name != "nt" and os.fstat(fd).st_mode & 0o777 != mode:
            os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            fd = None
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            f.flush()
            if sync:
                os.fsync(f.fileno())
    except BaseException:
        if fd is not None:
            os.close(fd)
        try:
            os.unlink(path)
        except OSError:
            pass
        raise


def _unlink_ours(tmp):
    """P250: a temporary file of this process taken away. It is written at the file's own mode, and on Windows a file
    with the read-only mark (mode 444) cannot be deleted: where the delete is refused, the file's own write bit is set
    (it is ours) and it is deleted once more. Elsewhere only the folder refuses a delete, and the second try is refused
    as the first. Only a plain file of that name is changed: a folder or a link there (macOS and Windows refuse to
    delete a folder with PermissionError too) is left exactly as it is, and the refusal is raised. Where what stands
    at the name cannot be read (gone between the two calls, or unreadable), nothing is changed and the same refusal is
    raised."""
    try:
        os.unlink(tmp)
    except PermissionError:
        try:
            plain = stat.S_ISREG(os.lstat(tmp).st_mode)
        except OSError:
            plain = False
        if not plain:
            raise                                        # the first refusal: the inner handler has ended
        os.chmod(tmp, stat.S_IREAD | stat.S_IWRITE)
        os.unlink(tmp)


# P250: a temporary file of Pit Board's own that write_atomic could not take away after both tries: (absolute path, the
# error's name). Never silent: uninstall's census names each one, and a run starts with none of an earlier one's.
LEFT_TMP = []


_MOVE_LEFT = [0.45]        # P373: the seconds this process may wait for refused moves, all together: a hook waits 1 s for
                           # a lane's lock, and one hold of it can make more than one move
MOVE_TYPED = 3.5           # P288: and in a command a person typed, for a move under no lock: with Windows' clock, whose
                           # sleeps run up to a quarter longer, it ends within 5 seconds


def move_refused(e):
    """P288: Windows' refusal of a move because a file is held, or may not be written: it does not tell which."""
    return isinstance(e, PermissionError) and getattr(e, "winerror", 0) in (5, 32)


def _move(tmp, path, left=None, how=None):
    """P373: a move into place. Windows refuses it (error 5 or 32) while another program holds that file open, if only
    to read it: such a refusal alone is tried again, and the last one is raised as it came. P288: `left`, a list of
    the seconds it may wait (else the process's own, _MOVE_LEFT); `how`, os.rename where nothing may be moved over."""
    left = _MOVE_LEFT if left is None else left
    while True:
        try:
            return (how or os.replace)(tmp, path)
        except PermissionError as e:
            if sys.platform != "win32" or not move_refused(e) or read_only_mark(path) or left[0] < 0.05:
                raise
        left[0] -= 0.05
        time.sleep(0.05)


_CREATE_FOLLOWS = os.name == "nt"   # P393: a create that fails over any file (O_EXCL) follows a link to nothing there


def write_first(path, data, mode=0o600):
    """P393: the file at a name where nothing may stand: FileExistsError where anything does by then, and that is left
    as it is. Windows' create would follow a link to nothing and make the file it names; its rename refuses a link as
    it refuses a file, in one step."""
    if _CREATE_FOLLOWS:
        write_atomic(path, data, mode, how=os.rename)
    else:
        write_new(path, data, mode)


def write_atomic(path, data, mode=0o600, how=None):
    """Write whole or not at all: a new temporary file of this process beside it (write_new), then a rename (`how`, as
    _move takes it). P376 (c): on Windows the new file gets the hidden and the system mark of the one it replaces."""
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        _unlink_ours(tmp)                                # one this process id left before: never reused
    except FileNotFoundError:
        pass
    write_new(tmp, data, mode)
    _keep_marks(path, tmp)
    try:
        _move(tmp, path, how=how)
    except BaseException:                                # P250: a refused rename leaves no file of ours beside it
        try:
            _unlink_ours(tmp)
        except FileNotFoundError:
            pass
        except OSError as e:                             # ... or names it: never silent
            LEFT_TMP.append((os.path.abspath(tmp), type(e).__name__))
        raise


# ------------------------------------------------------------------ a link the system does not follow (P389)
def unfollowed(path):
    """P389: the first link on the way to `path`, or `path` itself, that the system does not follow (Windows error
    448, seen over ssh on Windows 11): (the link, the error, what it leads to, `path` by that road; the two last None
    where the link's own words could not be read). None for every other answer: each reader says its own."""
    def refused(p):
        try:
            os.stat(p)
        except OSError as e:
            return e if getattr(e, "winerror", None) == 448 else None
        except ValueError:                                    # no path at all: its reader's to say
            return None
    path = os.path.abspath(path)
    if not refused(path):
        return None
    way = [path]
    while os.path.dirname(way[-1]) != way[-1]:
        way.append(os.path.dirname(way[-1]))
    link = next(p for p in reversed(way) if refused(p))
    if not _linked(link):
        return None
    try:
        to = os.path.normpath(os.path.join(os.path.dirname(link), re.sub(r"^\\\\\?\\(?=\w:)", "", os.readlink(link))))
    except (OSError, ValueError):
        return link, refused(link), None, None
    return link, refused(link), to, os.path.normpath(os.path.join(to, os.path.relpath(path, link)))


def not_followed(did, more, *places):
    """P389: the person's one line where the system does not follow a link on the way to one of `places`, each (path,
    the words that name it by the road the link leads to, or None where only the link can change): that link, by its
    path, and the one step, then `more`. None where there is no such link. Why it is not followed is not known here."""
    for path, named in places:
        got = unfollowed(path)
        if got:
            link, e, to, real = got
            said = f"{did}: {path_in(link)} is a link, and the system did not follow it here ({_err_words(e)})."
            if named and real:
                return f"{said} {named}, {path_in(real)}, {more}"
            kind = "file" if link == os.path.abspath(path) and link.endswith(".json") else "folder"
            return (said + (f" It leads to {path_in(to)}." if to else "")
                    + f" Put that {kind} itself in the link's place, {more}")
    return None


def ways(homes=(), folder=None, at="settings.json"):
    """P389: the places a command goes to, for not_followed: these homes, `at` in Claude Code's folder, and one folder
    with its settings file. A home is named by its variable only where the person set it (P134)."""
    mine = os.environ.get("PITBOARD_HOME")
    mine = None if mine == os.environ.get("PITBOARD_LAUNCH_HOME") else mine
    return ([(h, "Set PITBOARD_HOME to the folder the link leads to" if h == mine else None) for h in homes]
            + [(os.path.join(claude_dir(), at), None)]
            + ([(folder, "Name the folder by the path the link leads to"), (_folder_settings(folder), None)]
               if folder else []))


OR_WITHOUT = ". Or, to begin without what that folder holds, asks too, take the link away. Then"


def away(place, did, more):
    """P406, P411: the person's one line where `place`, or a folder above it, is a link to a folder that is not there:
    `did`, that link, the folder, and the one step, then `more`. None where there is no such link, and where the folder
    could not be looked at: that is never said as "not there"."""
    d = os.path.abspath(place)
    while not os.path.lexists(d) and os.path.dirname(d) != d:
        d = os.path.dirname(d)
    try:
        if not link_entry(d):                                 # a junction too, which os.path.islink does not see
            return None
        to = os.path.realpath(d)
        os.lstat(to)
        return None
    except (FileNotFoundError, NotADirectoryError):
        return (f"{did}: {path_in(d)} is a link, and the folder it leads to, {path_in(to)}, is not there. Make that "
                f"folder reachable (a folder not yet fetched, a drive not attached){more}")
    except OSError:
        return None


# ------------------------------------------------------------------ a home that is not named by a full path (P397)
def _full(path):
    """Does this path lead to one place from every folder? On Windows it begins with a drive or a share: Python there
    has taken \\pb for a full path, and it is on whichever drive the command runs from."""
    return os.path.isabs(path) and (os.path.sep != "\\" or bool(os.path.splitdrive(path)[0]))


def part_home():
    """P397: PITBOARD_HOME where it is set and is not a full path, else None. Never made a full one by ourselves: from
    another folder that is another home."""
    mine = os.environ.get("PITBOARD_HOME")
    return mine if mine and not _full(mine) else None


def part_there(rel, folder=None):
    """P397: the full path of the Pit Board home `rel` leads to from `folder`, else from the one this runs in; None
    where none is there."""
    try:
        at = os.path.abspath(os.path.join(folder or os.getcwd(), rel))
    except OSError:                                           # the folder this runs in was taken away
        return None
    there = (os.path.isdir(os.path.join(at, "lanes")) or os.path.isfile(os.path.join(at, SETUP_RECORD))
             or marked(at, wrapper_name()))
    return at if there else None


def part_told(did, then=""):
    """P397: the one step for a PITBOARD_HOME that is not a full path, as a "tell the person" line: `did`, why, the
    value to set, where the variable is set as far as that can be read, and the line for one terminal."""
    rel = part_home()
    home, at = part_there(rel), None
    said = (f"{did}, because PITBOARD_HOME is not a full path: {_shown(rel)}. With it each folder has a home, and "
            "asks, of its own. ")
    for path in (os.path.join(".claude", "settings.local.json"), os.path.join(".claude", "settings.json"),
                 os.path.join(claude_dir(), "settings.json")):
        try:
            env = (read_object(path) or {}).get("env")
        except Unread:
            continue
        if isinstance(env, dict) and env.get("PITBOARD_HOME") == rel:
            at = path
            break
    value = path_in(home) if home else "a full path"
    if at and os.path.isfile(os.path.join(os.path.dirname(at), FOLDER_RECORD)):      # setup for one folder wrote it
        here = os.path.dirname(os.path.dirname(os.path.abspath(at)))
        return (f"{said}An older setup wrote it in {path_in(os.path.abspath(at))}. The line below takes Pit Board off "
                "that folder and keeps your asks. Then set the folder up once more, with PITBOARD_HOME set to "
                f"{value}:\n"
                f"{keeps_step(here, home or default_home())}")
    said += (f"Set PITBOARD_HOME to the full path of the one here, {value} (its asks are then found from every folder)"
             if home else f"Set PITBOARD_HOME to a full path, such as {path_in(default_home())}. If asks were recorded "
             f"before, their home is a folder named {_shown(rel)} in the folder they were recorded from: name that one")
    said += (f". It is set under env in {path_in(os.path.abspath(at))}" if at else
             ". Change it where it is set: your shell's startup file, or env in a Claude Code settings file")
    return (f"{said}; a session takes it at its next start{then}. For one terminal, the line is:\n"
            f"{set_home(home or default_home())}")


def part_wrapper(command):
    """P397: the path to Pit Board's wrapper in a status line command of setup's form, where that path is not a full
    one (setup ran with such a PITBOARD_HOME); None for any other command."""
    if not isinstance(command, str):
        return None
    if sys.platform == "win32":
        path = win_line(command) or win_cmd(command) or ""
    else:
        got = _literal_word(command)
        path = got[0] if isinstance(got, tuple) and not got[1] else ""
    name = os.path.basename(path)
    ours = name.lower() in (WRAPPER_WIN, WRAPPER_CMD) if sys.platform == "win32" else name == WRAPPER
    return path if ours and os.path.dirname(path) and not _full(path) else None


def ends_in(home, rel):
    """P397: can `rel`, from some folder, be this home? By its last names."""
    tail = re.sub(r"^(\.\.?[\\/])+", "", os.path.normpath(rel))
    home = os.path.normpath(home)
    if sys.platform == "win32":
        home, tail = home.lower().replace("/", "\\"), tail.lower().replace("/", "\\")
    sep = "\\" if sys.platform == "win32" else os.sep
    return tail not in ("", ".", "..") and (home == tail or home.endswith(sep + tail))


# ------------------------------------------------------------------ a settings file that is a link (P144)
class LinkStop(OSError):
    """P144: a settings file is a symbolic link, and the file it leads to is not one Pit Board can write into.
    Nothing is written. `found`: what was found; `step`: the person's one next step, or None where there is none;
    `cmd` (P370): the line that does that step, where there is one."""

    def __init__(self, link, target, found, step, cmd=None):
        self.link, self.target, self.found, self.step, self.cmd = link, target, found, step, cmd
        short, _, more = found.partition("; ")               # short lines: none is cut at the CLI's width
        super().__init__((f"the settings file {short}.\n  the file: {_short(link)}" if link == target else
                          f"the settings file is a link, and the file it leads to {short}.\n"
                          f"  the link: {_short(link)}\n  the file it leads to: {_short(target)}")
                         + "".join(f"\n{m[0].upper()}{m[1:]}." for m in more.split("; ") if m))

    def said(self):
        """The words for a row: what was found, of the file itself or of the file the link leads to."""
        return (f"it {self.found}" if self.link == self.target else
                f"it is a link, and the file it leads to, {_short(self.target)}, {self.found}")


LINK_STEP = "Point the link at your settings file"
LINK_FOUND = {   # what the file a link leads to was found to be: (the words, the person's step or None)
    "absent": ('is not there; that is never taken for "no settings file": no file is made there',
               "Make the file the link leads to reachable (a folder not yet fetched, a drive not attached), "
               "or point the link at your settings file"),
    "loop": ("cannot be reached: the links loop", LINK_STEP),
    "other": ("is not a plain file", LINK_STEP),
    "theirs": ("is another account's; Pit Board writes nothing into another account's file", None),
    "shut": ("cannot be written; there is no write permission on it or in its folder",
             "Give yourself write permission there"),
    # a folder's settings file at setup: Claude Code's own install for one folder writes it, and was seen not to
    # write through a link, so setup for one folder stops before that install (said as seen, never as the product)
    "folder": ("is there; Claude Code's own install for one folder refused to write through a link; seen with "
               "Claude Code 2.1.332",
               "Setup for your whole account goes through a link. For this folder, move the file the link leads to "
               "into the link's place"),
}


# ------------------------------------------------------------------ whose a file is, on Windows (P268, P402)
EVERYONE = "S-1-1-0"
# SYSTEM, the Administrators group and Windows' own installer: as root on Linux and macOS, never "another account"
MACHINE = {"S-1-5-18", "S-1-5-32-544", "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464"}
_WIN_SECURITY = []


def sid_text(b):
    return "-".join(["S", str(b[0]), str(int.from_bytes(b[2:8], "big"))]
                    + [str(int.from_bytes(b[at:at + 4], "little")) for at in range(8, 8 + 4 * b[1], 4)])


def win_security():
    """Windows' own calls for an owner, an access list and this process's account."""
    import ctypes
    from ctypes import wintypes as w
    if _WIN_SECURITY:
        return _WIN_SECURITY[0]
    a, k = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    p = ctypes.POINTER(ctypes.c_void_p)
    a.GetNamedSecurityInfoW.argtypes = [w.LPCWSTR, ctypes.c_int, w.DWORD, p, p, p, p, p]
    a.GetNamedSecurityInfoW.restype = w.DWORD
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    a.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    a.LookupAccountSidW.argtypes = [w.LPCWSTR, ctypes.c_char_p, w.LPWSTR, ctypes.POINTER(w.DWORD), w.LPWSTR,
                                    ctypes.POINTER(w.DWORD), ctypes.POINTER(ctypes.c_int)]
    k.GetCurrentProcess.restype = w.HANDLE
    k.CloseHandle.argtypes = [w.HANDLE]
    k.LocalFree.argtypes, k.LocalFree.restype = [ctypes.c_void_p], ctypes.c_void_p
    _WIN_SECURITY.append((ctypes, w, a, k))
    return _WIN_SECURITY[0]


def sid_at(ctypes, at):
    return sid_text(ctypes.string_at(at, 8 + 4 * ctypes.string_at(at, 2)[1]))


def win_me():
    """This account's SID, from the process's own token."""
    if os.name != "nt":
        raise OSError(0, "no Windows here")
    ctypes, w, a, k = win_security()
    token, buf, n = w.HANDLE(), ctypes.create_string_buffer(256), w.DWORD()
    if not a.OpenProcessToken(k.GetCurrentProcess(), 8, ctypes.byref(token)):                     # TOKEN_QUERY
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not a.GetTokenInformation(token, 1, buf, len(buf), ctypes.byref(n)):                   # TokenUser
            raise ctypes.WinError(ctypes.get_last_error())
        return sid_at(ctypes, ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0])
    finally:
        k.CloseHandle(token)


def win_owner(path):
    """The SID of the account or group that owns a file or folder; OSError where Windows does not give it."""
    if os.name != "nt":
        raise OSError(0, "no Windows here")
    ctypes, _, a, k = win_security()
    owner, whole = ctypes.c_void_p(), ctypes.c_void_p()
    err = a.GetNamedSecurityInfoW(os.path.abspath(path), 1, 1, ctypes.byref(owner), None, None, None,
                                  ctypes.byref(whole))                                    # a file's; its owner alone
    if err:
        raise ctypes.WinError(err)
    try:
        if not owner.value:
            raise OSError(0, "no owner is kept for it")
        return sid_at(ctypes, owner.value)
    finally:
        k.LocalFree(whole)


def anothers(owner, mine):
    """P268, P402: is this owner another account's than `mine`? Never the machine's own: a file an elevated window makes
    can be the Administrators group's. Nor Everyone: a disk that keeps no owners says that of each file."""
    return owner != mine and owner not in MACHINE and owner != EVERYONE


def _posix():
    """Has this system owners by number? Windows has none (st_uid reads 0) and no os.geteuid (P183)."""
    return os.name != "nt" and hasattr(os, "geteuid")


def _owner(path):
    """The account that owns the file: its number, on Windows its SID (a test stands in for another account here)."""
    return os.stat(path).st_uid if _posix() else win_owner(path)


def _theirs(path):
    """P183, P402: whether the file is another account's. On Windows by its owner's SID; where Windows does not give
    it, no file is taken for another account's, and the write's own answer stands."""
    if _posix():
        return _owner(path) != os.geteuid()
    try:
        return anothers(_owner(path), win_me())
    except (OSError, AttributeError, ImportError, ValueError):
        return False


def _is_theirs(path):
    """P402: does the write of this settings file stop because the file, or the one its link leads to, is another's?"""
    try:
        return _theirs(link_target(path) or path)
    except OSError:
        return False


def through_link(path):
    """P144: where a write of a settings file goes: the file itself, or, where it is a symbolic link, the file the
    link leads to at this run, a chain of links and a relative link followed to their end. The link stays a link.
    LinkStop where that file is not there, is not a plain file, is reached by links that loop, is another account's,
    or it or its folder cannot be written; never an absence. Read at each run: no record decides where it goes."""
    if not os.path.islink(path):
        try:
            theirs = _theirs(path)
        except OSError:                                   # not there, or out of reach: the write's own answer
            theirs = False
        if theirs:                                        # a plain file of another account: nothing is written
            raise LinkStop(path, path, *LINK_FOUND["theirs"])
        return path
    target = os.path.realpath(path)
    try:
        st = os.stat(path)
    except FileNotFoundError:
        raise LinkStop(path, target, *LINK_FOUND["absent"]) from None
    except OSError:
        if os.path.islink(target):                        # realpath stops on a link only where the links loop
            raise LinkStop(path, target, *LINK_FOUND["loop"]) from None
        if os.path.isdir(target):                         # P285: a link made to a file, and a folder is there now:
            raise LinkStop(path, target, *LINK_FOUND["other"]) from None      # Windows refuses the look (error 5)
        raise
    if not stat.S_ISREG(st.st_mode):
        raise LinkStop(path, target, *LINK_FOUND["other"])
    if _theirs(target):
        raise LinkStop(path, target, *LINK_FOUND["theirs"])
    if read_only_mark(target):                                # P370: never "no permission" where the mark is read
        raise LinkStop(path, target, f"is {marks(target)}", clear_it(target), clear_line(target))
    if not (os.access(target, os.W_OK) and os.access(os.path.dirname(target), os.W_OK)):
        raise LinkStop(path, target, *LINK_FOUND["shut"])
    return target


def write_settings(path, data, mode=0o600):
    """P144: a settings file written whole or not at all, as write_atomic writes it; where it is a symbolic link,
    into the file the link leads to, and the link stays as it was."""
    write_atomic(through_link(path), data, mode)


def mode_of(path, none=0o600):
    """P26: the mode a settings file has now (the file a link leads to); `none` where there is no file."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        return none


def keep_writing(path, data, most=None):
    """P26, the folder road: a settings file written with the mode it has now, and not written at all where its bytes
    already are `data`. P347: never more open than `most`, the mode uninstall found it with before Claude Code's own
    uninstall ran (None: there was no file). Returns whether it was written."""
    to = through_link(path)
    b = data if isinstance(data, bytes) else data.encode("utf-8")
    now = mode_of(to)
    mode = now if most is None else now & most
    try:
        with open(to, "rb") as f:
            if f.read() == b and mode == now:
                return False
    except FileNotFoundError:
        pass
    write_atomic(to, b, mode)
    return True


LINK_PLAN = "it is a link: the change goes into the file it leads to, and the link stays:"


def link_target(path):
    """P144: the file a settings file that is a link leads to, at this run; None for a plain file."""
    return os.path.realpath(path) if os.path.islink(path) else None


def link_plan(path):
    """P144: the plan's lines for a settings file that is a link (the path on a line of its own, never cut)."""
    t = link_target(path)
    return [LINK_PLAN, "  " + _short(t)] if t else []


def link_told(e, who="setup"):
    """P144, P20: the person's one line for a stop at a link: the link and its file, what was found, the step."""
    said = (f"Pit Board's {who} changed nothing: {path_in(e.link)} {e.found}." if e.link == e.target else
            f"Pit Board's {who} changed nothing: {path_in(e.link)} is a link, and the file it leads to, "
            f"{path_in(e.target)}, {e.found}.")
    if not e.step:
        return f"{said} There is no step for Pit Board to name."
    return f"{said} {e.step}, then run {who} once more." + (f"\n{e.cmd}" if e.cmd else "")


def sha256(data):
    import hashlib                                         # P86: only where a sum is taken
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------ Claude Code's plugin command

# P69: every phrase of another program's words that Pit Board matches is one of these names, and each is listed in
# docs/MATCHED-PHRASES.md (program, version seen, whether another language changes it); a test holds the two equal.
ERROR_MARK = "✘"                                         # Claude Code: its first error line starts with it
RETRIED = "HTTPS clone failed, retrying with SSH"        # Claude Code
PROGRESS = ("SSH not configured, cloning via HTTPS:", RETRIED + ":")                              # printed last
NO_KEY = ("Host key verification failed", "Permission denied (publickey)")                        # ssh
NOT_SET_UP = "this account is not set up for GitHub over SSH (GitHub accepted no key from it)"
ERROR_LINES = 12
ANSWER_UNREAD = "Claude Code's answer could not be read"   # P195: a reader that failed, never an empty answer
WRAP = 100   # G6.8's width: these lines are wrapped to it, so the CLI never has to cut one


def error_text(stdout, stderr):
    """G18.1 step 6 (P9): Claude Code's error from its first error line (the first that starts with ✘, or else the
    first line of its error output) to the end, at most 12 lines, without its progress lines; first, in plain words,
    when the clone failed over SSH because GitHub accepted no key, with what to do. Every line is wrapped to G6.8's
    100 columns (a continued line starts with two spaces), so nothing is cut."""
    out, err = (stdout or "").splitlines(), (stderr or "").splitlines()
    lines = [ln.rstrip() for ln in out + err]
    start = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith(ERROR_MARK)), None)
    if start is None:
        start = len(out) if any(ln.strip() for ln in err) else 0
    body = [ln for ln in lines[start:] if ln.strip() and not ln.startswith(PROGRESS)][:ERROR_LINES]
    whole = "\n".join(lines)
    head = []
    if any(k in whole for k in NO_KEY):
        if RETRIED in whole:
            head = [f"Claude Code could not clone the plugin from GitHub over HTTPS, and the retry over SSH failed: "
                    f"{NOT_SET_UP}.", "Check that this machine reaches github.com over HTTPS, or add a GitHub key to "
                    "this account, then run the same command again."]
        else:
            head = [f"Claude Code could not clone the plugin from GitHub over SSH; {NOT_SET_UP}.",
                    "Update Claude Code (2.1.330 clones over HTTPS when SSH is not set up), or add a GitHub key to "
                    "this account, then run the same command again."]
    import textwrap
    return "\n".join(w for ln in head + body for w in textwrap.wrap(ln, WRAP, subsequent_indent="  ",
                                                                     break_on_hyphens=False) or [""])


def person_env():
    """P56: the environment the launcher was handed, which it kept aside for Claude Code's own `claude plugin`, the
    person's program: it runs as when the person types it. None (inherit) when Pit Board was not started by a launcher
    that keeps it (a test, or a launcher copy older than 0.1.5). Never given to any other program."""
    env = getattr(sys.modules.get("__main__"), "HANDED", None)
    if not isinstance(env, dict):
        return None
    env = dict(env)
    if os.name == "nt":                 # P294: Claude Code's program, and what its .cmd starts, from the PATH alone
        env = {k: v for k, v in env.items() if k.upper() != NO_CURRENT.upper()}     # one of it, in any case
        env[NO_CURRENT] = "1"
    return env


# P294: the lookup of a program, the same text as winline's (leave.py runs on its own, so it holds its own copy;
# tests/test_g18_3_p294_* holds the two alike).
NO_CURRENT = "NoDefaultCurrentDirectoryInExePath"               # P294: Windows, Command Prompt, Python 3.12+ read it
FROM_A_ROOT = re.compile(r"[A-Za-z]:[\\/]|[\\/]{2}[^\\/]")     # P294: a drive's root (C:\) or a share (\\server\...)
PATHEXT_DEFAULT = ".COM;.EXE;.BAT;.CMD"                          # Windows' own, when PATHEXT is not set


def _named(environ, name, nt):
    """environ[name], read as Windows reads names (any case) where nt; None when it is not there."""
    if name in environ or not nt:
        return environ.get(name)
    return next((v for k, v in environ.items() if k.upper() == name.upper()), None)


def path_folders(environ=None, nt=None):
    """P294: the folders of the PATH a program is looked for in. On Windows only those named from a drive's root or a
    share, quotes taken off: an empty entry, `.`, a name like bin or C:bin is read from the current folder, which is
    never looked in. Elsewhere every entry, as the PATH gives it (`` and `.` are the current folder there only when the
    person's own PATH says so)."""
    environ = os.environ if environ is None else environ
    nt = os.name == "nt" if nt is None else nt
    path = _named(environ, "PATH", nt) or os.defpath
    if not nt:
        return path.split(os.pathsep)
    return [d for d in (e.strip().strip('"') for e in path.split(";")) if FROM_A_ROOT.match(d)]


def on_path(name, environ=None, nt=None, isfile=os.path.isfile):
    """P294: a program by its full path, from the folders of the PATH alone (path_folders), or None. Never the current
    folder, which Windows, Command Prompt and Python's shutil.which (before 3.12 always; after, unless
    NoDefaultCurrentDirectoryInExePath is set) look in first. On Windows the name with each ending of PATHEXT in its
    order (Windows' own when it is not set), or as it is when it ends in one of them. Elsewhere as shutil.which."""
    environ = os.environ if environ is None else environ
    nt = os.name == "nt" if nt is None else nt
    if not nt:
        return shutil.which(name, path=os.pathsep.join(path_folders(environ, nt)))
    ends = [e.strip() for e in (_named(environ, "PATHEXT", nt) or PATHEXT_DEFAULT).split(";")
            if e.strip().startswith(".")] or PATHEXT_DEFAULT.split(";")
    names = [name] if ntpath.splitext(name)[1].lower() in [e.lower() for e in ends] else [name + e for e in ends]
    for folder in path_folders(environ, nt):
        for n in names:
            p = ntpath.join(folder, n)
            if isfile(p):
                return p
    return None


NO_CLAUDE = "the claude command is not on the PATH"
_FOUND = {}     # P56: the claude found on a PATH, once in a run
_NAMED = []     # P247: the claude this run was named with (uninstall --claude PATH), by its full path; empty for none
_DELETE = []    # P399: the flag, in a run asked to delete the asks and the log too: each line it hands keeps it
DELETE_FLAG = "--delete-asks-and-log"


def claude_path():
    """P56: Claude Code's own `claude`, by its full path, found once on the person's PATH; None when it is not there.
    P247: the one this run was named with (--claude) stands in place of the PATH's."""
    if _NAMED:
        return _NAMED[0]
    path = (person_env() or os.environ).get("PATH") or os.defpath
    if path not in _FOUND:
        found = on_path("claude", person_env() or os.environ)    # P294: from the PATH's folders, never the current one
        _FOUND[path] = os.path.abspath(found) if found else None
    return _FOUND[path]


# P58: Claude Code's own install places. Under the home folder: its installer's, the older local install, npm's with a
# prefix of the person's, and the folders of other package and version managers. On the system: npm's, a package's,
# Homebrew's, snap's. They are looked at; no package manager is run to ask.
HOME_PLACES = tuple(p.replace("/", os.sep) for p in (
    ".local/bin", ".claude/local", ".claude/local/node_modules/.bin", ".npm-global/bin", ".bun/bin", ".volta/bin",
    "Library/pnpm", ".local/share/pnpm", ".asdf/shims", ".nix-profile/bin", "n/bin"))
HOME_VERSIONS = os.path.join(".local", "share", "claude", "versions")      # each entry is the program itself
HOME_NODES = os.path.join(".nvm", "versions", "node")                      # each entry is a node with its own bin/
WINDOWS = os.name == "nt"
SYSTEM_PLACES = ("/usr/local/bin", "/usr/bin", "/opt/homebrew/bin", "/home/linuxbrew/.linuxbrew/bin", "/snap/bin")
# Claude Code sets both for what it runs. CLAUDE_CODE_SESSION_ID is on launch.NAMES. CLAUDECODE is not, and no check of
# the names the code reads sees it here: launch.keep_named() keeps aside the whole environment it was handed and drops
# the rest, so in the product the name is read from what was kept aside (person_env), and it reaches nothing.
IN_SESSION = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID")


def _leads_nowhere(path):
    """P58: the path was not there. Is that because a link on the way to it, or itself one, leads nowhere (a folder on
    a disk that is not mounted, say)? Unread then: what it would hold could not be looked at. Else nothing.
    P239: each step is built from the path's drive and root (C:\\, or \\\\server\\share\\ on Windows), then its folders:
    never from the separator alone, which on Windows left a drive with no separator (C:Users), a step read from that
    drive's current folder instead of the path asked about."""
    drive, rest = os.path.splitdrive(path)
    seps = (os.sep, os.altsep) if os.altsep else (os.sep,)
    at = drive + (os.sep if rest[:1] in seps else "")
    for part in [p for p in rest.replace(os.altsep or os.sep, os.sep).split(os.sep) if p]:
        at = os.path.join(at, part) if at else part
        try:
            if not stat.S_ISLNK(os.lstat(at).st_mode):
                continue
        except (FileNotFoundError, NotADirectoryError):
            return
        except OSError as e:
            raise Unread(f"{told(at)} could not be looked at ({type(e).__name__})")
        try:
            os.stat(at)
        except (FileNotFoundError, NotADirectoryError):
            raise Unread(f"{told(at)} is a link that leads nowhere")
        except OSError as e:
            raise Unread(f"{told(at)} could not be looked at ({type(e).__name__})")


def _runs(path):
    """P58: is a program at this path? True, False (nothing is there), or Unread: a thing there that could not be
    looked at, or is not a program, or a link on the way that leads nowhere. Only False is "not here"."""
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        _leads_nowhere(path)
        return False
    except OSError as e:
        raise Unread(f"{told(path)} could not be looked at ({type(e).__name__})")
    if not stat.S_ISREG(st.st_mode) or not os.access(path, os.X_OK):
        raise Unread(f"{told(path)} is there and is not a program this account can run")
    return True


def _bare(path):
    """P243: on Windows, a file named claude with no extension at a place (npm's script for another shell) is never
    Claude Code's program (P197) and is never run, but it is there: Unread, never "not here". Nothing there, or a
    folder of that name, is False."""
    try:
        st = os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        _leads_nowhere(path)
        return False
    except OSError as e:
        raise Unread(f"{told(path)} could not be looked at ({type(e).__name__})")
    if stat.S_ISDIR(st.st_mode):
        return False
    raise Unread(f"{told(path)} is there and is not a program this account can run")


def _entries(path):
    """P58: the names in a folder; none where there is no folder; Unread where it cannot be listed."""
    try:
        return sorted(os.listdir(path))
    except (FileNotFoundError, NotADirectoryError):
        _leads_nowhere(path)
        return []
    except OSError as e:
        raise Unread(f"{told(path)} could not be read ({type(e).__name__})")


def _path_folders():
    """P58: the folders of the person's PATH, whole: `..` after a link is not taken out, as it would not be."""
    if os.name == "nt":                            # P294: from a drive's root or a share only, never the current folder
        return path_folders(person_env() or os.environ, nt=True)
    path = (person_env() or os.environ).get("PATH") or os.defpath
    here = None
    if any(not os.path.isabs(d) for d in path.split(os.pathsep)):
        try:
            here = os.getcwd()
        except OSError as e:
            raise Unread(f"the current folder, which the PATH names, could not be read ({type(e).__name__})")
    return [d if os.path.isabs(d) else os.path.join(here, d) if d else here for d in path.split(os.pathsep)]


def _program_names():
    """P197: the names Claude Code's program has at an install place on this system. Off Windows: claude. On Windows:
    claude.exe and claude.cmd, in the order the person's PATHEXT gives them, and Windows' own order (.exe, then .cmd)
    for any it does not name. A file named claude with no extension at a place there is a script for another shell
    (npm puts one beside claude.cmd), which PowerShell and Command Prompt cannot run as printed: not taken. The
    installer's versions entries are the program itself and are looked at by their own names."""
    if not WINDOWS:
        return ("claude",)
    named = ((person_env() or os.environ).get("PATHEXT") or "").split(";")
    order = [e.strip().lower() for e in named if e.strip().lower() in (".exe", ".cmd")]
    return tuple("claude" + e for e in dict.fromkeys(order + [".exe", ".cmd"]))


def in_session():
    """P58: the name that says this command runs inside a Claude Code session, or None."""
    handed = person_env() or {}
    return next((n for n in IN_SESSION if n in os.environ or n in handed), None)


def claude_place():
    """P58: where Claude Code is when it was not run: (its path, None) at one of its own install places or in a folder
    of the PATH; (None, None) when every place was looked at and it is in none; (None, why) when one could not be
    looked at, or this command runs inside a Claude Code session. A folder of the PATH that cannot be looked at is such
    a place: which() passes over it."""
    here, why = _home_dir(), None
    inside = in_session()
    if inside:
        why = f"This command runs inside Claude Code ({inside} is set)"
    try:
        folders = _path_folders()
    except Unread as e:
        folders, why = [], why or str(e)
    folders += [os.path.join(here, d) for d in HOME_PLACES] + list(SYSTEM_PLACES)
    names = _program_names()
    places = [os.path.join(d, n) for d in dict.fromkeys(folders) for n in names]
    for tree, tails in ((HOME_VERSIONS, [()]), (HOME_NODES, [("bin", n) for n in names])):
        try:
            places += [os.path.join(here, tree, e, *tail) for e in reversed(_entries(os.path.join(here, tree)))
                       for tail in tails]
        except Unread as e:
            why = why or str(e)
    for place in places:
        try:
            if _runs(place):
                return place, None
        except Unread as e:
            why = why or str(e)
    if WINDOWS:                                    # P243: a bare claude beside where the program would be, once no
        for place in places:                       # program was found at any place: there, never "not here"
            if os.path.basename(place) == names[0]:
                try:
                    _bare(os.path.join(os.path.dirname(place), "claude"))
                except Unread as e:
                    why = why or str(e)
    return None, why


def other_config():
    """P56: the config folder the person's environment names for Claude Code (CLAUDE_CONFIG_DIR) when it is not the
    one whose plugin list Pit Board reads (claude_dir); else None. `claude plugin` is never run where it is set."""
    named = (person_env() or os.environ).get("CLAUDE_CONFIG_DIR")
    if not named:
        return None
    named = os.path.abspath(os.path.expanduser(named))
    return None if os.path.realpath(named) == os.path.realpath(claude_dir()) else named


def other_config_line(named):
    return (f"Claude Code here uses the config folder {_short(named)} (CLAUDE_CONFIG_DIR), and Pit Board reads "
            f"Claude Code's plugin list in {_short(claude_dir())}, so it does not run claude plugin, which would "
            "act on a list it does not read")


# P290: Windows runs a .cmd or .bat through Command Prompt, even when it is started from an argument list, and Python
# quotes a word only where it holds a space: Command Prompt then acts on the signs in the program's own path. Seen
# 2026-12-13 on Windows 11 with an npm-style claude.cmd in a folder named a&echo.CANARY: the text after the & ran as a
# command of its own, the program never started, and the call ended 0. Git Bash's line does the same, quoted or not;
# PowerShell's & '<path>' ran it right. So a .cmd or .bat whose path holds anything but what passes here is never
# started, and its line is handed in PowerShell only. What passes is what is allowed, not a list of bad signs.
# A % is judged over the whole line Command Prompt gets (the program and its arguments): one alone stays as it is
# there (a folder named 50%off), and two make a pair, the text between them read as a variable's name (the
# maintainer's ruling, 2026-12-13).
_CMD_PATH_OK = frozenset(" \\:/._-~'%")
CMD_NOT_RUN = "not run:"


def cmd_reads(exe, args=(), windows=None):
    """P290: on Windows, the signs in the path of a .cmd or .bat program other than letters (of any language), digits,
    space, \\ : / . _ - ~ and an apostrophe, each once, in the order first seen, and a % where the program's path and
    its arguments hold two or more together (no argument Pit Board passes holds one today: the plugin's name and the
    scope; the whole line is counted all the same); "" for any other program, and off Windows (windows: True for the
    Windows form of a line, wherever it is made)."""
    if not exe or not (WINDOWS if windows is None else windows):
        return ""
    if os.path.splitext(str(exe))[1].lower() not in (".cmd", ".bat"):
        return ""
    signs = "".join(dict.fromkeys(c for c in str(exe) if not (c.isalnum() or c in _CMD_PATH_OK)))
    return signs + ("%" if sum(str(w).count("%") for w in [exe, *args]) > 1 else "")


# P421: the signs with which a claude.cmd was seen not to run (Windows 11, 2026-12-23, a path that is not quoted). Any
# other refused sign was seen to run, or was not looked at: of those Pit Board says no more than its own rule.
_CMD_READS = frozenset("&^;,=(\u00a0\u3000\u0085")
_UNSEEN = {"\u00a0": " (a no-break space)", "\u3000": " (an ideographic space)"}


def _signs(signs):
    """Each sign as a reader can tell it: itself, or its number where nothing would be seen (P421)."""
    return " ".join(c if c.isprintable() else f"U+{ord(c):04X}{_UNSEEN.get(c, '')}" for c in signs)


def _why(signs):
    """P290: why the program is not started, in words that are true for each sign (P421): those in the path that Command
    Prompt was seen to act on, the others in it, and a pair of %."""
    read = "".join(c for c in signs if c in _CMD_READS)
    other = "".join(c for c in signs if c not in _CMD_READS and c != "%")
    said = []
    if read:
        said.append(f"its path holds {_signs(read)}, which Command Prompt reads as part of a command or as the "
                    "path's end")
    if other:
        said.append(f"its path holds {_signs(other)}, which is not among the signs Pit Board knows to be safe there")
    if "%" in signs:
        said.append("its line holds two or more %, and Command Prompt may read the text between two % as a "
                    "variable's name")
    return " and ".join(said)


def not_run_text(exe, signs):
    """P290: the sentence where Claude Code's program is not started for the signs in its path or line."""
    return (f"{CMD_NOT_RUN} Claude Code's program here is a {os.path.splitext(str(exe))[1].lower()} file, {exe}, and "
            f"{_why(signs)}. Command Prompt runs that file, " + (
                "so Pit Board does not start it" if signs == "%" else                                  # P421
                "and Pit Board starts such a file only from a path made of signs it knows to be safe there"))


def start_claude(exe, args, run, **how):
    """P290: the one road by which Pit Board starts Claude Code's program (uninstall's, and setup's for one folder):
    run([exe] + args, **how), as each caller has it, except a .cmd or .bat whose path Command Prompt would act on,
    which is never started. (what run gave, None), or (None, the sentence that says it was not started)."""
    signs = cmd_reads(exe, args)
    if signs:
        return None, not_run_text(exe, signs)
    return run([exe] + args, **how), None


NO_FOLDER = CMD_NOT_RUN + " the folder {} is not there, so Claude Code's command was not started in it"      # P400


def claude(args, cwd, run=None, said=None):
    """Run `claude ...` in cwd: (ok, Claude Code's error when it failed, whether `claude` was missing). A list given
    as `said` receives what it printed when it ended without an error (P105), its last lines. P56: in the person's
    own environment (person_env), by the full path found once (claude_path), and never where that environment names
    another config folder (other_config)."""
    run = run or subprocess.run
    named = other_config()
    if named:
        return False, other_config_line(named), False
    exe = claude_path()
    if exe is None:
        return False, NO_CLAUDE, True
    if cwd and not os.path.isdir(cwd):                        # P400: asked first: a program started in a folder that
        return False, NO_FOLDER.format(_short(cwd)), False    # is not there fails as if it were not there itself
    try:
        r, not_run = start_claude(exe, args, run, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=CLAUDE_LIMIT_SECONDS, env=person_env())
    except (OSError, subprocess.SubprocessError) as e:        # P400: the folder went meanwhile (Windows' error 267
        if cwd and not os.path.isdir(cwd):                    # is NotADirectoryError); else the program, by a look
            return False, NO_FOLDER.format(_short(cwd)), False
        if isinstance(e, FileNotFoundError):
            return (False, f"{CMD_NOT_RUN} {_short(exe)} is there and could not be started: a program it needs is not "
                    "there", False) if os.path.exists(exe) else (False, NO_CLAUDE, True)
        return False, str(e), False
    if r is None:                                             # P290: never started, said as that
        return False, not_run, False
    # P195: an output that is None was not read (its reader failed): said so, never shown as one that said nothing
    if r.returncode == 0 and said is not None:
        said.append(ANSWER_UNREAD if r.stdout is None
                    else "\n".join(r.stdout.strip().splitlines()[-ERROR_LINES:]) or "nothing")
    if r.returncode == 0:
        return True, "", False
    got = error_text(r.stdout, r.stderr)
    if r.stdout is None or r.stderr is None:
        got = ANSWER_UNREAD + ("\n" + got if got else "")
    return False, got, False


def _installs(path, entries):
    """P23: Pit Board's entry in Claude Code's plugin list, as the list of its installs. An entry of any other shape
    is the third answer, Unread: never "no install". (No key, and an empty list, are both "no install".)"""
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise Unread(f"{told(path)} could not be read (its entry for Pit Board is not a list of installs)")
    return entries


def listed_after(name, scope, project=""):
    """P105: whether Claude Code's plugin list, read now, still names this install: True or False; Unread when the
    list is there and cannot be read. A list that is not there names nothing."""
    path = os.path.join(claude_dir(), "plugins", "installed_plugins.json")
    d = read_object(path)
    if d is None:
        return False
    plugins = d.get("plugins", {})
    if not isinstance(plugins, dict):
        raise Unread(f"{told(path)} has no object of plugins")
    for e in _installs(path, plugins[name]) if name in plugins else []:
        if str(e.get("scope") or "user") != (scope or "user"):
            continue
        if scope in ("local", "project") and os.path.realpath(str(e.get("projectPath") or "")) != os.path.realpath(project):
            continue
        if linked_since([(name, scope, str(e.get("projectPath") or ""))]):      # P404: another row: no uninstall that
            continue                                          # runs in that folder is about it
        return True
    return False


def gone_after(census, out, what, cmd, said, name, scope, project="", step=None):
    """P105: after Claude Code's own uninstall ended without an error, say gone only when its list no longer names
    the install. Returns True when it is gone; else the kept row is written and the run is not complete. step: the
    kept row's words where they are not cmd's (P247: a named claude, said with the line by its full path)."""
    try:
        still = listed_after(name, scope, project)
    except Unread as e:
        census.kept(what, "Claude Code's uninstall ended without an error, but its plugin list could not be read "
                          f"after, so Pit Board cannot say that it is gone: {e}", INCOMPLETE)
        return False
    if still:
        out.append(f"{what}: Claude Code's uninstall ended without an error and said:\n{said[-1] if said else 'nothing'}")
        why = "Claude Code's uninstall ended without an error, and its plugin list still names it"
        if step:
            census.kept(what, step, INCOMPLETE)
        else:                                                 # P251: said once, in the block where that holds it
            census.pointed(what, why, f"{why}; run it yourself:\n{cmd}", cmd)
        return False
    return True


# ------------------------------------------------------------------ what Claude Code's own uninstall did (P30)

def _print(path):
    """(size, mtime_ns, sha256) of a file, "missing", or "unreadable": read, never assumed."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        st = os.stat(path)
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unreadable"
    import hashlib
    return (st.st_size, st.st_mtime_ns, hashlib.sha256(data).hexdigest())


def claude_files():
    """The files of Claude Code's own that its `plugin uninstall` was seen to change (rule 23 round, P30)."""
    return [os.path.join(claude_dir(), "plugins", "installed_plugins.json"), os.path.join(_home_dir(), ".claude.json")]


def claude_left(census, names, before):
    """P30: after Claude Code's own uninstall, name what it changed and what it kept, as read now. `names` are the
    plugins it uninstalled; `before` the prints of claude_files() taken before the first call."""
    changed = [_short(p) for p in claude_files() if before.get(p) != _print(p)]
    if changed:
        census.kept("Claude Code's own files: " + ", ".join(changed),
                    "changed by Claude Code's own uninstall, which Pit Board ran; they are Claude Code's")
    cats = []
    for name in dict.fromkeys(names):                        # P115: two installs of one plugin keep one folder
        plugin, _, cat = name.partition("@")
        if cat and cat not in cats:
            cats.append(cat)
        top = os.path.join(claude_dir(), "plugins", "cache", cat, plugin)
        try:
            vers = sorted(v for v in os.listdir(top) if os.path.isdir(os.path.join(top, v)))
        except FileNotFoundError:
            vers = []
        except OSError as e:
            census.kept(_short(top), f"could not be read ({type(e).__name__}), so Pit Board cannot say what Claude "
                                     "Code kept there")
            continue
        for v in vers:
            d = os.path.join(top, v)
            marked = os.path.exists(os.path.join(d, ".orphaned_at"))
            census.kept(_short(d), "Pit Board's code, a version folder Claude Code keeps in its plugin cache after its "
                        "own uninstall" + (" (it marked it .orphaned_at)" if marked else "")
                        + "; Claude Code's to clean up, so Pit Board leaves it")
    known = os.path.join(claude_dir(), "plugins", "known_marketplaces.json")
    for cat in cats:
        try:
            with open(known, encoding="utf-8") as f:
                listed = cat in (json.load(f) or {})
        except FileNotFoundError:
            listed = False
        except (OSError, ValueError, TypeError) as e:
            census.kept(f"the plugin catalog {cat}", f"{_short(known)} could not be read ({type(e).__name__}), "
                        "so Pit Board cannot say whether Claude Code still lists it")
            continue
        if listed:
            census.kept(f"the plugin catalog {cat} in Claude Code's list",
                        "other plugins install and update from it; removing that catalog from Claude Code also uninstalls "
                        "every plugin installed from it, so Pit Board leaves it")


OFF_LEAD = "Pit Board is off this computer. "
NOT_YET_OFF = {0: "Pit Board is not yet off this computer. ",                # P306: a run left unfinished, by the
               1: "Pit Board is not yet off this computer: the step below finishes it. "}   # steps it hands
NOT_YET_OFF_MANY = "Pit Board is not yet off this computer: the steps below finish it. "
IN_USE = ("Pit Board's own files are removed from this account's home, but an install Claude Code still lists loads "
          "Pit Board again in its sessions, as named above, until that install is taken off too. ")
IN_USE_TAIL = ("An install Claude Code still lists loads Pit Board again in its sessions, as named above, until that install "
               "is taken off too. ")                     # P306 (c): what follows "not yet off" where a run was left unfinished
IN_USE_PLAN = ("With --apply, Pit Board's own files are removed from this account's home, but an install Claude Code "
               "still lists loads Pit Board again in its sessions, as named above, until that install is taken off too.")
GOES_PLAN = "With --apply, Pit Board goes off this computer. "
UNREAD_PLAN = "With --apply, uninstall stops at {}, where a read failed as named above, and takes nothing away there."
UNREAD_STEP = " Put that right first, then take the step in the numbered block below."    # P328
CACHE_UNREAD = "could not be read ({}), so Pit Board cannot say what Claude Code kept there"
BLOCK_HOLDS = "its step is in the numbered block below"     # P251: a census row whose step the block holds, once
STEP_BELOW = "the step in the numbered block below"
OFF_THERE = "Neither that folder's settings nor your account's switch it on {}"                # P404
BY_ACCOUNT = "Sessions started there load Pit Board by the install for your account"


def _staying(census, apply):
    """P236: (staying, going): Pit Board's installs that Claude Code's list holds after this run, and in the plan the
    ones this plan takes off, each [(name, scope, project, installPath)]. After --apply the list as read now (going is
    empty). Unread when the list is there and cannot be read."""
    path = os.path.join(claude_dir(), "plugins", "installed_plugins.json")
    d = read_object(path)
    if d is None:
        return [], []
    plugins = d.get("plugins", {})
    if not isinstance(plugins, dict):
        raise Unread(f"{_short(path)} has no object of plugins")
    going = [w for s, w, _ in census.rows if s in ("gone", "would go")]
    out, off = [], []
    for name, entries in plugins.items():
        if name.split("@", 1)[0] != PLUGIN:
            continue
        for e in _installs(path, entries):
            scope, project = str(e.get("scope") or "user"), str(e.get("projectPath") or "")
            if not apply and (f"plugin {name} ({scope} scope)" in going or scope == "local" and project     # P382
                              and (name, project) not in census.linked
                              and (name, os.path.realpath(project)) in census.takes):
                off.append((name, scope, project, e.get("installPath")))
                continue
            out.append((name, scope, project, e.get("installPath")))
    return out, off


def _steps_of(census, name, scope, project):
    """P384: the lines that take this very install off, as the numbered block may hold them. The line that names
    Claude Code's program by its place runs Pit Board's uninstall, which never takes a repository's own install off."""
    own = _install_off_step(name, scope, project)[1:]
    return ([own] + ([census.claude_line] if census.claude_line and scope != "project" else [])
            + [cmd for _, cmd in census.steps if scope == "user" and f" {shlex.quote(name)} --scope user" in str(cmd)])


def _install_off_step(name, scope, project, verb="uninstall"):
    """P236: Claude Code's own line that takes one install off (P413: or, with the verb "install", puts it on), as P216
    builds a person's line; it stands on a line of its own below its row, on every system, so it is run as printed."""
    place = None if _NAMED or claude_path() else claude_place()[0]     # P235, P384: never a bare claude off the PATH
    if os.name == "nt" and place and os.path.splitext(place)[1].lower() not in STARTED:
        place = None
    prog = _NAMED[0] if _NAMED else place or "claude"         # P247: the claude this run was named with, by its path
    cmd = (f"{prog if prog == 'claude' else _shell(prog)} plugin {verb} {shlex.quote(name)} "
           f"--scope {shlex.quote(scope)}")
    argv = [prog, "plugin", verb, name, "--scope", scope]
    clear = "CLAUDE_CONFIG_DIR" if other_config() else None   # P169: the line works in the shell that set it
    cmd = unconfigured(cmd) if clear else cmd
    if scope in ("local", "project") and project:
        step = person_step(f"cd {_shell(project)} && {cmd}", [["pushd", os.path.abspath(project)], argv], clear)
    else:
        step = person_step(cmd, [argv], clear)
    return "\n" + str(step)


def switched_on(census, name, project, plan=None):
    """P404: the settings file that switches this plugin on for a session there, or None: the account's, then the
    folder's shared and own; the last that speaks counts. `plan`: {path: bytes or None} as --apply will leave them.
    Unread as it is."""
    on, plan = None, {os.path.realpath(p): raw for p, raw in (plan or {}).items()}
    account = os.path.join(claude_dir(), "settings.json")
    there = os.path.join(os.path.realpath(project), ".claude")
    for p in [account] + ([os.path.join(there, f) for f in ("settings.json", "settings.local.json")]
                          if project else []):
        if p == account and ("would go", f"plugin {name} (user scope)") in [r[:2] for r in census.rows]:
            continue                                          # Claude Code's own uninstall takes its entry out
        real = os.path.realpath(p)
        d = (_object_of(plan[real], p) if plan[real] else None) if real in plan else read_object(p)
        said = (d or {}).get("enabledPlugins")
        if isinstance(said, dict) and name in said:
            on = p if said[name] else None
    return on


def _loads(census, name, project, plan):
    """P236, P404: whether sessions load an install that Claude Code still lists, in words; census.in_use where so."""
    try:
        on = switched_on(census, name, project, plan)
    except Unread as e:
        return (f"Whether sessions started {'there' if project else 'for this account'} still load it could not be "
                f"read ({e}).")
    if on:
        census.in_use = True
        return ("Sessions started " + (f"in {project}" if project else "for this account") + " still load Pit Board, "
                "and their hooks make Pit Board's home again (its lane map and its log).")
    return (OFF_THERE.format(_then(census)) + ", so sessions started there do not load it." if project else
            "Your account's settings do not switch it on, so a session loads it only where a folder's own settings do.")


def _then(census):
    return "now" if census.apply else "after --apply"


def _row_off(name, f, at, to):
    """P404: how a person takes that row off: in words, then the lines. They keep the link: it is put aside, an empty
    folder stands in its place while Claude Code's own line runs there, and the link comes back (walked 2026-12-23 with
    the real Claude Code 2.1.356 on Linux). Where the link cannot be put aside, the folder itself in its place."""
    line, up = _install_off_step(name, "local", f), [os.path.abspath(f)]
    while up[-1] != at:
        up.append(os.path.dirname(up[-1]))
    held = [p for p in (_home_dir(), claude_dir()) if os.path.normcase(os.path.abspath(p) + os.sep).startswith(
        os.path.normcase(at + os.sep))]
    if held or not os.access(os.path.dirname(at), os.W_OK):
        return (f"put the folder the link leads to, {_short(to)}, in that link's place (while the link is there, no "
                f"line can take it off{', and your home folder is under that link' if held else ''}), then run:{line}")
    aside = at + ".link"
    while os.path.lexists(aside):
        aside += "2"
    if os.name == "nt":
        gone = f"that empty folder{f' and the empty {_short(at)}' if up[1:] else ''}"
        return (f"and keep the link: give the link another name, say {_short(aside)}; make an empty folder "
                f"{_short(up[0])}; run the line below; then delete {gone} and give the link its name back. The line:"
                + line)
    a, b = _shell(at), _shell(aside)
    return ("and keep the link, run these three lines, one after the other. They put the link aside, let Claude Code "
            f"take the plugin off in an empty folder in its place, and put the link back:\nmv {a} {b} && mkdir -p "
            f"{_shell(up[0])}{line}\ncd && rmdir {' '.join(_shell(p) for p in up)} && mv {b} {a}")


def link_rows(census, plan=None):
    """P404: each row of Claude Code's list that names a folder by a path that leads through a link now. Claude Code's
    own uninstall is never called for it, since it cannot succeed; what was Pit Board's there went as anywhere else. The
    row can stay: Claude Code finds no install for the folder's real path, so it loads nothing by that row, whatever the
    settings there say (seen 2026-12-23 with the real 2.1.356: "enabled in project settings but isn't installed")."""
    for (name, f), (at, to) in census.linked.items():
        what = f"plugin {name} in {f} (local scope)"
        if census.unread:                                     # P128
            census.kept(what, "not taken off: this run stops at the line above that could not be read, before anything "
                        "changes")
            continue
        try:
            on = switched_on(census, name, f, plan)
            also = (OFF_THERE.format(_then(census)) if not on else BY_ACCOUNT if _by_account(on, name) else
                    f"{_short(on)} still switches the plugin on, but Claude Code finds it not installed there; "
                    "sessions there would load it if the folder itself came back to that place")
        except Unread as e:
            also = f"What the settings there say of the plugin could not be read ({e})"
        census.kept(what, f"{_short(at)} is a link now, and Claude Code takes the plugin off only in a folder that "
                    "stands there itself. So its entry stays in Claude Code's list, and it can stay: nothing of Pit "
                    f"Board's runs by it. {also}. To take it off too, " + _row_off(name, f, at, to))


def _by_account(on, name):
    """P404: is it the account's own install that sessions there load? It has its own row, or its own road."""
    return on == os.path.join(claude_dir(), "settings.json") and listed_after(name, "user")


def cache_left(census, skip, apply, plan=None):
    """P236: on every road the account's uninstall takes, each version folder of Pit Board's code in Claude Code's
    plugin cache is named, as what was read there: in use by an install Claude Code still lists (sessions there load
    Pit Board again), marked .orphaned_at by Claude Code, or neither. `skip`: the catalogs claude_left named already.
    Pit Board never deletes inside Claude Code's cache."""
    base = os.path.join(claude_dir(), "plugins", "cache")
    try:
        cats = sorted(os.listdir(base))
    except (FileNotFoundError, NotADirectoryError):
        return
    except OSError as e:
        census.kept(_short(base), CACHE_UNREAD.format(type(e).__name__))
        return
    try:
        (staying, off), why = _staying(census, apply), None
    except Unread as e:
        staying, off, why = None, [], str(e)
    later = {os.path.normcase(os.path.realpath(ip)) for _, _, _, ip in off if isinstance(ip, str) and ip}
    used = {}
    for name, scope, project, ip in sorted(staying or [], key=lambda r: (r[0], r[2]) in census.linked):     # P404: last
        if isinstance(ip, str) and ip:
            used.setdefault(os.path.normcase(os.path.realpath(ip)), (name, scope, project))
    for cat in cats:
        if cat in skip:
            continue
        top = os.path.join(base, cat, PLUGIN)
        try:
            vers = sorted(v for v in os.listdir(top) if os.path.isdir(os.path.join(top, v)))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as e:
            census.kept(_short(top), CACHE_UNREAD.format(type(e).__name__))
            continue
        for v in vers:
            d = os.path.join(top, v)
            real = os.path.normcase(os.path.realpath(d))
            user = used.get(real)
            if real in later and not user:                    # the plan: named after Claude Code's own call (P30)
                continue
            if user:
                name, scope, project = user
                said = ("Pit Board's code, in Claude Code's plugin cache, used by the install Claude "
                        f"Code still lists ({scope} scope" + (f", for {project}" if project else "") + "). ")
                if project and os.path.realpath(project) in census.away:       # P400: its line cannot run now
                    census.kept(_short(d), said + "That folder cannot be reached now, as a line above says")
                    continue
                if (name, project) in census.linked:          # P404
                    census.kept(_short(d), said + "A line above says why it stays there")
                    continue
                said += _loads(census, name, project, plan) + " To take that install off too, run"
                own = f"{said}:{_install_off_step(name, scope, project)}"
                if census.claude_line or census.steps or census.left:    # P384, P251: the block holds this very step
                    census.points.append((_short(d), f"{said} {STEP_BELOW}", own,
                                          _steps_of(census, name, scope, project)))
                    own = f"{said} {STEP_BELOW}"
                census.kept(_short(d), own)

            elif os.path.exists(os.path.join(d, ".orphaned_at")):
                census.kept(_short(d), "Pit Board's code, a version folder Claude Code keeps in its plugin cache after "
                            "its own uninstall (it marked it .orphaned_at); Claude Code's to clean up, so Pit Board "
                            "leaves it")
            elif staying is None:
                census.kept(_short(d), "Pit Board's code, a version folder in Claude Code's plugin cache that Claude "
                            f"Code has not marked; whether an install in its list uses it could not be read ({why})")
            else:
                census.kept(_short(d), "Pit Board's code, a version folder in Claude Code's plugin cache that Claude "
                            "Code has not marked and that no install in its list uses; Pit Board does not delete "
                            "inside Claude Code's cache. It is safe to remove by hand:\n" + _person_path(d))


# ------------------------------------------------------------------ the census

def _no_line_said(why):
    """P290 (b), P292: where the step is Pit Board's no-line sentence, the row never says "until this is run" or
    "This takes it off" before it: there is nothing to run."""
    return re.sub(r"(?: until this is run(?: in [^:\n]*)?|\. This takes it off):\n(?=" + re.escape(NO_LINE_HEAD) + ")",
                  ".\n", why) if isinstance(why, str) else why


class Census:
    def __init__(self, apply=True):
        self.rows, self.code, self.apply = [], 0, apply
        self.failed = False        # P122: a removal or a read in a home failed; the last lines give the one step
        self.stopped = None        # P122: the error uninstall does not know that stopped it, in a line
        self.not_back = []         # P128: (settings file, why, its backups by name): a status line not put back
        self.own_at = {}           # P411: {a status line file of Pit Board's: own_line_of's answer}
        self.home_stays = {}       # P415: {home: why its own folder stays when it is empty, "" where it goes}
        self.unread = False        # P128: the plan stops at a record or a wrapper it could not read
        self.yours = set()         # P128: a file at the wrapper's path that is the person's own; it stays
        self.not_counted = False   # P23: a home was kept whole, so its asks are in no row of this census
        self.unread_in = []        # P328: each home a read failed in: --apply stops there and takes nothing away in it
        self.mine = set()          # P161: what of the person's this run saw kept: "asks", "log"
        self.apart = None          # P133: a home a status line setting names and this run does not undo, and the
        self.apart_in = None       # settings file that names it: the account's, or a folder's setup --folder set up
        self.takes = set()         # P382: (plugin, folder) of each folder's install that this plan's --apply takes off
        self.in_use = False        # P236: Claude Code still lists an install that loads Pit Board's code from its cache
        self.claude_line = None    # P236: the line naming claude by its place (--claude), as handed in the census
        self.fault = None          # P20: the first thing kept because something could not be done, (what, why)
        self.left = []             # P158: a folder whose plugin may still be in Claude Code's list:
                                   # (text, line, whether its second half is added, whether it is P58's middle answer)
        self.points = []           # P384: (row or None, its why that points at the block, the why with the step's own
                                   # line in it, the lines that are that step)
        self.steps = []            # P251: (words, line) of a step of Claude Code's that the numbered block holds
        self.clear = []            # P370: (words, line) that takes a settings file's read-only mark off, each once
        self.hide = []             # P376: the step that puts that file's hidden mark back, said last
        self.held = []             # P306 (c), P251, P335: (home, why) of each home kept because a step was not finished
        self.stay_on = []          # P349: (catalog, why) of each update switch setup wrote that stays on
        self.away = set()          # P400: the real path of each folder that cannot be reached now
        self.linked = {}           # P404: (plugin, path in Claude Code's list): (the link on it, where that leads)
        self.let_go = False                                   # P403: this run only takes a folder off the home's list
        self.folder = None         # P403: the one folder this run is for (--folder)
        self.busy = None           # P335: the lane a session was writing to, which kept its home whole

    def stop(self, e, where=None):
        """P122: an error uninstall does not know. It is said, with where; nothing is done after it."""
        said = type(e).__name__
        if isinstance(e, OSError) and e.strerror:
            said += f" ({e.strerror})" + (f" at {_short(e.filename)}" if isinstance(e.filename, str) else "")
        elif str(e):
            said += ": " + str(e)
        self.stopped = re.sub("[\x00-\x1f\x7f-\x9f\u2028\u2029]", "\ufffd", said)[:300]
        self.failed, self.code = True, max(self.code, INCOMPLETE)
        if where:
            self.kept(f"Pit Board's files in {_short(where)}", "uninstall was stopped there by an error it does not "
                      "know, named below; it went no further")

    def home_unread(self, home):
        """P23, P328: a read in this home failed, so nothing of it goes and its asks are not counted."""
        self.failed = self.not_counted = True
        self.unread_in.append(home)

    def gone(self, what, how=""):
        self.rows.append(("gone" if self.apply else "would go", what, how))

    def kept(self, what, why, code=0):
        why = _no_line_said(why)
        if ("kept", what, why) not in self.rows:              # P115: a kept thing is named once
            self.rows.append(("kept", what, why))
        if code == INCOMPLETE and self.fault is None:
            self.fault = (what, why)
        self.code = max(self.code, code)

    def pointed(self, what, why, full, step):
        """P251: a kept row that points at the block's step; `full` is its why where the block does not hold it (P384)."""
        self.kept(what, f"{why}; {BLOCK_HOLDS}", INCOMPLETE)
        self.points.append((what, f"{why}; {BLOCK_HOLDS}", full, [step]))

    def out_of_reach(self, folder, found, step):
        """P400: a folder that cannot be reached now, named once, with the step the block holds before every other."""
        self.away.add(os.path.realpath(folder))
        self.pointed(f"Pit Board in {_short(folder)}", f"{found}, so what is there of Pit Board's could not be read; it "
                     "stays, and so do Pit Board's own files, which that folder's status line runs", f"{found}. {step}",
                     step)
        self.clear.append((step, None))

    def settle(self, block):
        """P384: a row points at the numbered block only where `block`, the one printed with it, holds its step;
        elsewhere the row gives the step's own line."""
        said = "\n".join(str(b) for b in block)
        for what, why, full, steps in self.points:
            # a step that goes on in the block is the same step: in PowerShell's form it goes on inside its braces
            if not any(all(ln.rstrip(" }") in said for ln in str(s).split("\n")) for s in steps):
                self.rows = [(st, w, _no_line_said(full) if st == "kept" and y == why and what in (None, w) else y)
                             for st, w, y in self.rows]

    def lines(self):
        """A row's reason in brackets; a command in it (after a line feed) stands alone on a line of its own below."""
        out = []
        for state, what, why in self.rows:
            head, *cmds = (why or "").split("\n")
            out.append(f"  {state}: {what}" + (f" ({head})" if head else "") + "".join(f"\n      {c}" for c in cmds))
        return out


def _home_dir():
    return os.path.expanduser("~")


# P123: the one rule for a text shown to the person: each control character (every C0 but tab and line feed, DEL,
# every C1) as the visible mark, and nothing else turned. The rule's home is contract.shown; it is written here too
# because this file imports nothing else of Pit Board, so the way back runs alone. Change one, change the other; the
# test that holds the two the same for every character there is, in tests/test_g11_2_p123_a_persons_path_as_printed.py:
# test_G11_2_P123_the_rule_leave_py_writes_for_itself_is_contract_shown_for_every_character
_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def _shown(text):
    return _CONTROL.sub("\ufffd", text) if isinstance(text, str) else text


def _one_form(path):
    """P189: on Windows a path is printed with Windows' own separator only. Git Bash exports a variable such as
    PITBOARD_HOME with forward slashes, and a path joined under it then held both (C:/Users/<name>/pb\\logs)."""
    return path.replace("/", "\\") if sys.platform == "win32" and isinstance(path, str) else path


def _short(path):
    """A path as Pit Board prints it to the person: ~ for their home folder, and shown by the one rule (P123).
    P189: on Windows in one form, and from ~ whichever separators the path or the home folder came with."""
    h, path = _one_form(_home_dir()), _one_form(path)
    sep = "\\" if sys.platform == "win32" else os.sep
    return told(_shown("~" + path[len(h):] if path == h or path.startswith(h + sep) else path))


def git_ignore():
    """P109: the git ignore file in the person's home that Claude Code's own install for one folder was seen to make,
    or to add the line `**/.claude/settings.local.json` to (2026-11-25, Claude Code 2.1.332, Linux and macOS). Pit
    Board looks whether it is there and says so; it never edits or removes it."""
    return os.path.join(_home_dir(), ".config", "git", "ignore")


def git_ignore_left(census, record):
    """P109: the census row for that file when it is there, with what the folder's record keeps of it. Once."""
    note = record.get("git_ignore") if isinstance(record.get("git_ignore"), dict) else None
    path = note["path"] if note and isinstance(note.get("path"), str) else git_ignore()
    what, seen = _short(path), ""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return
    except OSError as e:                                      # P23: not seen is never "not there"
        seen = f"whether it is there could not be seen ({type(e).__name__}); "
    if any(w == what for _, w, _ in census.rows):
        return
    before = ("this setup's record is from a version that did not note whether it was there before" if note is None
              else "whether it was there before setup ran for this folder could not be seen then"   # P23
              if note.get("was_there") is None
              else "it was already there when setup ran for this folder" if note.get("was_there")
              else "it was not there before setup ran for this folder")
    census.kept(what, seen + "Claude Code's own install for one folder makes this file, or adds a line to it, so that git "
                f"does not list .claude/settings.local.json; {before}; it is Claude Code's and yours, and Pit Board "
                "never edits or removes it")


# P96: the shape Claude Code itself gives a plugin's name (name@catalog) and an install's scope in its plugin list
PLUGIN_SHAPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9][A-Za-z0-9._-]*")
SCOPES = ("user", "project", "local", "managed")


def unusual(name, scope="user"):
    """P96: what is unusual in a plugin name or a scope Pit Board did not write ("a name", "a scope", "a name and a
    scope"), or None when both have the shape Claude Code gives them. For an unusual one no line to type is printed
    and Claude Code's uninstall is not run: a line built from it could do something other than what it says."""
    odd = [what for what, fits in (("a name", bool(PLUGIN_SHAPE.fullmatch(name))), ("a scope", scope in SCOPES))
           if not fits]
    return " and ".join(odd) or None


UNUSUAL = ("of an unusual shape, so Pit Board gives no line to type for it and does not run Claude Code's uninstall "
           "on it; look at that entry first, then take the plugin off in Claude Code's own /plugin screen")


def _n(count, word):
    return f"{count} {word}" + ("" if count == 1 else "s")


def _shell(path):
    """The path as a person types it in a shell: ~/... when it is under the home folder and needs no quoting; shown
    by the one rule (P123), as _short is."""
    short = _short(path)
    return short if short.startswith("~/") and shlex.quote(short[2:]) == short[2:] else told(
        _shown(shlex.quote(_one_form(path))))


def default_home():
    return os.path.join(_home_dir(), ".pitboard")


# ------------------------------------------------------------------ what a person must hear, and their own eyes (P28)
TELL_PASTE = "Give the person the {what} below whole, word for word, numbers included:"
TELL_HERE = "Read the {what} below before anything changes:"
# P20: a step said for each of Windows' windows is several lines under one number, never "the numbered line"
PASTE_WINDOWS = "Give the person everything below, word for word, with its numbers and the name of each window:"
HERE_WINDOWS = "Read everything below before anything changes:"
PRESS = "Press Enter alone to go on. Ctrl-C, or anything typed before Enter, stops it: nothing has changed yet."
NOT_GONE_ON = "No Enter alone was read. Nothing changed."
INTERRUPTED = 130                                        # what a shell reports for a command ended by Ctrl-C


PATH_MARK = "\x1e"   # P28: around a path in a "tell the person" line, where the line is made; tell_lines alone reads it
_BREAK = re.compile(r"\s")   # what a line of text can be broken at


def path_in(path):
    """P28: a path of the person's in a "tell the person" line: said as _short says it, so by the one rule (P123),
    which shows the mark's own character in a value as the visible mark; then marked, so that the block can keep it
    whole. The mark never leaves Pit Board: every road out of a tell line is tell_lines."""
    return PATH_MARK + _short(path) + PATH_MARK


def tell_lines(text, width=None, head="", in_sentence=False):
    """P28: the one function that reads the marks of a "tell the person" line: its sentence, then each command it
    names after a line feed, as lines to print. Every text is shown by the one rule (P123), and no mark is left.
    - With a width (the printed block): the sentence, `head` first, wrapped at the width with a continued line two
      spaces in, never cut. A marked path that holds a space, or would not fit on a line, stands whole on a line of
      its own, two spaces in, and the sentence goes on below it, two spaces in. Each command is four spaces in.
    - With none (an item of a JSON answer's "tell"): the same, except that only a space puts a path on a line of
      its own, so one call gives the same answer on every terminal; a command follows its line feed with no indent.
    - in_sentence (uninstall's one "next" line): each path stays inside its sentence.
    The mark is never counted in a width. A sentence with an odd mark has every mark taken out and goes out plain."""
    said, *commands = text.split("\n")
    pieces = said.split(PATH_MARK)
    if in_sentence or len(pieces) % 2 == 0:
        pieces = ["".join(pieces)]
    chunks, prose = [], ""                                    # (True, a path alone) or (False, the sentence's words)
    for i, piece in enumerate(pieces):
        piece = _shown(piece)
        if i % 2 and (_BREAK.search(piece) or (width and len(piece) > width - 2)):
            chunks += [(False, prose), (True, piece)]
            prose = ""
        else:
            prose += piece
    chunks.append((False, prose))
    lines = []
    for alone, piece in chunks:
        first = not lines
        if alone:
            lines += ([head.rstrip()] if first and head.strip() else []) + ["  " + piece]
            continue
        piece = head + piece.rstrip() if first else piece.strip()
        if not piece.strip():
            continue
        if width:
            import textwrap
            lines += [unheld(ln) for ln in textwrap.wrap(hold(piece), width, initial_indent="" if first else "  ",
                                                         subsequent_indent="  ", break_on_hyphens=False,
                                                         break_long_words=False)]             # P420
        else:
            lines.append(piece if first else "  " + piece)
    return lines + [("    " if width else "") + _shown(c.replace(PATH_MARK, "")) for c in commands]


def tell_items(lines):
    """P28: a tell list as a JSON answer gives it: each item one text, as tell_lines makes it with no width."""
    return ["\n".join(tell_lines(text)) for text in lines]


def tell_block(lines, here=False):
    """P28: what a person must hear, as one numbered block: "tell the person 1 of N: ..." to "N of N", so a line
    dropped or merged on its way to the person shows. Above it, one line that says what to do with it: for an agent,
    to hand it on whole; at the person's own terminal (`here`), to read it. A sentence is wrapped at 100 columns
    (a continued line starts with two spaces) and never cut; a path of the person's in it is never broken (where it
    holds a space or does not fit, it stands whole on a line of its own, two spaces in); a command it names comes
    after a line feed in the text and stands alone on a line of its own under its sentence, four spaces in, whole
    however long it is (tell_lines)."""
    n = len(lines)
    if any(for_windows(text) for text in lines):
        out = [HERE_WINDOWS if here else PASTE_WINDOWS]
    else:
        out = [(TELL_HERE if here else TELL_PASTE).format(what="numbered line" if n == 1 else f"{n} numbered lines")]
    for i, text in enumerate(lines, 1):
        out += tell_lines(text, WRAP, head=f"tell the person {i} of {n}: ")
    return out


def at_terminal(stdin, stdout):
    """Can a person read here and press a key: both ends are a terminal. An agent's tool call has neither."""
    try:
        return bool(stdin.isatty() and stdout.isatty())
    except (AttributeError, ValueError):                 # a closed stream, or one that is no file
        return False


def enter(stdin, stdout):
    """P28: ask for Enter alone at the person's own terminal. None when it was read; else the exit code to end
    with, after saying that nothing changed: Ctrl-C as a shell reports it, and 0 for the end of input or a line
    with anything typed in it (the person's own no, as with a count not typed)."""
    stdout.write(PRESS + " ")
    stdout.flush()
    try:
        got = stdin.readline()
    except KeyboardInterrupt:
        stdout.write("\n" + NOT_GONE_ON + "\n")
        return INTERRUPTED
    if got in ("\n", "\r\n"):
        return None
    stdout.write(("" if got.endswith("\n") else "\n") + NOT_GONE_ON + "\n")
    return 0


def own_eyes(shown, lines, stdin, stdout):
    """P28: the person's own eyes. What the command will do (`shown`) and the block are printed by the command the
    person runs, in their own terminal, before it changes anything, and it goes on only on Enter alone. Returns as
    enter() does."""
    stdout.write("".join(_shown(ln) + "\n" for ln in list(shown) + tell_block(lines, here=True)))    # P123
    return enter(stdin, stdout)


def install_before(folder):
    """P165: whether the plugin's install for this folder was there before setup, by the folder's own record; None where
    the record does not say. Read before a run changes anything: uninstall takes the record away."""
    try:
        rec = read_object(os.path.join(os.path.realpath(folder), ".claude", FOLDER_RECORD)) or {}
    except Unread:
        return None
    before = rec.get("installed_before")
    return before if isinstance(before, bool) else None


def must_hear(census, folder=None, delete=False, *before):
    """P28: what a person must hear before an uninstall, each line a fact that stands by itself. [] when the
    census takes nothing away: then there is nothing to hear and no key to press. before: install_before's answer,
    where the caller read it (a run that is over has taken the record away)."""
    if not any(state in ("gone", "would go") for state, _, _ in census.rows):
        return []
    if folder and census.let_go:                              # P403: nothing in the folder is changed by this run
        return [f"Pit Board is already off in {path_in(os.path.realpath(folder))}. Pit Board's own list of folders "
                "still named it, and this run only takes it out of that list.",
                "Your asks and your account's own settings are not touched by it."]
    if folder:
        before = before[0] if before else install_before(folder)                      # P165: whose the install is
        setups = "what setup changed in that folder (the {}folder's status line setting)"
        install = {False: setups.format("plugin's install for it and the "),
                   True: setups.format("") + "; the plugin's install for that folder was there before setup, and it is "
                   "taken off too"}.get(before, setups.format("") + "; the plugin's install for "
                                        "that folder is taken off too: its record does not say whether setup made it")
        if census.linked:                                     # P404: Claude Code's own entry is not touched
            install = (setups.format("") + ". Claude Code's own entry for the plugin stays in its list, and the census "
                       "above says why")
        return [f"Pit Board's uninstall for one folder takes Pit Board off {path_in(os.path.realpath(folder))} only: "
                f"it takes back {install}.",
                "Your asks, Pit Board's own files and your account's own settings are not touched by it."]
    plugin = any(state != "kept" and what.startswith("plugin ") for state, what, _ in census.rows)
    stay = " and ".join(dict.fromkeys(_short(h) for h, _ in census.held))         # P236: never "removed" with a home kept
    lines = [(f"As things are now, Pit Board's uninstall does not take all of Pit Board off your account on this "
              f"computer: Pit Board's own files stay in {stay}. The census above says why, and what goes. This run ends "
              "with what is left to do." if stay else
              "Pit Board's uninstall takes Pit Board off your account on this computer: what setup changed in Claude "
              "Code's settings goes back, " + ("Claude Code uninstalls the plugin, " if plugin else "")
              + "and Pit Board's own files are removed. Whatever it has to leave, it names with the reason.")
             + (" An install Claude Code still lists loads Pit Board again in its sessions: it is named, with "
                "the line that takes it off." if census.in_use else "")]
    lines += [f"Claude Code's automatic update for the plugin catalog {cat}, which Pit Board's setup switched on, stays on: "
              f"{why}. To turn it off, {TURN_OFF.format(cat)}." for cat, why in census.stay_on]                     # P349
    seen = [w for k, w in (("asks", "your asks"), ("notes", NOTES_ARE), ("log", "the log of what Pit Board did"))
            if k in census.mine]                              # P156: the notes, where there are any
    named = ", ".join(seen[:-2] + [" and ".join(seen[-2:])])  # P161: only what this run saw is named
    many = bool({"asks", "notes"} & census.mine) or len(seen) > 1       # "your asks" are many; the log is one
    if delete:
        lines.append("You gave --delete-asks-and-log. This run deletes nothing of yours: that is done only in a run "
                     "that takes Pit Board's own files away too. The line this run ends with does both, and asks "
                     "you for the count." if census.code else                 # P399
                     f"Because you gave --delete-asks-and-log, {named or 'what is yours in its home'} "
                     f"{'are' if many else 'is'} deleted too, once you have typed their count.")
        return lines
    kept = any(state == "kept" and why == "yours" for state, _, why in census.rows)
    if seen:                                                  # P161: only what this run saw is named as staying
        lines.append(named[0].upper() + named[1:] + (" stay where they are: they are" if many else
                                                     " stays where it is: it is") + " yours, to keep or to delete.")
    elif kept and not census.not_counted:                     # P23: "none" only when nothing went uncounted
        lines.append("Pit Board holds no ask of yours here and no log of what it did; what it keeps of yours, the "
                     "census names: it is yours, to keep or to delete.")
    if census.not_counted:                                    # P23: not counted is never "none"; said in every case
        lines.append("Any asks of yours and any log of what Pit Board did stay where they are: this run did not "
                     "count them, and the census says why.")
    elif not kept:
        lines.append("Pit Board holds no ask of yours here, so nothing of yours goes with it.")
    return lines


# ------------------------------------------------------------------ the status line setting, as a shell reads it (P99)
_PLAIN = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_@%+=:,./-")
_NAME_IS = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def one_word(path):
    """P99: the path as ONE shell word, which is what setup writes as statusLine.command: Claude Code hands that
    string to /bin/sh -c as it stands. Unchanged when no character in it means anything to a shell, else in single
    quotes."""
    return shlex.quote(path)


def _literal_word(command):
    """What a shell takes the command for, when it is one word that nothing is expanded in: (the word, tilde) where
    tilde says it began with an unquoted ~/ ; "other" when it is more than one word or holds anything a shell would
    expand or act on; "unread" when a quote is left open. Nothing is run. Stricter than a shell where shells differ:
    what is not plainly literal is "other"."""
    s = command.strip(" \t")
    if not s or _NAME_IS.match(s):                           # NAME=value at the start sets a variable, runs nothing
        return "other"
    out, i, n, tilde = [], 0, len(s), s.startswith("~/")
    while i < n:
        c = s[i]
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                return "unread"
            out.append(s[i + 1:j])
            i = j + 1
        elif c == '"':
            j, buf = i + 1, []
            while j < n and s[j] != '"':
                if s[j] == "\\":
                    if j + 1 >= n:
                        return "unread"
                    if s[j + 1] in '$`"\\':
                        buf.append(s[j + 1])
                        j += 2
                        continue
                    if s[j + 1] == "\n":
                        return "other"
                    buf.append("\\")
                    j += 1
                    continue
                if s[j] in "$`":
                    return "other"
                buf.append(s[j])
                j += 1
            if j >= n:
                return "unread"
            out.append("".join(buf))
            i = j + 1
        elif c == "\\":
            if i + 1 >= n:
                return "unread"
            if s[i + 1] == "\n":
                return "other"
            out.append(s[i + 1])
            i += 2
        elif c in _PLAIN or c.isalnum() or (c == "~" and (i > 0 or tilde)):   # a letter of any script is literal
            out.append(c)
            i += 1
        else:
            return "other"
    return "".join(out), tilde


# W-SEGMENT: on Windows setup writes `<python> -I "<the wrapper's path>"`, one line that means the same in Git Bash and
# in PowerShell: a bare word in the place of the command runs that program in both, and a double-quoted word with no $
# and no backtick is passed whole in both. The python word is "python" or a path with no space and nothing a shell acts
# on; the wrapper's path is written with forward slashes, which both shells pass and Windows opens.
_WIN_PY = re.compile(r"[A-Za-z0-9_.:/~\\-]+")
_WIN_LINE = re.compile(r'[ \t]*([A-Za-z0-9_.:/~\\-]+)[ \t]+-I[ \t]+"([^"$`]*)"[ \t]*')


# P217: from 0.1.6 the setting is the path of statusline.cmd beside the wrapper, as one bare word (its short form when
# the long one is not bare): a bare word is run alike in Git Bash, PowerShell and cmd, and nothing in it is read as an
# operator. A path holding & ^ ' or a space as Windows keeps it is never written so (cmd /c is never used: it strips
# the outer quotes and runs what a folder name says).
_WIN_CMD = re.compile(r"[ \t]*([A-Za-z0-9_.:/~\\-]+\.[Cc][Mm][Dd])[ \t]*")


def win_line(command):
    """W-SEGMENT: the path a Windows status line setting of setup's form runs, or None when it is not of that form."""
    m = _WIN_LINE.fullmatch(command) if isinstance(command, str) else None
    return m.group(2) if m and not m.group(1).startswith("-") else None


def win_cmd(command):
    """P217: the .cmd path a Windows status line setting of setup's 0.1.6 form names, or None when it is not that."""
    m = _WIN_CMD.fullmatch(command) if isinstance(command, str) else None
    return m.group(1) if m and not m.group(1).startswith(("-", "~")) else None


def _long_there(path):
    """P217: Windows' long form of a path that is there (GetLongPathNameW); None when it is not, or none is given."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetLongPathNameW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
        k.GetLongPathNameW.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(1024)
        n = k.GetLongPathNameW(path, buf, len(buf))
        return buf.value if 0 < n < len(buf) else None
    except (OSError, AttributeError, ValueError):
        return None


def win_long(path):
    """P217: Windows' long form of a path. P371: Windows gives it only for what is there, so where the end of the path
    is gone it is the long form of the longest part that is there, with the rest as given."""
    import ntpath
    head, rest = path, ""
    while True:
        long = _long_there(head)
        if long:
            return ntpath.join(long, rest) if rest else long
        up, name = ntpath.split(head.rstrip("/\\"))
        if up == head or not name:
            return path
        head, rest = up, ntpath.join(name, rest) if rest else name


def _short_for(short, name):
    """P371: can `short` be the 8.3 name Windows gives a folder called `name` (up to six of its letters, ~, a number)?
    Its other forms (a hash's letters, an ending) are not told: never guessed."""
    m, letters = re.fullmatch(r"([^~.]{1,6})~[0-9]{1,6}", short), name.lstrip(".").replace(" ", "")
    return bool(m) and "." not in letters and letters[:6].lower() == m.group(1).lower()


def win_cmd_is(cmd, wpath):
    """P217, P371: does this .cmd path of a Windows setting name Pit Board's own .cmd, beside the wrapper at wpath? By
    either form of the path, also where the file is gone, and where its folder is gone too: a folder that is not there
    has no long form, so its short name counts only where it can stand for that folder's name, in the same folder."""
    import ntpath
    want = ntpath.join(ntpath.dirname(wpath), WRAPPER_CMD)
    if win_same(win_long(cmd), win_long(want)):
        return True
    folder, leaf = ntpath.split(cmd)
    up, name = ntpath.split(folder)
    top, pb = ntpath.split(ntpath.dirname(want))
    return (leaf.lower() == WRAPPER_CMD and not _long_there(folder) and _short_for(name, pb)
            and bool(_long_there(up)) and win_same(win_long(up), win_long(top)))


def win_gone_cmd(command, wpath):
    """P371: the path in this Windows status line that ends in statusline.cmd, in a folder Pit Board does not find
    that can be the home of the wrapper at wpath: it has that folder's own name, or a short name (~ and a digit). None
    when there is none: a statusline.cmd in a folder with any other name is the person's. One it names may be Pit
    Board's own from a folder since removed, and may be the person's: that cannot be told, so it is never taken for
    theirs, which would have the status line run itself."""
    import ntpath
    pb = ntpath.basename(ntpath.dirname(wpath)).lower()
    for m in re.finditer(r"\"([^\"]*)\"|'([^']*)'|([^\s\"']+)", command):
        path = next(g for g in m.groups() if g is not None)
        folder, leaf = ntpath.split(path)
        name = ntpath.basename(folder)
        if leaf.lower() != WRAPPER_CMD or not (name.lower() == pb or re.search(r"~[0-9]", name)):
            continue
        full = re.sub(r"^(~|\$HOME|\$\{HOME\}|\$env:USERPROFILE|%USERPROFILE%)(?=[/\\]|$)",
                      lambda _: _home_dir(), folder, flags=re.IGNORECASE)
        full = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", full) if os.name == "nt" else full     # Git Bash's /c/Users
        if not (os.path.isdir(full) or _long_there(full)):
            return path
    return None


def win_same(a, b):
    """Two paths name one file as Windows reads them: either separator, any case."""
    import ntpath
    return ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))


def win_from_home(path, h):
    """P271: a path under the person's home h as a Windows setting may write it from ~, in lower case with "/"; None
    when it is not under h. Claude Code there runs "~/.pitboard/statusline.cmd" (seen with Git Bash, 2.1.355)."""
    import ntpath
    h, up = (ntpath.normcase(ntpath.normpath(win_long(p))).replace("\\", "/") for p in (h, ntpath.dirname(path)))
    return "~" + up[len(h):] + "/" + ntpath.basename(path).lower() if (up + "/").startswith(h + "/") else None


def reads_as(command, wpath, userhome=None):
    """P99: does a shell take this statusLine.command as the one path wpath? True, False, or None when it could not be
    read (not text, or a quote left open). The tilde form counts: an unquoted ~/ at the start is the person's home.
    On Windows the question is whether it runs the wrapper at wpath in setup's one-line form (W-SEGMENT)."""
    if not isinstance(command, str):
        return None
    if sys.platform == "win32":
        path = win_line(command)
        if path is not None:
            return win_same(path, wpath)
        cmd = win_cmd(command)
        if cmd is not None:                                   # P217: the .cmd beside the wrapper, by either form
            return win_cmd_is(cmd, wpath)
        if command.startswith("~/", len(command) - len(command.lstrip(" \t"))):   # P271: run as the full path is
            word = win_from_home(os.path.join(os.path.dirname(wpath), WRAPPER_CMD), userhome or _home_dir())
            if command.strip(" \t").lower() == word:
                return True
        return None if _literal_word(command) == "unread" else False
    got = _literal_word(command)
    if got == "unread":
        return None
    if got == "other":
        return False
    word, tilde = got
    if tilde:
        word = os.path.join(userhome or _home_dir(), word[2:])
    return word == wpath


def setting_kind(command, wpath, userhome=None):
    """P99: whose is this statusLine.command? "ours": a form a known version of setup wrote, or the tilde form (the
    plain full path as every version before 0.1.4 wrote it, whatever a shell makes of it; the one shell word 0.1.4
    writes). "changed": it names the wrapper in another form, so the person changed it: kept and named, never
    rewritten. "unread": it could not be read. "unsure" (P371, Windows): it names a statusline.cmd in a folder that
    could be Pit Board's and that it does not find, so whose it is cannot be told. "other": it is not about the wrapper
    at all."""
    if command is None:
        return "other"
    if not isinstance(command, str):
        return "unread"
    if command == wpath or reads_as(command, wpath, userhome) is True:
        return "ours"
    part = part_wrapper(command)                              # P397: an older setup's, from the folder it ran in
    if part and ends_in(os.path.dirname(wpath), os.path.dirname(part)):
        return "ours"
    h = userhome or _home_dir()
    names = {wpath, one_word(wpath)} | ({"~" + wpath[len(h):]} if wpath.startswith(h + os.sep) else set())
    if sys.platform == "win32":                               # either separator, any case, as Windows reads a path
        cmdp = os.path.join(os.path.dirname(wpath), WRAPPER_CMD)
        names = {wpath.lower().replace("\\", "/"), cmdp.lower().replace("\\", "/")}   # P217: the .cmd beside it too
        names |= {n for n in (win_from_home(p, h) for p in (wpath, cmdp)) if n}          # P271: and from ~
        command_seen = command.lower().replace("\\", "/")
        first = command.split(None, 1)[0] if command.strip() else ""
        if first.lower().endswith(".cmd") and win_cmd_is(first, wpath):
            names.add(first.lower().replace("\\", "/"))          # the .cmd in Windows' short form, more words after it
    else:
        command_seen = command
    if not any(x in command_seen for x in names):
        return "unsure" if sys.platform == "win32" and win_gone_cmd(command, wpath) else "other"
    return "unread" if _literal_word(command) == "unread" else "changed"


UNSURE = "it names {}, in a folder Pit Board does not find, so whose it is cannot be told"     # P371


def claude_dir():
    return os.path.join(_home_dir(), ".claude")


# ------------------------------------------------------------------ one folder (G18.1 folder mode)

class NoRecord(Exception):
    """The folder has no record: setup --folder did not set up here."""


def _drop(d, home, plugin, strip_env=True):
    """d without Pit Board's entries: the home's wrapper as statusLine, the plugin key, the home in env."""
    d = dict(d)
    sl = d.get("statusLine")                                  # P99 (c): ours in any form a known version wrote
    if isinstance(sl, dict) and setting_kind(sl.get("command"), os.path.join(home, wrapper_name())) == "ours":
        d.pop("statusLine")
    env = dict(d.get("env") or {})
    if strip_env and env.get("PITBOARD_HOME") == home:
        env.pop("PITBOARD_HOME")
        if env:
            d["env"] = env
        else:
            d.pop("env", None)
    ep = dict(d.get("enabledPlugins") or {})
    ep.pop(plugin, None)
    if ep:
        d["enabledPlugins"] = ep
    else:
        d.pop("enabledPlugins", None)
    return d


def _first_failed(ok, tail, said, plugin, folder):
    """P166: what the first try of Claude Code's uninstall for a folder did, where it failed: it ended with an error,
    or its list still names the install; "" where it took the install off, or the list does not name one (P160)."""
    try:
        listed = listed_after(plugin, "local", folder)
    except Unread:                                            # an error stands; no error is not known to have failed
        listed = not ok
    if not listed:
        return ""
    return (f"Claude Code's uninstall ended without an error, its plugin list still names it, and it said:\n"
            f"{said[-1] if said else 'nothing'}" if ok else f"uninstall said:\n{tail}")


def folder_undo(folder, run=None, envhome=None, census=None, apply=True, went=None, by_setup=False, homes=None,
                plan=None):
    """Uninstall the plugin from one folder and put its settings back (G18.1 folder mode, now G18.3's).
    Returns (lines, home). Raises NoRecord when the folder has no record, Unread when the record cannot be read.
    P23: the folder's settings are read before anything is started; where the file, or its statusLine.command, could
    not be read, nothing in the folder is changed, Claude Code's uninstall is not started and the record stays.
    P382: `plan`, as settings_back's: what --apply would leave in the folder's settings file."""
    census = census if census is not None else Census()
    folder = os.path.realpath(folder)
    cd = os.path.join(folder, ".claude")
    ls, rec = os.path.join(cd, "settings.local.json"), os.path.join(cd, FOLDER_RECORD)
    r = read_object(rec)
    if r is None:
        raise NoRecord(f"no record at {rec}: setup --folder did not set up here")
    plugin, before = r.get("plugin") or f"{PLUGIN}@thewindstorm", r.get("settings_local_before")
    home = r.get("home") or envhome or os.environ.get("PITBOARD_HOME") or default_home()
    if unusual(plugin):                                       # P96: the record's value came from a flag at setup
        census.kept(f"Pit Board in {folder}", f"its record, {_short(rec)}, names a plugin {UNUSUAL} (the name it "
                    f"holds: {json.dumps(plugin)}); nothing in this folder was changed", INCOMPLETE)
        return [], home
    git_ignore_left(census, r)                                # P109: outside the folder, and not Pit Board's
    try:
        found = mode_of(ls, None)                             # P347: before Claude Code's own uninstall edits the file
    except OSError:                                           # P285: it cannot be looked at: the read below says so
        found = None
    mode_said = mode_back(found & 0o777, r.get("settings_local_mode"))[1] if found is not None else ""
    try:
        sl = (read_object(ls) or {}).get("statusLine")
    except Unread as e:
        census.kept(f"{ls}", f"{e}; nothing in it was changed", INCOMPLETE)
        return ([f"{ls}: {e}; nothing in it was changed, and the record stays for the next run"] if apply else []), home
    if isinstance(sl, dict) and setting_kind(sl.get("command"), os.path.join(home, wrapper_name())) == "unread":
        census.kept(f"status line setting in {ls}", "statusLine.command could not be read; nothing in this folder "
                    "was changed, and the record stays for the next run", INCOMPLETE)
        return [], home
    try:
        through_link(ls)                                      # P144: where its bytes go back, read at this run
    except LinkStop as e:
        census.kept(f"status line setting in {ls}", f"{e.said()}; nothing in this folder was changed, and the "
                    "record stays for the next run", INCOMPLETE)
        return [], home
    try:                                                      # P324: a junction too; read before anything is changed
        cd_link = link_entry(cd) and not r.get("claude_dir_existed", True)
    except OSError as e:
        census.kept(_short(cd), f"could not be read ({type(e).__name__}); nothing in this folder was changed, and the "
                    "record stays for the next run", INCOMPLETE)
        return [], home
    via = f"through the link, into {_short(link_target(ls))}" if link_target(ls) else ""
    plugin_cmd = f"claude plugin uninstall {shlex.quote(plugin)} --scope local"
    prog = _NAMED[0] if _NAMED else "claude"                  # P247: the claude this run was named with, by its path
    typed = f"{_shell(prog) if _NAMED else prog}{plugin_cmd[len('claude'):]}"
    by_hand = person_step(f"cd {_shell(folder)} && {typed}",                               # P216
                          [["pushd", os.path.abspath(folder)], [prog, "plugin", "uninstall", plugin, "--scope", "local"]])
    linked = any(n == plugin and os.path.realpath(f) == folder for n, f in census.linked) and not listed_after(
        plugin, "local", folder)                              # P404: no uninstall takes that row off; link_rows says it
    named = None if linked else other_config()                # P56: claude is not run; said as that, in both runs
    if named:                                                 # P169: the line works in the shell that set it
        by_hand = person_step(f"cd {_shell(folder)} && {unconfigured(typed)}",
                              [["pushd", os.path.abspath(folder)], [prog, "plugin", "uninstall", plugin, "--scope",
                                                                    "local"]], clear="CLAUDE_CONFIG_DIR")
    old = json.loads(bare(before)) if before and bare(before).strip() else {}
    keep_env = (old.get("env") or {}).get("PITBOARD_HOME") == home   # the person's own, set before setup

    def after():                                              # the folder's settings as they go back: (the text or
        raw = read_bytes(ls)                                  # None, --apply's words, the plan's)
        mine = _drop(_object_of(raw, ls) or {}, home, plugin, not keep_env)
        # P381: emptied or taken away since setup, perhaps to be written anew: nothing of Pit Board's is or goes in it
        empty, was_empty = raw is not None and not raw.strip(), before is not None and not bare(before).strip()
        if (empty and not was_empty) or (raw is None and before is not None and not was_empty):
            how = (f"it is {'empty now' if empty else 'not there any more'}, so nothing of Pit Board's is in it; "
                   "left as it is")
            return raw if raw is None else raw.decode("utf-8", "replace"), how, how
        if mine != _drop(old, home, plugin, not keep_env):
            return (json.dumps(mine, indent=2) + "\n", "Pit Board's entries removed; other changes made since setup "
                    "are kept", "Pit Board's entries taken out; the rest kept")
        if before is not None:
            return before, "put back byte for byte", "as it was before setup, byte for byte"
        if os.path.islink(ls):                                # P144: a link made since setup is the person's
            return (json.dumps(mine, indent=2) + "\n", "Pit Board's entries removed; the link is yours and stays",
                    "Pit Board's entries taken out; the link is yours and stays")
        return None, "removed (there was none before)", "the file goes: there was none before"

    if cd_link:                                               # P401: setup made a folder there, never this link
        census.kept(_short(cd), "a link made since setup; it stays, and so does the folder it leads to")
    if not apply:
        exe = claude_path()                                   # P56: the claude it runs, named
        missing = exe is None and not named and not linked    # P383: off the PATH, never "would go"
        if missing and homes is not None:                     # P58: as --apply says it, in its three answers
            census.kept(f"plugin {plugin} in {folder}", *in_the_block(census, *no_claude(census, homes, plugin_cmd,
                                                                                    folder)))
        elif missing:                                         # --folder alone: --apply hands this same line
            why = f"{NO_CLAUDE}, so Claude Code's own entry for the plugin stays"
            census.kept(f"plugin {plugin} in {folder}", f"{why}; {BLOCK_HOLDS}", INCOMPLETE)
            census.points.append((None, f"{why}; {BLOCK_HOLDS}", f"{why} until this is run:\n{by_hand}", [by_hand]))
            census.steps.append(("The claude command is not on the PATH, so --apply puts that folder's settings back "
                                 "and leaves the plugin in Claude Code's list. To take it off, run:", by_hand))
        signs = "" if named or missing or linked else cmd_reads(exe, ["plugin", "uninstall", plugin, "--scope",
                                                                      "local"])
        if signs:                                             # P290: as --apply says it, never "would go"
            census.kept(f"plugin {plugin} in {folder}", f"{not_run_text(exe, signs)}; Claude Code's own entry for "
                        f"the plugin stays until this is run:\n{by_path(plugin_cmd, folder, exe)}", INCOMPLETE)
        census.gone(f"Pit Board in {folder}", ("its settings back" if named or missing or signs or linked else
                    f"{_shell(exe)} plugin uninstall {shlex.quote(plugin)} --scope local there, "
                    "then its settings back"))
        to, _, how = after()                                  # P382: its settings file by name, once
        census.gone(f"{ls}: Pit Board's settings", how + (f"; {via}" if via else "") + mode_said)
        if plan is not None:
            plan[ls] = to if to is None else to.encode("utf-8")
        if not (named or missing or signs or linked):
            census.takes.add((plugin, folder))
        if named:
            census.kept(f"plugin {plugin} in {folder}", f"{other_config_line(named)}; run it yourself:\n{by_hand}",
                        INCOMPLETE)
        return [], home

    def back():                                               # the folder's settings put back: how, in words
        to, how, _ = after()
        if how.endswith("left as it is"):                     # P381: not touched, whatever stands there by now
            return how
        if to is None:
            if os.path.exists(ls):
                os.remove(ls)
        elif not keep_writing(ls, to, found) and to is before:  # P26: its mode kept; nothing written where already so
            return "already as before, byte for byte"
        return how
    out, said, how, twice = [], [], None, False
    left, again = None, False                                 # P158: (what failed, the line to type), the plugin stays
    ok = tail = missing = None
    kept_before = by_setup and r.get("installed_before") is True     # setup's own undo: an install it did not make
    if not named and not kept_before and not linked:
        ok, tail, missing = claude(["plugin", "uninstall", plugin, "--scope", "local"], folder, run, said)
        started = not missing and (ok or not tail.startswith(CMD_NOT_RUN))
        first = _first_failed(ok, tail, said, plugin, folder) if started else ""
        if first:                                             # P166: once more, with the settings put back
            try:
                how = back()
            except Unread:                                    # said below, where they are read again
                pass
            else:
                out += [f"plugin {plugin}: {first}", "Second try, after the folder's settings were put back:"]
                said, twice = [], True
                ok, tail, missing = claude(["plugin", "uninstall", plugin, "--scope", "local"], folder, run, said)
    if kept_before:
        out.append(f"plugin {plugin}: installed for {folder} before this setup; kept")
        census.kept(f"plugin {plugin} in {folder}", "it was installed for this folder before this setup, which "
                    "leaves it as it was")
    elif linked:
        pass
    elif named:
        census.kept(f"plugin {plugin} in {folder}", f"{other_config_line(named)}; run it yourself:\n{by_hand}",
                    INCOMPLETE)
        left = ("Claude Code's own uninstall of the plugin was not run", by_hand)
    elif ok and not gone_after(census, out, f"plugin {plugin} in {folder}", by_hand, said, plugin, "local", folder):
        left = ("Claude Code's own uninstall of the plugin ended, and we could not see it leave the list", by_hand)
    elif ok:
        out.append(f"plugin {plugin}: removed from this folder")
        census.gone(f"plugin {plugin} in {folder}", "Claude Code's uninstall took it off at the second try, after the "
                    "folder's settings were put back" if twice else "")
        if went is not None:
            went.append(plugin)
    elif missing and homes is not None:                       # P58: the leave's own three answers
        out.append(f"plugin {plugin}: {NO_CLAUDE}")
        why, code = no_claude(census, homes, plugin_cmd, folder)
        census.kept(f"plugin {plugin} in {folder}", *in_the_block(census, why, code))        # P251
        if code:
            left = ("Claude Code's own uninstall of the plugin was not run: claude was not found",
                    "\n".join(why.split("\n")[1:]))             # P200: the step whole (on Windows, several lines)
            again = not left[1]                               # P58's middle answer: its own step, the same one
    elif tail.startswith(CMD_NOT_RUN):                        # P290: never started; PowerShell's line
        out.append(f"plugin {plugin}: {tail}")
        step = by_path(plugin_cmd, folder)
        why = "Claude Code's own entry for the plugin stays"
        census.pointed(f"plugin {plugin} in {folder}", why, f"{why} until this is run:\n{step}", step)      # P251
        left = ("Claude Code's own uninstall of the plugin was not run", step)
    else:
        out.append(f"plugin {plugin}: uninstall said:\n{tail}")
        try:                                                  # P160: after its error, Claude Code's list read once
            unlisted = not missing and not listed_after(plugin, "local", folder)
        except Unread:
            unlisted = False                                  # could not be read: as before
        if unlisted:
            out.append(f"plugin {plugin}: Claude Code's plugin list does not name it for this folder, so nothing "
                       "was left for it to take off there")
        else:
            if missing:                                       # P251: the block holds the line
                census.pointed(f"plugin {plugin} in {folder}", NO_CLAUDE, f"run it yourself:\n{by_hand}", by_hand)
            else:
                census.kept(f"plugin {plugin} in {folder}", "Claude Code's uninstall failed" + (
                    " at both tries; what each said is above" if twice else "; its error is above"), INCOMPLETE)
            left = ("Claude Code's own uninstall of the plugin was not run: claude was not found" if missing else
                    "Claude Code's own uninstall of the plugin ended with an error", by_hand)
    try:
        now_how = back()
    except Unread as e:            # never write a settings file that could not be read
        why = (f"{e}; it was put back before the second try, and what that try wrote there is not known" if twice else
               f"{e}; nothing in it was changed")             # P166
        census.kept(f"{ls}", why, INCOMPLETE)
        out.append(f"{ls}: {why}, and the record stays for the next run")
        return out, home
    how = now_how if how is None or not now_how.startswith("already as before") else how      # P166: what the run did
    how += (f"; {via}" if via else "") + mode_said
    os.remove(rec)                                            # P403: before the home's record lets go of the folder:
    if not r.get("claude_dir_existed", True) and not cd_link and os.path.isdir(cd) and not os.listdir(cd):
        os.rmdir(cd)                                          # Claude Code's list has by now, and one must name it
    if not by_setup:                                          # setup's own undo puts the record back itself (P391)
        _strike(home, folder)                                 # stopped before this: let_go, at the next run
    census.gone(f"{ls}: Pit Board's settings", how)
    out.append(f"{ls}: {how}")
    if left:                                                  # P158: never "off" while Claude Code may still list it
        failed, line = left
        census.left.append((f"Pit Board's uninstall for {path_in(folder)} did part of its work. Done: that folder's "
                            f"settings file: {how}. Failed: {failed}. What that leaves: the plugin may still be "
                            "in Claude Code's list, and a new session in that folder may load it; we have not seen one. ",
                            line, homes is not None and not missing, again))     # P58's lines carry theirs
        out.append(f"Its asks stay in {home}.")
        return out, home
    if linked:                                                # P404: "off" only where the account's does not load there
        try:
            left = _by_account(switched_on(census, plugin, folder), plugin)
        except Unread:
            left = True
        if left:
            return out + [f"Its asks stay in {home}."], home
    out += [f"Pit Board is off in {folder}.", f"Its asks stay in {home}.",
            "Restart or resume the session there to drop the hooks."]
    return out, home


# ------------------------------------------------------------------ the person's settings file

def _original_from_wrapper(wpath):
    """The person's own status line command, as the wrapper recorded it: str, "" (none), or Unread."""
    raw = read_bytes(wpath)
    if raw is None:
        return None
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith(MARK):
            try:
                v = json.loads(line[len(MARK):])
            except ValueError:
                raise Unread(f"{told(wpath)}'s recorded command could not be read")
            return v if isinstance(v, str) else ""
    raise Unread(f"{told(wpath)} has no recorded command")


def wrapper_read(wpath):
    """P128: what the file at the wrapper's path tells of the person's own status line command, by two reads (its
    bytes; Pit Board's own first lines and the line for the command): ("command", the command), ("none", "") when
    setup recorded that there was none, ("not known", None) when setup wrote the wrapper anew where it could not
    read the one before (the line holds null), ("not there", None), ("empty", None), ("no line", None) for a wrapper
    of Pit Board's own that lacks the line, ("yours", None) for a file that is not empty and does not carry Pit Board's
    own first lines. Unread when it is there and cannot be opened, or its line for the command cannot be read."""
    raw = read_bytes(wpath)
    if raw is None:
        return "not there", None
    if not raw.strip():
        return "empty", None
    text = raw.decode("utf-8", "replace")
    for line in text.splitlines():
        if line.startswith(MARK):
            try:
                v = json.loads(line[len(MARK):])
            except ValueError:
                raise Unread(f"{told(wpath)}'s recorded command could not be read")
            if v is None:
                return "not known", None
            return ("command", v) if isinstance(v, str) and v else ("none", "")
    return ("no line", None) if MARKS[WRAPPER] in text[:400] else ("yours", None)


NOT_BACK_WHY = {"not there": "is not there", "empty": "is empty", "no line": "lacks the line for that command",
                "itself": "holds Pit Board's own line in its place",                        # P371
                "not known": "was written anew by setup when the one before it could not be read"}
# P128: where Pit Board cannot know that the account had a status line of its own, its words do not say that it had
IF_ONE = "if you had one before Pit Board"


def or_held(step):
    """P372: a step for a file whose read was refused. On Windows a program that has the file open can refuse it with
    the very error a missing permission gives (seen 2026-12-23), so there the step names both; elsewhere it cannot."""
    return "Close any program that has that file open, or " + step[0].lower() + step[1:] if sys.platform == "win32" \
        else step


def wrapper_stop(wpath, e):
    """P128: the words of a stop at a wrapper that is there and could not be read (`e` is the reader's Unread), and
    its one next step: (what the file holds, the step). In one place, so that every reader of the wrapper stops with
    the same words."""
    if _opens(wpath):                                          # it opens: its line for the command is cut short (P313)
        return (f"{e}, and it holds your own status line command",
                "Move that file out of Pit Board's home (do not delete it: what is left of your command is in it)")
    return (f"{e}, and it holds your own status line command {IF_ONE}",
            or_held("Let your account read that file; if you cannot, move it out of Pit Board's home (do not delete "
                    "it)"))


def not_back_lines(census):
    """P128: for the numbered block: each status line that could not be put back, why, and each backup of that
    settings file by name as the place to look. Uninstall guesses no command out of a backup and writes none."""
    out = []
    for path, why, baks in census.not_back:
        d = os.path.dirname(path)
        where = ("Look for a statusLine entry in " + ", ".join(path_in(os.path.join(d, b)) for b in baks)
                 + f", and if there is one, put it into {path_in(path)} yourself; delete no backup before you have "
                 "looked."
                 if baks else "No backup of that file is beside it." if baks is not None
                 else f"Whether a backup of that file is beside it could not be seen: {path_in(d)} could not be "
                 f"listed. Look there yourself for files named {os.path.basename(path)}.bak- and a date and time, "
                 "and for a statusLine entry in each; delete none before you have looked.")    # P23
        out.append(f"Your own status line {'could not' if census.apply else 'cannot'} be put back in {path_in(path)}: "
                   f"{why}. Pit Board took no command out of a backup and wrote none. {where}")
    return out + [got[0] for got in census.own_at.values()]                                  # P411


def own_line_of(f, path, now, homes, held, keeps, then=""):
    """P411, for uninstall and setup: a status line file of Pit Board's, f, holds the person's own command and the
    settings file at `path`, which runs `now`, does not (as 0.1.7 left it): (what to tell them, whether f must stay,
    the command), else None. The backup that holds it is named; with none that is read to hold it, the file, at `held`.
    Nothing is put back: they may have chosen another line since, or none. The command itself is never printed."""
    try:
        state, own = wrapper_read(f)
    except Unread:
        return (f"A status line command of your own may be in {path_in(held)}, and it could not be read: {keeps} that "
                "file. Look in it before you delete it.", True, None)
    if state != "command" or own == now or any(                # (one that runs a home of Pit Board's is not theirs)
            setting_kind(own, os.path.join(h, wrapper_name())) in ("ours", "changed") for h in homes):
        return None
    head = (f"A status line command of your own, kept by Pit Board, is not in {path_in(path)}, and Pit Board does not "
            "put it back by itself: you may have chosen another since, or none. It is in ")
    for b in [os.path.join(os.path.dirname(path), n) for n in reversed(_backups(path) or [])]:
        if _runs_now(b) == own:
            return (f"{head}{path_in(b)}. To have it back, copy the statusLine entry of that file into {path_in(path)} "
                    f"yourself{then}; do not delete that file before.", False, own)
    return (f"{head}{path_in(held)}, after {MARK.strip()}, and in no backup of your settings that Pit Board could "
            f"read: {keeps} that file. To have it back, put a statusLine entry with that command into {path_in(path)} "
            f"yourself{then}; after that you can delete that file.", True, own)


def _runs_now(p, plan=None):
    """P411: the status line command in that settings file (as the plan would leave it), or None."""
    try:
        return json.loads(bare(plan[p] if plan and p in plan else read_bytes(p)))["statusLine"]["command"]
    except (Unread, ValueError, TypeError, KeyError):
        return None


def own_line_at(home, homes, census, plan):
    """P411: own_line_of the status line file in this home, and of each copy setup kept of one, the newest first. A copy
    whose command a backup holds is told of only where no status line stands in the settings."""
    path, wpath = os.path.join(claude_dir(), "settings.json"), os.path.join(home, wrapper_name())
    if any(p == path and baks for p, _, baks in census.not_back):       # P139: each backup is named, and none is read
        return
    now, seen = _runs_now(path, plan), set()
    for f in [wpath] + [os.path.join(home, n) for n in reversed(_backups(wpath) or [])]:
        got = own_line_of(f, path, now, homes, f, "uninstall leaves")
        if got and (got[2] is None or got[2] not in seen) and (f == wpath or got[1] or now is None):
            census.own_at[f] = got
            seen.add(got[2])


def made_dirs_off(path, entry, census, apply):
    """P46 (seen on a real Mac): the folders setup made on the way to a settings file that was not there (as ~/.claude
    with no Claude Code) go when nothing else is in them, deepest first; otherwise each is named. Read, never assumed."""
    going = {os.path.basename(path)}
    for d in [x for x in entry.get("made_dirs") or [] if isinstance(x, str)]:
        try:
            left = sorted(set(os.listdir(d)) - (going if not apply else set()))
            linked = link_entry(d)
        except FileNotFoundError:
            continue
        except OSError as e:
            census.kept(_short(d), f"could not be read ({type(e).__name__})", INCOMPLETE)
            return
        if linked:                                            # P324: Windows' rmdir takes a junction itself away
            census.kept(_short(d), HOME_LINK)
            return
        if left:
            census.kept(_short(d), "made by setup when there was none; left because "
                        + ", ".join(left[:3]) + (" and more" if len(left) > 3 else "") + " in it is not Pit Board's; yours")
            return
        if apply:
            try:
                os.rmdir(d)
            except OSError as e:
                census.kept(_short(d), f"could not be removed ({type(e).__name__})", INCOMPLETE)
                return
        census.gone(_short(d), "made by setup when there was none; empty")
        going = {os.path.basename(d)}


def mode_back(now, was, made_private=False):
    """P250, P347: the one rule for the mode a settings file is written back with: (the mode, the words for its row,
    whether Pit Board's own setup closed the file and it stays closed). `now` is the mode uninstall found, `was` the one
    setup's record says it had before setup (None: not recorded). The mode is never more open than `now`: no bit is set
    that was not. P26, P250: never a mode setup did not give; only made_private shows that Pit Board made a file 600."""
    if not isinstance(was, int) or was == now:
        return now, "", False
    if now == 0o600 and made_private:                          # a setup of 0.1.3 or 0.1.4 made the file private
        if was & ~now:
            return now, "", True
        return was, f"; its mode is back to {was:o}, as it was before setup", False
    if now == 0o600:
        return now, (f"; its mode (600) is not the {was:o} it had before setup, and nothing shows that Pit "
                     "Board made it 600: left as it is"), False
    return now, (f"; its mode ({now:o}) is not the {was:o} it had before setup: it was changed since "
                 "setup, left as it is"), False


def _names_wrapper(before, wpath):
    """P371: does this text of a settings file, recorded as the one before setup, run Pit Board's own wrapper?"""
    try:
        sl = json.loads(bare(before)).get("statusLine")
        return setting_kind(sl.get("command"), wpath) in ("ours", "changed")
    except (ValueError, TypeError, AttributeError):
        return False


def _runs_ours(path, wpath):
    """P402: could this settings file's status line run Pit Board's wrapper? Yes too where it cannot be read or told."""
    try:
        sl = (read_object(path) or {}).get("statusLine")
    except Unread:
        return True
    return isinstance(sl, dict) and setting_kind(sl.get("command"), wpath) != "other"


def settings_back(path, home, entry, census, apply, plan=None, made_private=False):
    """G18.3 point 3: put one settings file back. Returns True when nothing of Pit Board's is left in it.
    P139: `plan`, in a run that changes nothing, holds what an earlier step of the same run would have written to a
    file, so that a later step answers for the file as it would stand then, as it does in the run that changes it.
    P250: made_private, the home's record was last written by a setup that always wrote the file 600 (MADE_PRIVATE):
    only then is a file at 600 shown to be Pit Board's doing. P347: it is never left more open than it was found."""
    wpath = os.path.join(home, wrapper_name())
    if _names_wrapper((entry or {}).get("before"), wpath):    # P371: 0.1.6 could record Pit Board's own line as the
        entry = {k: v for k, v in entry.items() if k not in ("before", "after_sha256")}       # text from before setup
    planned = plan is not None and path in plan
    try:
        try:
            through_link(path)                                # P144: where its bytes go back, read at this run
        except LinkStop:
            if _is_theirs(path) and not _runs_ours(path, wpath):       # P402: nothing to write, so nothing stops
                return True
            raise
        via = f"; through the link, into {_short(link_target(path))}" if link_target(path) else ""
        raw = plan[path] if planned else read_bytes(path)
        if raw is None:
            return True
        was = (entry or {}).get("before_mode")
        mode, mode_said, closed = mode_back(os.stat(path).st_mode & 0o777, was, made_private)

        def closed_said():                                    # P347: what stands, and the person's own step
            if closed:
                census.kept(f"the mode of {_short(path)}", f"600, not the {was:o} it had before setup: a setup of 0.1.3 "
                            "or 0.1.4 made it 600, and uninstall never leaves the file more open than it found it. To "
                            f"give it that mode back, run:\n{kept(f'chmod {was:o} {_shell(path)}')}")
        if entry and entry.get("after_sha256") == sha256(raw) and not (entry.get("before") is None and via):
            before = entry.get("before")                      # (a link made since setup is the person's: it stays)
            if apply:
                if before is None:
                    os.remove(path)
                else:
                    write_settings(path, before, mode)
            elif plan is not None:
                can_go(path)
                plan[path] = before if before is None or isinstance(before, bytes) else before.encode("utf-8")
            census.gone(f"status line setting in {_short(path)}",
                        ("put back byte for byte" + (mode_said if os.name != "nt" else "") if before is not None else
                         "file removed: there was none before") + via)
            if before is None:
                made_dirs_off(path, entry, census, apply)
            else:
                closed_said()
            return True
        d = _object_of(raw, path) if planned else read_object(path)
        sl = d.get("statusLine")
        kind = setting_kind(sl.get("command"), wpath) if isinstance(sl, dict) else "other"      # P99 (c)
        if kind == "other":
            return True
        if kind == "unsure":                                   # P371: named, never silent; nothing of ours is held
            census.kept(f"status line setting in {_short(path)}",
                        UNSURE.format(_short(win_gone_cmd(sl["command"], wpath))) + ": left as it is")
            return True
        if kind == "unread":
            census.kept(f"status line setting in {_short(path)}", "statusLine.command could not be read; the file "
                        "was not touched", INCOMPLETE)
            return False
        if kind == "changed":                                  # never rewritten, never printed: named by its place
            census.kept(f"status line setting in {_short(path)}", "it names Pit Board's wrapper in a form setup did "
                        "not write, so you changed it: left as it is. Take the wrapper out of statusLine.command "
                        "there, then run uninstall again", INCOMPLETE)
            return False
        old = None
        if entry and entry.get("before"):
            try:
                old = json.loads(bare(entry["before"])).get("statusLine")
            except (ValueError, AttributeError):
                old = None
        why = ""
        if old is None:
            try:
                state, orig = wrapper_read(wpath)
            except Unread as e:                                # P128: cannot be opened: a stop that names its step
                census.unread = census.failed = True
                holds, step = wrapper_stop(wpath, e)
                census.kept(f"status line setting in {_short(path)}", f"{holds}; the settings file was not "
                            f"touched. {step}", INCOMPLETE)
                return False
            if state == "yours":                               # P128: not Pit Board's wrapper: entry and file stay
                census.yours.add(wpath)
                census.kept(f"status line setting in {_short(path)}", f"it runs {_short(wpath)}, which is not empty "
                            "and does not carry Pit Board's own first lines: that file is yours, so the entry and "
                            "the file stay")
                return True
            if state == "command" and setting_kind(orig, wpath) in ("ours", "changed"):
                state = "itself"                              # P371: Pit Board's own line, kept there as the person's
            # (one that cannot be told or read goes back: with Pit Board gone it starts nothing of Pit Board's)
            old = dict(sl, command=orig) if state == "command" else None
            if state in NOT_BACK_WHY:
                why = (f"Pit Board's wrapper {_short(wpath)}, which held your own status line command {IF_ONE}, "
                       f"{NOT_BACK_WHY[state]}, and setup's record does not hold your setting from before")
                census.not_back.append((path, why, _backups(path)))
        new = dict(d)
        if old is None:
            new.pop("statusLine", None)
        else:
            new["statusLine"] = old
        if apply:
            write_settings(path, json.dumps(new, indent=2, ensure_ascii=False) + "\n", mode)
        elif plan is not None:
            can_go(path)
            plan[path] = (json.dumps(new, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        census.gone(f"status line setting in {_short(path)}", "Pit Board's entry taken out; the rest kept"
                    + ("" if not old else "; your own status line is back" if not _runs_home(old) else   # P128
                       f"; the setting {'now' if apply else 'then'} runs Pit Board in {_short(_runs_home(old))}")
                    + (f"; your own status line {'could not' if apply else 'cannot'} be put back: {why}" if why else "")
                    + mode_said + via)
        closed_said()
        return True
    except Unread as e:
        census.kept(f"status line setting in {_short(path)}", f"{e}; the file was not touched", INCOMPLETE)
        return False
    except LinkStop as e:                                     # P144: nothing written, the link and its file named
        if read_only_row(census, f"status line setting in {_short(path)}", path, e):
            return False
        census.kept(f"status line setting in {_short(path)}", f"{e.said()}; "
                    + ("the file was" if e.link == e.target else "the link and that file were") + " not touched",
                    INCOMPLETE)
        return False
    except OSError as e:
        if not refused_row(census, f"status line setting in {_short(path)}", path, e):
            census.kept(f"status line setting in {_short(path)}", f"could not be written ({type(e).__name__})", INCOMPLETE)
        return False


# ------------------------------------------------------------------ Claude Code's update switch for the catalog (P349)
KNOWN = "extraKnownMarketplaces"
TURN_OFF = 'type /plugin, open the Marketplaces tab, choose {}, choose "Turn off auto-update"'


def switches_of(rec):
    """P349: what setup's record says it switched on: [{path, catalog, before, wrote, made_key}], each of that shape."""
    got = (rec or {}).get("auto_update")
    return [s for s in (got if isinstance(got, list) else []) if isinstance(s, dict) and isinstance(s.get("path"), str)
            and isinstance(s.get("catalog"), str) and isinstance(s.get("before"), (dict, type(None)))
            and isinstance(s.get("wrote"), dict)]


def _entry_of(d, cat):
    """The catalog's own entry in a settings object, or None."""
    extra = d.get(KNOWN) if isinstance(d, dict) else None
    entry = extra.get(cat) if isinstance(extra, dict) else None
    return entry if isinstance(entry, dict) else None


def neighbours(cat):
    """P349: the other plugins of a catalog that Claude Code's list names, in any scope. The switch is the catalog's, so
    it is theirs too. Unread when the list is there and cannot be read; an empty file is never "none"."""
    path = os.path.join(claude_dir(), "plugins", "installed_plugins.json")
    raw = read_bytes(path)
    if raw is None:
        return []
    plugins = _object_of(raw, path).get("plugins")
    if not isinstance(plugins, dict):
        raise Unread(f"{_short(path)} has no object of plugins")
    theirs = {n: v for n, v in plugins.items() if n.partition("@")[2] == cat and n.partition("@")[0] != PLUGIN}
    if not all(isinstance(v, list) for v in theirs.values()):
        raise Unread(f"{_short(path)} could not be read (an entry of that catalog is not a list of installs)")
    return sorted(n for n, v in theirs.items() if v)


def copied_word(cat):
    """P349: autoUpdate as Claude Code's own list of catalogs holds it: True, False, or None for no word. Its next session
    after setup copies the settings' word there, and the copy counts where the settings hold none. Unread when the list
    is there and cannot be read. That list is Claude Code's: never written here."""
    path = os.path.join(claude_dir(), "plugins",
                        f"known_marketplaces{'_claudeai' if cat.startswith('claudeai-') else ''}.json")
    raw = read_bytes(path)
    entry = {} if raw is None else _object_of(raw, path).get(cat, {})
    word = entry.get("autoUpdate") if isinstance(entry, dict) else 0
    if word is not None and not isinstance(word, bool):
        raise Unread(f"{_short(path)} could not be read (its entry for that catalog)")
    return word


class Switch:
    """P349: one switch setup wrote, in one run of uninstall. `found`: the entry's autoUpdate as this run found it;
    `stays`: why it stays on, or ""; `says_off`: no word stood there before setup and Claude Code's own copy says on, so
    the word left is false; `copy_unread`: why that copy could not be read, or ""."""

    def __init__(self, path, sw):
        self.path, self.cat, self.before, self.wrote = path, sw["catalog"], sw["before"], sw["wrote"]
        self.made_key, self.stays, self.unread = sw.get("made_key") is True, "", False
        self.was = (self.before or {}).get("autoUpdate")
        self.name = f"automatic update for catalog {self.cat} in {_short(path)}"
        try:
            self.found = (_entry_of(read_object(path), self.cat) or {}).get("autoUpdate")
        except Unread:                                        # the step for that file says it, and holds the home
            self.found, self.unread = None, True
        if self.found is True:
            try:
                others = neighbours(self.cat)
                if others:
                    many = len(others) > 1
                    self.stays = (", ".join(others[:3]) + (" and more" if len(others) > 3 else "")
                                  + f" {'are' if many else 'is'} installed too, and the switch is the catalog's")
            except Unread as e:
                self.stays = f"whether another plugin of that catalog is installed could not be read ({e})"
        self.copy, self.copy_unread = None, ""
        if self.was is None and not self.stays:
            try:
                self.copy = copied_word(self.cat)
            except Unread as e:
                self.copy_unread = str(e)
        self.says_off = self.found is True and self.copy is True

    def not_whole(self, entry, raw):
        """Whether the bytes setup recorded from before it would not leave this switch right."""
        if self.found is not True or not entry or entry.get("after_sha256") != sha256(raw):
            return False
        try:
            before = json.loads(bare(entry["before"])) if entry.get("before") is not None else {}
        except ValueError:
            before = None
        return bool(self.stays) or self.says_off or _entry_of(before, self.cat) != self.before

    def undone(self, d):
        """The settings without what setup wrote: the entry as it stood where it is still setup's, else its
        autoUpdate alone."""
        extra = dict(d[KNOWN])
        if self.says_off:
            return dict(d, **{KNOWN: dict(extra, **{self.cat: dict(extra[self.cat], autoUpdate=False)})})
        if extra[self.cat] == self.wrote and self.before is None:
            del extra[self.cat]
        elif extra[self.cat] == self.wrote:
            extra[self.cat] = self.before
        else:
            entry = {k: v for k, v in extra[self.cat].items() if k != "autoUpdate"}
            extra[self.cat] = dict(entry, autoUpdate=self.was) if self.was is not None else entry
        new = dict(d, **{KNOWN: extra})
        if not extra and self.made_key:
            del new[KNOWN]
        return new

    def back(self, census, apply, plan):
        """The switch's own step, after the status line's of the same file. True unless a write or a read failed."""
        if self.unread:
            return True
        if self.found is not True:                            # the person's since, or back by an earlier run
            if self.found is False and self.copy is not None:      # an unfinished run's word, or the person's
                census.kept(self.name, "off, as updates were before setup: left as it is")
            elif self.found != self.was:
                census.kept(self.name, "changed since setup: left as it is")
            return True
        if self.stays:
            census.kept(self.name, f"stays on: {self.stays}. To turn it off, {TURN_OFF.format(self.cat)}")
            census.stay_on.append((self.cat, self.stays))
            return True
        try:
            raw = plan[self.path] if plan is not None and self.path in plan else read_bytes(self.path)
            d = _object_of(raw, self.path) or {}
            if (_entry_of(d, self.cat) or {}).get("autoUpdate") is True:       # else the file went back whole
                new = (json.dumps(self.undone(d), indent=2, ensure_ascii=False) + "\n").encode("utf-8")
                if apply:
                    write_settings(self.path, new, mode_of(self.path))         # P347: never more open than it is
                else:
                    can_go(self.path)
                    plan[self.path] = new
        except (Unread, LinkStop) as e:
            if isinstance(e, LinkStop) and read_only_row(census, self.name, self.path, e):
                return False
            census.kept(self.name, f"{e.said() if isinstance(e, LinkStop) else e}; not put back", INCOMPLETE)
            return False
        except OSError as e:
            if not refused_row(census, self.name, self.path, e):
                census.kept(self.name, f"could not be written ({type(e).__name__})", INCOMPLETE)
            return False
        census.gone(self.name, "put back to false, as before setup" if self.was is False else
                    "set to off: nothing was set there before setup, but Claude Code's own copy of the switch says on, and "
                    "it counts where nothing is set. So updates for this catalog are off, as they were before setup"
                    if self.says_off else "put back as before setup: not set there" + (
                        f"; whether updates are off now could not be read: {self.copy_unread}. If they are on, "
                        f"{TURN_OFF.format(self.cat)}" if self.copy_unread else ""))
        return True


# P250: the setups that wrote a settings file 600 whatever its mode (0.1.3 and 0.1.4; from 0.1.5 setup keeps the mode,
# P26). A record's version is the last setup's that wrote it, and an entry's fields are the same in every version since
# 0.1.3, so only a record one of these wrote last shows that Pit Board made a file 600.
MADE_PRIVATE = ("0.1.3", "0.1.4")


def read_only_mark(path):
    """P250: on Windows, whether the file's read-only mark is read as set (the file a link leads to); False elsewhere,
    and where it cannot be read: never guessed. P370: False for a folder, whose mark stops nothing on Windows."""
    return bool(file_marks(path) & stat.FILE_ATTRIBUTE_READONLY)


def file_marks(path):
    """Windows' marks of a file (the file a link leads to), as one number; 0 elsewhere and where they are not read."""
    if os.name != "nt":
        return 0
    try:
        st = os.stat(path)
        return st.st_file_attributes if stat.S_ISREG(st.st_mode) else 0
    except (OSError, AttributeError):
        return 0


def _keep_marks(path, tmp):
    """P376 (c): the new file `tmp` gets the marks `path` has. A mark that cannot be set never stops the write."""
    keep = file_marks(path) & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM)
    if keep:
        try:
            _put_marks(tmp, file_marks(tmp) | keep)
        except Exception:  # noqa: BLE001
            pass


def _put_marks(path, marks):
    import ctypes
    from ctypes import wintypes
    put = ctypes.WinDLL("kernel32", use_last_error=True).SetFileAttributesW
    put.argtypes, put.restype = [wintypes.LPCWSTR, wintypes.DWORD], wintypes.BOOL
    if not put(os.path.abspath(path), marks):
        raise ctypes.WinError(ctypes.get_last_error())


def _more_marks(path):
    """P376: [(attrib's letter, its word)] for the hidden and the system mark, where set. attrib changes no mark of a
    file with one of these that its line does not name: it says "Not resetting hidden file" (or "system file") and ends
    0. So one line clears all that is set, and names nothing else."""
    n = file_marks(path)
    return ([("h", "hidden")] if n & stat.FILE_ATTRIBUTE_HIDDEN else []) + (
        [("s", "system")] if n & stat.FILE_ATTRIBUTE_SYSTEM else [])


def marks(path):
    more = ["a system file" if w == "system" else w for _, w in _more_marks(path)]
    return ", ".join(["read-only"] + more[:-1]) + (f" and {more[-1]}" if more else "")


def clear_what(path):
    return ("its read-only mark", "both marks", "all three marks")[len(_more_marks(path))]


def clear_it(path):
    return (f"Clear {clear_what(path)} with the line below"
            + (" that is under your window's name" if for_windows(clear_line(path)) else ""))


def clear_line(path):
    """P370: the one line that takes the read-only mark off the file (the file a link leads to), in each shell's form;
    P376: the hidden and the system mark with it."""
    return Steps([["attrib", "-r"] + ["-" + x for x, _ in _more_marks(path)]
                  + [os.path.abspath(link_target(path) or path)]])


def hide_steps(path, done):
    """P376: the last step, where clear_line takes another mark off too: the line that puts it back; else none."""
    more = _more_marks(path)
    return [f"Last, with {done}, and if that file is still there, put its {' and '.join(w for _, w in more)} "
            f"mark{'s' if len(more) > 1 else ''} back:\n"
            + Steps([["attrib"] + ["+" + x for x, _ in more] + [os.path.abspath(link_target(path) or path)]])] \
        if more else []


class ReadOnly(OSError):
    """P370: a plan's answer where the run would be refused: the file's read-only mark is set. Nothing was tried."""


def may_write(path):
    """P374: may this process add files and folders in this folder, or write this file? Asked of the system, never read
    from the mode; os.access reads no access list on Windows, so there the path is opened for that right alone and
    closed again: nothing is made and no date moves. True, False (access denied, or a disk that is write protected), or
    None where Windows gave another answer: that is not asked, never a yes."""
    if os.name != "nt":
        return os.access(path, os.W_OK | (os.X_OK if os.path.isdir(path) else 0),
                         effective_ids=os.access in os.supports_effective_ids)
    try:
        import ctypes
        from ctypes import wintypes as w
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
        k.CreateFileW.restype = w.HANDLE
        k.CloseHandle.argtypes = [w.HANDLE]
        folder = os.path.isdir(path)
        # add a file | add a folder, or write; every sharing; it must be there; a folder may be opened
        h = k.CreateFileW(os.path.abspath(path), 0x2 | (0x4 if folder else 0), 1 | 2 | 4, None, 3, 0x02000000, None)
        if h not in (None, w.HANDLE(-1).value):
            k.CloseHandle(h)
            return True
        return False if ctypes.get_last_error() in (5, 19) else None
    except (OSError, AttributeError, ImportError, ValueError):
        return None


class Closed(OSError):
    """P424: a plan's answer where the run would be refused: nothing can be made in the settings file's folder."""


def _folder_of(path):
    return os.path.dirname(os.path.abspath(link_target(path) or path))


def can_go(path):
    """P370, P424: asked by a plan before it says a settings file would be written: one with the read-only mark is not,
    nor one in a folder that is closed to this account (the new file is made there)."""
    if read_only_mark(path):
        raise ReadOnly(path)
    if may_write(_folder_of(path)) is False:
        raise Closed(path)


def refused_row(census, what, path, e):
    """The row of a settings file that could not be written, or in a plan could not be, with its cause where that is
    read: its folder is closed to this account (P424), whose step then stands first of all, or its read-only mark
    (P370). False, and nothing said, for every other cause."""
    d = _folder_of(path)
    if not isinstance(e, (PermissionError, Closed, ReadOnly)) or may_write(d) is not False:
        return read_only_row(census, what, path, e)
    step = f"Your account cannot write in the folder {path_in(d)}. Give yourself write permission there."
    if (step, None) not in census.clear:
        census.clear.append((step, None))
    if not read_only_row(census, what, path, e):
        said = "cannot be written" if isinstance(e, Closed) else f"could not be written ({type(e).__name__})"
        census.pointed(what, f"{said}: no write permission in {_short(d)}", f"{said}. {step}", step)
    return True


def read_only_row(census, what, path, e):
    """P250, P370: a settings file that could not be written because Windows' read-only mark is read as set: its row
    says so, and the step that clears the mark goes into the numbered block, once, before the uninstall that follows
    it. False, and nothing said, for every other cause: a read-only file does not stop a rename on Linux or macOS, so
    the mark is never named there."""
    link = isinstance(e, LinkStop)
    if not (e.cmd if link else read_only_mark(path)):
        return False
    said = (e.said() if link else "cannot be written: the file is read-only" if isinstance(e, ReadOnly)
            else f"could not be written ({type(e).__name__}): the file is read-only")
    census.kept(what, f"{said}; {BLOCK_HOLDS}", INCOMPLETE)
    step = (f"{path_in(link_target(path) or path)} is {marks(path)}. Clear {clear_what(path)}:", clear_line(path))
    census.points.append((what, f"{said}; {BLOCK_HOLDS}", f"{said}. {step[0]}\n{step[1]}", [step[1]]))        # P384
    if step not in census.clear:
        census.clear.append(step)
        census.hide += hide_steps(path, "the uninstall done")
    return True


def clear_steps(census):
    return [f"{words}\n{cmd}" if cmd else words for words, cmd in census.clear]           # P400: one in words alone


def out_of_reach(folder):
    """P400: (what is not there, the step) for a folder that is not there now, else None. A folder deleted and one whose
    drive is away look the same from here, so the step is for both. P403: also where it, its .claude or a folder above
    is a link whose target is not there. A folder with no .claude in it can be reached, and holds nothing of ours."""
    folder = os.path.abspath(folder)
    at, below = os.path.join(folder, ".claude"), None
    while at != below:
        if os.path.islink(at) and not os.path.exists(at):
            to = link_target(at)
            return (f"{_short(at)} is a link, and what it leads to, {_short(to)}, is not there", f"Bring back what "
                    f"{path_in(at)} leads to, {path_in(to)} (attach its drive, say). Is it gone for good? Then put an "
                    "empty folder in that link's place.")
        at, below = os.path.dirname(at), at
    if os.path.isdir(folder):
        return None
    return (f"the folder {_short(folder)} is not there", f"Bring {path_in(folder)} back to its place (attach its drive, "
            "or move it back). Did you delete it? Then make an empty folder there.")


def linked_since(rows):
    """P404: {(plugin, path): (the link on that path, where it leads)} of each folder's install that Claude Code's list
    names by a path that leads through a link now. Claude Code compares that path with the real path of the folder it
    runs in, so it takes the plugin off only where the folder stands at that path itself."""
    out = {}
    for name, scope, f in rows or []:
        if scope != "local" or not os.path.isabs(f) or unusual(name):
            continue
        at, below = os.path.abspath(f), None
        try:
            real = os.path.realpath(f)
            if os.path.normcase(real) == os.path.normcase(at) or not os.path.isdir(real):
                continue
            while at != below and not link_entry(at):         # a junction too
                at, below = os.path.dirname(at), at
        except (OSError, ValueError):                         # not to be seen: Claude Code's own answer says it
            continue
        if at != below:                                       # a link, not only another spelling (Windows' short names)
            out[(name, f)] = (at, os.path.realpath(at))
    return out


def _strike(home, folder):
    """P403: a folder whose setup was taken out leaves the home's record, so no later uninstall looks for it. Where the
    record cannot be read or written, the folder stays named there, as before."""
    path = os.path.join(home, SETUP_RECORD)
    try:
        rec = read_object(path) or {}
        had = [f for f in rec.get("folders") or [] if isinstance(f, str)]
        left = [f for f in had if os.path.realpath(f) != folder]
        if left != had:
            write_atomic(path, json.dumps(dict(rec, folders=left), indent=1, ensure_ascii=False) + "\n")
    except (Unread, OSError, TypeError):
        pass


def _naming(folder):
    """The homes whose own record names this folder."""
    named = {h: (read_object(os.path.join(h, SETUP_RECORD)) or {}).get("folders") for h in _homes()}
    return [h for h, fs in named.items() if isinstance(fs, list)
            and folder in [os.path.realpath(f) for f in fs if isinstance(f, str)]]


def let_go(folder, apply, census):
    """P403: the last step of an uninstall for one folder that was stopped before it (or run by a version before 0.1.8,
    which had no such step): setup's record there is gone, and the home's record still names the folder. The lines to
    print; None where that is not so, or where the folder's settings still hold anything of Pit Board's. Unread where
    one of the files cannot be read."""
    folder = os.path.realpath(folder)
    homes, d = _naming(folder), read_object(_folder_settings(folder)) or {}
    sl, on, env = ([d.get(k)] if isinstance(d.get(k), dict) else [] for k in ("statusLine", "enabledPlugins", "env"))
    if (not homes or any(n.split("@", 1)[0] == PLUGIN for x in on for n in x)
            or any(x.get("PITBOARD_HOME") == h for x in env for h in homes)
            or any(setting_kind(x.get("command"), os.path.join(h, wrapper_name())) != "other"
                   for x in sl for h in homes)):
        return None
    for h in homes if apply else ():
        _strike(h, folder)
    still, census.let_go = _naming(folder) if apply else [], True
    for h in homes:
        what = f"{_short(folder)} in the list of folders in {_short(os.path.join(h, SETUP_RECORD))}"
        if h in still:
            census.kept(what, "that file could not be written, so it still names this folder", INCOMPLETE)
        else:
            census.gone(what, "it was still named there")
    return [f"Pit Board is already off in {folder}."]


def own_line_said(home):
    """P370: one sentence for a step that has the person take Pit Board's wrapper out of the account's settings by
    hand: where their own status line from before setup stands, or that there was none. The line itself is never
    printed. Setup's record tells; with none that tells, the backups beside the file, then the wrapper. A place in
    Pit Board's home goes with the uninstall that follows, so the sentence says to copy it out first."""
    path, wpath = os.path.join(claude_dir(), "settings.json"), os.path.join(home, wrapper_name())
    none = "You had no status line of your own before setup."

    def own(text):                                            # (whether the text tells, the person's setting or None)
        try:
            d = json.loads(bare(text))
            sl = d.get("statusLine")
            return (True, None) if sl is None else (setting_kind(sl.get("command"), wpath) == "other", sl)
        except (ValueError, TypeError, AttributeError):
            return False, None
    try:
        files = (read_object(os.path.join(home, SETUP_RECORD)) or {}).get("files")
    except Unread:
        files = None
    entry = next((e for e in files if isinstance(e, dict) and e.get("path") == path and "before" in e), None) \
        if isinstance(files, list) else None
    knows, was = (False, None) if entry is None else (True, None) if entry["before"] is None else own(entry["before"])
    if knows and was is None:
        return none
    for b in reversed(_backups(path) or []):
        b = os.path.join(os.path.dirname(path), b)
        try:
            tells, theirs = own(read_bytes(b) or b"")
        except Unread:
            continue
        if tells and theirs is not None and (theirs == was or not knows):
            return f"Your own status line from before setup is in {path_in(b)}."
    try:
        state = wrapper_read(wpath)[0]
    except Unread:
        state = None
    if state == "none":
        return none
    if knows or state == "command":
        return (f"Your own status line from before setup is in {path_in(os.path.join(home, SETUP_RECORD) if knows else wpath)}, "
                "which goes with Pit Board: copy it out first.")
    return "Whether you had a status line of your own before setup could not be read."


# ------------------------------------------------------------------ a home

def count_asks(home, notes=None):
    """(asks, open, lane logs) in the home's lanes/; Unread when a lane log cannot be read. notes: a set that takes
    each note's uid (P156), of any age: what the logs hold is what stays or goes, not only what `pb` still shows."""
    lanes = os.path.join(home, "lanes")
    try:
        names = sorted(n for n in os.listdir(lanes) if n.endswith(".jsonl"))
    except FileNotFoundError:
        return 0, 0, 0
    except OSError as e:
        raise Unread(f"{told(lanes)} could not be read ({type(e).__name__})")
    status, notes = {}, set() if notes is None else notes
    for n in names:
        raw = read_bytes(os.path.join(lanes, n)) or b""
        for line in raw.decode("utf-8", "replace").split("\n"):   # P75: a line ends at a line feed only
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            t, uid = (ev.get("type"), ev.get("uid")) if isinstance(ev, dict) else (None, None)
            if uid and t in ("asked", "reopened"):
                status[uid] = "open"
            elif uid and t in ("answered", "done", "withdrawn"):
                status[uid] = "closed"
            elif uid and t == "note":
                notes.add(str(uid))
    return len(status), sum(1 for s in status.values() if s == "open"), len(names)


def count_notes(home):
    """P156: how many notes the lane logs of the home hold; Unread as count_asks."""
    notes = set()
    count_asks(home, notes)
    return len(notes)


def held_words(asks, open_, notes):
    """P156: what the lane logs hold, for the census and the question: "1 ask (1 open) and 2 notes", "2 notes"."""
    return " and ".join([f"{_n(asks, 'ask')} ({open_} open)"] * bool(asks or not notes)
                        + [_n(notes, "note")] * bool(notes))


NOTES_ARE = "the notes your agents left"                      # P156: a note is the person's record, as an ask is


def yours_words(home):
    """What the person has in the home, for a line on both: the notes by name only where there are any (P156)."""
    try:
        notes = set()
        asks = count_asks(home, notes)[0]
    except Unread:
        asks, notes = 0, ()
    if not notes:
        return "your asks and the log of what Pit Board did"
    return ("your asks, " if asks else "") + f"{NOTES_ARE} and the log of what Pit Board did"


_HELD = {errno.EACCES, getattr(errno, "EDEADLOCK", errno.EDEADLK)}   # P336: what msvcrt.locking says of a held byte


def lock_holder(home, wait=True):
    """The lane whose lock a writer holds now, after waiting as other commands do; None when none is held.
    P23: Unread when the folder of the locks could not be listed or a lock file could not be opened. With wait
    false (a plan) each lock file is opened and closed, no lock is taken, and the answer is None. P336: on Windows
    the lock is read as Pit Board's writers take it there (store.LaneLock: msvcrt.locking on byte 0); a lock that
    could not be tried for another reason than a lock held is Unread, never "none held"."""
    if fcntl is None and msvcrt is None:
        raise Unread("whether a session is writing to a lane could not be read on this system")
    locks = [os.path.join(home, "lanes.json.lock")]
    try:
        locks += [os.path.join(home, "lanes", n) for n in os.listdir(os.path.join(home, "lanes")) if n.endswith(".lock")]
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError as e:
        raise Unread(f"{told(os.path.join(home, 'lanes'))} could not be read ({type(e).__name__})")
    end = time.monotonic() + LOCK_WAIT_SECONDS
    for path in locks:
        while True:
            try:
                fd = os.open(path, os.O_RDWR)
            except (FileNotFoundError, NotADirectoryError):
                break
            except OSError as e:
                raise Unread(f"{told(path)} could not be opened ({type(e).__name__})")
            try:
                if wait and fcntl is not None:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(fd, fcntl.LOCK_UN)
                elif wait:                                    # P336: the byte the writer locks, tried, not waited
                    os.lseek(fd, 0, 0)                        # for, and let go at once
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    os.lseek(fd, 0, 0)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                break
            except OSError as e:
                if fcntl is None and e.errno not in _HELD:
                    raise Unread(f"{told(path)} could not be read ({type(e).__name__})")
                if time.monotonic() >= end:
                    return os.path.basename(path)[:-len(".lock")]
                time.sleep(0.1)
            finally:
                os.close(fd)
    return None


def _is_tool(name):
    base = name.split(".bak-")[0]
    return (base in TOOL or name.startswith(".refresh-") or name.endswith(".tmp")
            or name in ("lanes.json.lock", "lanes.json.tmp"))


def _remove(path, census, apply, label=None):
    """One file, or one folder only when it is empty (rule 23: a folder goes only when empty)."""
    try:
        if apply:
            os.rmdir(path) if os.path.isdir(path) and not os.path.islink(path) else os.remove(path)
        if label:
            census.gone(label)
        return True
    except OSError as e:
        census.kept(_short(path), f"could not be removed ({type(e).__name__})", INCOMPLETE)
        census.failed = True
        return False


def _slashed(rel):
    """P204: a path relative to the home in the one form the home's own read (foreign) and Pit Board's marks name it,
    a forward slash between names, whatever separator the system spells paths with (on Windows, a backslash). Every
    file call takes this form as it is."""
    return rel.replace(os.sep, "/") if os.sep != "/" else rel


def _files_in(home, rel, theirs=()):
    """Every path under home/rel, deepest first (files before their folders), relative to home, in _slashed's form.
    P23: Unread when a folder there could not be listed, never walked as empty. Nothing is asked of a folder that the
    home's own read names as not Pit Board's (theirs, P121): one of those that cannot be listed stops nothing."""
    under = tuple(t + "/" for t in theirs)

    def unread(e):
        r = _slashed(os.path.relpath(e.filename, home))
        if r not in theirs and not r.startswith(under):
            raise Unread(f"{told(e.filename)} could not be read ({type(e).__name__})")
    seen = {}                                                 # by _slashed's form: the same whichever separator
    for d, dirs, files in os.walk(os.path.join(home, rel), onerror=unread):
        into = [x for x in dirs if not _linked(os.path.join(d, x))]
        seen[_slashed(os.path.relpath(d, home))] = (sorted(files), sorted(dirs), into)
        dirs[:] = into                                        # P324: a link (a junction too) is named, never gone into
    out = []

    def deepest_first(r):                                     # os.walk's bottom-up order, its folders in its own order
        files, names, into = seen[r]
        for x in into:
            if f"{r}/{x}" in seen:
                deepest_first(f"{r}/{x}")
        out.extend([f"{r}/{f}" for f in files] + [f"{r}/{x}" for x in names])
    top = _slashed(os.path.relpath(os.path.join(home, rel), home))
    if top in seen:
        deepest_first(top)
    return out


# P122: the home's launcher and the two files it runs. They go last, in this order, so that whatever stops an
# uninstall before them leaves the command for the next run in place.
LAUNCHER = {"bin": ("bin/pitboard",), "pitboard": ("pitboard/launch.py", "pitboard/leave.py")}   # _slashed's form


def _there(path):
    """True when the file is there, or when that cannot be told (its folder cannot be read now)."""
    try:
        os.stat(path)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return True


def _step_runs(h):
    """P311: the files of home h that the step next_step hands for it runs, by next_step's own choice; () where it hands
    none. On Windows the step runs Python on the home's own files by their full paths, never bin/pitboard."""
    launcher, launch_py, leave_py = (os.path.join(h, *f.split("/")) for f in ("bin/pitboard", "pitboard/launch.py",
                                                                             "pitboard/leave.py"))
    if not _there(leave_py):
        return ()
    if _there(launch_py) and (os.name == "nt" or _there(launcher)):
        return (launch_py, leave_py) if os.name == "nt" else (launcher, launch_py, leave_py)
    return (leave_py,)


def _home_line(h, tail):
    """P122, P306: the line that runs home h's own uninstall (tail: " --apply" or ""): its launcher while it and the
    two files it runs are there, else its leave.py, else None (nothing that runs is left there). For a home that is
    not the default one the line names that home."""
    launcher, leave_py = os.path.join(h, "bin", "pitboard"), os.path.join(h, "pitboard", "leave.py")
    launch_py, line, runs = os.path.join(h, "pitboard", "launch.py"), None, _step_runs(h)
    if os.name == "nt":                                       # P184: lines cmd and PowerShell run: Python by its
        own = None if _same_place(h, default_home()) is True else os.path.abspath(h)   # P310: can't tell: named
        # P270, P306: a home that is not the default one: each shell's line sets PITBOARD_HOME to it for itself,
        # whatever the window holds (a set PITBOARD_HOME wins over the home a copy sits in), never in words only,
        # and also where this window's PITBOARD_HOME names it: the line may be typed in a new window, which has none
        if launch_py in runs:                                 # full path, no VAR= prefix
            line = Steps([_python_argv(launch_py) + ["uninstall", *tail.split()]], home=own)
        elif runs:
            line = Steps([_python_argv(leave_py) + tail.split()], home=own)
    else:
        own = ("" if os.path.realpath(h) == os.path.realpath(default_home())
               else f"PITBOARD_HOME={shlex.quote(os.path.abspath(h))} ")
        if launcher in runs:
            line = f"{own}{_shell(launcher)} uninstall{tail}"
        elif runs:
            line = f"{own}python3 -I {_shell(leave_py)}{tail}"
    return line


_THEN_THE_ASKS = ", and deletes your asks and their log once you have typed their count"       # P399


def held_steps(census, homes, apply):
    """P306 (c), P251, P335 (seen 2026-12-19 on a stock Linux guest and three Windows accounts): a run that kept a home
    of Pit Board's because a step before it was not finished, with no failed read or removal of its own (so
    next_step hands nothing), never ends on census lines. Returns (lead, tell, line): the plain line said last above
    the block ("not yet off", the homes named; none for a plan, which changes nothing: P286), the block's steps,
    counted, each said once (Claude Code's own step, then Pit Board's uninstall again; or the one line naming Claude
    Code's program by its place, which does both, its last line printed last: P236), and the last step's line."""
    if census.failed or census.stopped or census.left:        # P158's folder roads hand their own
        return None, [], None
    first = clear_steps(census)                               # P370: before every other step: each needs it done
    if not census.held:                                       # P251 (P235's world, seen 2026-12-19 on CI's Windows
        if census.claude_line:                                # legs): no home of Pit Board's is kept, and the row
            tell = ["Claude Code's own entry for the plugin stays until it is taken off. This one line takes it off:"
                    f"\n{census.claude_line}"]                # points at the block: Claude Code's step is its one
            line = census.claude_line
        elif census.steps:
            tell = [f"{words}\n{cmd}" for words, cmd in census.steps]
            line = census.steps[-1][1]
        elif first:
            tell, line = [], census.clear[-1][1]
        else:
            return None, [], None
        tell = first + tell
        if not apply or census.folder:                        # P403: one folder's run says nothing of the computer
            return None, tell, line
        return NOT_YET_OFF.get(len(tell), NOT_YET_OFF_MANY).rstrip(), tell, line
    kept = [h for h, _ in census.held]
    where = " and ".join(_short(h) for h in kept)
    tell, line = [], None
    if census.claude_line:                                    # P236, P247: one line takes both off, in each shell
        tell = first + [f"Pit Board's files stay in {where} until Claude Code's own entry for the plugin is taken off. This "
                f"one line takes both off{_THEN_THE_ASKS if _DELETE else ''}:\n{census.claude_line}"]
        line = census.claude_line
    else:
        tell = first + [f"{words}\n{cmd}" for words, cmd in census.steps]
        for h, why in census.held:
            again = _home_line(h, " ".join([" --apply"] + _DELETE))
            if again is None:
                continue
            if census.busy:                                   # P335: the wait's own words (P70)
                head = (f"A session is writing to lane {census.busy} now; run uninstall again in a moment. If this same "
                        "line comes back, running it again changes nothing: that lane's session must finish writing or "
                        "end first. The line:")
            elif census.steps or first:
                head = "Then, with that done, run Pit Board's own uninstall --apply again:"
            elif why.startswith("a status line setting"):
                sp = os.path.join(claude_dir(), "settings.json")
                head = f"{own_line_said(h)} " + (
                    f"The account that owns {path_in(link_target(sp) or sp)} takes Pit Board's wrapper out of "
                    "statusLine.command there. Then run:" if _is_theirs(sp) else                  # P402
                    f"Take Pit Board's wrapper out of statusLine.command in {path_in(sp)}, then run:")
            else:
                head = "Put right what the census above names as not finished, then run:"
            tell.append(f"{head}\n{again}")
            line = again
        if not tell:                                          # nothing of Pit Board's that runs is left there
            tell = [f"Pit Board's uninstall did not finish, and nothing of Pit Board's that runs is left in {where}. "
                    "What it could not take off stays: look at it, then delete it yourself."]
    if not apply:
        return None, tell, line
    n = len(tell) if line is not None else 0
    lead = NOT_YET_OFF.get(n, NOT_YET_OFF_MANY) + f"Its files stay in {where}."
    return lead, tell, line


def next_step(census, homes, apply):
    """P122: the last lines of an uninstall that a failed removal, a failed read or an unknown error left unfinished:
    what stopped it, and the one step, with the line to type on a line of its own. The line names the home's
    launcher while it and the two files it runs are there, else the home's leave.py, else it says that nothing that
    runs is left. For a home that is not the default one the line names that home: a home's own copy reads
    PITBOARD_HOME and, without it, acts on the default home (seen 2026-11-26: the line taken as printed said
    "nothing of Pit Board is here").
    P20: returns (lines, tell, line): the lines printed above the block; the person's step for the numbered block
    printed last ([] when the step is the agent's own, which stays a Next step line); and the line to type, if any
    (--json's "next")."""
    if not census.failed:
        return [], [], None
    lines = []
    if census.stopped:
        lines += ["Stopped by an error uninstall does not know; it went no further:", "  " + census.stopped]
        what = f"Pit Board's uninstall was stopped by an error it does not know ({census.stopped})"
    elif census.fault:
        where, why = census.fault                             # a path under the home as ~, as the census names it
        why = why.replace(f"; {BLOCK_HOLDS}", "").replace(f" until {STEP_BELOW} is run", "")       # P384
        what = f"Pit Board's uninstall did not finish at {where}: " + why.replace(_home_dir() + os.sep, "~" + os.sep)
    else:
        what = "Pit Board's uninstall did not finish"
    if census.folder:                                         # P401: one folder's run hands that folder's own line
        line = keeps_step(census.folder)
        return lines, [f"{what}. Put that right, then run:\n{line}"], line
    tail = " ".join([" --apply"] + _DELETE) if apply else ""
    found = []                                                # P306: one line for each home the run has, in its order
    for h in ([census.apart] if census.apart else []) + list(homes):
        line = _home_line(h, tail)
        if line and h == census.apart:                        # P133: the agent's own step, the line it ran, again
            return lines + ["Next step: run this in place of the line you ran; it names that home:", indented(line, "  ")], \
                [], line
        if line:
            if str(line) not in [str(x) for _, x in found]:
                found.append((h, line))
            continue
        if h == census.apart:                                 # P133: no line is made up for a home nothing runs in
            settings = path_in(census.apart_in)               # P28: said in the block
            return lines, [f"Pit Board's uninstall changed nothing: the status line setting in {settings} runs the "
                           f"wrapper of {path_in(h)}, and nothing of Pit Board's that runs is left there. "
                           f"{own_line_said(h)} Take that wrapper out of statusLine.command in {settings} yourself, "
                           "then run uninstall once more."], \
                None
    if len(found) == 1:
        return lines, [f"{what}. Put that right, then run:\n{found[0][1]}"], found[0][1]
    if found:                                                 # P306: every home it has, each by its own line; one
        n = len(found)                                        # left out stays set up with no word of it
        return lines, ([f"{what}. Put that right, then run the {n} steps below, one for each home, one after the "
                        f"other, each in the form for your window. For the first home: {path_in(found[0][0])}\n"
                        f"{found[0][1]}"]
                       + [f"Then, for the next home: {path_in(h)}\n{line}" for h, line in found[1:]]), found[0][1]
    return lines, [f"{what}, and nothing of Pit Board's that runs is left here. What it could not take off stays: "
                   "look at it, then delete it yourself."], None


def _deletes_all(home):
    """P429: the delete line is one home's own copy, and its run deletes the asks of every home it finds, each named with
    its count before the count is typed. Said before that line where this run sees more than one home that holds asks,
    with the way to keep one home's."""
    seen = {os.path.realpath(h): h for h in _homes() + [home]}
    n = sum(1 for h in seen.values() if any(os.path.exists(os.path.join(h, x)) for x in PERSON) and not is_home_folder(h))
    return "" if n < 2 else (
        f"Pit Board has {n} homes with asks or a log on this computer. The line below can delete those of all {n}: it "
        "names each home with its count before you type anything. To keep one home's, run the plain --apply instead, "
        "which keeps them all, and then delete the other home's folder yourself.\n")


def home_off(home, census, apply, blocked="", homes=None):
    """G18.3 point 5 and P40 (rules 23 and 8). What carries Pit Board's mark, or setup's record lists, goes wherever it
    is. Pit Board's other files go only from folders that hold nothing but Pit Board's own names; a folder goes only
    when it is empty. Anything else stays and is named, with whose it is. A home that is not Pit Board's alone never
    stops the leave: everything outside it already came off. Returns the kept line, if any."""
    try:
        names = sorted(os.listdir(home))
    except FileNotFoundError:
        return None
    except OSError as e:
        census.kept(_short(home), f"could not be read ({type(e).__name__})", INCOMPLETE)
        census.home_unread(home)
        return None
    if blocked:
        census.not_counted = True
        census.kept(f"Pit Board's files in {_short(home)}", f"{blocked}; they stay so that "   # P182: a copy that is
                    f"{_again_said(homes or [home])} uninstall can run again", INCOMPLETE)            # there, as P58's line
        return None
    try:                                                      # every read first: nothing goes on an unread one
        asks, open_, logs = count_asks(home)
        notes = count_notes(home)                             # P156
    except Unread as e:
        census.kept(f"Pit Board's files and your asks in {_short(home)}", f"{e}; nothing in this home was changed",
                    INCOMPLETE)
        census.home_unread(home)
        return None
    try:                                                      # P23: not known is never "no writer". A plan looks
        held = lock_holder(home, wait=apply)                  # too: it opens each lock file and takes no lock
    except Unread as e:
        census.kept(f"Pit Board's files in {_short(home)}", f"{e}, so whether a session is writing there now "
                    "could not be told; nothing in this home was changed", INCOMPLETE)
        census.home_unread(home)
        return None
    if held:
        census.busy = held                                    # P335: its wait is the block's step
        census.held.append((home, "a session is writing to it"))
        census.kept(f"Pit Board's files in {_short(home)}", f"a session is writing to lane {held} now; "
                    "run uninstall again in a moment. If this same line comes back, running it again changes "
                    "nothing: that lane's session must finish writing or end first", BUSY)      # P70: a wait
        return None
    answer, err = home_folder_answer(home)
    yours_folder = answer != "no"                             # P312: could not tell is kept as the person's, said so
    found = foreign(home)
    top_foreign = [f for f in found if "/" not in f.rstrip("/")]
    shared = {f.split("/", 1)[0] for f in found if "/" in f.rstrip("/")}   # Pit Board's folders holding another's
    alone = not yours_folder and not top_foreign              # the home itself is Pit Board's alone
    in_yours = ("it is in your home folder" if answer == "yes" else cannot_tell_text(home, err))   # P312
    why_top = "your home folder" if yours_folder else ", ".join(_one_form(f) for f in top_foreign[:3]) + (
        " and more" if len(top_foreign) > 3 else "")                                     # P189: said in one form
    left = False
    going = set()
    theirs = {f.rstrip("/") for f in found}                  # P121: by path, as foreign() names them
    rec = os.path.join(home, SETUP_RECORD)
    try:                                                      # P23: every read first, as above: setup's record,
        had = read_object(rec)                                # and each folder the loop below goes
        made_home = (had or {}).get("made_home") is True
        for name in names:                                    # through. Nothing of this walk is kept: the loop walks
            path = os.path.join(home, name)                   # again, since the launcher's folders are gone through
            if (name != "logs" and name not in top_foreign and path not in census.yours    # twice (P122)
                    and os.path.isdir(path) and not _linked(path)):                         # P324
                _files_in(home, name, theirs)
    except Unread as e:
        census.kept(f"Pit Board's files in {_short(home)}", f"{e}; nothing in this home was changed", INCOMPLETE)
        census.home_unread(home)
        return None
    last = [n for n in LAUNCHER if n in names]               # P122: what runs goes last. The folder beside the
    names = [n for n in names if n not in LAUNCHER] + last[1:] + last     # launcher's is gone through twice: first
    early = set(last[1:])                                     # for all but the files a later run needs
    for name in names:
        path = os.path.join(home, name)
        first_pass = name in early
        early.discard(name)
        if name in LAUNCHER and census.failed and os.path.lexists(path):
            if first_pass:
                continue                                      # said once, at the second pass
            needed = [f for f in _step_runs(home) if f.startswith(path + os.sep)]   # P311: said only where true
            census.kept(_short(path), "Pit Board's, left because a line above was not finished"
                        + (": the step below needs it" if needed else ""))
            left = True
            continue
        if name in top_foreign or path in census.yours:        # P128: the person's own file at the wrapper's path
            census.kept(_short(path), "not made by Pit Board; yours")
            left = True
            continue
        theirs_why = not_our_config(home, name) or (         # P393; P411
            "your own status line command may be only there" if census.own_at.get(path, ("", False))[1] else "")
        if theirs_why:
            census.kept(_short(path), theirs_why)
            left = True
            continue
        if os.path.isdir(path) and not _linked(path):        # P324: a junction too
            if name in ("lanes", "logs"):                     # the person's asks and log: kept and counted below
                if not os.listdir(path) and not yours_folder:  # P43, P46: an empty logs/ or lanes/ is Pit Board's
                    _remove(path, census, apply, _short(path))
                    continue
                if name == "lanes" and not yours_folder and name not in shared:
                    rels = _files_in(home, name, theirs)
                    for rel in rels:
                        if rel.endswith(".lock"):
                            _remove(os.path.join(home, rel), census, apply)
                    if all(rel.endswith(".lock") for rel in rels):    # P110: it held only Pit Board's lock files,
                        _remove(path, census, apply, _short(path))    # so it goes too and is not left unnamed
                        going.add(name)
                continue
            mine_only = not yours_folder and name not in shared     # this folder holds only Pit Board's names
            gone_all = True
            rels = _files_in(home, name, theirs)
            if name in LAUNCHER:                              # P122: the files a later run needs go last of all, and
                tools = [r for r in LAUNCHER[name] if r in rels]     # nothing more goes once one line has failed
                rels = [r for r in rels if r not in tools] + ([] if first_pass else tools)
            for rel in rels:
                if name in LAUNCHER and census.failed:
                    gone_all = False
                    break
                full = os.path.join(home, rel)
                if _linked(full) or rel in theirs or rel.startswith(tuple(t + "/" for t in theirs)):   # P324
                    gone_all = False                          # P121: what the home's own read names as not Pit
                    continue                                  # Board's never goes, empty or not, and nothing is
                if os.path.isdir(full):                       # asked of what a link points to
                    if mine_only or not os.listdir(full) and not yours_folder:
                        gone_all = _remove(full, census, apply) and gone_all
                    else:
                        gone_all = False
                elif marked(home, rel) or mine_only:
                    gone_all = _remove(full, census, apply) and gone_all
                else:
                    gone_all = False
            if first_pass:
                continue
            if name in LAUNCHER and census.failed:            # P122: said once, by the line that failed
                census.kept(_short(path), "Pit Board's, left with what the step below needs")
                left = True
            elif mine_only or (not yours_folder and gone_all):
                if _remove(path, census, apply, _short(path)) is False:
                    left = True
            else:
                inside = [f for f in found if f.startswith(name + "/")]
                if name == VIEWS and inside:                  # P88: said as it is known, never as the person's: an
                    census.kept(_short(path), "Pit Board's, left because " + ", ".join(   # empty file may be ours
                        f"{_one_form(f)} ({entry_word(os.path.join(home, f.rstrip('/')))})" for f in inside[:3])
                        + (" and more" if len(inside) > 3 else "") + " in it is not known as Pit Board's own (a file "
                        "of yours, or a page write that was cut); look inside, then move what is yours somewhere else")
                    left = True
                    continue
                census.kept(_short(path), "Pit Board's, left because " + (
                    f"{', '.join(_one_form(f) for f in inside[:3])} in it is not" if inside      # P189
                    else in_yours)
                    + "; yours to delete after looking inside")
                left = True
            continue
        if name in PERSON:
            continue
        if marked(home, name) or (name == "config.json" and recorded(home, name)) or alone:
            _remove(path, census, apply, _short(path))
        else:
            census.kept(_short(path), "Pit Board's, left because " + (
                in_yours if yours_folder else f"{why_top} beside it is not")
                + "; yours to delete after looking at it")
            left = True
    rec = os.path.join(home, SETUP_RECORD)                   # P48 (rule 8): setup's record is Pit Board's; it goes
    record_goes = alone and os.path.lexists(rec) and census.code == 0     # last, once every step above was done
    # a home a setting names is Pit Board's only when setup made it, or it is the default (P23: the record
    ours_err, linked = None, False                            # was read above, first)
    try:
        ours = made_home or os.path.realpath(home) == os.path.realpath(default_home())
        linked = link_entry(home)                             # P324: Windows' rmdir takes a junction itself away
    except OSError as e:                                      # P312: could not tell: never removed as Pit Board's,
        ours, ours_err = False, e                             # and said so where it is kept for it (below)
    stays = census.home_stays[home] = (HOME_LINK if linked else "") if ours else (    # P415: by the record, read above
        f"Pit Board could not read whether {_short(home)} is the folder it made ({_err_words(ours_err)}), so it kept "
        "it; yours to delete after looking inside") if ours_err else (                                  # P312
        "empty; it was there before the last setup, so it stays") if had is not None else HOME_UNKNOWN
    if record_goes and _remove(rec, census, apply):
        census.gone(_short(rec), "setup's record; last, once every step above was done")
    kept = [n for n in PERSON if os.path.lexists(os.path.join(home, n)) and not (n == SETUP_RECORD and record_goes)
            and n not in going
            and not (n in ("logs", "lanes") and os.path.isdir(os.path.join(home, n))
                     and not os.listdir(os.path.join(home, n)))]
    if not kept and not left:
        if not yours_folder and stays:
            census.kept(_short(home), stays)
        elif not yours_folder:                                # P48 (rule 8): the home goes too, named, when empty
            try:
                if apply:
                    os.rmdir(home)
                census.gone(_short(home), "Pit Board's home, empty" + ("" if apply else " by then"))
            except OSError as e:
                census.kept(_short(home), f"could not be removed ({type(e).__name__}): something is in it now; "
                            "yours to look at")
        return None
    if kept:                                                  # P43: only what is there is named; P110: each by
        parts = []                                            # its own name; P59: asks are counted only when there
        if "lanes" in kept:                                   # is one
            parts.append(f"{held_words(asks, open_, notes)} in {_n(logs, 'lane log')} (lanes/)" if asks or notes
                         else f"{_n(logs, 'lane log')} with no ask in {'it' if logs == 1 else 'them'} (lanes/)" if logs
                         else "the folder of the lane logs (lanes/)")
        parts += ["the lane map (lanes.json)"] if "lanes.json" in kept else []
        try:                                                  # P33: the rotated files are counted with the log
            n_logs = len([n for n in os.listdir(os.path.join(home, "logs")) if n.startswith("pitboard.log")])
        except OSError:
            n_logs = 1
        parts += [f"the log of what Pit Board did{f', {n_logs} files' if n_logs > 1 else ''} (logs/)"] \
            if "logs" in kept else []
        parts += [f"setup's record ({SETUP_RECORD})"] if SETUP_RECORD in kept else []
        census.mine |= ({"asks"} if "lanes" in kept and asks else set()) | (
            {"notes"} if "lanes" in kept and notes else set()) | ({"log"} if "logs" in kept else set())
        census.kept(f"{', '.join(parts[:-1]) + ', and ' + parts[-1] if len(parts) > 1 else parts[0]} "
                    f"in {_short(home)}", "yours")                # one row with the count; the line below says how
    if left:                                                  # P40: no command for a folder that is not Pit Board's alone
        if apply:                                             # P286: the plan says what --apply will do, never done
            lead = IN_USE if census.in_use else OFF_LEAD
        else:
            lead = IN_USE_PLAN + " " if census.in_use else GOES_PLAN
        return (lead + f"What it {'left' if apply else 'leaves'} in {_short(home)}, and why, is named above; it is "
                "yours, to keep or delete after you look at it.")
    back = ("A setup after this leave takes up what is kept here as it is"                # P63: the way back in
            + (": the same lanes, the same open asks.\n" if asks else ".\n"))
    copy = os.path.join(home, "bin", "pitboard")             # rule 7: only a line run as printed, this computer's way
    named = ["--claude", _NAMED[0]] if _NAMED else []         # P399: as this run was told, or the line stops there
    if not apply and os.path.isfile(copy):                    # P48 (rule 23): the one way offered is Pit Board's own
        return back + _deletes_all(home) + ("They are yours. To delete them too, run this in place of the plain "  # flag;
                "--apply, not after it (the plain one takes this command away), at your own terminal:"                  # no line is ever `rm -r`
                + (f"\n{home_steps(home, 'uninstall', '--apply', DELETE_FLAG, *named)}" if os.name == "nt"   # P216
                   else " " + " ".join([_shell(copy), "uninstall --apply", DELETE_FLAG, *map(_shell, named)])))   # P104
    return back + (f"They are yours, in {_short(home)}: keep them, or delete them yourself after you look at them; "
                    "no Pit Board command is left that deletes them.")


def countable(homes):
    """{home: count_asks(home)} for each home whose asks and log `--delete-asks-and-log` offers to delete: a home of
    Pit Board's alone that holds any. Unread goes up: nothing changes."""
    found = {}
    for h in homes:
        if os.path.isdir(h) and any(os.path.exists(os.path.join(h, n)) for n in PERSON) and not foreign(h) and not is_home_folder(h):
            found[h] = count_asks(h)
    return found


def ask_count(homes, stdin, stdout):
    """G18.3 point 6, first: the person types the count before anything changes. {home: count} when they typed it,
    {} when there is nothing to delete, None when they did not (then nothing at all changes)."""
    found = countable(homes)
    if not found:
        return {}
    notes = {h: count_notes(h) for h in found}
    asked, noted = sum(c[0] for c in found.values()), sum(notes.values())
    for h, (asks, open_, logs) in found.items():
        stdout.write(f"This deletes {held_words(asks, open_, notes[h])} in {_n(logs, 'lane log')} and the log of what "
                     f"Pit Board did, at {_short(h)}, after it takes Pit Board off.\n")
    # P156: the number is the count of the asks, and says so where notes go too; with no ask it is the count of the
    # notes: a typed 0 would not show that the person read what goes
    total, of = (asked, " (the count of your asks)" if noted else "") if asked or not noted else (
        noted, " (the count of the notes)")
    stdout.write(f"Type {total}{of} to do both, or anything else to change nothing: ")
    stdout.flush()
    if stdin.readline().strip() != str(total):
        return None
    return {h: (c[0], notes[h]) for h, c in found.items()}


LINK_KEPT = ("a link or a junction, not followed: what it leads to is not Pit Board's to delete; it can be "
             "taken off by hand once you have looked at where it leads")


HOME_LINK = ("a link or a junction, which Pit Board did not make; it stays, and so does the folder it leads to, with "
             "nothing of Pit Board's in it")                  # P324
HOME_UNKNOWN = ("empty; Pit Board does not know who made it, for setup's record is not there: it can be deleted by "
                "hand if nothing else uses it")                    # P415


def delete_kept(home, expected, census, noted=0):
    """G18.3 point 6: delete the asks and the log the person counted, unless the count changed since: of the asks
    (expected), or of the notes the question named (noted, P156)."""
    yours = yours_words(home)
    mine = f"{yours}, in {_short(home)}"
    counted = f" in {_short(home)}"                            # home_off's one counted row (P43: its words vary)
    census.rows = [r for r in census.rows if not (r[0] == "kept" and r[1].endswith(counted) and r[2] == "yours")]
    try:
        now = count_asks(home)[0]
        notes = count_notes(home)
    except Unread as e:
        census.kept(mine, f"{e}; nothing deleted", INCOMPLETE)
        return
    if now != expected:
        census.kept(mine, f"there are {now} asks now, not the {expected} you typed; nothing deleted")
        return
    if notes != noted:                                        # P156: one written since the question was not agreed to
        census.kept(mine, f"the lane logs hold {_n(notes, 'note')} now, not the {noted} this run named; "
                    "nothing deleted")
        return
    answer, err = home_folder_answer(home)                    # P40: checked again at the moment of deleting
    if answer != "no":
        census.kept(mine, ("your home folder is there too, and is not Pit Board's" if answer == "yes"
                           else cannot_tell_text(home, err)) + "; nothing deleted")                      # P312
        return
    theirs, unread = home_read(home)                          # P283: what could not be read is said as such
    if theirs or unread:
        census.kept(mine, "; ".join(([f"{foreign_text(theirs)} is there too, and is not Pit Board's"] if theirs else [])
                                    + ([f"{unread_text(home, unread)} could not be read"] if unread else []))
                    + "; nothing deleted")
        return
    there = [n for n in PERSON if os.path.lexists(os.path.join(home, n))]
    stayed = {}                                               # P293: name -> why it is still there
    for n in there:
        p = os.path.join(home, n)
        try:
            if link_entry(p):                                 # P293, P326: never gone into, never deleted; one whose
                stayed[n] = LINK_KEPT                         # kind could not be read is said as that, below
                continue
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
        except OSError as e:
            stayed[n] = f"it could not be deleted ({type(e).__name__}" + (f": {e.strerror}" if e.strerror else "") + ")"
    stays, empty = census.home_stays.get(home, HOME_UNKNOWN), False    # P415: the folder itself goes only where it is
    try:                                                               # Pit Board's
        empty = not os.listdir(home)
        if not stays:
            os.rmdir(home)
    except OSError:
        pass
    if not os.path.lexists(home) or stays and empty:          # P293: gone only when read back as gone
        census.gone(mine, "you typed the count")
        if stays:
            census.kept(_short(home), stays)
        return
    went = [n for n in there if not os.path.lexists(os.path.join(home, n))]
    for n in PERSON:
        p = os.path.join(home, n)
        if os.path.lexists(p) and n not in stayed:
            stayed[n] = "it is still there"
    if went:
        census.gone(", ".join(_short(os.path.join(home, n)) for n in went), "you typed the count")
    for n, why in stayed.items():
        census.kept(_short(os.path.join(home, n)), why, INCOMPLETE)
    if not stayed:
        try:
            left = sorted(os.listdir(home))
        except OSError as e:
            left = [f"(could not be read: {type(e).__name__})"]
        census.kept(_short(home), "Pit Board's home is still there" + (f", holding {', '.join(left)}" if left else "")
                    + f"; {yours.replace(' of what Pit Board did', '')} in it went", INCOMPLETE)


# ------------------------------------------------------------------ the whole computer

def registry(cdir):
    """Pit Board's rows in Claude Code's plugin registry: [(name, scope, projectPath)]; Unread when unreadable."""
    path = os.path.join(cdir, "plugins", "installed_plugins.json")
    d = read_object(path)
    if d is None:
        return []
    plugins = d.get("plugins", {})
    if not isinstance(plugins, dict):
        raise Unread(f"{told(path)} has no object of plugins")
    return [(name, str(e.get("scope") or ""), str(e.get("projectPath") or ""))
            for name, entries in plugins.items() if name.split("@", 1)[0] == PLUGIN
            for e in _installs(path, entries)]


def _backups(path):
    """The backups beside a settings file, by name: [] when there is none, or no such folder; None when the folder
    could not be listed (P23: the third answer, never "none")."""
    d, base = os.path.split(path)
    try:
        return sorted(n for n in os.listdir(d) if n.startswith(base + ".bak-"))
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError:
        return None


BACKUP_STAMP = r"\.bak-[0-9]{8}-[0-9]{6}(-[0-9]+)?"          # setup's own form: its _stamp, and -2 in the same second


def _not_ours_to_close(st):
    """P347: why a file at a backup's name is left as it is, by what lstat or fstat read of it; "" for the person's."""
    return ("it is a link" if stat.S_ISLNK(st.st_mode) else "it is not a plain file" if not stat.S_ISREG(st.st_mode)
            else "it is another account's" if st.st_uid != os.geteuid() else "")


def close_backups(path, apply):
    """P347: the backups beside a settings file hold what the file held, and until 0.1.6 took its mode. Each one more
    open than 600 is closed to it, and no bit is set that was not. Only a name of setup's own form is looked at, and a
    link, a file that is not plain and another account's are left and named. The mode is set on the file that was opened
    (no link followed) and looked at once more, so nothing put in its place since is changed. Returns (the paths closed,
    or that --apply would close; [(path, why it is left as it is)]). Windows has no such modes: nothing is done there."""
    if not _posix():                                          # as _theirs asks it
        return [], []
    d, base = os.path.split(path)
    names, closed, left = _backups(path), [], []
    if names is None:                                         # P23: never "none"
        return [], [(path + ".bak-*", "their folder could not be listed")]
    for p in [os.path.join(d, n) for n in names if re.fullmatch(BACKUP_STAMP, n[len(base):])]:
        fd = None
        try:
            st = os.lstat(p)
            why = _not_ours_to_close(st)
            if not why and stat.S_IMODE(st.st_mode) & ~0o600:
                if apply:
                    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                    st = os.fstat(fd)
                    why = _not_ours_to_close(st)
                    if not why:
                        os.fchmod(fd, stat.S_IMODE(st.st_mode) & 0o600)
                if not why:
                    closed.append(p)
        except FileNotFoundError:
            continue
        except OSError as e:
            why = f"its mode could not be closed to 600 ({type(e).__name__})"
        finally:
            if fd is not None:
                os.close(fd)
        if why:
            left.append((p, why))
    return closed, left


def _set_up(home):
    """Pit Board's own files are still in this home (a 0.1.2 home has them and no record; a home left has neither)."""
    return any(os.path.lexists(os.path.join(home, n)) for n in TOOL)


def _setting_names(path):
    """P133: the folder whose wrapper this settings file's statusLine.command runs: the command is that one path as a
    shell reads it (or the plain full path, as every version before 0.1.4 wrote it), and the file there carries Pit
    Board's mark. None otherwise, and where the file or the command could not be read: the step that puts that file
    back says so."""
    try:
        sl = (read_object(path) or {}).get("statusLine")
    except Unread:
        return None
    return _runs_home(sl)


def _folder_settings(folder):
    return os.path.join(folder, ".claude", "settings.local.json")


def _runs_home(sl):
    """_setting_names, of a statusLine already in hand."""
    command = sl.get("command") if isinstance(sl, dict) else None
    if not isinstance(command, str):
        return None
    if sys.platform == "win32":
        cmd = win_cmd(command)
        if cmd is not None:                                   # P217: the .cmd names the home it sits in, by either form
            home, name = os.path.split(win_long(cmd).replace("/", os.sep))
            return (home if name.lower() == WRAPPER_CMD and os.path.isabs(home) and marked(home, wrapper_name())
                    else None)
        word = win_line(command) or ""
    else:
        got = _literal_word(command)
        word = command if isinstance(got, str) else os.path.join(_home_dir(), got[0][2:]) if got[1] else got[0]
    home, name = os.path.split(word)
    return home if name == wrapper_name() and os.path.isabs(home) and marked(home, wrapper_name()) else None


def _apart(homes, acct=None):
    """P133: a Pit Board home that a status line setting (the account's, or that of the settings file given) names and
    that is none of these: (the home, whether its own record names that settings file as one its setup set). (None,
    False) where there is none."""
    acct = acct or os.path.join(claude_dir(), "settings.json")
    home = _setting_names(acct)
    if not home or os.path.realpath(home) in [os.path.realpath(h) for h in homes]:
        return None, False
    try:
        files = (read_object(os.path.join(home, SETUP_RECORD)) or {}).get("files")
    except Unread:
        files = None
    return home, any(isinstance(e, dict) and e.get("path") == acct for e in (files if isinstance(files, list) else []))


def _account_part():
    """P397: the folder of the wrapper the account's status line names, where that is not a full path; else None."""
    try:
        sl = (read_object(os.path.join(claude_dir(), "settings.json")) or {}).get("statusLine")
    except Unread:                                            # the step that puts that file back says so
        return None
    path = part_wrapper(sl.get("command")) if isinstance(sl, dict) else None
    return os.path.dirname(path) if path else None


def _homes(extra=()):
    out, mine = [], os.environ.get("PITBOARD_HOME")
    part = [at for rel in (part_home(), _account_part()) if rel   # P397: by its full path, where it is found
            for at in (part_there(rel), part_there(rel, _home_dir())) if at]
    for h in [default_home()] + (part or [mine]) + ([mine] if part and not part_home() else []) + list(extra):
        if h and os.path.realpath(h) not in [os.path.realpath(x) for x in out]:
            out.append(h)
    home, its_setup_set_it = _apart(out)                      # P133: where that home's own record names the file, it
    return out + [home] if its_setup_set_it else out          # is a home found, as one found through a folder (P131)


ALARM = os.path.join(".windstorm", "alarm")                   # P340: the family's one alarm, outside Pit Board's home


def alarm_off(census, apply, homes):
    """P340 (h): Pit Board leaves the family's alarm, by the alarm's own command: its timer, its line in the file a
    terminal reads and its folder go with the last tool, and stay while another tool uses them. Nothing when Pit
    Board never joined it, or joined it from a home this run does not take off."""
    d = os.path.join(_home_dir(), ALARM)
    prog = os.path.join(d, "alarm.py")
    try:
        mine = read_object(os.path.join(d, "tools", "pit-board.json"))
        if mine is None:
            return
        at = (mine.get("env") or {}).get("PITBOARD_HOME")
        if isinstance(at, str) and not any(os.path.realpath(at) == os.path.realpath(h)
                                           or not _full(at) and ends_in(h, at) for h in homes):      # P397
            return
        r = subprocess.run([sys.executable, "-I", prog, "leave", "pit-board"] + ([] if apply else ["--plan"]),
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=CLAUDE_LIMIT_SECONDS)
        got = json.loads(r.stdout.decode("utf-8", "replace"))
        said, left = got["said"], got["left"]
    except (Unread, OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        census.kept(f"Windstorm's alarm in {_short(d)}", f"it could not be asked to go ({type(e).__name__}); its own "
                    "command takes it off:\n" + person_step(f"python3 -I {_shell(prog)} off",
                                                            [_python_argv(prog) + ["off"]]), INCOMPLETE)
        return
    for x in said:
        (census.kept if " stays: " in x else census.gone)(*(x.split(": ", 1) if " stays: " in x else (x, "")))
    for x in left:
        census.kept(f"Windstorm's alarm: {x}", "could not be taken away for the reason beside it; put that right, then run "
                                                    "uninstall again", INCOMPLETE)


def uninstall(apply=True, folder=None, run=None, census=None):
    """G18.3. Returns (lines to print before the census, kept lines, census, homes)."""
    census = census or Census(apply)
    out, kept_lines, census.folder = [], [], folder
    before, went = {p: _print(p) for p in claude_files()}, []       # P30: what Claude Code's own uninstall does
    if folder:
        plan = None if apply else {}
        try:                                                  # P404
            census.linked = {k: v for k, v in linked_since(registry(claude_dir())).items()
                             if os.path.realpath(k[1]) == os.path.realpath(folder)}
        except Unread:                                        # Claude Code's own answer says it, as before
            pass
        try:
            lines, _ = folder_undo(folder, run=run, census=census, apply=apply, went=went, plan=plan)
            out += lines
        except NoRecord as e:
            away, mine, last = out_of_reach(folder), [], None
            if away:                                          # P403: never "did not set up here"; its own line (P388)
                why = f"{away[0]}, so setup's record there could not be read; nothing changed"
                census.pointed(folder, why, f"{why}. {away[1]}", away[1])
                census.clear.append((away[1], None))
                census.steps.append(("Then run uninstall for that folder once more:", keeps_step(folder)))
                return out, kept_lines, census, []
            try:                                              # an install Claude Code's list holds there has its line
                mine = [n for n, scope, f in registry(claude_dir()) if scope == "local" and f
                        and os.path.realpath(f) == os.path.realpath(folder) and not unusual(n)
                        and (n, f) not in census.linked]
                last = None if mine else let_go(folder, apply, census)       # stopped before its last step
            except Unread:                                    # not known: nothing said of one
                pass
            if last:
                out += last
            elif census.linked and not mine:                    # P404: a later run: link_rows says what is left
                out += ["Nothing changed."] if apply else []
            else:
                census.kept(folder, f"{e}; nothing changed" + "".join(
                    ". Claude Code's list names the plugin for it; to take it off there, run:"
                    + _install_off_step(n, "local", folder) for n in mine[:1]), INCOMPLETE)
        except Unread as e:
            census.kept(folder, f"{e}; nothing changed", INCOMPLETE)
        link_rows(census, plan)
        if went:
            claude_left(census, went, before)
        return out, kept_lines, census, []
    try:
        rows = registry(claude_dir())
    except Unread as e:
        rows = None
        census.kept("Pit Board's installs in Claude Code", f"{e}; no plugin install was changed", INCOMPLETE)
    census.linked = linked_since(rows)                        # P404
    homes, parts = _homes(), {part_home()} - {None}           # P397: the names an older setup had for a home

    def set_apart(at):                                        # P133: in every other case that home is named, with the
        apart, _ = _apart(homes, at)                          # one line; neither closing sentence is said
        if not apart or census.apart:
            return
        census.apart, census.apart_in, census.failed = apart, at, True
        census.kept(f"Pit Board in {_short(apart)}", f"the status line setting in {_short(at)} runs its wrapper, and "
                    "this run does not act for that home: PITBOARD_HOME does not name it, and its own record does not "
                    "say that its setup set that file. Nothing in that home was changed", INCOMPLETE)
    set_apart(os.path.join(claude_dir(), "settings.json"))
    records = {}

    def record_of(h):
        try:
            records[h] = read_object(os.path.join(h, SETUP_RECORD)) or {}
        except Unread as e:
            records[h] = None
            census.unread = census.failed = True               # P128: a stop that names its step
            census.kept(f"the setup record in {_short(h)}", f"{e}; without it uninstall cannot tell what setup "
                        f"changed. {record_step(h)}", INCOMPLETE)
    for h in list(homes):
        record_of(h)
    folders = []
    for name, scope, project in rows or []:
        if scope == "local" and project:
            folders.append(project)

    def named_in(rec):                                        # the folders a home's record names
        return [f for f in (rec or {}).get("folders", []) if isinstance(f, str)]
    for rec in records.values():
        folders += named_in(rec)
    seen_folders, unseen, plan = set(), set(), None if apply else {}
    for f in folders:                                         # the folders first: each holds its own settings
        # (P131: the list grows while it is walked, by the folders of each home met on the way)
        real = os.path.realpath(f)
        if real in seen_folders or real in unseen or real in census.away:
            continue
        rec_path = os.path.join(real, ".claude", FOLDER_RECORD)
        try:
            os.stat(rec_path)
        except (FileNotFoundError, NotADirectoryError):
            away = out_of_reach(f)                            # P400, P403: named, with its step; the home stays
            if away:
                census.out_of_reach(f, *away)
            continue
        except OSError as e:                                  # P23: not seen is never "not set up there": the folder
            unseen.add(real)                                  # is named, its install stays, and so does the home
            census.failed = True                              # (P122: the last lines give the one step)
            census.kept(f"Pit Board in {real}", "whether setup --folder set it up could not be seen: "
                        f"{rec_path} could not be looked at ({type(e).__name__}); nothing there was changed", INCOMPLETE)
            continue
        seen_folders.add(real)
        try:
            lines, h = folder_undo(real, run=run, census=census, apply=apply, went=went, homes=homes,
                                   plan=plan)
            out += lines
            if not _full(h):                                  # P397: looked for with the others, below
                parts.add(h)
            elif h not in homes:
                homes.append(h)
                record_of(h)                                  # P23: a home that only a folder's record names: its
                folders += named_in(records[h])               # setup record is read too, before anything changes;
                                                              # P131: and the folders it names are gone through
            h, its = _apart(homes, _folder_settings(real))    # P133: a home whose own record names this file is a
            if its:                                           # home found, as the account's is in _homes
                homes.append(h)
                record_of(h)
                folders += named_in(records[h])
        except (NoRecord, Unread) as e:
            census.kept(f"Pit Board in {real}", f"{e}; nothing there was changed", INCOMPLETE)
    account = _account_part()
    off = ("To take one off, set PITBOARD_HOME to its full path and run uninstall from Pit Board's own copy in that "
           "folder")
    for rel, f in [(rel, f) for rel in sorted(parts | ({account} - {None})) for f in [None, _home_dir()] + folders]:
        at = part_there(rel, f)                               # P397: from each folder this run knows of
        if at and os.path.realpath(at) not in [os.path.realpath(h) for h in homes]:
            homes.append(at)
            record_of(at)
    if [h for h in homes if _full(h) and any(ends_in(h, rel) for rel in parts)]:
        homes[:] = [h for h in homes if _full(h)]             # found: the name itself is no home of this run's
    if account and not any(ends_in(h, account) for h in homes):
        census.kept(f"status line setting in {_short(os.path.join(claude_dir(), 'settings.json'))}",
                    f"it runs {_shown(os.path.join(account, wrapper_name()))}, which is not a full path, so whose it "
                    "is cannot be told from here: left as it is. If it is Pit Board's, its home is a folder named "
                    f"{_shown(account)} in one of your other folders. {off}")
    elif account:
        parts.add(account)
    for rel in sorted(parts):
        census.kept(f"Pit Board homes named {_shown(rel)}", "PITBOARD_HOME was not a full path, so each folder Pit "
                    "Board ran in could get one. Those in the folders this run knows of are in this census; more may "
                    "be in other folders, with asks of yours. " + off)
    for real in sorted(seen_folders):                         # P133: with every home of this run known: what a folder's
        set_apart(_folder_settings(real))                     # setting, changed by hand since setup, still runs
    settings_ok, said = {}, {}

    def back(p, h, e):                                        # P139: one census line for one file, the last answer
        n = len(census.rows)                                  # standing (two homes may each put the same file back)
        ok = settings_back(p, h, e, census, apply, plan, (records.get(h) or {}).get("version") in MADE_PRIVATE)
        new = [r for r in census.rows[n:] if r[0] != "kept" and r[1] == f"status line setting in {_short(p)}"]
        if new and said.get(p) in census.rows:
            census.rows.remove(said[p])
        if new:
            said[p] = new[-1]
        return ok
    switches = {h: [Switch(s["path"], s) for s in switches_of(records.get(h))] for h in homes}      # P349

    def as_recorded(p, h, e):                                 # P349: without the sum of what setup wrote where the
        if e and any(s.path == p for s in switches[h]):       # bytes from before it would not leave the switch right:
            try:                                              # then only Pit Board's own entry is taken out
                raw = plan[p] if plan is not None and p in plan else read_bytes(p)
            except Unread:
                raw = None
            if raw is not None and any(s.not_whole(e, raw) for s in switches[h] if s.path == p):
                return {k: v for k, v in e.items() if k != "after_sha256"}
        return e
    files_of = {}
    for h in homes * len(homes):                              # then the person's settings files, so a running
        rec = records.get(h, {})                              # session's status line goes back to their own.
        if rec is None:                                       # P139: once round for each home, so that where a step
            settings_ok[h] = False                            # put back a setting that runs the wrapper of a home
            continue                                          # this run takes off, that home's own step answers
        files = {e["path"]: e for e in rec.get("files", []) if isinstance(e, dict) and isinstance(e.get("path"), str)}
        files.setdefault(os.path.join(claude_dir(), "settings.json"), None)
        for f in sorted(seen_folders):                        # P133: a folder's setting changed by hand to run this
            at = _folder_settings(f)                          # home's wrapper: taken out before the wrapper goes
            named = _setting_names(at)
            if named and os.path.realpath(named) == os.path.realpath(h):
                files.setdefault(at, None)
        files_of[h] = files
        settings_ok[h] = all([back(p, h, as_recorded(p, h, e)) for p, e in files.items()])
    for h in homes:                                           # P349: then the switch, where that file's step was done
        for s in switches[h]:
            if settings_ok.get(h):
                settings_ok[h] = s.back(census, apply, plan)
            else:
                census.kept(s.name, "left until the settings file's own step is done")
    for p in () if census.unread else dict.fromkeys(p for h in homes for p in files_of.get(h, {})):     # P347
        closed, left = close_backups(p, apply)
        if closed:
            census.kept(f"{_n(len(closed), 'file')} named as setup names its backups of {_short(p)}",
                        "their mode is closed to 600: it was more open" if apply else
                        "their mode would be closed to 600: it is more open")
        for b, why in left:
            census.kept(_short(b), f"left as it is: {why}")
    for h in homes:                                           # P139: the backups, once every step has answered
        rec = records.get(h, {})
        for p, e in files_of.get(h, {}).items():             # only the backups setup's record lists (P29)
            if any(p == nb[0] for nb in census.not_back):     # P128: never "yours to keep or delete" where the
                others = _backups(p)                          # status line is not back: the place to look
                if others:
                    census.kept(f"{_n(len(others), 'file')} named {_short(p)}.bak-*", "kept: look in "
                                + ("them" if len(others) > 1 else "it") + " for a statusLine entry before you "
                                "delete any; the numbered lines below name each")
                continue
            if census.unread:                                 # nor in a run that stops before it can tell
                others = _backups(p)
                if others:
                    census.kept(f"{_n(len(others), 'file')} named {_short(p)}.bak-*", "kept; delete none before "
                                "uninstall has finished: your own status line setting may be in "
                                + ("them" if len(others) > 1 else "it"))
                continue
            listed = e.get("backups") if isinstance(e, dict) else None
            if isinstance(listed, list):
                d = os.path.dirname(p)
                baks = [b for b in listed if isinstance(b, str) and os.path.exists(os.path.join(d, b))]
                if baks:
                    census.kept(f"{_n(len(baks), 'backup')} setup made of {_short(p)}",
                                "yours: " + ", ".join(_short(os.path.join(d, b)) for b in baks))
            elif e is not None or not rec and _set_up(h):     # no list then (P48: a home already left has none)
                others = _backups(p)
                if others:
                    census.kept(f"{_n(len(others), 'file')} named {_short(p)}.bak-*",
                                "setup kept no list of its backups then, so Pit Board cannot tell which are its own; "
                                "yours to keep or delete")
    late = bool(apply and _NAMED)                             # P247: named by --claude, Pit Board's own step goes
                                                              # first, then that claude: its uninstall marks the
                                                              # cache folder orphaned, after which no copy runs

    def take_plugins():
        for name, scope, project in rows or []:                   # then the plugin installs
            if scope == "local" and os.path.realpath(project) in seen_folders | census.away:       # P400: named above
                continue
            if (name, project) in census.linked:                  # P404: link_rows names it
                continue
            if census.unread:                                     # P128: nothing is taken off in a run that stops at
                census.kept(f"plugin {name} ({scope or 'user'} scope)", "not taken off: this run stops at the line "
                            "above that could not be read, before anything changes")      # a record or a wrapper
                continue
            if unusual(name, scope or "user"):                    # P96: no line is built from it, and no call made
                census.kept(f"an entry for Pit Board in Claude Code's plugin list, "
                            f"{_short(os.path.join(claude_dir(), 'plugins', 'installed_plugins.json'))}",
                            f"it has {unusual(name, scope or 'user')} {UNUSUAL} (the name it holds: {json.dumps(name)}; "
                            f"the scope: {json.dumps(scope or 'user')})", INCOMPLETE)
                continue
            if scope == "local" and project and os.path.realpath(project) in unseen:      # P23
                census.kept(f"plugin {name} in {project} (local scope)", "not taken off: whether setup --folder set "
                            "that folder up could not be seen, as a line above says", INCOMPLETE)
                continue
            where = project if scope in ("local", "project") and project else _home_dir()
            cmd = f"claude plugin uninstall {shlex.quote(name)} --scope {shlex.quote(scope or 'user')}"
            if scope == "project":
                census.kept(f"plugin {name} in {project} (project scope)", "it lives in that repository's shared "
                            f"settings; to take it off there:{_install_off_step(name, scope, project)}")     # P395
                continue
            named = other_config()                                # P56: claude is not run; said as that
            if named:                                             # P169: the line works in the shell that set it
                there = where if where != _home_dir() else None       # an install for one folder: from that folder
                step = person_step((f"cd {_shell(there)} && " if there else "") + unconfigured(cmd),
                                   ([["pushd", os.path.abspath(there)]] if there else []) +
                                   [["claude", "plugin", "uninstall", name, "--scope", scope or "user"]],
                                   clear="CLAUDE_CONFIG_DIR")
                census.kept(f"plugin {name} ({scope or 'user'} scope)", f"{other_config_line(named)}; run it yourself:"
                            f"\n{step}", INCOMPLETE)
                continue
            if not apply:
                exe = claude_path()                               # P56: the claude it runs, named
                if exe is None:                   # P58, as --apply says it; P248: off the PATH, never "would go"
                    census.kept(f"plugin {name} ({scope or 'user'} scope)", *in_the_block(
                        census, *no_claude(census, homes, cmd, where if where != _home_dir() else None)))
                    continue
                signs = cmd_reads(exe, ["plugin", "uninstall", name, "--scope", scope or "user"])
                if signs:                                         # P290: as --apply says it, never "would go"
                    census.kept(f"plugin {name} ({scope or 'user'} scope)", f"{not_run_text(exe, signs)}; "
                                "Claude Code's own entry for the plugin stays until this is run:\n"
                                f"{by_path(cmd, where, exe)}", INCOMPLETE)
                    continue
                census.gone(f"plugin {name} ({scope or 'user'} scope)", f"{_shell(exe)}{cmd[len('claude'):]}" if exe
                            else cmd)                     # a line to type as it is (P96); the apply says what is not found
                continue
            said = []
            ok, tail, missing = claude(["plugin", "uninstall", name, "--scope", scope or "user"], where, run, said)
            if ok:
                if scope == "local" and project:              # P384: that install's line works in its folder only
                    cmd = _install_off_step(name, scope, project)[1:]
                points = len(census.points)
                gone = gone_after(census, out, f"plugin {name} ({scope or 'user'} scope)", cmd, said, name,
                                  scope or "user", project,
                                  named_left(cmd, where) if late else None)    # P247: never a bare claude
                if len(census.points) > points:               # P251: its row points at the block, which holds the line
                    census.steps.append(("Claude Code's own uninstall of the plugin ended without an error, and its "
                                         "plugin list still names it. Run it yourself:", cmd))
                if not gone:
                    continue
            if ok:
                user_settings = f"status line setting in {_short(os.path.join(claude_dir(), 'settings.json'))}"
                census.rows = [(st, w, y + "; then Claude Code's own uninstall changed its entries in that file")
                               if w == user_settings and st == "gone" and scope in ("", "user") else (st, w, y)
                               for st, w, y in census.rows]       # P17 ruling: byte for byte only where it is true
                census.gone(f"plugin {name} ({scope or 'user'} scope)")
                went.append(name)
            elif late:                                            # P247: Pit Board's own files went; said as that
                why = "could not be run" if missing else f"ended with an error:\n{tail}"
                out.append(f"plugin {name} ({scope or 'user'} scope): " + (tail if tail.startswith(CMD_NOT_RUN)
                           else f"{_shell(_NAMED[0])} {why}"))        # P290: never started, never "ended"
                census.kept(f"plugin {name} ({scope or 'user'} scope)", named_left(cmd, where, bool(census.held)), INCOMPLETE)
            elif missing:                                         # P58's first half (0.1.3): a step the person can take
                out.append(f"plugin {name} ({scope or 'user'} scope): the claude command is not on the PATH")
                census.kept(f"plugin {name} ({scope or 'user'} scope)",
                            *in_the_block(census, *no_claude(census, homes, cmd, where if where != _home_dir() else None)))
            elif tail.startswith(CMD_NOT_RUN):                    # P290: never started; PowerShell's line
                out.append(f"plugin {name} ({scope or 'user'} scope): {tail}")
                census.kept(f"plugin {name} ({scope or 'user'} scope)", "Claude Code's own entry for the plugin stays "
                            f"until this is run:\n{by_path(cmd, where)}", INCOMPLETE)
            else:
                out.append(f"plugin {name} ({scope or 'user'} scope): uninstall said:\n{tail}")
                why = "Claude Code's own uninstall of it ended with an error, as said above"
                census.kept(f"plugin {name} ({scope or 'user'} scope)", f"{why}; {BLOCK_HOLDS}", INCOMPLETE)
                if scope == "local" and project:                  # P384: that install's line works in its folder only
                    cmd = _install_off_step(name, scope, project)[1:]
                census.points.append((f"plugin {name} ({scope or 'user'} scope)", f"{why}; {BLOCK_HOLDS}",
                                      f"{why}. Run it yourself:\n{cmd}", [cmd]))
                census.steps.append(("Claude Code's own uninstall of the plugin ended with an error, as said above. "
                                     "Run it yourself:", cmd))    # P251: the step said once, in the block

    if not census.unread:
        alarm_off(census, apply, homes)

    def after_plugins():
        if went:
            claude_left(census, went, before)
        link_rows(census, plan)                               # P404: once the account's own install went
        cache_left(census, {n.partition("@")[2] for n in went}, apply, plan)     # P236: on every road, the person's too
    if not late:
        take_plugins()
        after_plugins()
    unfinished = census.code != 0                             # a read failed or a step failed above
    code_before = census.code
    held = []                                                 # P236: a home kept because a step was not finished
    for h in homes:                                           # last, each home: the running launcher copy goes last
        blocked = ("this run stops at the line above that could not be read" if census.unread
                   else "a status line setting still runs its wrapper; fix that file" if not settings_ok.get(h, True)
                   else "a step above was not finished" if unfinished else "")
        try:
            if not blocked:                                   # P411: before its files go
                own_line_at(h, homes, census, plan)
            line = home_off(h, census, apply, blocked, homes)
        except Exception as e:  # noqa: BLE001 - P122: whatever it is, it is said and nothing is done after it
            census.stop(e, h)
            break
        if line:
            kept_lines.append(line)
        if blocked and os.path.isdir(h):
            held.append(h)
            census.held.append((h, blocked))
            if census.unread:                                 # P328: the read of its record or its wrapper failed
                census.unread_in.append(h)
    if late:                                                  # P247: then the named claude, only when Pit Board's own
        if census.code == code_before and not census.stopped:     # step finished: never one without the other's word
            take_plugins()
        else:
            for name, scope, project in rows or []:
                if scope == "local" and (os.path.realpath(project) in seen_folders | census.away
                                         or (name, project) in census.linked):
                    continue
                census.kept(f"plugin {name} ({scope or 'user'} scope)", "not taken off: Pit Board's own step above "
                            f"did not finish, so {_shell(_NAMED[0])} was not run", INCOMPLETE)
        after_plugins()
    # P236 (seen 2026-12-09): never "removed" with a home kept; with one kept, the line to type is the numbered
    # block's, last (held_steps, P251)
    if not apply and census.unread_in and not census.stopped and not census.apart:
        # P328: what --apply does is said only of a home that was read; never "removed", never "off"
        kept_lines = [re.sub("^(?:%s|%s)What it" % (re.escape(IN_USE_PLAN + " "), re.escape(GOES_PLAN)),
                             "With --apply, what it", ln) for ln in kept_lines]
        kept_lines.append(UNREAD_PLAN.format(" and ".join(_short(h) for h in census.unread_in)) + UNREAD_STEP
                          + (" " + IN_USE_TAIL.rstrip() if census.in_use else ""))
    elif not held and census.in_use and not census.stopped and not any(l.startswith((IN_USE, IN_USE_PLAN))
                                                                       for l in kept_lines):
        kept_lines.append(IN_USE.rstrip() if apply else IN_USE_PLAN)   # P236: said even where the home went whole
    return out, kept_lines, census, homes


def _pass(apply, folder, run):
    """P122: one pass of uninstall that never ends in an error of its own: (out, kept lines, census, homes)."""
    census = Census(apply)
    del LEFT_TMP[:]                                           # P250: only this run's own are said by this run
    try:
        return uninstall(apply=apply, folder=folder, run=run, census=census)
    except Exception as e:  # noqa: BLE001
        census.stop(e)
        try:
            homes = _homes()
        except Exception:  # noqa: BLE001 - the homes it always looks at: a copy there is never said to be gone
            homes = [h for h in (default_home(), os.environ.get("PITBOARD_HOME")) if h]
        return [], [], census, homes


def named_left(cmd, where=None, held=False):
    """P247: the named claude did not take the plugin off, after Pit Board's own files went. Said as that, never as
    removed, with the one step that finishes: that claude's own line, by its full path (on Windows, in each shell;
    for an installer's versions entry, Command Prompt's line, as P235 has it). P424: `held`: they did not go."""
    place = _NAMED[0]
    still = ("Claude Code's own entry for the plugin is still listed" if held else
             "Pit Board's own files are gone from this account's home, and Claude Code's own entry for the plugin is "
             "still listed")
    head = f"{still}. This takes it off"
    if os.name == "nt" and os.path.splitext(place)[1].lower() not in STARTED:
        rest = _cmd_only(place, _path_steps(cmd, where, place)).split("; ", 1)[1]   # "it is at X, a file with no .exe"
        return f"{still}. Claude Code's program " + rest[len("it "):]
    return f"{head}:\n{by_path(cmd, where, place)}"


def _path_steps(cmd, where, place):
    return ([["pushd", os.path.abspath(where)]] if where and where != _home_dir() else []) + [
        [place] + shlex.split(cmd)[1:]]


def by_path(cmd, where=None, place=None):
    """P247, P290: the `claude ...` line cmd, run by Claude Code's program at its full path place (the one this run
    was named with, else the one found), in where when that is not the home. On Windows in each shell's own form, and
    in PowerShell's only where Command Prompt would act on that path (_win_steps)."""
    place = place or (_NAMED[0] if _NAMED else claude_path())
    if not place:
        return cmd
    if os.name == "nt":
        return Steps(_path_steps(cmd, where, place))
    cd = f"cd {_shell(where)} && " if where and where != _home_dir() else ""
    return f"{cd}{_shell(place)}{cmd[len('claude'):]}"


def in_the_block(census, why, code):
    """P251: where no_claude handed the line naming Claude Code's program by its place, that line is the numbered
    block's one step (held_steps), said once: the census row points at it."""
    if census.claude_line and str(census.claude_line) in why:
        full, why = why, why.split("\n", 1)[0].replace(" until this is run:", f" until {STEP_BELOW} is run")
        census.points.append((None, why, full, [census.claude_line]))      # P384
    return why, code


def owed_steps(census, said):
    """P384: the steps a census row points at, for a block that has other steps (`said`) and not these: (those that go
    before them, the one that goes after). Claude Code's own line for the account goes first: what follows it runs
    Pit Board's uninstall. The line naming its program by its place is that uninstall itself, so it goes last."""
    if census.apart:                                          # P133: this run's one step is the other home's line
        return clear_steps(census), []
    line = census.claude_line
    return (clear_steps(census) + [f"{words}\n{cmd}" for words, cmd in census.steps],
            [f"Then, if Claude Code's own entry for the plugin is still listed, this one line takes it off:\n{line}"]
            if line and not any(str(line) in str(x) for x in said) else [])


def no_claude(census, homes, cmd, where=None):
    """P58: `claude` did not run. (why, code) of the plugin's kept row, in one of three answers. It is at a place of its
    own: that path and the one line. It is nowhere: Claude Code is not on the account, so nothing is unfinished; what
    is Claude Code's stays, with the line for the day it comes back. A place could not be looked at, or it is on the
    PATH after all: never "not here", and the 0.1.3 line."""
    place, why = claude_place()
    again = _again(homes)
    try:
        on_path = _path_folders()
    except Unread:
        on_path = []
    cd = f"cd {_shell(where)} && " if where else ""
    if place and os.path.dirname(place) not in [d.rstrip(os.sep) or os.sep for d in on_path]:
        # P247 (seen 2026-12-09 in a stock machine): never "claude plugin uninstall ... && pitboard uninstall": Claude
        # Code's own uninstall marks the cache folder orphaned, and a copy run from it after that runs nothing, so
        # the second half ended 1 with Pit Board's files still there. One command, Pit Board's own, told which claude
        # to run: its own step first, then that claude, in the folder each install is for. No && and no pushd, so
        # the line is one in each shell (P235: PowerShell starts the launcher, and the launcher starts the program,
        # with no .exe too: Python starts a program by its full path, as Command Prompt does).
        if os.name == "nt":                                   # P184: no ~; P216: said in each shell's quoting
            steps = [_again_argv(homes) + ["uninstall", "--apply", *_DELETE, "--claude", place]]
            census.claude_line = _win_steps(steps)
            return (f"{NO_CLAUDE}; it is at {place}, so Claude Code's own entry for the plugin stays until this is "
                    f"run:\n{census.claude_line}", INCOMPLETE)
        census.claude_line = " ".join([again, "uninstall --apply", *_DELETE, "--claude", _shell(place)])
        return (f"{NO_CLAUDE}; it is at {_short(place)}, so Claude Code's own entry for the plugin stays until this is "
                f"run:\n{census.claude_line}", INCOMPLETE)
    if place or why:
        if why and not place:
            why = f". {why}, so Pit Board does not take Claude Code for gone"
            if in_session():                                  # a terminal can have the name from what started it
                why += ": do as above, or run this in a new terminal that Claude Code did not start"
        else:
            why = ""
        return _no_claude_line(census, homes) + why, INCOMPLETE
    cdir = _short(os.path.join(claude_dir(), "plugins"))
    if os.name == "nt":                                       # P200: the builder's step, pushd, never cd and &&
        line = Steps(([["pushd", os.path.abspath(where)]] if where else []) + [shlex.split(cmd)])
    else:
        line = f"{cd}{cmd}"
    return ("Claude Code was not found on this account: it is in no folder of the PATH and at none of its usual install "
            f"places. Its own entry for the plugin and the plugin's code stay in {cdir}, and they are Claude Code's. If Claude "
            f"Code comes back, take them off with "
            + ("the line for your window" if for_windows(line) else "this line") + f":\n{line}", 0)


STARTED = (".exe", ".com", ".cmd", ".bat")       # P235: the ends of a name PowerShell starts as a program


def _cmd_only(place, steps):
    """P235: on Windows, Claude Code's program at an entry of its installer's versions folder, a file with no .exe.
    PowerShell does not start it ("The operation attempted is not supported", seen 2026-12-07); Command Prompt does
    (seen the same day). So the step is Command Prompt's line, said once, with how to reach Command Prompt from the
    other shells and back. Where a word of it holds % or ", Command Prompt would change it: no shell both starts the
    file and takes the line, and that is said, with no line (never one that fails)."""
    quoted = [w for c in steps for i, w in enumerate(c) if not _plain(i, w)]
    head = f"{NO_CLAUDE}; it is at {place}, a file with no .exe, which PowerShell does not start"
    if any("%" in w or '"' in w for w in quoted):
        return (f"{head}, and a word of the line that would take the plugin off holds % or \", which Command Prompt "
                "would change: so no shell both starts it and takes the line, and Pit Board cannot hand one. Claude "
                "Code's own entry for the plugin stays until Claude Code itself takes it off")
    return (f"{head} and Command Prompt does, so Claude Code's own entry for the plugin stays until this is run in "
            "Command Prompt. In PowerShell or Git Bash, type cmd and press Enter first, and after the line type exit "
            f"to go back to your shell:\n{' && '.join(_cmd_line(c) for c in steps)}")


def _again(homes):
    """P58: the copy to run again: one that is there, of the home this call acted for first, else of another (P96)."""
    if os.name == "nt":                                       # P184; P216: a caller on Windows adds words by argv
        return Steps([_again_argv(homes)])                    # P310: before any real path is read (_again_argv's own)
    there = [h for h in homes if os.path.isfile(os.path.join(h, "bin", "pitboard"))]
    mine = os.path.realpath(os.environ.get("PITBOARD_HOME") or default_home())
    there.sort(key=lambda h: os.path.realpath(h) != mine)
    return _shell(os.path.join(there[0], "bin", "pitboard")) if there else _running_copy()


def _python_argv(path):
    """P184: Python by its full path on one of Pit Board's files, as an argument list."""
    return [sys.executable, "-I", os.path.abspath(path)]


# P216: each Windows shell's own literal quoting. PowerShell ends a '...' string at any of five characters, the
# straight one and four curly ones, so each is doubled; its line starts with & where its first word is quoted.
# Command Prompt takes "...", but changes a %NAME% inside it when NAME is set, so a word holding % (or ") gets no
# Command Prompt line. Git Bash takes the Command Prompt line, unless a word holds $, `, ! or a backslash that ends
# the word or stands before another: then it gets its own line in '...'.
_PS_QUOTES = "'\u2018\u2019\u201a\u201b"
_PLAIN_ARG = re.compile(r"[A-Za-z0-9_.:=+/-][A-Za-z0-9_.:=@+/-]*\Z")
_PLAIN_PROGRAM = re.compile(r"[A-Za-z0-9_.-]+\Z")         # a bare name: no folder, so no quotes in any shell
_BASH_OWN = re.compile(r"[$`!]|\\\\|\\\Z")
NO_CMD_LINE = ("Command Prompt gets no line here: it would change the % in this path. Run it in PowerShell, as "
               "above.")
NO_CMD_HEAD = "Command Prompt gets no line here:"
# P270's cure (ruled 2026-12-13): a step said through a child cmd (cmd /c "set ...", for clear or home) has quotes
# inside its outer pair, so the window's own Command Prompt reads each quoted word, and the home, bare: an & there
# cuts the line (seen in a real cmd.exe: "The filename, directory name, or volume label syntax is incorrect.", and
# nothing ran) and a ^ is taken out (D:\R^D\pb reached the child as D:\RD\pb). A plain line keeps both whole inside
# its one pair of quotes. So where a child form's word or home holds one, Command Prompt gets no line, as for %.
_CMD_HARM = (("%", "change the %"), ("&", "cut the line at the &"), ("^", "take out the ^"))


def no_cmd_line(words, child=False):
    """P216, P270: the sentence said where Command Prompt gets no line for these words, naming what it would do to
    each character there (%, and in a child form & and ^), or None where it gets its line. A " counts as % did."""
    harm = [h for ch, h in _CMD_HARM if (child or ch == "%") and any(ch in w for w in words)]
    if not harm and any('"' in w for w in words):
        harm = ["change the %"]
    if not harm:
        return None
    return f"{NO_CMD_HEAD} it would {' and '.join(harm)} in this path. Run it in PowerShell, as above."


def _plain(i, word):
    return bool((_PLAIN_PROGRAM if i == 0 else _PLAIN_ARG).match(word))


def _ps_quote(word):
    return "'" + "".join(c * 2 if c in _PS_QUOTES else c for c in word) + "'"


def _ps_line(argv):
    if argv[0] == "export":                                   # P397: a variable for this window: [export, NAME, value]
        return f"$env:{argv[1]} = {_ps_quote(argv[2])}"
    if argv[0] in ("pushd", "cd") and len(argv) == 2:          # P292: a folder by its letters, never a pattern
        return f"{'Push-Location' if argv[0] == 'pushd' else 'Set-Location'} -LiteralPath {_ps_quote(argv[1])}"
    words = [w if _plain(i, w) else "'" + "".join(c * 2 if c in _PS_QUOTES else c for c in w) + "'"
             for i, w in enumerate(argv)]
    return ("& " if words[0].startswith("'") else "") + " ".join(words)


def _cmd_line(argv):
    if argv[0] == "export":
        return f'set "{argv[1]}={argv[2]}"'
    return " ".join(w if _plain(i, w) else f'"{w}"' for i, w in enumerate(argv))


def _bash_line(argv):
    if argv[0] == "export":
        return f"export {argv[1]}='" + argv[2].replace("'", "'\\''") + "'"
    return " ".join(w if _plain(i, w) else "'" + w.replace("'", "'\\''") + "'" for i, w in enumerate(argv))


def _ps_chain(lines):
    """P216 (P158's gap): PowerShell's commands as one line, each after the first run only when the one before ended
    well: A; if ($?) { B; if ($?) { C } }. Windows PowerShell 5.1 has no &&."""
    out = lines[-1]
    for line in reversed(lines[:-1]):
        out = f"{line}; if ($?) {{ {out} }}"
    return out


def _win_steps(cmds, clear=None, home=None):
    """P184, P216: a step on Windows, each program by its full path, no VAR= prefix. A step of more than one command
    is ONE line in each shell, each command after the first run only when the one before ended well (a paste of the
    whole never takes the home off after the plugin's uninstall failed, nor runs claude after a failed pushd):
    A && B in Command Prompt and Git Bash, A; if ($?) { B } in PowerShell. Each line is given in the quoting of the
    shell it is for, each set under its shell's name, PowerShell's first (what Windows Terminal opens): then Command
    Prompt and Git Bash together, or each on its own where a word needs Git Bash's own form, or Git Bash alone with
    one sentence where a word holds a % or a " (in a child form, for clear or home, also an & or a ^: P270's cure,
    the sentence naming each). Where the line is the same in every shell, it is given once,
    unlabelled.
    P169: clear names a variable the step runs without (CLAUDE_CONFIG_DIR), and the window keeps its own value:
    PowerShell keeps it, takes it out and puts it back in a finally (so a stop part-way still puts it back); Command
    Prompt runs the step in a child
    (cmd /c), whose change ends with it; Git Bash runs each program but pushd under env -u. Each shell is then said
    under its own name.
    P270: home names a Pit Board home the step runs for, whatever PITBOARD_HOME the window holds, and the window keeps
    its own value: PowerShell sets it and puts the window's back in a finally; Command Prompt sets it in a child
    (cmd /c); Git Bash gives it to each program (env NAME=value). Each shell is then said under its own name."""
    cmds = [[str(w) for w in c] for c in cmds]
    ps, cmd = ([f(c) for c in cmds] for f in (_ps_line, _cmd_line))
    bash = [_bash_line((["env", "-u", clear] if clear and c[0] not in ("pushd", "cd") else [])
                       + (["env", f"PITBOARD_HOME={home}"] if home and c[0] not in ("pushd", "cd") else []) + c)
            for c in cmds]
    ps, cmd, bash = [_ps_chain(ps)], [" && ".join(cmd)], [" && ".join(bash)]
    if clear:
        ps = [f"$pitboardKept = $env:{clear}; try {{ Remove-Item Env:{clear}; {ps[0]} }} "
              f"finally {{ $env:{clear} = $pitboardKept }}"]
        cmd = [f'cmd /c "set {clear}=& {cmd[0]}"']
    if home:
        value = "'" + "".join(c * 2 if c in _PS_QUOTES else c for c in home) + "'"
        ps = [f"$pitboardHomeKept = $env:PITBOARD_HOME; try {{ $env:PITBOARD_HOME = {value}; {ps[0]} }} "
              f"finally {{ $env:PITBOARD_HOME = $pitboardHomeKept }}"]
        cmd = [f'cmd /c "set "PITBOARD_HOME={home}"&& {cmd[0]}"']
    progs = [c[0] for c in cmds if c[0] not in ("pushd", "cd")]
    none = [(c[0], "[" if "[" in c[0] else "%") for c in cmds if c[0] not in ("pushd", "cd") and _cmd_file(c[0])
            and ("[" in c[0] or "%" in cmd_reads(c[0], c[1:], windows=True))]
    if none:                                                  # P290 (b), P292: no shell runs it as written
        return no_line_text(*none[0])
    signs = "".join(dict.fromkeys("".join(cmd_reads(c[0], c[1:], windows=True) for c in cmds)))   # each command alone
    if signs:                                                 # P290: PowerShell's line only, and why
        return "\n".join(["In PowerShell:"] + ps + [no_sign_line(signs)])
    if any("[" in p for p in progs):                          # P292 (a): PowerShell's & reads [ as a pattern
        said = no_cmd_line([w for c in cmds for i, w in enumerate(c) if not _plain(i, w)] + ([home] if home else []),
                           child=bool(clear or home))
        said = said and said.replace("Run it in PowerShell, as above.", "Run it in Git Bash, as above.")
        return "\n".join((["In Git Bash:"] + bash + [said] if said else
                          ["In Command Prompt:"] + cmd + ["In Git Bash:"] + bash) + [NO_PS_LINE])
    if ps == cmd == bash:
        return "\n".join(ps)
    quoted = [w for c in cmds for i, w in enumerate(c) if not _plain(i, w)] + ([home] if home else [])
    out = ["In PowerShell:"] + ps
    said = no_cmd_line(quoted, child=bool(clear or home))
    if said:
        return "\n".join(out + ["In Git Bash:"] + bash + [said])
    if clear or home or cmds[0][0] == "export" or any(_BASH_OWN.search(w) for w in quoted):
        return "\n".join(out + ["In Command Prompt:"] + cmd + ["In Git Bash:"] + bash)
    return "\n".join(out + ["In Command Prompt or Git Bash:"] + cmd)


def _person_path(path):
    """P236 (b), as P216 says a word: a path the person takes by hand, on lines of its own. Off Windows as _shell says
    it. On Windows the full path in each shell's own quoting, labelled as _win_steps labels a step: never a line that
    runs it (a lone quoted word in PowerShell is not started, and no & is put before it)."""
    if os.name != "nt":
        return kept(_shell(path))                                             # P254: whole
    w = _one_form(os.path.abspath(path))
    if _PLAIN_ARG.match(w):
        return kept(_shown(w))
    ps = "'" + "".join(c * 2 if c in _PS_QUOTES else c for c in w) + "'"
    cmd, bash = f'"{w}"', "'" + w.replace("'", "'\\''") + "'"
    out = ["In PowerShell:", ps]
    if "%" in w or '"' in w:
        out += ["In Git Bash:", bash, NO_CMD_PATH]
    elif _BASH_OWN.search(w):
        out += ["In Command Prompt:", cmd, "In Git Bash:", bash]
    else:
        out += ["In Command Prompt or Git Bash:", cmd]
    return kept(_shown("\n".join(out)))


NO_CMD_PATH = "Command Prompt gets no line here: it would change the % in this path. Use the PowerShell one, above."
NO_SIGN_HEAD = "Command Prompt and Git Bash get no line here:"
NO_PS_LINE = ("PowerShell gets no line here: it reads the [ in this path as a pattern, and could start another "
              "program.")                                     # P292 (a), the maintainer's words
NO_LINE_HEAD = "Pit Board has no line for this path:"


def _cmd_file(exe):
    return os.path.splitext(str(exe))[1].lower() in (".cmd", ".bat")


def no_line_text(exe, sign):
    """P290 (b), P292: said in place of every line where the program is a .cmd or .bat whose path holds a [ (each
    shell would read it as a pattern or start that file through Command Prompt) or whose line holds two or more %."""
    why = ("its path holds [, which PowerShell reads as a pattern and could start another program, and Command Prompt "
           "runs that file" if sign == "[" else
           "its line holds two or more %, and Command Prompt, which runs that file from every shell, may read the "
           "text between two % as a variable's name")
    return (f"{NO_LINE_HEAD} Claude Code's program here is a {os.path.splitext(str(exe))[1].lower()} file, {exe}, and "
            f"{why}. Its entry for the plugin stays in Claude Code's list until that program is run from a path "
            "without them.")


def no_sign_line(signs):
    """P290: said under PowerShell's line where Claude Code's program is a .cmd or .bat whose path holds signs."""
    return (f"{NO_SIGN_HEAD} Claude Code's program is a file that Command Prompt runs, and {_why(signs)}. Run it in "
            "PowerShell, as above.")


def indented(text, pad):
    """P216: every line of a step set in by pad, not only its first."""
    return "\n".join(pad + line for line in str(text).split("\n"))


KEPT = set()   # P254: the lines handed to type in this command, which the CLI's printer never cuts (cli.fit)
_LABELS = ("In PowerShell:", "In Command Prompt:", "In Git Bash:", "In Command Prompt or Git Bash:")


def for_windows(text):
    """P20: does this text say a step by the name of each window, so that the person types one of its lines, not all?"""
    return any(line.strip() in _LABELS for line in str(text).split("\n"))


def way_back(step, does):
    """P28: the words that give a way back, then the step: `does`, what it does, "it takes ... off ... ."""
    if for_windows(step):
        return ("The way back is below, one line for each kind of window; type the one for yours. "
                f"{does[0].upper()}{does[1:]}\n{step}")
    return f"The way back is the command below: {does}\n{step}"


def kept(text):
    """P254: every line of a step handed to type is printed whole, however long its paths: each of its lines (not
    a shell's label, nor the sentence said where Command Prompt gets no line) is kept here, and the printer every
    command's message goes through leaves a line that is one of them as it is (the terminal wraps it). The text is
    returned as it came. cli.main empties KEPT before each command."""
    for line in str(text).split("\n"):
        s = line.strip()
        if s and s not in _LABELS and s != NO_CMD_PATH and not s.startswith((NO_CMD_HEAD, NO_SIGN_HEAD)):
            KEPT.add(s)
    return text


class Steps(str):
    """P216: a person's step on Windows: its text is what _win_steps gives for its commands, which it keeps (cmds),
    so a step that has more to do after it is said again whole (then), never with words added to its last line.
    P254: its lines are kept whole by the printer."""
    def __new__(cls, cmds, clear=None, home=None):
        cmds = [[str(w) for w in c] for c in cmds]
        made = str.__new__(cls, _win_steps(cmds, clear, home))
        made.cmds, made.clear, made.home = cmds, clear, home
        kept(made)
        return made

    def then(self, *more):
        return Steps(self.cmds + [list(c) for c in more], self.clear, self.home)


def person_step(posix, cmds, clear=None):
    """P216: the one builder of a line a person runs in their own terminal: on Linux and macOS the line as it was
    (posix), on Windows the commands (argument lists) in each shell's own form (Steps). P169: clear, a variable the
    step runs without (on Linux and macOS posix says it with env -u)."""
    return Steps(cmds, clear) if os.name == "nt" else kept(posix)           # P254: whole


def set_home(home):
    """P397: the line that sets PITBOARD_HOME for the terminal it is typed in."""
    return person_step(f"export PITBOARD_HOME={shlex.quote(home)}", [["export", "PITBOARD_HOME", home]])


def unconfigured(posix_cmd):
    """P169: a claude line run without CLAUDE_CONFIG_DIR, so it acts on the list Pit Board reads (HOME/.claude), and
    the shell keeps its own value."""
    return f"env -u CLAUDE_CONFIG_DIR {posix_cmd}"


STEP_LEAD = " · run in PowerShell: "                        # P200 (ruling B): the status line's step on Windows
POINTER = " · Pit Board's {} step: see its README, Windows"   # where the whole line does not fit (launch.py says the
                                                              # same where this file cannot be read)


def status_width():
    """G6.8: the status line's width, as render.width_of gives it with no flag: COLUMNS, else 100."""
    try:
        c = int(os.environ.get("COLUMNS", ""))
        if c > 0:
            return max(20, c)
    except ValueError:
        pass
    return WRAP


def launcher_step(head, sub, home, said=None):
    """P200: a line that names the home's own copy with sub, on Windows (the launcher imports nothing of Pit Board,
    so it calls this in the leave.py beside it). Head alone while the home's launch.py is not there: the command only
    while its copy is there (P96).
    - said (a command's own line at a terminal, where there is room): head and said, then the home's own step whole,
      each of its lines two spaces in.
    - else the status line's (ruling B): it holds one line, so its step is PowerShell's line, whole, when the whole
      message fits the width, else a short pointer to the README's Windows lines; never a cut command (a pasted half
      line with an open quote leaves PowerShell waiting at >>)."""
    launch = os.path.join(home, "pitboard", "launch.py")
    if not os.path.isfile(launch):
        return head
    if said is not None:
        return head + said + "\n" + indented(home_steps(home, sub), "  ")
    whole = head + STEP_LEAD + _ps_line(_python_argv(launch) + [sub])
    return whole if len(whole) <= status_width() else head + POINTER.format(sub)


IN_PLACE = "In this terminal, in place of `pitboard`, type:"       # P422: it has no `pitboard`, Git Bash or not
PS_IN_PLACE = "On Windows `pitboard` runs in Git Bash. In PowerShell, in place of `pitboard`, type:"
TYPED = re.compile(r"(?<![\w./\\-])pitboard (?:add|update|answer|done|withdraw|reopen|list|board|status|show|"
                   r"lane|lanes|page|shortcut|export|version|setup|uninstall|self-update|hook)\b")


def _windows():
    return os.name == "nt"


def ps_pitboard(home):
    """P295, P298: PowerShell's line for Python by its full path on the home's launch.py (P200's form, P184's road),
    else on the running copy: what PowerShell types in place of `pitboard`."""
    return _ps_line(_again_argv([home]))


def ps_beside(text, home, width=WRAP):
    """P298: on Windows, a message that names `pitboard` for someone to type (a next step, a board's cut line, a
    refusal's way on) ends with PowerShell's line in its place, once; elsewhere, and with no such line, the text as
    it came. One road for every command's output (cli._emit), so no line is left out. P304: the sentence on lines of
    its own within `width`, the columns of the message it ends; under it PowerShell's line alone, whole."""
    if not _windows() or not TYPED.search(text):
        return text
    line = ps_pitboard(home)
    import textwrap
    # P422: at a terminal with no `pitboard`, every shell's line for the home's copy; the board's own two lines are
    # no such line
    here = bare_terminal() and os.path.isfile(os.path.join(home, "pitboard", "launch.py"))
    said = re.search(re.escape(line) + r"(?! (?:list --all-lanes|page)$)", text, re.M)
    add = [] if said else textwrap.wrap(IN_PLACE if here else PS_IN_PLACE, width, break_on_hyphens=False) + [
        str(home_steps(home)) if here else kept(line)]
    if WORDS_SAY not in text:                       # P295 (c): a line with an ask's words gets its standard input form
        forms = []
        for m in WORDS_TYPED.finditer(text):
            form = _words_form(line, m.group(1), m.group(2))
            if form and form not in forms and form not in text:
                forms.append(form)
        if forms:
            add.append(WORDS_SAY + "\n" + "\n".join(kept(f) for f in forms))
    return text if not add else text.rstrip("\n") + "\n" + "\n".join(add)


# P295 (c): in PowerShell an ask's words never go as arguments. Windows PowerShell 5.1 rewrites their double quotes on
# the way to a native program, and Python cannot tell from its arguments. They go on standard input, one `name: value`
# line each, from a single-quoted here-string (PowerShell rewrites nothing in it), under a check line whose letters
# outside ASCII must arrive whole: 5.1's pipe is ASCII until $OutputEncoding is set, and makes them '?'.
WORDS_CHECK = "\u00e9\u2713"
WORDS_CHECK_LINE = "check: " + WORDS_CHECK
PS_ENCODING = "$OutputEncoding = [System.Text.UTF8Encoding]::new($false)"
WORDS_SAY = ("In PowerShell an ask's words never go as arguments (PowerShell changes their double quotes): give them "
             "on standard input, one `name: value` line each under the check line, as:")
WORD_FIELDS = {
    "add": ("title", "yours", "suggested", "option", "why", "detail", "step", "deadline", "stops", "stops-all",
            "held-for"),
    "update": ("title", "yours", "suggested", "option", "why", "detail", "step", "deadline", "stops", "stops-all",
               "held-for"),
    "answer": ("answer",), "done": ("note",), "withdraw": ("reason",), "reopen": ("reason",),
    "note": ("note",)}                               # P156: given as TEXT, not as an option
_KEPT_FLAGS = {"--lane": 1, "--by": 1, "--kind": 1, "--severity": 1, "--stops-nothing": 0, "--json": 0}
WORDS_TYPED = re.compile(r"(?<![\w./\\-])pitboard (add|update|answer|done|withdraw|reopen)\b([^`\n]*)")


def ps_words(line, argv, fields):
    """P295 (c): PowerShell's form of a command with an ask's words: the encoding line, the single-quoted here-string
    (the check line, then each field as `name: value`), piped into `line` (Python on launch.py) with `argv` and
    `--words -`. argv's words are quoted as PowerShell's line quotes them."""
    tail = " ".join(w if _plain(1, w) else _ps_quote(w) for w in list(argv) + ["--words", "-"])
    return "\n".join([PS_ENCODING, "@'", WORDS_CHECK_LINE] + [f"{n}: {v}" for n, v in fields]
                     + ["'@ | " + line + " " + tail])


def sh_pitboard(home):
    """P369: Git Bash's line for the same program ps_pitboard names."""
    return shlex.join(_again_argv([home]))


def sh_words(line, argv, fields):
    """P369: Git Bash's form of a command with an ask's words: the check line, then each field as `name: value`, in a
    quoted here-document (the shell rewrites nothing in it), read by `line` with `argv` and `--words -`."""
    return "\n".join([" ".join([line, shlex.join(list(argv) + ["--words", "-"]), "<<'PITBOARD'"]), WORDS_CHECK_LINE]
                     + [f"{n}: {v}" for n, v in fields] + ["PITBOARD"])


def _words_form(line, command, rest):
    """P295 (c): the standard input form of one printed `pitboard <command> ...` line that gives an ask's words, or
    None when it gives none. The line's own placeholders ("WORDS", '...', <ID>) are kept as they are printed."""
    try:
        words = shlex.split(rest)
    except ValueError:
        words = rest.split()
    argv, fields, i = [command], [], 0
    if command != "add" and words and not words[0].startswith("-"):
        argv.append(words[0].rstrip(".,;:)"))
        i = 1
    while i < len(words):
        w = words[i]
        name = w[2:]
        if w in _KEPT_FLAGS and i + _KEPT_FLAGS[w] < len(words):
            argv += words[i:i + 1 + _KEPT_FLAGS[w]]
            i += 1 + _KEPT_FLAGS[w]
        elif w.startswith("--") and name in WORD_FIELDS[command] and i + 1 < len(words):
            fields.append((name, words[i + 1].rstrip(").,;") if i + 2 == len(words) else words[i + 1]))
            i += 2
        else:
            break                                   # the printed line's own words end where the sentence goes on
    return ps_words(line, argv, fields) if fields else None


def own_step(posix, home, *words):
    """P200: where a line names Pit Board's command: on Linux and macOS the line as it was (posix; P422: a bare
    `pitboard` as typed() says it); on Windows the home's own copy with these words, by the builder (a Windows terminal
    has no bare `pitboard`)."""
    if os.name == "nt":
        return home_steps(home, *words)
    return kept(typed(*words) if posix.startswith("pitboard ") else posix)     # P254: whole


def own_word(home):
    """P422: off Windows, the home's own copy as a person types it, or the bare `pitboard` where the home holds none."""
    copy = os.path.join(home, "bin", "pitboard")
    return _shell(copy) if os.path.isfile(copy) else "pitboard"


def own_line(*words):
    """P422: the command a person types in a terminal of their own: the copy in Pit Board's home by its full path, in
    this system's form (P200); the bare `pitboard` where the home holds no copy."""
    home = os.environ.get("PITBOARD_HOME") or default_home()
    if os.name == "nt" and os.path.isfile(os.path.join(home, "pitboard", "launch.py")):
        return home_steps(home, *words)
    word = "pitboard" if os.name == "nt" else own_word(home)
    line = " ".join((word,) + words)
    return line if word == "pitboard" else kept(line)


def bare_terminal():
    """P422: the one place that decides whether a bare `pitboard` runs for the reader. True: this command's standard
    output is a terminal, outside a Claude Code session, with no `pitboard` on its PATH, or for a home that only this
    terminal's own PITBOARD_HOME names: the bare word would reach the default home in the next one."""
    out = getattr(sys.modules.get((__package__ or "") + ".cli"), "_RUN", {}).get("out")
    try:
        if out is None or not out.isatty() or in_session():
            return False
    except (OSError, ValueError, AttributeError):             # a stream that is closed, or cannot say: no terminal
        return False
    named = os.environ.get("PITBOARD_HOME")
    if named and _same_place(named, default_home()) is not True:
        return True
    name = "pitboard.ps1" if os.name == "nt" else "pitboard"
    return not any(os.path.isfile(os.path.join(d, name)) for d in path_folders(person_env()))


def typed(*words, lane=None):
    """P422: a `pitboard` command inside a line of Pit Board's, as its reader types it: the bare word in a session, to a
    program and where it is on the PATH, else own_line. On Windows the bare word: ps_beside says what to type for it.
    `lane`: the key the command needs at such a terminal, which has no lane of its own."""
    bare = bare_terminal()
    if bare and lane and "--lane" not in words:
        words += ("--lane", lane)
    return " ".join(("pitboard",) + words) if _windows() or not bare else str(own_line(*words))


SPACE = "\ufdd0"     # a held space while a text is wrapped, never printed (Unicode sets it aside for such a use)


PATHS = set()   # P420: the paths with a space in them that this command says, told where they are said


def told(path):
    """P420: `path` as it came, and the printers are told that it is one path, as kept() tells them a line to type: they
    never break it at a space in it. _short and _shell tell each path they say; a path said by itself is told here."""
    PATHS.update(p for p in (path, _shown(path)) if " " in p)
    return path


def told_of(e):
    """P420: the paths an error names, in its own text too (Python writes a path there as repr does)."""
    while e is not None:
        for p in (getattr(e, "filename", None), getattr(e, "filename2", None)):
            if isinstance(p, str):
                told(p)
                told(repr(p)[1:-1])
        e = e.__cause__ or e.__context__


def hands(text):
    """P422: does a command that is handed to type (KEPT) stand in `text`?"""
    return any(" " in p and p in text for p in KEPT)


def hold(text):
    """P422: `text` with the spaces of each command to type (KEPT) and of each path (PATHS, P420) in it held, so that a
    printer which wraps at spaces keeps it whole; unheld gives them back."""
    for piece in sorted((p for p in KEPT | PATHS if " " in p and p in text), key=len, reverse=True):
        text = text.replace(piece, piece.replace(" ", SPACE))
    return text


def unheld(text):
    return text.replace(SPACE, " ")


def copy_line(home, *words):
    """P162, P171: off Windows, the line a plain terminal runs for this home, never a bare `pitboard`: the home's own
    copy where it is there (it acts for its home, P134), else the running copy with the home named before it."""
    copy = os.path.join(home, "bin", "pitboard")
    if os.path.isfile(copy):
        return kept(" ".join([_shell(copy), *words]))                     # P254: whole
    own = ("" if os.path.realpath(home) == os.path.realpath(default_home())
           else f"PITBOARD_HOME={shlex.quote(os.path.abspath(home))} ")
    return kept(own + " ".join([str(_running_copy()), *words]))


def keeps_step(folder=None, home=None):
    """P171: the line that takes Pit Board off (P388: out of `folder` alone) and keeps the asks, for `home`, else the
    one this call acts for: off Windows copy_line's; there each shell's own form, the home named where it is not the
    default one (P270)."""
    home = home or os.environ.get("PITBOARD_HOME") or default_home()
    folder = os.path.abspath(folder) if folder else None
    if os.name != "nt":
        return copy_line(home, "uninstall", *(["--folder", _shell(folder)] if folder else []), "--apply")
    return Steps([_again_argv([home]) + ["uninstall", *(["--folder", folder] if folder else []), "--apply"]],
                 home=None if _same_place(home, default_home()) is True else os.path.abspath(home))


def home_steps(home, *words):
    """P216: on Windows, Python by its full path on a home's own launch.py (P184's road; the sh launcher is not run by
    a Windows shell), with the words after it; on the running copy where that home has none."""
    return Steps([_again_argv([home]) + list(words)])


def _python_on(path, *more):
    """P184: the line that runs Python by its full path on one of Pit Board's files, as cmd and PowerShell run it."""
    return Steps([_python_argv(path) + list(more)])


def _same_place(a, b):
    """P310: are two paths one place, by their real paths: True, False, or None where a real path cannot be read
    (Windows refuses a link that leads through a mount point it does not trust, winerror 448). Never judged by the
    paths' text (two spellings of one place would read as two), never an error: each caller takes the road that is
    right whatever the truth is."""
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except (OSError, ValueError):
        return None


def _again_argv(homes):
    """P184: on Windows, the copy to run again as an argument list: Python on a home's launch.py, of the home this
    call acted for first, else of another, else on the running copy (a sh launcher is not run by a Windows shell)."""
    there = [h for h in homes if os.path.isfile(os.path.join(h, "pitboard", "launch.py"))]
    mine = os.environ.get("PITBOARD_HOME") or default_home()
    there.sort(key=lambda h: _same_place(h, mine) is not True)   # P310: one that can't be told keeps its place;
                                                                   # the line names its copy by its full path
    if there:
        return _python_argv(os.path.join(there[0], "pitboard", "launch.py"))
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    launch = os.path.join(root, "pitboard", "launch.py")
    return _python_argv(launch if os.path.isfile(launch) else os.path.abspath(__file__))


def _again_said(homes):
    """P184: the copy to run again, inside a sentence, its words after it. On Windows it is the line itself where one
    line runs in both shells, else it is said in words (a line for two shells does not fit in a sentence)."""
    if os.name != "nt":
        return _again(homes)
    argv = _again_argv(homes)
    one = _win_steps([argv])
    return one if "\n" not in one else f"Python ({argv[0]}) on {argv[2]}, with"


def _running_copy():
    """The copy running this uninstall, by its full path, so the words never lean on the PATH: its launcher where
    the folder has one, on Windows Python on its launch.py (a sh launcher is not run by a Windows shell), and this
    file itself when it runs alone."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    launcher, launch = os.path.join(root, "bin", "pitboard"), os.path.join(root, "pitboard", "launch.py")
    if os.name == "nt":
        return _python_on(launch if os.path.isfile(launch) else os.path.abspath(__file__))
    if os.path.isfile(launcher):
        return _shell(launcher)
    return f"{_shell(sys.executable)} -I {_shell(os.path.abspath(__file__))}"


def left_items(census, homes):
    """P158: [(text, line)] of the block, one for each folder whose plugin may still be in Claude Code's list. On the
    whole account's uninstall its line ends with the uninstall again (P58's form: the second half only when the first
    ended well), and says so in words where no copy that runs is left."""
    out = []
    copy = any(os.path.isfile(os.path.join(h, "bin", "pitboard")) for h in homes)
    for text, line, more, again in census.left:
        if again:
            line = (Steps([_again_argv(homes) + ["uninstall", "--apply", *_DELETE]]) if os.name == "nt"     # P216
                    else " ".join([_again(homes), "uninstall --apply", *_DELETE]))
            text += "One next step, if Claude Code is still on this account: put its claude command on the PATH, then run:"
        else:
            text += "One next step, to take it off Claude Code's list:"
            if more and copy:
                line = (line.then(_again_argv(homes) + ["uninstall", "--apply", *_DELETE])          # P216
                        if isinstance(line, Steps) else
                        " ".join([line, "&&", _again(homes), "uninstall --apply", *_DELETE]))
            elif more:
                text = text[:-1] + ". After it, run Pit Board's uninstall once more. The step:"
        out.append((text, line))
    return out


def _no_claude_line(census, homes):
    """P58 (0.1.3 half): with no `claude` on the PATH the leave cannot take Claude Code's own entry for the plugin
    off, and "run yourself: claude plugin uninstall" would be a step the person cannot take. Say what was not found,
    what is already done, what stays and where, and the one step there is."""
    back = any(st == "gone" and w.startswith("status line setting in ") for st, w, _ in census.rows)
    again = _again_said(homes)
    return ("The claude command was not found on the PATH, so Claude Code's own entry for the plugin stays"
            + ("; your status line is already back" if back else "")
            + ", and Pit Board's files stay where the line below says. If Claude Code is still on this account, put "
            f"its claude command on the PATH and run {again} uninstall --apply again"
            + (f", with {DELETE_FLAG} once more" if _DELETE else "") + ". If Claude Code is gone, nothing of Pit "
            "Board runs any more")

USAGE_LINE = ("usage: pitboard uninstall [--folder DIR] [--apply] [--claude PATH] [--delete-asks-and-log] [--lane KEY] "
              "[--json]\n")


def _args(argv):
    """(apply, delete, folder, as_json, claude) or None on bad usage. `--lane` is taken and not needed: uninstall is
    for the whole computer (G6.2: every command accepts it). P247: `--claude PATH` names Claude Code's program, for a
    run where it is not on the PATH (the step no_claude hands)."""
    apply = delete = as_json = False
    folder, named, i = None, None, 0
    while i < len(argv):
        a = argv[i]
        if a == "--apply":
            apply = True
        elif a == "--delete-asks-and-log":
            delete = True
        elif a == "--json":
            as_json = True
        elif a in ("--folder", "--lane", "--claude") and i + 1 < len(argv):
            folder = argv[i + 1] if a == "--folder" else folder
            named = argv[i + 1] if a == "--claude" else named
            i += 1
        else:
            return None
        i += 1
    return apply, delete, folder, as_json, named


# P195: the same rule as cli._utf8_streams, written here too because this file runs before cli (and leave.py,
# which imports nothing else of Pit Board, runs from here). Change one, change the three; a test holds them the same.
def _utf8_streams():
    """Pit Board's words are UTF-8 on every system. Python on Windows writes to a pipe in the console's code page
    (cp1252, say), which has no red mark, and the launcher runs Python with -I, so PYTHONUTF8 is not read: the process's
    own streams are set to UTF-8 here, before anything is read or written. A stream that cannot be set is left.
    stdin replaces a byte that is not UTF-8 on every system: one such byte in a hook's input (a folder's name) would
    otherwise stop the read, and the hook, which never fails loudly, would drop the reminder without a word."""
    for s, errors in ((sys.stdout, "replace"), (sys.stderr, "replace"), (sys.stdin, "replace")):
        enc = (getattr(s, "encoding", None) or "").lower().replace("-", "").replace("_", "")
        if (enc != "utf8" or getattr(s, "errors", errors) != errors) and hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors=errors)
            except (ValueError, OSError, AttributeError):
                pass


# P206 (G6.3, the family's rule 55): the same class in launch.py and leave.py, the two files that run as a program;
# change one, change both (a test holds them the same).
class QuietStream(object):
    """A program's own stdout or stderr, as a program it starts with. A write or a flush to a reader that has stopped
    reading (a broken pipe on POSIX, errno 22 on Windows) points the stream's file at the null device and goes on, so
    the program still ends with the code its line promises, and Python's own flush at exit has nowhere to fail. Only
    a reader that stopped is taken: any other OSError (a full disk) goes up as before, and a ValueError is taken only
    for a stream that is closed; any other is a fault of Pit Board's and goes up."""

    def __init__(self, stream):
        self._stream = stream

    def _quiet(self):
        try:
            null = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(null, self._stream.fileno())
            finally:
                os.close(null)
        except (OSError, ValueError, AttributeError):
            pass

    def _closed(self, e):
        if not getattr(self._stream, "closed", False):
            raise e

    def _stopped(self, e):
        # the family's rule 55 (a): a broken pipe (EPIPE, 32) or errno 22 (EINVAL, Windows' word for the same) and no
        # other; the numbers, not errno's names, because the launcher imports nothing it need not (G21.4), and both
        # are the same on every system Pit Board runs on
        if not (isinstance(e, BrokenPipeError) or getattr(e, "errno", None) in (32, 22)):
            raise e
        self._quiet()

    def write(self, text):
        try:
            return self._stream.write(text)
        except OSError as e:
            self._stopped(e)
        except ValueError as e:
            self._closed(e)
        return len(text)

    def flush(self):
        try:
            self._stream.flush()
        except OSError as e:
            self._stopped(e)
            try:
                self._stream.flush()                      # what waits in the buffer goes to the null device now
            except (OSError, ValueError):
                pass
        except ValueError as e:
            self._closed(e)

    def __getattr__(self, name):
        return getattr(self._stream, name)


def quiet_streams():
    """P206: stdout and stderr through QuietStream, a program's first act after its floor and environment. A stream
    closed before the run (Python leaves it None) is a reader already gone (rule 55 (g)): its words go to os.devnull."""
    for name in ("stdout", "stderr"):
        s = getattr(sys, name)
        if s is None:
            try:
                s = open(os.devnull, "w", encoding="utf-8")
            except OSError:
                continue
        if not isinstance(s, QuietStream):
            setattr(sys, name, QuietStream(s))


def end_with(code):
    """P206: flush both streams through QuietStream, then the line's own code."""
    for s in (sys.stdout, sys.stderr):
        if isinstance(s, QuietStream):
            s.flush()
    return code


def _its_home(folder):
    """P411: the Pit Board home a folder's own record names; None for none, or for a record that could not be read."""
    try:
        its = (read_object(os.path.join(os.path.realpath(folder), ".claude", FOLDER_RECORD)) or {}).get("home")
    except (Unread, OSError):                                 # said by the uninstall itself, as before
        return None
    return its if isinstance(its, str) and its else None


def _way_stop(folder):
    """P389: uninstall's words where the system does not follow a link on its way: for one folder that folder and Claude
    Code's (its list is there); else the homes, the account's settings, and each folder that list or a home's record
    names. P411: and where the folder of a home it acts for is away: its asks and its record are there. None: go on."""
    did, more = "Pit Board's uninstall changed nothing", "then run uninstall once more."
    homes, without = [h for h in (os.environ.get("PITBOARD_HOME"), default_home()) if h], OR_WITHOUT + more[4:]
    if folder:
        return not_followed(did, more, *ways((), folder, "")) or away(_its_home(folder) or homes[0], did, without)
    told, found = not_followed(did, more, *ways(homes)), []
    if told:
        return told
    for read in [lambda: [f for _, scope, f in registry(claude_dir()) if scope == "local" and f]] + [
            lambda h=h: (read_object(os.path.join(h, SETUP_RECORD)) or {}).get("folders") or [] for h in homes]:
        try:
            found += read()
        except Unread:                                        # said by the uninstall itself, as before
            pass
    found = [f for f in found if isinstance(f, str)]
    return not_followed(did, more, *[(_folder_settings(f), None) for f in found]) or next(filter(None, (
        away(h, did, without) for h in homes + [_its_home(f) for f in found] if h)), None)


def main(argv=None, stdin=None, stdout=None, stderr=None, run=None):
    _utf8_streams()                                           # P195: run by the launcher, or alone
    argv = list(sys.argv[1:] if argv is None else argv)
    stdin, stdout, stderr = stdin or sys.stdin, stdout or sys.stdout, stderr or sys.stderr
    parsed = _args(argv)
    if parsed is None:
        stderr.write(USAGE_LINE)
        return USAGE
    apply, delete, folder, as_json, named = parsed
    if named is not None and not (os.path.isabs(named) and os.path.isfile(named)):      # P247: the program itself
        stderr.write(_shown(f"pitboard: --claude names Claude Code's program by its full path, and {named} is not a "
                            "file by a full path.\nNothing changed.\n"))
        return USAGE
    told = _way_stop(folder)
    if told:                                                  # P389: before anything is read by that road, or changed
        census = Census(apply)
        census.kept("Pit Board", " ".join(tell_lines(told)), INCOMPLETE)
        return _say(stdout, as_json, ["pitboard: uninstall: stopped before any change."] + tell_block([told]), census,
                    apply, extra={"tell": tell_items([told]), "next": tell_items([told])[0]})
    _NAMED[:] = [os.path.abspath(named)] if named else []
    try:
        return _main(apply, delete, folder, as_json, stdin, stdout, stderr, run)
    finally:
        _NAMED[:], _DELETE[:] = [], []                        # never carried into another call in this process


def _main(apply, delete, folder, as_json, stdin, stdout, stderr, run):
    if delete and folder:                                     # P388: at a terminal or not, with --apply or not
        stderr.write("pitboard: --delete-asks-and-log does not go with --folder: your asks and their log are in one "
                     "place for every folder.\nNothing changed.\n" + "\n".join(tell_block([
                         "Pit Board's uninstall changed nothing: your asks and their log are in one place for every "
                         "folder, so they are never deleted with one folder. To take Pit Board out of "
                         f"{path_in(folder)} and keep your asks and the log, run:\n{keeps_step(folder)}"])) + "\n")
        return USAGE
    if delete and not (apply and stdin.isatty() and stdout.isatty()):
        stderr.write("pitboard: --delete-asks-and-log runs only at your own terminal, with --apply: your asks are "
                     "yours to delete.\nNothing changed.\n" + "\n".join(tell_block([      # P171: the last thing printed
                         "Pit Board's uninstall changed nothing: the line that deletes your asks and their log too "
                         "runs only at your own terminal, with --apply. To take Pit Board off and keep your asks "
                         f"and the log, run:\n{keeps_step()}"])) + "\n")
        return USAGE
    counted, went_on = {}, False
    try:                                                      # P399: what there is to delete; None: could not be read
        theirs = countable(_homes()) if delete else {}
    except Unread:
        theirs = None
    _DELETE[:] = [] if theirs == {} else [DELETE_FLAG]
    found = [install_before(folder)] if folder else []        # P165: read before anything is taken away
    if apply:                                                 # P122: the plan is made first, without a change; an
        p_out, p_kept, p_census, p_homes = _pass(False, folder, run)     # error uninstall does not know stops it
        if p_census.stopped or p_census.unread or p_census.apart:    # there, before anything is changed (P128: the plugin;
            # P133: a home this run does not act for, too: the one line acts for it with the rest, from a whole world)
            step, tell, line = next_step(p_census, p_homes, True)        # included, at an unread record or wrapper)
            p_census.settle(tell)                             # P384
            text = (list(p_out) + ["census:"] + p_census.lines() + ["Nothing changed."] + step
                    + (tell_block(tell) if tell else []))
            return _say(stdout, as_json, text, p_census, True, extra=dict(
                {"stopped": p_census.stopped} if p_census.stopped else {},
                **({"tell": tell_items(tell)} if tell else {}),     # P28: "next", a path inside its sentence
                next=line or (tell_lines(tell[-1], in_sentence=True)[0] if tell else step[-1].split("\n")[0]).strip()))
    if apply and not as_json and at_terminal(stdin, stdout):  # P28: the person's own eyes, before anything changes
        tell = must_hear(p_census, folder, bool(theirs), *found)  # the delete is said only where there is one to make;
        #                                                     one not read: the count, next, says so and stops
        tell += not_back_lines(p_census) if tell else []      # P128: read before anything changes, too
        if tell:                                              # the plan's own advice on the delete flag is for a plan
            p_census.settle(tell)                             # P384: this block has no step yet: the rows give theirs
            shown = list(p_out) + (["census:"] + p_census.lines() if p_census.rows else []) + (
                [] if delete else [ln.replace(UNREAD_STEP, "") for ln in p_kept])      # P328: this block has no step
            stdout.write("".join(_shown(ln) + "\n" for ln in shown + tell_block(tell, here=True)))   # P123
            went_on = True
    if delete and not (theirs and p_census.code):             # the count first: a wrong one changes nothing at all.
        #                                                     P399: none is asked by a run that will delete nothing
        try:
            counted = ask_count(_homes(), stdin, stdout)
        except Unread as e:
            stderr.write(_shown(f"pitboard: {e}.\nNothing changed.\n"))                  # P123
            return INCOMPLETE
        if counted is None:
            stdout.write("\nYou did not type the count. Nothing changed.\n")
            return 0
        stdout.write("\n")
    if went_on and not counted:                               # P28: the typed count is the key; with none asked for,
        code = enter(stdin, stdout)                           # Enter alone is
        if code is not None:
            return code
        if theirs and _pass(False, folder, run)[2].code == 0:     # P399: its cause was put right while the run waited:
            stdout.write("\n".join(["Nothing changed."] + tell_block([     # going on would take Pit Board off and keep
                "Pit Board's uninstall changed nothing: what kept Pit Board's files here is put right now, and this "  # them
                "run did not ask you for the count. Type the same line once more: it asks for the count, "
                "then takes Pit Board off and deletes them."], here=True)) + "\n")
            return INCOMPLETE
    out, kept_lines, census, homes = _pass(apply, folder, run)
    not_yet = []
    if theirs and census.code:                                # P399: said, whether their count was typed or not asked
        not_yet = ["Nothing of yours was deleted yet: the last line below does that too, and asks you for the count."]
        for h in theirs:
            census.kept(f"{yours_words(h)}, in {_short(h)}", "you asked to delete them; "
                        "that is done only in a run that takes Pit Board's own files away too, so nothing there was deleted")
    if counted and census.code == 0:
        for h, expected in counted.items():
            delete_kept(h, expected[0], census, expected[1])
            kept_lines = [ln for ln in kept_lines if _short(h) not in ln
                          or any(os.path.lexists(os.path.join(h, n)) for n in PERSON)]    # P415: the folder may stay
    if delete:                                                # P40: say why a home's asks were not offered for deleting
        for h in homes:
            if h in (counted or {}) or not any(os.path.exists(os.path.join(h, n)) for n in PERSON):
                continue
            why = not_deleted_why(h)
            if why:
                census.kept(f"{yours_words(h)}, in {_short(h)}", why)
    while LEFT_TMP:                                           # P250: a temporary file of ours it could not take away
        left, why = LEFT_TMP.pop(0)
        census.kept(_shown(left), "Pit Board's own temporary file, a copy of what it was writing to the settings file "
                    f"beside it; its row above says how it stands; deleting it was refused ({why}), and it can be "
                    "deleted", INCOMPLETE)
    tell = must_hear(census, folder, delete, *found) if apply and not went_on and census.code == 0 else []
    tell = tell + not_back_lines(census)                      # P128: a status line not put back is in the block,
    step, todo, line = next_step(census, homes, apply)        # P122: an unfinished uninstall ends with the one step;
    held_lead, held_tell, held_line = held_steps(census, homes, apply)    # P306 (c), P251, P335: a home kept by a step
    lefts = left_items(census, homes)
    tell += [f"{said}\n{cmd}" for said, cmd in lefts] + todo + held_tell     # P158; P236: the line by its place last
    first, last = ([], []) if held_tell else owed_steps(census, tell)      # P370, P384: on this road too
    tell = first + tell + last + census.hide                  # P376: after the uninstall that the block has them run
    census.settle(tell)                                       # P384
    text = list(out)
    if not any(state in ("gone", "would go") for state, _, _ in census.rows) and census.code == 0 and homes:
        text.append(f"nothing of Pit Board is here in {' or '.join(_short(h) for h in homes)}; a home PITBOARD_HOME "
                    "named is found only with that variable set")             # P133: which home it looked at
    if not apply:
        text.append("pitboard uninstall: the plan (nothing changes without --apply)")
    if census.rows:
        text += ["census:"] + census.lines()
    if not apply and census.claude_line:                      # P248: the plan's step is that line, said last
        text.append("Nothing changed.")
    text += kept_lines
    if not apply and not census.claude_line:
        text.append("Nothing changed." if census.failed else "Nothing changed. Run again with --apply to do it.")
    if census.failed:                                         # P306: an unfinished run left a home of Pit Board's own
        n = 0 if line is None else max(1, len(first + todo + last))     # with its files: never "off", its steps counted
        lead = NOT_YET_OFF.get(n, NOT_YET_OFF_MANY)          # (c): after a run, the in-use words too, never "files
        text = [ln.replace(OFF_LEAD, lead) for ln in text]    # are removed" (a plan's own sentence is P286's)
        if apply:
            text = [ln.replace(IN_USE.rstrip(), (lead + IN_USE_TAIL).rstrip()) for ln in text]
    text += step                                              # P20: the person's is in the one block, printed last
    text += [held_lead] if held_lead else []                  # a home kept: not yet off, then its steps, counted
    text += not_yet if DELETE_FLAG in "\n".join(str(x) for x in tell) else []                    # P399
    left_line = lefts[-1][1] if lefts else None
    text += tell_block(tell, here=went_on) if tell else []    # P28: with no terminal, the last thing printed
    nxt = line or held_line or ("\n".join(tell_lines(todo[-1], in_sentence=True)) if todo   # P28: a path inside
                                else step[-1].strip() if step else left_line)            # its sentence
    extra = dict({"tell": tell_items(tell)} if tell else {}, **({"next": nxt} if nxt else {}),
                 **({"stopped": census.stopped} if census.stopped else {}))
    return _say(stdout, as_json, text, census, apply, extra)


def _say(stdout, as_json, text, census, apply, extra=None):
    text = [_shown(ln) for ln in text]                        # P123: what is printed, by the one rule; the data as read
    if as_json:
        stdout.write(json.dumps({"ok": census.code == 0, "exit": census.code, "message": "\n".join(text), "ids": [],
                                 "asks": [], "data": dict({"applied": apply, "census": [
                                     {"state": st, "what": w, "why": y} for st, w, y in census.rows]},
                                     **(extra or {}))},
                                ensure_ascii=False) + "\n")
    else:
        stdout.write("".join(ln + "\n" for ln in text))
    return census.code


# ---------------------------------------------------------------- P232: the launcher's words when no version runs
# launch.py loads this file only then (and on its other rare roads), so the code of a road that is seldom taken is not
# compiled on every call of the status line and the hooks. The launcher imports nothing of Pit Board: it hands itself
# in as L. The roads, in order: a read that failed (P19); Claude Code's own uninstall took Pit Board off its list; the
# listed version's folder is gone (P64); its folder is there and not whole, or whole and held back by
# update/bad-versions (P232); setup with no Pit Board on the list (P63); and the bare line, for the rest. These words
# live in leave.py, a name every release knows in the home, never in a file of their own: an older copy takes a name
# it does not know for the person's, and its setup refuses such a home (P120).
NOWHERE_NOT_HERE = (
    "pitboard: setup: nothing run: Claude Code has no installed version of Pit Board ({}). Nothing changed.\n"
    "  to install it:\n    claude plugin marketplace add TheWindstorm/windstorm-pit-stop\n"       # P63: the README's
    "    claude plugin install windstorm-pit-board@thewindstorm\n"                                # two lines
    "  then, in a new Claude Code session: pitboard setup --minimal\n")
NOT_WHOLE, HELD = "Pit Board's installed folder is not whole", "Pit Board's installed version is held back"
SEEN = "Claude Code fetches it again at its next plugin list (seen on Claude Code 2.1.339)"


def _nowhere_log(L, hook, what):
    """One line in logs/pitboard.log when no folder runs to write it (P19). Best effort: never fails a hook."""
    try:
        with open(os.path.join(L._home(), "logs", "pitboard.log"), "a", encoding="utf-8") as f:
            f.write("{} {} - {}\n".format(time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), hook, what))
    except OSError:
        pass


def _copy_cmd(home, sub):
    """P96: " · run <the home's copy> <sub>", the copy as one shell word, only while the copy is there. Moved here from
    launch.py (P252, the launcher's line), so this file asks no launcher for it: every launcher has _home()."""
    p, u = os.path.join(home, "bin", "pitboard"), os.path.expanduser("~") + os.sep
    shown = ("~/" + p[len(u):] if p.startswith(u) else p) if re.fullmatch(r"[\w/.-]+", p) else "'" + p.replace("'", "'\\''") + "'"
    return " · run {} {}".format(shown, sub) if os.path.isfile(p) else ""


def _nowhere_step(L, head, sub, said=None):
    """P96, P200: head, then the step to the home's own copy only while it is there; on Windows by the builder, else
    the README's pointer; never nothing, nor a line in another form."""
    try:
        line = launcher_step(head, sub, L._home(), said) if os.name == "nt" else head + _copy_cmd(L._home(), sub)
    except Exception:  # noqa: BLE001 - never nothing, nor a line in another form
        line = None
    return line or head + POINTER.format(sub)


def held(L, rows):
    """P232: for the newest version the list's full rows name whose folder is there (of equal versions, the user row,
    as P64's gone() takes it): (NOT_WHOLE, version, its folder, where) when the folder does not hold Pit Board's code;
    (HELD, version, update/bad-versions, where) when it does and that file holds the version; else None."""
    named = [r for r in rows or [] if L._vkey(r[1]) and os.path.isdir(r[0])]
    if not named:
        return None
    top = max(named, key=lambda r: L._vkey(r[1]))
    where = " in " + top[3] if top[2] in ("local", "project") and isinstance(top[3], str) else ""
    if not L._runnable(top[0]):
        return NOT_WHOLE, top[1], os.path.normpath(top[0]), where
    bad = os.path.join(L._home(), "update", "bad-versions")
    if top[1] in (L._read(bad) or []):
        return HELD, top[1], bad, where
    return None


def held_said(why, v, path, where):
    """P232: the words of held(), with the one next step, each path printed whole."""
    if why == NOT_WHOLE:
        return ("pitboard: Claude Code's plugin list names {0} and its folder is not whole: {1} has no "
                "pitboard{2}cli.py; nothing run\n  to put it back, take away the folder {1} (that folder only), "
                "then run{3}:\n    claude plugin list\n  {4}\n".format(v, path, os.sep, where, SEEN))
    return ("pitboard: Claude Code's plugin list names {0}, and {1} marks it bad, so it is held back; nothing run\n"
            "  nothing of Pit Board writes that file: whoever put {0} there can take it off, and with the line {0} "
            "taken off {1}, {0} runs again\n".format(v, path))


def _ends(folder, name):
    """P417: whether that file of the code holds its own last line (compiled.whole); None: it could not be read."""
    try:
        with open(os.path.join(folder, name), "rb") as f:
            return b"the last line of %s." % name.encode() in f.read()
    except OSError:
        return None


def lost_code(root, e):
    """P396: the files of Pit Board's code that `root` does not hold and `e` met, as pitboard/NAME ([]: `e` is about
    something else). Read from the error's own words and then on the disk, never from a list of this version's files:
    `root` may be another version. `e.lost`: the names cli.py looked for in its own folder, or the one compiled.py found
    damaged. P417: also a file there that could not be read or is no code, by the error's own name for it, and the two
    that run before compiled.py looks at any; an error inside whole code names none."""
    names, folder = getattr(e, "lost", None), os.path.join(root, "pitboard")
    if names is None:
        m = re.match(r"cannot import name '(\w+)' from (?:partially initialized module )?'pitboard' |"
                     r"No module named 'pitboard\.(\w+)'$", str(e)) if isinstance(e, ImportError) else None
        names = [] if m is None else [(m[1] or m[2]) + ".py"]
        if m and not os.path.lexists(os.path.join(folder, "__init__.py")):
            names = ["__init__.py"]                    # without it no name of the folder can be imported
        names = [n for n in names if n != "__version__.py" and not os.path.lexists(os.path.join(folder, n))]
    if not names and isinstance(e, (OSError, SyntaxError)) and e.filename:
        at, name = os.path.split(str(e.filename))
        if at == "<pitboard>" or os.path.normcase(os.path.normpath(at)) == os.path.normcase(os.path.normpath(folder)):
            names = [name] * (isinstance(e, SyntaxError) or _ends(folder, name) is None)
    if not names and _ends(folder, "cli.py"):          # a version whose files have that line
        names = [n for n in ("__init__.py", "compiled.py") if not _ends(folder, n)]
    return ["pitboard/" + n for n in names]


def code_fault(root, lost, whose="Pit Board's", it="Pit Board"):
    """P396, P417: what is wrong with those files, as the disk shows it now: not there, closed to this account, else
    damaged."""
    gone = [n for n in lost if not os.path.lexists(os.path.join(root, n))]
    shut = [n for n in lost if n not in gone and _ends(root, n) is None]
    bad = [n for n in lost if n not in gone + shut]
    return " and ".join(([f"{whose} folder has no {', '.join(gone)}"] if gone else [])
                        + ([f"{it} cannot read {', '.join(shut)}"] if shut else [])
                        + ([f"{whose} {', '.join(bad)} {'is' if len(bad) == 1 else 'are'} damaged"] if bad else []))


def raised_said(L, root, e):
    """P253: the code in `root` can be read and raised `e` at its import. Taking the folder away (P232's step) is said
    only of the one Claude Code's plugin list names (any other may be a person's own checkout), and never where the
    system refused a file outside it: a new folder would meet the same refusal."""
    root = os.path.normpath(root)
    rows = [r for r in L._registry(L._claude_dir(), True) or [] if os.path.normpath(r[0]) == root]
    whose, lost = "of " + rows[0][1] if rows else "in " + root, lost_code(root, e)
    said = "pitboard: the code {} stops at its import ({}); nothing run\n".format(whose, type(e).__name__)
    if lost and not isinstance(e, OSError):            # P396: a file that is not there is named
        said = "pitboard: the code {} is not whole: {}; {}\n".format(
            whose, code_fault(root, lost, "its", "it"),
            "this command did not finish" if getattr(e, "begun", False) else "nothing run")
    if isinstance(e, OSError) and e.filename:
        return said + f"  the system refused {e.filename}; put that right, then run the command again\n"
    if not rows:
        return said + "  to put it right, update Pit Board or install it again\n"
    where = " in " + rows[0][3] if rows[0][2] in ("local", "project") and isinstance(rows[0][3], str) else ""
    return said + (f"  to put it back, take away the folder {root} (that folder only), then run{where}:\n"
                   f"    claude plugin list\n  {SEEN}\n")


def unread_home_step(home, e):
    """P325: Pit Board's home could not be read: nothing was removed, why, and the one next step, whole."""
    look = (f'open that folder in File Explorer, or run dir "{home}"' if os.name == "nt"
            else f'open that folder, or run ls "{home}"')
    return (f"Nothing was removed. {home} could not be read ({_err_words(e)}). Next: {look}; once it opens, run the same "
            "uninstall command again.\n")


def file_gone(root, lost, nothing=False):
    """P396: the one line for the person in a session. Claude Code shows about 150 characters of a failed hook's line
    (P416), so the cause and the step stand first, by the road that needs no path, and the folder last."""
    said = code_fault(root, lost, "its", "it") if nothing else code_fault(root, lost)
    return "{}{}. Next step: {}uninstall the plugin and install it again. The folder: {}".format(
        "Pit Board recorded nothing: " if nothing else "", said,
        "let your account read it, or " if "cannot read" in said else "", os.path.normpath(root))


_PICK = r"A[1-9][0-9]*[\s,]+[0-9]{1,2}"                 # P91: an ask's ID, then the number of one of its options
PICKS = re.compile(r"\s*{0}(?:[\s,]+{0})*\s*[.!]?\s*".replace("{0}", _PICK), re.I)
ANSWER = re.compile(r"\s*(?:(?:ok|yes|approve|approved)\s+(?:all|{0})\s*[.!]?|(?:no|decline|declined)\s+{0}\s*[.!]?|"
                    r"pb(?=\s)(?:[\s,]+ok[\s,]+all|(?=[\s,]+\w)(?:[\s,]+{2})*(?:[\s,]+(?:ok|no)[\s,]+{1})*)[\s,]*)\s*"
                    .replace("{0}", r"A\d+(?:[\s,]+A\d+)*").replace("{1}", r"A[1-9]\d*(?:[\s,]+A[1-9]\d*)*")
                    .replace("{2}", _PICK), re.I)
FAULT = {                                                   # P417: how far a typed answer came, and the step
    "nothing": "Pit Board recorded nothing: it met an error ({}). Next step: type the answer once more; if this comes "
               "again, give it to your agent in other words.",
    "recorded": "Pit Board recorded your answer but could not tell your agent ({}). Next step: tell your agent that "
                "the board holds it.",
    "not known": "It is not known whether Pit Board recorded your answer ({}). Next step: type the answer once more."}


def picks(text):
    """P91: a whole message that takes options by their numbers (`A3 2`; `A3 2, A4 1`), as [(ID, number)], each once;
    [] for any other text. The one reader of that form: hooks.py's, and is_answer's."""
    words = re.findall(r"[0-9A-Za-z]+", text) if PICKS.fullmatch(text) else []
    return list(dict.fromkeys((i.upper(), int(n)) for i, n in zip(words[::2], words[1::2])))


def is_answer(raw):
    """P417: whether a prompt hook's input holds an answer typed for an ask, as hooks.py reads one. Here too, for a
    fault that leaves hooks.py out of reach."""
    try:
        got = json.loads(raw)
        return isinstance(got, dict) and isinstance(got.get("prompt"), str) and bool(
            ANSWER.fullmatch(got["prompt"]) or picks(got["prompt"]))
    except (TypeError, ValueError, RecursionError):
        return False


def _handed(seconds=3):
    """P417: what the hook was handed, where no other code has read it. P353: an input left open is not waited for."""
    import threading
    parts = []

    def read():
        try:
            for part in iter(lambda: os.read(0, 65536), b""):
                parts.append(part)
        except OSError:
            pass
    t = threading.Thread(target=read, daemon=True)
    t.start()
    t.join(seconds)
    return b"".join(parts).decode("utf-8-sig", "replace")


def _answer_lost(argv, e):
    """P417: the exit code of a hook that met `e`: 1 and one line for a typed answer, else 0 and nothing."""
    if argv[1:2] != ["user-prompt-submit"] or not is_answer(e.raw if hasattr(e, "raw") else _handed()):
        return 0
    sys.stderr.write(FAULT[getattr(e, "at", "nothing")].format(type(e).__name__) + "\n")
    return 1


def _hook_lost(L, argv, root, lost, at="nothing"):
    """P396, P417: a hook whose version folder misses a file it needs or has it damaged: its log line, and for the two
    whose work a person would miss, the start's and the prompt's, one line on standard error with exit 1, which Claude
    Code shows them."""
    hook = argv[1] if len(argv) > 1 else "hook"
    _nowhere_log(L, hook, "Pit Board {} is not whole: {}; nothing run".format(
        os.path.basename(os.path.normpath(root)), code_fault(root, lost, "its", "it")))
    if hook not in ("session-start", "user-prompt-submit"):
        return 0
    if at != "nothing":                                # P417: the answer came further than that
        sys.stderr.write(FAULT[at].format(code_fault(root, lost, "its", "it")) + "\n")
        return 1
    sys.stderr.write(file_gone(root, lost, nothing=True) + "\n")
    return 1


def nowhere(L, argv, unread, is_hook):
    """The launcher's answer when no folder runs: the exit code, its words written here."""
    if isinstance(unread, tuple) and is_hook:      # P145: a hook ends 0 and says nothing to the session: its log line;
        root, e = unread
        lost = lost_code(root, e) if root else []
        if lost:                                       # but one not there or damaged is said (P396, P417)
            return _hook_lost(L, argv, root, lost, getattr(e, "at", "nothing"))
        ver = "Pit Board " + os.path.basename(os.path.normpath(root or ""))
        _nowhere_log(L, argv[1] if len(argv) > 1 else "hook",
                     "{} met an error ({})".format(ver, type(e).__name__) if getattr(e, "begun", False) else
                     "the launcher could not {} ({}); nothing run".format(
                         "start " + ver if root else "tell which version to run", type(e).__name__))
        return _answer_lost(argv, e)
    if isinstance(unread, tuple) and not unread[0]:     # P145: the choice itself raised: no folder to name
        sys.stderr.write("pitboard: the launcher could not tell which version of Pit Board to run ({}); nothing run\n"
                         "  to see which version is installed, run: claude plugin list\n".format(type(unread[1]).__name__))
        return 1
    if isinstance(unread, tuple):                  # P253: a folder was picked, and its code raised at its import
        sys.stderr.write(raised_said(L, *unread))
        return 1                                   # `status` too, with nothing on stdout: P231's mark
    if unread:                                     # P19: nothing run, and say which read failed
        if is_hook:
            _nowhere_log(L, argv[1] if len(argv) > 1 else "hook", "launcher could not read " + unread + "; nothing run")
            return _answer_lost(argv, OSError())
        if argv[:1] == ["status"]:                 # plan 1.31: an error is never shown as nothing
            sys.stdout.write(_nowhere_step(L, "Pit Board cannot read its files", "version"))
            return 0
        sys.stderr.write("pitboard: could not read {}; nothing run\n".format(unread))
        return 1
    reg = os.path.join(L._claude_dir(), "plugins", "installed_plugins.json")
    rows = L._registry(L._claude_dir(), True)
    removed = os.path.isfile(reg) and rows == []       # read, no key for Pit Board: Claude Code's uninstall
    if is_hook:
        if removed:
            _nowhere_log(L, argv[1] if len(argv) > 1 else "hook", "Pit Board was removed by Claude Code; nothing done")
            return 0
        kept = held(L, rows)                           # P396: without cli.py no folder is picked at all
        if kept and kept[0] == NOT_WHOLE:
            return _hook_lost(L, argv, kept[2], ["pitboard/cli.py"])
        return 0
    lost, kept = L.gone(rows), held(L, rows)
    if argv[:1] == ["status"] and (removed or lost or kept):     # P231 (G10.4): a cause it can name, never the mark
        head = L.REMOVED if removed else L.GONE if lost else kept[0]
        sys.stdout.write(_nowhere_step(L, head, "uninstall" if removed else "version"))   # version: P64's step
        return 0
    if lost:                                           # P64: said as that, with the one next step
        sys.stderr.write("pitboard: Claude Code's plugin list names {} and its folder is gone; nothing run\n"
                         "  to put it back, {}\n".format(*lost))
        return 1
    if kept:                                           # P232: there and not whole, or held back, said as which
        sys.stderr.write(held_said(*kept))
        return 1
    if argv[:1] == ["setup"] and not rows:             # P63: what was found, and the one way in
        sys.stderr.write(NOWHERE_NOT_HERE.format("its plugin list has no Pit Board in it" if removed
                                                 else "it has no plugin list"))
        return 1
    if removed and argv[:1] == ["uninstall"] and "--apply" in argv and hasattr(L, "_off") and L._off(L._home()):
        return 0
    try:                                               # P325: a home that could not be read is never said off, nor
        os.lstat(L._home())                            # not there, nor removed: what is true, and the one next step
    except FileNotFoundError:
        pass
    except OSError as e:
        if removed and argv[:1] == ["uninstall"]:
            sys.stderr.write(unread_home_step(os.path.abspath(L._home()), e))
            return 1
    head = L.REMOVED                                   # P247: never "removed" while Pit Board's folder is there
    if os.path.lexists(L._home()):
        head = ("Claude Code's plugin list has no Pit Board, and Pit Board's files are still in "
                + os.path.abspath(L._home()))
    sys.stderr.write("pitboard: no installed version found\n" + (
        _nowhere_step(L, head, "uninstall", "; what it left is shown by:") + "\n" if removed else ""))
    return 1


if __name__ == "__main__":
    quiet_streams()         # P206: a line into a reader that stopped still ends with its own code
    sys.exit(end_with(main()))
# P417: the last line of leave.py.
