"""Pit Board launcher (plan G21.4): pick the version folder to run, then call its cli.main().

This file must stay tiny and import nothing from Pit Board: the stable copy in
$PITBOARD_HOME/pitboard/launch.py runs alone, and an older copy of it must always be
able to run the newest code. It only picks a folder and calls cli.main(), with one exception
(plan 1.28): `uninstall` runs leave.py beside it, so what stays on the computer can take itself off.

As a program, its first act keeps the named set of the environment (P56); the next is the Python floor check
(G21.15). This file must stay readable by Python 3.6's grammar, so an older interpreter reaches that check instead of
stopping on a syntax error.
"""
import json
import os
import re
import sys
import time
sys.dont_write_bytecode = True    # P37, rule 23: no .pyc in the version folder, which is Claude Code's
PLUGIN = "windstorm-pit-board"
VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(-dev)?$")
FLOOR = (3, 9)          # G21.15: the oldest Python Pit Board runs on; rule 4, the README and CI name the same

# P56 (G21.4): the names of the environment Pit Board keeps; each with what reads it. The launcher's first act drops
# every other name, so nothing else reaches Pit Board's own code or a program it starts.
NAMES = frozenset((
    # read by name in Pit Board's code: the settings the README names, its own marks, and what Claude Code and the
    # terminal give (tests/test_g2_settings.py finds each of these)
    "PITBOARD_HOME", "PITBOARD_LANE", "PITBOARD_MACHINE", "PITBOARD_SELF_UPDATE", "PITBOARD_TZ",
    "PITBOARD_LAUNCH_HOME", "PITBOARD_LAUNCH_NS", "PITBOARD_LAUNCH_STEP", "PITBOARD_LAUNCH_UNREAD",
    "PITBOARD_WRAPPER_NAME", "PITBOARD_WRAPPER_SID", "PITBOARD_WORDS_WHOLE", "WINDSTORM_HOME",
    "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "CLAUDE_ENV_FILE", "CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_GIT_BASH_PATH",
    "CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY", "COLUMNS", "KITTY_WINDOW_ID", "NO_COLOR", "TERM_PROGRAM", "TMUX_PANE", "TZ",
    "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_PID",   # P201: a session with no person in it
    # read with no name in the code
    "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",     # os.path.expanduser; on Windows (P192) the last three, never HOME
    "PATH", "PATHEXT", "SYSTEMROOT",    # programs started (tmux, ps, lsof, python3); Windows (P192): shutil.which, Winsock
    "LANG", "LC_ALL", "LC_CTYPE",       # the text encoding of a Python started, and of ps and lsof
    "TMPDIR", "TERM",                   # the programs started (tmux, ps)
    "TMUX",                             # tmux reaches the pane's server, on whatever socket, only through it
    "PYTHONTZPATH",                     # zoneinfo reads it when it is imported, -I or not (the time zone)
))
HANDED = None   # P56: the environment as it was handed over, handed to `claude plugin`, else only read (leave.person_env)


def keep_named():
    """P56: the launcher's first act as a program (bin/pitboard, the hooks, the status line), before any of Pit Board's
    own modules is imported and before any program is started; G21.15's floor check comes next. Keep aside the
    environment as it was handed over, then drop every name not in NAMES. A name kept stays exactly as it is, set to
    nothing included. Nothing of what is kept aside is printed or logged."""
    global HANDED
    HANDED = dict(os.environ)
    for name in [n for n in os.environ if n not in NAMES]:
        del os.environ[name]
    if os.name == "nt":     # P294: no program started is looked for in the current folder (Windows, cmd, Python 3.12+)
        os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"


def _found():
    return tuple(sys.version_info[:3])


def floor_refusal(argv):
    """G21.15: None when this Python is new enough. Otherwise (exit code, stdout text, stderr text), so the caller
    stops before it reads or writes anything. 3.8 is refused: no zoneinfo, so it showed wrong times with no error."""
    found = _found()
    if found[:2] >= FLOOR:
        return None
    want, got = "{}.{}".format(*FLOOR), ".".join(str(n) for n in found)
    cmd = argv[0] if argv else ""
    if cmd == "status":                                   # G10.4's one exception: a short true line
        return 0, "Pit Board needs Python {} or newer, found {}".format(want, got), ""
    line = "Pit Board needs Python {} or newer; found {} at {}\n".format(want, got, sys.executable or "python")
    if cmd == "hook":                                     # a hook never breaks the session (rule 6)
        return 0, "", line
    name = "python" if sys.platform == "win32" else "python3"     # P184: on Windows "python3" is the Store's alias
    return 10, "", line + "pitboard: install Python {} or newer, or put one first on PATH as {}\n".format(want, name)


def floor_stop(refusal, stdout=None, stderr=None):
    code, out, err = refusal
    (stdout or sys.stdout).write(out)
    (stderr or sys.stderr).write(err)
    return code


def _home():
    return os.environ.get("PITBOARD_HOME") or os.path.join(os.path.expanduser("~"), ".pitboard")


def _claude_dir():
    return os.path.join(os.path.expanduser("~"), ".claude")


STOPPED_PART_WAY = 13   # P129 (G6.3): uninstall stopped part way, after it began; a second run is safe
UNREAD = []             # P19 (plan 1.29): the reads the last choose() could not make, as (path, error name)
REMOVED, GONE = "Pit Board was removed by Claude Code", "Pit Board's installed folder is gone"    # GONE: P231 (P64)


def _read(path):
    """Three answers (P19): the lines (yes), [] when the file is missing (no), None when it could not be read."""
    try:
        with open(path, encoding="utf-8-sig") as f:        # P302: a byte order mark a person's editor put first
            return [ln.strip() for ln in f if ln.strip()]
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError) as e:
        UNREAD.append((path, type(e).__name__))
        return None


def _orphaned(folder):
    return os.path.exists(os.path.join(folder, ".orphaned_at"))


def _self_update(home):
    env = os.environ.get("PITBOARD_SELF_UPDATE")
    if env in ("0", "1"):
        return env == "1"
    lines = _read(os.path.join(home, "config.json"))   # P326: could not be read: None, and noted in UNREAD
    try:
        return None if lines is None else json.loads("\n".join(lines or ["{}"])).get("self_update", True) is not False
    except (ValueError, AttributeError):               # read, and not as setup writes it: P107 says so
        return True


def _runnable(root, unseen=None):
    """Three answers (P23): yes; no (its code is not there); could not be looked at: no, with the folder added to
    `unseen` and a note in UNREAD by its version, never its path (P68); P108's note for that folder stands for it."""
    if not root:
        return False
    path = os.path.join(root, "pitboard", "cli.py")
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as e:
        v, why = os.path.basename(os.path.normpath(root)), type(e).__name__
        if ("Claude Code's plugin cache", why) not in UNREAD:
            UNREAD.append(("Pit Board {} in Claude Code's plugin cache".format(v) if _vkey(v) else "Pit Board's own code", why))
        (unseen if unseen is not None else []).append(root)
        return False
    return os.path.isfile(path)


def _vkey(v):
    m = VERSION.match(v or "")                 # P341: X.Y.Z-dev sorts after every release before X.Y.Z, and before X.Y.Z
    return None if not m else (int(m[1]), int(m[2]), int(m[3]) - 1, 1) if m[4] else tuple(map(int, m.groups()[:3]))


def _registry(claude_dir, full=False):
    """installed_plugins.json entries for Pit Board, the user-scope install first: [(path, version)], with full also
    scope and projectPath. Three answers (P19): [] when the registry is missing or has no key for Pit Board, None
    when it cannot be opened, decoded, is not an object of plugins, or (P64) its key names no folder."""
    path = os.path.join(claude_dir, "plugins", "installed_plugins.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        UNREAD.append((path, type(e).__name__))
        return None
    plugins = data.get("plugins", {}) if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        UNREAD.append((path, "not a JSON object with plugins"))
        return None
    rows, keyed = [], False
    for name, entries in plugins.items():
        if name.split("@", 1)[0] != PLUGIN:
            continue
        keyed = True
        for e in entries if isinstance(entries, list) else []:
            if isinstance(e, dict) and isinstance(e.get("installPath"), str):
                rows.append((e.get("scope") != "user", e["installPath"], str(e.get("version") or ""),
                             e.get("scope"), e.get("projectPath")))
    if keyed and not rows:      # P64: Claude Code's own uninstall takes the key off, so this is "could not be read"
        UNREAD.append((path, "its key for Pit Board names no folder"))
        return None
    rows.sort(key=lambda r: r[0])
    return [r[1:] if full else r[1:3] for r in rows]


def gone(rows):
    """P64: (version, the one next step) when the newest version the list's full rows name has no folder. The step
    was seen to put it back and to change nothing else; for a local or project install only in the project's folder."""
    named = [r for r in rows or [] if _vkey(r[1])]
    top = max(named, key=lambda r: _vkey(r[1])) if named else None          # of equal versions, the user row
    if top is None or os.path.isdir(top[0]):
        return None
    where = " in " + top[3] if top[2] in ("local", "project") and isinstance(top[3], str) else ""
    return top[1], f"run{where}:\n    claude plugin list"                   # the command alone on its own line


def _cached(claude_dir, pin=None):
    """Version folders in the plugin cache: {version: folder}, skipping orphaned ones, but never the pinned one (P344)."""
    out = {}
    cache = os.path.join(claude_dir, "plugins", "cache")
    for m in _ls(cache):
        base = os.path.join(cache, m, PLUGIN)
        for v in _ls(base):
            if _vkey(v) and (not _orphaned(os.path.join(base, v)) or v == pin and v not in out):
                out[v] = out[v] if v in out and not _orphaned(out[v]) else os.path.join(base, v)
    return out


def _ls(folder):
    """P108: a folder of Claude Code's plugin cache: [] when not there; not read is said, never by its path (P68)."""
    try:
        return os.listdir(folder)
    except OSError as e:
        if not isinstance(e, (FileNotFoundError, NotADirectoryError)):
            UNREAD.append(("Claude Code's plugin cache", type(e).__name__))
        return []


def choose(home=None, claude_dir=None, own_root=None, skip_pin=False):
    """G21.4: (folder, step) for the version to run, or (None, 7); the steps are _choose's. P23: when a version folder
    on the way could not be looked at, no other version starts on this pass: the launcher's own folder, or nothing."""
    unseen = []
    got = _choose(home, claude_dir, own_root, skip_pin, unseen)
    if unseen:
        return (own_root, 5) if _runnable(own_root) and not _orphaned(own_root) else (None, 7)
    return got


def _choose(home, claude_dir, own_root, skip_pin, unseen):
    """G21.4: (folder, step) for the version to run, or (None, 7).

    A version in update/bad-versions is never picked (G21.10), except by step 2 as the operator set it:
    with self_update off the operator's own install runs whatever its version (G21.12).
    skip_pin (for `self-update`, plan 1.18): start at step 2, so a pin to a version without
    self-update can still be released."""
    home = home or _home()
    claude_dir = claude_dir or _claude_dir()
    upd = os.path.join(home, "update")
    del UNREAD[:]
    good, bad, pins = (_read(os.path.join(upd, n)) for n in ("good-versions", "bad-versions", "pin"))
    rows = _registry(claude_dir, True)
    installed = [r[:2] for r in rows or []]
    if UNREAD:      # P19: could not be read is not "none": do not move to another version on this pass
        if _runnable(own_root) and not _orphaned(own_root):
            return own_root, 5
        return None, 7
    good, bad, pin = set(good), set(bad), (pins or [None])[0]
    cached = _cached(claude_dir, None if skip_pin else pin)
    for path, _ in installed:                          # P108: the folder the list names, there and not read
        _ls(path)

    if pin and not skip_pin and pin not in bad and _runnable(cached.get(pin), unseen):      # 1
        return cached[pin], 1
    moves = _self_update(home)      # P326: None, config.json could not be read: the own folder, else the one the list
    if moves is None and _runnable(own_root) and not _orphaned(own_root):   # names (P107: no ask is lost); no other
        return own_root, 5
    for path, v in installed if not moves else []:                                  # 2
        if _runnable(path, unseen) and (moves is False or v not in bad):
            return path, 2
    if moves is None:
        return None, 7
    for path, v in installed:                                                       # 3
        if v in good and v not in bad and _runnable(path, unseen):
            return path, 3
    for v in sorted(cached, key=_vkey, reverse=True):                               # 4
        if v in good and v not in bad and _runnable(cached[v], unseen):
            return cached[v], 4
    def at(p):                      # P344: Claude Code's list says it, not the mark: own folder, the account's, a project's
        return [os.path.normcase(x) for x in (os.path.realpath(os.path.dirname(p)), os.path.basename(p))]
    here = at(own_root) if own_root else [None, None]
    for r in sorted(rows, key=lambda r: (at(r[0]) != here, r[2] != "user", [-n for n in _vkey(r[1]) or (-1,)])):
        if at(r[0])[0] == here[0] and not bad & {r[1], os.path.basename(r[0])} and _runnable(r[0], unseen):
            return (own_root, 5) if at(r[0]) == here else (r[0], 6)
    if _runnable(own_root) and os.path.basename(own_root) not in bad and not _orphaned(own_root):   # 5
        return own_root, 5
    for path, v in sorted(installed, key=lambda r: _vkey(r[1]) or (-1,), reverse=True):  # 6
        if v not in bad and _runnable(path, unseen):        # the highest version, never the first entry (P8)
            return path, 6
    return None, 7


def _leave_path(beside=False):
    """leave.py beside this file, or the home's when this folder is orphaned (G18.3 point 9); P63: beside, for setup."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(_home(), "pitboard", "leave.py") if not beside and _orphaned(os.path.dirname(here)) else \
        os.path.join(here, "leave.py")


def _leave(argv, name="main"):
    """G18.3 point 9: run leave.py beside this file (the home's, if this folder is orphaned); None if there is none."""
    path = _leave_path()
    try:
        with open(path, encoding="utf-8") as f:
            code = compile(f.read(), path, "exec")
    except OSError:                                    # P247: not there, or not read: _nowhere says which, never
        return None                                    # a traceback
    except (SyntaxError, ValueError):                  # P129: damaged, so nothing of it ran: as not there
        return None
    ns = {"__name__": "pitboard_leave", "__file__": path}
    try:                                               # P129: its top level defines and changes nothing: one that
        exec(code, ns)                                 # fails there, or has no such function, is as not there
        run = ns[name]
    except Exception:  # noqa: BLE001 - a damaged copy, before it began
        return None
    try:
        return run(list(argv[1:])) if name == "main" else run(*argv)    # P200: another, with argv as its arguments
    except Exception as e:  # noqa: BLE001 - P129: after it began, one line and the step, never a second leave
        sys.stderr.write("pitboard: uninstall stopped part way: Pit Board's copy of its uninstall failed as it ran: "
                         "{} ({})\n{}\n".format(_tilde(path), type(e).__name__, _own_uninstall(argv)))
        return STOPPED_PART_WAY


def _tilde(path):
    p, u = os.path.abspath(path), os.path.expanduser("~")
    return "~" + p[len(u):] if p.startswith(u + os.sep) else p


def _own_uninstall(argv):
    """P129: the installed version's own uninstall by its full path, from Claude Code's plugin list (three answers);
    never a guessed path, never the copy that failed. Words as sh reads them back (shlex's rule; no import, G21.4)."""
    del UNREAD[:]
    rows, nt = _registry(_claude_dir()), os.name == "nt"
    if rows is None:
        where, why = (UNREAD or [(os.path.join(_claude_dir(), "plugins", "installed_plugins.json"), "?")])[-1]
        return ("Claude Code's plugin list could not be read: {} ({}), so the installed version's own uninstall cannot "
                "be named. Put that right, then run the installed version's own uninstall.".format(_tilde(where), why))
    for folder, _ in rows:
        run = [sys.executable, "-I", os.path.join(folder, "pitboard", "launch.py")] if nt else \
            [os.path.join(folder, "bin", "pitboard")]
        if os.path.isfile(run[-1]):
            return "A second run is safe: run the installed version's own uninstall:\n  " + " ".join(
                ('"{}"'.format(a) if " " in a else a) if nt else a if re.match(r"^[\w@%+=:,./-]+$", a) else
                "'" + a.replace("'", "'\"'\"'") + "'" for a in run + list(argv))
    return "Claude Code's plugin list names no installed copy of Pit Board: install it as its README says, then uninstall."

def _nowhere(argv, unread, is_hook):
    """P232: no folder runs. Each cause's words are in leave.py, loaded only on rare roads; where it cannot be loaded,
    one fixed line with the true step for its place, the home's copy or a plugin folder: never a crash, never nothing."""
    path = _leave_path(argv[:1] == ["setup"])
    try:
        with open(path, encoding="utf-8") as f:
            code = compile(f.read(), path, "exec")
        ns = {"__name__": "pitboard_leave", "__file__": path}
        exec(code, ns)
        words = ns["nowhere"]                          # KeyError: an older leave.py, without the words
    except Exception as e:  # noqa: BLE001 - P417: damaged in whatever way
        folder = os.path.dirname(os.path.dirname(path))
        try:
            own = os.path.realpath(folder) == os.path.realpath(_home())
        except (OSError, ValueError):                  # P310: a real path that cannot be read: not known, never
            own = None                                 # judged by the text; the fixed line names no folder to take away
        if own is True and isinstance(e, OSError) and not os.path.isfile(os.path.join(folder, "pitboard", "launch.py")):
            reg = os.path.join(_claude_dir(), "plugins", "installed_plugins.json")   # no copy in the home at all: the
            removed = os.path.isfile(reg) and _registry(_claude_dir(), True) == []   # bare line, never "not whole"
            if is_hook:
                return 0
            if argv[:1] == ["status"] and removed:
                sys.stdout.write(REMOVED)
                return 0
            if removed and argv[:1] == ["uninstall"] and "--apply" in argv and _off(folder):
                return 0                               # P263: already off, said so
            if removed and os.path.lexists(folder):   # P247: never "removed" while the folder is there
                sys.stderr.write(left_words(folder))
                return 1
            sys.stderr.write("pitboard: no installed version found\n" + (REMOVED + "\n" if removed else ""))
            return 1
        first = ("take away {}, then ".format(path) if isinstance(e, OSError) and not isinstance(e, FileNotFoundError)
                 else "") if own is True else "take away the folder {} (that folder only), then ".format(folder) \
            if own is False else ""
        said = "Pit Board's {} {} is not whole ({} could not be loaded: {}); nothing run · to put it back, {}run: claude " \
               "plugin list{}".format("copy in" if own else "folder", folder, path, type(e).__name__, first, (
                   ", then start a new Claude Code session: its hooks write the copy again") if own else "")
        if is_hook:                                    # its log line, best effort (never nothing)
            try:
                with open(os.path.join(_home(), "logs", "pitboard.log"), "a", encoding="utf-8") as f:
                    f.write("{} {} - {}\n".format(time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                                                   argv[1] if len(argv) > 1 else "hook", said))
            except OSError:
                pass
            if own or argv[1:2] not in (["session-start"], ["user-prompt-submit"]):
                return 0
            sys.stderr.write("Pit Board recorded nothing: its pitboard/leave.py could not be loaded ({}). Next step: uninstall "
                             "the plugin and install it again. The folder: {}\n".format(type(e).__name__, folder))
            return 1                                   # P396: on the person's screen, as leave.py's own line
        if argv[:1] == ["status"]:
            sys.stdout.write(said)
            return 0
        sys.stderr.write("pitboard: " + said + "\n")
        return 1
    return words(sys.modules[__name__], argv, unread, is_hook)


# P247 (G18.3): what Pit Board writes in its home that is its own to go: leave.py's TOOL names (and its temporary
# .refresh-*), one level into its folders by leave.py's OWN_NAMES, and a page only where it begins with PAGE_MARK.
# Copied here because this road runs where no leave.py can be loaded; change one, change both (a test holds them the
# same). The person's (lanes, lanes.json, logs, the setup record), a link and any other name are never Pit Board's.
_S = r"(\.prev|\.bak-[0-9-]+|\.tmp|\.[0-9]+\.tmp)?"
OWN_TOP = re.compile(r"(bin|pitboard|state|update|views|statusline\.(sh|py|cmd)|config\.json)" + _S + r"|\.refresh-.+")
OWN_IN = {
    "bin": re.compile(r"pitboard" + _S),
    "pitboard": re.compile(r"(launch\.py|leave\.py|copied-from|__pycache__)" + _S),
    "state": re.compile(r"[a-z0-9][a-z0-9-]*\.(json|activity|wake|page-told|reminded|seg)" + _S + r"|permission-open"),
    "update": re.compile(r"(last-check\.json|good-versions|bad-versions|pin|minute|last-seen-version|generation-shown)"
                         + _S),
    "pitboard/__pycache__": re.compile(r"[A-Za-z0-9_.-]+\.pyc"),
    "update/generation-shown": re.compile(r"[A-Za-z0-9_.-]+"),
    "views": re.compile(r"[A-Za-z0-9_.-]+"),
}
LOCK = re.compile(r"[a-z0-9][a-z0-9-]*\.lock")      # lanes/ of these alone, or an empty lanes/ or logs/: Pit Board's
PAGE_MARK = '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="generator" content="Windstorm Pit Board">'


def _link(path):
    """P326: as leave.py's link_entry: a symbolic link, or on Windows a name surrogate (a junction); OSError: not read."""
    st = os.lstat(path)
    return st.st_mode & 0o170000 == 0o120000 or bool(getattr(st, "st_reparse_tag", 0) & 0x20000000)


def _all_own(path, rel):
    """P247: every entry of this folder of the home is one Pit Board writes, read one by one (OSError: not read)."""
    for n in sorted(os.listdir(path)):
        q, r = os.path.join(path, n), rel + "/" + n
        if rel not in OWN_IN or not OWN_IN[rel].fullmatch(n) or _link(q):
            return False
        if os.path.isdir(q):
            if r not in OWN_IN or not _all_own(q, r):
                return False
        elif rel == "views":
            with open(q, "rb") as f:
                if f.read(len(PAGE_MARK.encode("utf-8"))) != PAGE_MARK.encode("utf-8"):
                    return False
    return True


def _not_own(home):
    """P247: the names at the top of the home that are not Pit Board's own to go (empty: all are). OSError: unread."""
    out = []
    for n in sorted(os.listdir(home)):
        p, q = os.path.join(home, n), (lambda e: os.path.join(home, n, e))
        if n in ("lanes", "logs") and os.path.isdir(p) and not _link(p) and all(n == "lanes" and LOCK.fullmatch(
                e) and os.path.isfile(q(e)) and not _link(q(e)) for e in os.listdir(p)):   # as leave.py: P43, P46, P110
            continue
        if not OWN_TOP.fullmatch(n) or _link(p) or (os.path.isdir(p) and not _all_own(p, n)):
            out.append(n)
    return out


def _noted(home):
    """P247: what setup's record notes it changed (settings files, folders); None: no record. ValueError, TypeError,
    KeyError, AttributeError or OSError: not read as setup writes it (never taken for "nothing noted")."""
    p = os.path.join(home, "setup-record.json")
    if not os.path.lexists(p):
        return None
    with open(p, encoding="utf-8") as f:
        rec = json.load(f)
    out = [e["path"] for e in rec.get("files") or []] + list(rec.get("folders") or [])
    if _link(p) or not all(isinstance(x, str) for x in out):
        raise ValueError("not as setup writes it")
    return out


def _delete_lines(home):
    """P247: the person's own line to delete the folder, its absolute path quoted, in each shell's form."""
    if os.name != "nt":
        return "    rm -r -- '{}'".format(home.replace("'", "'\\''"))
    ps = "    Remove-Item -LiteralPath '{}' -Recurse -Force".format(home.replace("'", "''"))
    bash = "    rm -r -- '{}'".format(home.replace("\\", "/").replace("'", "'\\''"))
    if "%" in home:                                    # Command Prompt would change it: no line for it, said
        return "In PowerShell:\n{}\nIn Git Bash:\n{}\n(no Command Prompt line: the path holds a %, which Command " \
               "Prompt would change)".format(ps, bash)
    return "In PowerShell:\n{}\nIn Command Prompt:\n    rmdir /s /q \"{}\"\nIn Git Bash:\n{}".format(ps, home, bash)


def left_words(home):
    """P247: Claude Code's list has no Pit Board, no copy of Pit Board can run, and its home folder is still there.
    Never said as removed. Three answers: all of it Pit Board's own (the person's line to delete it: Pit Board never
    deletes it itself); some of it the person's or not known (named, and no line); not read (said, and no line)."""
    home = os.path.abspath(home)
    head = ("pitboard: no installed version found\nClaude Code's plugin list has no Pit Board, and Pit Board's files "
            "are still in {}".format(home))
    try:
        other = [n for n in _not_own(home) if n != "setup-record.json"]     # setup's record is Pit Board's (P48)
    except OSError as e:
        return ("{}, which could not be read ({}): what it holds is not known, so no line to delete it is handed. "
                "Nothing of Pit Board is left to take its files off.\n".format(head, type(e).__name__))
    try:
        noted = _noted(home)
        rec = "" if noted is None else " Setup's record there notes no setting Pit Board changed." if not noted else (
            " Setup's record there (setup-record.json) notes what Pit Board changed: {}. Nothing of Pit Board is left "
            "to put it back, and the record is the only note of how it was, so no line to delete the folder is handed."
            " To have it put back, install Pit Board again in Claude Code, then run the same uninstall command again."
            .format(", ".join(noted)))                    # no claude line: this road has found no claude (P235)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
        noted, rec = True, (" Setup's record there (setup-record.json) could not be read ({}): whether it notes a "
                            "setting Pit Board changed is not known, so no line to delete the folder is handed."
                            .format(type(e).__name__))
    if other:
        return ("{}, with what is not Pit Board's own: {}. Nothing of Pit Board is left to take its own files off, "
                "and Pit Board deletes nothing there: look inside, and keep or delete what is yours.{}\n"
                .format(head, ", ".join(other), rec))
    if noted:
        return head + "." + rec + "\n"
    return ("{}.{} Nothing of Pit Board is left to take them off, and Pit Board does not delete them itself. None of "
            "them is yours (no asks, no log), so you can delete the folder:\n{}\n".format(head, rec, _delete_lines(home)))


def _off(home):
    """P263: Pit Board's home is not there, or holds only the person's names and no setup record: Pit Board is already
    off, said first, then what is left, as the person's (True: exit 0). Anything of its own, or not read: False."""
    try:
        try:
            os.lstat(home)                             # P325: only a home that is not there is not there; one that
        except FileNotFoundError:                      # could not be read is never said off (OSError below: False)
            left = None
        else:
            left = os.listdir(home)
        if left is not None and (not left or sorted(left) != _not_own(home) or "setup-record.json" in left):
            return False
    except OSError:
        return False
    say = ("What is left in {} is yours: {}. Pit Board deletes nothing there: look inside, and keep or delete what is "
           "yours.\n" if left else "Pit Board's home folder {} is not there.\n")
    sys.stdout.write("Pit Board is already off this computer.\n" + say.format(os.path.abspath(home),
                                                                             ", ".join(sorted(left or []))))
    return True


def _seat(own, argv):
    """P134: a home's own copy acts for the home it sits in when PITBOARD_HOME is not set. A home's copy has
    `copied-from` beside it (setup and the refresh write it); the plugin's own folder and a clone have none, and go on
    as before, on the default home. None: go on. A marker that is there and could not be looked at stops the call."""
    mark = os.path.join(own, "pitboard", "copied-from")
    if os.environ.get("PITBOARD_HOME"):                # the variable, when set, wins
        return None
    try:
        os.stat(mark)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as e:
        if argv[:1] == ["hook"]:                       # a hook never breaks the session
            return 0
        if argv[:1] == ["status"]:                     # an error is never shown as nothing
            sys.stdout.write("Pit Board cannot read its files")
            return 0
        sys.stderr.write("pitboard: could not read {} ({}); nothing run\n".format(mark, type(e).__name__))
        return 1
    try:                                               # P310: whether it is the default home cannot be told: the
        other = os.path.realpath(own) != os.path.realpath(_home())    # copy acts for the home it sits in, right
    except (OSError, ValueError):                                     # whichever it is
        other = True
    if other:
        os.environ["PITBOARD_HOME"] = os.environ["PITBOARD_LAUNCH_HOME"] = own    # the mark: not the person's setting
    return None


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


def load(root, hook=False):
    """P234, P252: the code of the folder choose() picked, imported as the launcher runs it: its cli module, or None
    (noted in UNREAD) when a file of it could not be read at its import. Other faults go up, a hook's all (P417)."""
    sys.path.insert(0, root)
    for name in [n for n in sys.modules if n == "pitboard" or n.startswith("pitboard.")]:
        del sys.modules[name]
    try:
        from pitboard import cli
        return cli
    except OSError as e:
        if hook or not os.path.normcase(str(e.filename)).startswith(os.path.normcase(os.path.join(root, ''))):
            raise
        UNREAD.append(("Pit Board {} in Claude Code's plugin cache".format(os.path.basename(root)), type(e).__name__))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    os.umask(os.umask(0) | 0o022)                      # rule 28: no group or other write in a mode it makes
    refusal = floor_refusal(argv)                      # G21.15: main's first act, before anything is read or written
    if refusal:
        return floor_stop(refusal)
    _utf8_streams()                                    # P195: before anything else is written
    os.environ["PITBOARD_LAUNCH_NS"] = str(time.time_ns())   # P54: before anything is read; the status line's file
    own = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    seat = _seat(own, argv)                            # P134: before the home is read by anything below
    if seat is not None:
        return seat
    if argv[:1] == ["uninstall"]:                      # plan 1.28: the one exception, no orphaned code runs
        code = _leave(argv)
        if code is not None:
            return code
    is_hook = bool(argv) and argv[0] == "hook"
    root = ""
    try:
        root, step = choose(own_root=own, skip_pin=argv[:1] == ["self-update"])
        cli = load(root, is_hook) if root is not None else None  # before anything is said of it; P252: version asks too
    except Exception as e:  # noqa: BLE001 - P253, P145: said in words, never a traceback; a hook's in the log, and it
        return _nowhere(argv, (root, e), is_hook)       # never breaks the session (INV6)
    root = root if cli else None
    unread = "; ".join(dict.fromkeys("{} ({})".format(p, e) for p, e in UNREAD))    # each said once (P108)
    if root is None:                                   # P232: its words load only now, from nowhere.py
        return _nowhere(argv, unread, is_hook)
    os.environ["PITBOARD_LAUNCH_STEP"] = str(step)     # P15: each hook log line names the step that picked it
    os.environ.update(PITBOARD_LAUNCH_UNREAD=unread) if unread else os.environ.pop("PITBOARD_LAUNCH_UNREAD", None)  # P19, never stale
    sys.argv = [sys.argv[0]] + list(argv)
    return cli.main()


if __name__ == "__main__":
    keep_named()            # P56: the launcher's first act as a program; main() called from code changes nothing here
    quiet_streams()         # P206: then a line into a reader that stopped still ends with its own code
    code = end_with(main())
    ENDED = True            # P417: each hook's line looks for this: without it nothing of Pit Board did the work
    sys.exit(code)
# P129: the last line of launch.py. The home's launcher runs this file only when it ends with this line and compiles.
