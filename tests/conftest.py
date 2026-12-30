"""The suite's guard (P51, the family's rule 17, THE GUARD HAS FIVE PARTS). A test never uses the home or the tools
of the account running the suite.

1. Before anything imports the tool, the whole run gets its own temporary home (and its own tmux folder), loses this
   account's lines to its session (XDG_RUNTIME_DIR, DBUS_SESSION_BUS_ADDRESS, TMUX, TMUX_PANE) and Pit Board's own
   settings from the shell that started it; git finds no global or system config there. Every child inherits that.
2. What answers for the account and not for its home (claude, tmux, crontab, systemctl, loginctl, launchctl)
   resolves first to a stand-in that exits loudly; a test brings its own.
3. A hook in the test process counts: an open, listing or change in the real home outside this checkout and
   Python's own libraries; a child handed the real home, or none; one of those programs found outside a temporary
   folder.
4. The count fails the test in its own result, also when the test swallowed the error.
5. A gate test (tests/test_g20_ci.py) plants a test for each kind, sees each one caught, and sees them pass with the
   guard taken out.
The guard has no switch: nothing here reads a setting that takes it out or sends the run to the real home. The gate
test takes the hook out only in its own planted copy of this file, and a test holds that this file reads no such
setting.
Not seen by the hook: a read that only stats a path (no audit event), and what a child does by itself (parts 1 and 2
are for those).

The umask (P116). Before anything imports the tool, the whole run gets the umask the launcher gives every command (022
added to that of the shell that started the run), so a test that calls a command in its own process, past the launcher,
sees the modes a real run makes. A test that leaves the process umask changed fails in its own result, and the umask
is put back for the next one; a fixture that leaves it changed is an error at its test's teardown. The gate test is
tests/test_g20_3_p116_umask.py.

The width and the temp path. A test runs with no COLUMNS of the runner's: a CI step or a terminal that sets it never
widens a test's output (a test that wants a width sets its own). The run's temporary folders sit under a short base
of the suite's own (the temp folder when its path is short, else /tmp, else the temp folder), so a line a test holds
to a width is not cut by a long temp path. A run given --basetemp keeps it, and that base is one of the run's own temp areas for the watch (a stand-in a test
makes in its own folder there is the test's own) and is left out of the file watch, inside the home too (P265); when a test fails and the base is longer than SHORT_BASE characters,
its report says so, since a width-bound line may then be cut by the path alone.

What a run leaves behind (the family's rule 92 (d)). The run's own folder goes when the process that made it ends, also
where this file was imported by a script and no pytest ran. When a run has ended, each temporary file or folder its
process made with tempfile that is still there is named and the run is not green; where the temp folder was empty at
the start (a runner that gave the run one of its own), so is everything in it, whoever made it. The gate test is
tests/test_g20_7_p92d_a_run_leaves_nothing_behind.py.
"""
import atexit
import functools
import os
import re
import shutil
import site
import stat
import subprocess
import sys
import sysconfig
import tempfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_RUN_UMASK = os.umask(0) | 0o022                       # P116: the launcher's first act, for the whole run
os.umask(_RUN_UMASK)
try:
    import pwd
    REAL_HOME = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)
except (ImportError, KeyError):
    REAL_HOME = os.path.realpath(os.path.expanduser("~"))
os.environ.setdefault("PYTHONUSERBASE", site.getuserbase())   # the runner's own pytest stays importable in a child
if os.name != "nt":
    # The computer's list of accounts is read once in a run and kept. `version` and setup ask it for each file of the
    # installed copy that its group may write, so a run asks tens of thousands of times, and on a Linux with systemd
    # about each 1,600th of so many answers in a row takes one second: 43 of the 47 s of one test (2026-12-25).
    pwd.getpwall = functools.lru_cache(maxsize=None)(pwd.getpwall)
_STARTED_IN = os.path.realpath(tempfile.gettempdir())
# On Windows pytest's own capture files, open before this file is read, have names there (tmp and eight signs); on Linux
# and macOS they have none.
_THERE = {n for n in os.listdir(_STARTED_IN) if re.fullmatch("tmp[a-z0-9_]{8}", n) and os.path.isfile(os.path.join(_STARTED_IN, n))}
_OWN_TEMP = set(os.listdir(_STARTED_IN)) <= _THERE      # empty: a runner gave this run a temp folder of its own
_SESSION_TMP = os.path.realpath(tempfile.mkdtemp(prefix="pitboard-tests-"))
_MADE_BY = os.getpid()


def _take_away():
    """The run's own folder goes when the process that made it ends, never when a forked child does."""
    if os.getpid() == _MADE_BY:
        shutil.rmtree(_SESSION_TMP, ignore_errors=True)


atexit.register(_take_away)
os.environ.update(HOME=os.path.join(_SESSION_TMP, "home"), TMUX_TMPDIR=os.path.join(_SESSION_TMP, "tmux"),
                  GIT_CONFIG_NOSYSTEM="1")
for _k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "TMUX", "TMUX_PANE", "PITBOARD_HOME", "PITBOARD_LANE",
           "PITBOARD_MACHINE", "PITBOARD_TZ", "PITBOARD_SELF_UPDATE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PLUGIN_ROOT",
           "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL", "TERM_PROGRAM", "KITTY_WINDOW_ID"):   # P88: the suite's own terminal
    os.environ.pop(_k, None)
if os.name == "nt":      # Windows reads the home from USERPROFILE, not HOME (os.path.expanduser and its own programs)
    os.environ["USERPROFILE"] = os.environ["HOME"]

    # A test names its home as HOME, the way Linux and macOS read it; on Windows the same home is named USERPROFILE
    # too (P192), both where the test sets HOME and in the environment it hands a child. Tests only: Pit Board itself
    # reads USERPROFILE, never HOME, there.
    _mp_setenv, _mp_delenv = pytest.MonkeyPatch.setenv, pytest.MonkeyPatch.delenv

    def _setenv(self, name, value, prepend=None):
        _mp_setenv(self, name, value, prepend)
        if name == "HOME":
            _mp_setenv(self, "USERPROFILE", value, prepend)

    def _delenv(self, name, raising=True):
        _mp_delenv(self, name, raising)
        if name == "HOME":
            _mp_delenv(self, "USERPROFILE", raising=False)

    pytest.MonkeyPatch.setenv, pytest.MonkeyPatch.delenv = _setenv, _delenv
    _popen_init = subprocess.Popen.__init__

    def _popen(self, *a, **kw):
        # A child handed HOME gets the same folder as USERPROFILE, unless the test chose the Windows home itself: a
        # USERPROFILE other than the one this run set, or HOMEDRIVE and HOMEPATH with no USERPROFILE (P192 reads both).
        env = kw.get("env")
        if env is not None and "HOME" in env:
            up = [k for k in env if k.upper() == "USERPROFILE"]
            chosen = (any(env[k] != os.environ["HOME"] for k in up)          # this run keeps USERPROFILE = HOME
                      or (not up and any(k.upper() in ("HOMEDRIVE", "HOMEPATH") for k in env)))
            if not chosen:
                kw["env"] = {k: v for k, v in env.items() if k not in up} | {"USERPROFILE": env["HOME"]}
        env = kw.get("env")                       # P295 (c): a child Python starts with its words handed whole
        if os.name == "nt" and env is not None and "PITBOARD_WORDS_WHOLE" not in env:   # (list2cmdline quotes
            kw["env"] = dict(env, PITBOARD_WORDS_WHOLE="1")                             # them); a test of a shell
        _popen_init(self, *a, **kw)                                                     # sets it to "" itself

    subprocess.Popen.__init__ = _popen
    if os.name == "nt":
        os.environ["PITBOARD_WORDS_WHOLE"] = "1"
os.makedirs(os.environ["HOME"])
os.makedirs(os.environ["TMUX_TMPDIR"])
SHORT_BASE = 32                                       # characters of the base temp path a width-bound test is written for


def _short_root():
    """The temp folder when its real path is short, else /tmp when it can be written, else the temp folder."""
    tmp = os.path.realpath(tempfile.gettempdir())
    if len(tmp) + 13 <= SHORT_BASE or not os.path.isdir("/tmp") or not os.access("/tmp", os.W_OK | os.X_OK):
        return tmp
    return os.path.realpath("/tmp")


_SYSTEM = ("claude", "tmux", "crontab", "systemctl", "loginctl", "launchctl")
_STUBS = os.path.join(_SESSION_TMP, "stubs")
os.makedirs(_STUBS)
for _n in _SYSTEM:
    with open(os.path.join(_STUBS, _n), "w") as _f:
        _f.write(f'#!/bin/sh\necho "rule 17 stub: {_n} $* (a test brings its own {_n})" >&2\nexit 97\n')
    os.chmod(os.path.join(_STUBS, _n), 0o755)
    if os.name == "nt":                                # Windows finds a program only by an extension PATHEXT names
        with open(os.path.join(_STUBS, _n + ".cmd"), "w", newline="") as _f:
            _f.write(f"@echo rule 17 stub: {_n} %* (a test brings its own {_n}) 1>&2\r\n@exit /b 97\r\n")
os.environ["PATH"] = _STUBS + os.pathsep + os.environ.get("PATH", "")
# A child that must find no `claude` is handed NO_CLAUDE_PATH, never /usr/bin:/bin (the family's rule 17, a child's own
# PATH is watched too): the stand-ins for the other programs above, then the system folders' programs linked one by
# one into a folder of this run, leaving out every name above, so no child reaches this machine's own copy of one.
# A name that is a link to one of them is left out by what it resolves to as well as by its name.
_SYSBIN = os.path.join(_SESSION_TMP, "sysbin")
os.makedirs(_SYSBIN)
_REAL_SYSTEM = {os.path.realpath(os.path.join(_d, _n)) for _d in ("/usr/bin", "/bin") for _n in _SYSTEM
                if os.path.lexists(os.path.join(_d, _n))}
for _d in ("/usr/bin", "/bin"):
    for _n in (sorted(os.listdir(_d)) if os.path.isdir(_d) else []):
        _r = os.path.realpath(os.path.join(_d, _n))
        if (_n not in _SYSTEM and _r not in _REAL_SYSTEM and os.path.basename(_r) not in _SYSTEM
                and not os.path.lexists(os.path.join(_SYSBIN, _n))):
            os.symlink(os.path.join(_d, _n), os.path.join(_SYSBIN, _n))
_NOCLAUDE = os.path.join(_SESSION_TMP, "stubs-no-claude")
os.makedirs(_NOCLAUDE)
for _n in _SYSTEM[1:]:
    try:
        os.symlink(os.path.join(_STUBS, _n), os.path.join(_NOCLAUDE, _n))
    except OSError:
        # A standard Windows account may make no link (no Developer Mode, no SeCreateSymbolicLinkPrivilege: WinError
        # 1314, a stock Windows 10 seat, 2026-12-15): a copy of the stand-in is the same stand-in.
        if os.name != "nt":
            raise
        shutil.copy2(os.path.join(_STUBS, _n), os.path.join(_NOCLAUDE, _n))
NO_CLAUDE_PATH = _NOCLAUDE + os.pathsep + _SYSBIN
# A line the README hands for Linux and macOS starts python3, and tests run it in Git Bash on Windows too. GitHub's
# runner lays a python3.exe beside python.exe; a Python from python.org or NuGet has none. There, with_python() also
# hands this run's own python3: a sh script (Git Bash runs it by its first line) that starts the running Python.
_PY3 = None
if os.name == "nt" and not os.path.exists(os.path.join(os.path.dirname(sys.executable), "python3.exe")):
    _PY3 = os.path.join(_SESSION_TMP, "python3-of-this-run")
    os.makedirs(_PY3)
    with open(os.path.join(_PY3, "python3"), "w", newline="\n") as _f:
        _f.write('#!/bin/sh\nexec "%s" "$@"\n' % sys.executable.replace("\\", "/"))
# A link a test makes for its own world is made here. A Windows account with no right to make a link (no Developer
# Mode, not an administrator: WinError 1314, an ordinary person's Windows, seen on a stock Windows 10 seat 2026-12-15)
# cannot make that world: the test is skipped by name, never passed. Every other error is raised. What the product
# does with a link a person already has stays tested where links can be made (Linux, macOS, CI's Windows).
NO_LINK_HERE = "this account may not make a link here"
LINK_NOT_FOLLOWED = "Windows does not follow a link this account made here"


def make_link(to, at, target_is_directory=False):
    """os.symlink(to, at), or a skip by name: NO_LINK_HERE where Windows refuses this account a link (WinError 1314),
    LINK_NOT_FOLLOWED where it makes one and then follows none this account made (WinError 448: over ssh, Windows 11)."""
    try:
        os.symlink(to, at, target_is_directory=target_is_directory)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:
            pytest.skip(f"{NO_LINK_HERE} (WinError 1314: {e.strerror})")
        raise
    try:
        os.stat(at)
    except OSError as e:                                    # a link to nothing, or one that loops, is a test's own world
        if getattr(e, "winerror", None) == 448:
            (os.rmdir if target_is_directory else os.unlink)(at)
            pytest.skip(f"{LINK_NOT_FOLLOWED} (WinError 448: {e.strerror})")


def led_to(at):
    """What the link at `at` says, without the long-path form (\\\\?\\) Windows' readlink may give it (P205)."""
    p = os.readlink(str(at))
    if os.name == "nt" and p.startswith("\\\\?\\"):
        return "\\\\" + p[8:] if p.startswith("\\\\?\\UNC\\") else p[4:]
    return p


def junction(to, at):
    """`at`, a folder link as an ordinary Windows account can make one, with no right asked: a junction (what
    mklink /J makes), or a skip by name where Windows follows none this account made (WinError 448). Off Windows a
    symbolic link to the folder stands in its place."""
    if os.name != "nt":
        make_link(str(to), str(at), target_is_directory=True)
        return
    import _winapi
    _winapi.CreateJunction(str(to), str(at))
    try:
        os.listdir(at)
    except OSError as e:
        if getattr(e, "winerror", None) == 448:
            os.rmdir(at)
            pytest.skip(f"{LINK_NOT_FOLLOWED} (WinError 448: {e.strerror})")
        raise


def still_leads(at, to):
    """The link is there, is a link, and leads where it led."""
    from pitboard import leave
    return bool(leave.link_entry(str(at))) and os.path.samefile(str(at), str(to))


# P193: os.geteuid is Unix only. Windows' Python has none, and a test file that calls it as it is read is not collected
# there at all: so the files ask this instead.
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
# The sh wrapper (statusline.sh) and its setting are written on Linux and macOS only: on Windows setup writes
# statusline.py and its one-line setting, which P191's tests hold. A case that opens or runs the sh wrapper is not
# run there (the Windows leg, 2026-12-06).
SH_WRAPPER_ONLY = "the sh wrapper is written on Linux and macOS only; on Windows setup writes statusline.py (P191)"
SETTING_NAMES = "statusline.cmd" if os.name == "nt" else "statusline.sh"   # the file setup's setting names here (P217)
NOT_ON_WINDOWS_SH = pytest.mark.skipif(sys.platform == "win32", reason=SH_WRAPPER_ONLY)
# On Windows an account is its SID, not a POSIX number: a test that reads an owner or a group by its number (os.getuid,
# pwd, grp) is not run there, by name. P268's own tests read a folder's owner there, and P402's a settings file's.
OWNER_BY_NUMBER_ONLY = ("an owner by its number, and a file's group, are Linux and macOS only (P183); on Windows the "
                        "owners are read by SID (P268, P402)")
NOT_ON_WINDOWS_OWNER = pytest.mark.skipif(sys.platform == "win32", reason=OWNER_BY_NUMBER_ONLY)
# Windows gives a file or folder no POSIX mode: what keeps Pit Board's home and files the account's own there is their
# access list, and P267's own tests read it. A test that checks only modes, and the sibling named ..._mode that holds a
# test's mode checks, is not run there, by name: never by a condition inside it.
OWN_MODES_BY_POSIX_ONLY = ("a mode (700, 600) is Linux and macOS only; on Windows the home and its files are the "
                           "account's own by their access list (P267)")
NOT_ON_WINDOWS_MODE = pytest.mark.skipif(sys.platform == "win32", reason=OWN_MODES_BY_POSIX_ONLY)
# Windows refuses a C0 control character in a file's or a folder's name, so no path there holds one. A case named C0
# that makes such a path is not run there, by name; its DEL and C1 cases are (P123).
C0_IN_A_NAME = "Windows refuses a C0 control character in a file's or folder's name: no path there holds one (P123)"


def c0_cases(names):
    return [pytest.param(n, marks=pytest.mark.skipif(sys.platform == "win32" and n.startswith("C0"),
                                                     reason=C0_IN_A_NAME)) for n in names]

# PowerShell 7 is a program a person adds to Windows: many computers have none. There a case that runs a line in it is
# not run, by name, and counts as not run, never as red. In CI, whose Windows has it, its absence stays red: the
# promises name it, and that leg is where those cases must pass.
NO_PWSH = "PowerShell 7 (pwsh) is not on this Windows: the line was not run in it"
PWSH = pytest.param("pwsh", marks=pytest.mark.skipif(
    sys.platform == "win32" and not os.environ.get("CI") and not shutil.which("pwsh") and not os.path.isfile(
        os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "PowerShell", "7", "pwsh.exe")),
    reason=NO_PWSH))


def _zone_list():
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("America/New_York")
        return True
    except Exception:                                      # no zoneinfo, or no tzdata under it
        return False


# python.org's and NuGet's Python for Windows have no time zone list (no tzdata), and CI does not add one. There a zone
# named by TZ, PITBOARD_TZ or display_tz is not read: times are shown in Windows' own zone, and the board says so (P185,
# P380). A test of how a named zone is shown is not run where this Python has no list, by name; P185's own tests are the
# Windows road. A test that does not read times names its zone only where it is read (display_zone).
ZONE_LIST = _zone_list()
# A clock time as the board writes it, in whatever zone the machine shows: "8:28 PM ET", on CI's Windows "8:28 PM UTC+0".
A_TIME = r"\d{1,2}:\d\d [AP]M (?:[A-Z]{2,5}|UTC[+-]\d{1,2}(?::\d\d)?)"
NO_ZONE_LIST = "this Python has no time zone list (no tzdata): a zone named here is not read (P185's tests)"
NEEDS_ZONE_LIST = pytest.mark.skipif(not ZONE_LIST, reason=NO_ZONE_LIST)


def eastern_in_winter(monkeypatch):
    """America/New_York as the display zone, for a test that reads its times on winter dates: named where this Python reads
    it; else its winter offset stands in, whatever zone the computer is in (CI's Windows: UTC, and no zone list)."""
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    if not ZONE_LIST:
        from datetime import timedelta, timezone
        from pitboard import timefmt
        monkeypatch.setattr(timefmt, "zone", lambda name=None: timezone(timedelta(hours=-5), "EST"))


def display_zone(monkeypatch, name="America/New_York"):
    """PITBOARD_TZ for a test that does not read times: the zone named where this Python reads it; else none, so the
    board shows the machine's own zone and says nothing of a zone not read (P185)."""
    if ZONE_LIST:
        monkeypatch.setenv("PITBOARD_TZ", name)
    else:
        monkeypatch.delenv("PITBOARD_TZ", raising=False)


_UNREADABLE = []          # what gives the read back, for each file unreadable() made in the test that is running


def unreadable(path):
    """Make a file this account cannot read, as a person's file can be, and return what gives the read back. On Linux
    and macOS: mode 000. Windows keeps no read bit in a mode (os.chmod there sets only read-only), but an unreadable
    file exists there too: a deny entry on reading the file's data, in its access list (icacls), for Everyone (the
    well-known S-1-1-0, so no setting names the account), so opening it to read fails with PermissionError while
    looking at it (os.stat) still works, as with mode 000. The read is given back at the test's end, failed or not
    (_unreadable_given_back), so no entry outlives its test in the run's temp folder."""
    path = os.fspath(path)
    if os.name != "nt":
        mode = os.stat(path).st_mode & 0o7777
        os.chmod(path, 0o000)
        undo = lambda: os.chmod(path, mode)                                    # noqa: E731
    else:
        subprocess.run(["icacls", path, "/deny", "*S-1-1-0:(RD)"], check=True, capture_output=True)
        undo = lambda: subprocess.run(["icacls", path, "/remove:d", "*S-1-1-0"], check=True,  # noqa: E731
                                      capture_output=True)

    def give_back():
        if give_back in _UNREADABLE:
            _UNREADABLE.remove(give_back)
            if os.path.lexists(path):                                          # a test may have moved it away
                undo()
    _UNREADABLE.append(give_back)
    return give_back


def code_unreadable(folder):
    """P234: a version folder that can be looked at (os.stat says it and its files are there) while its code cannot
    be read, and return what gives the read back. On Linux and macOS: every file in it mode 000, its folders as they
    are. On Windows the same world by an access list: one entry on the folder that its files alone inherit, a deny for
    Everyone on reading a file's data. It says nothing of the folders, so an ordinary account and an elevated one see
    the same: the folders are listed, each file answers a look, and opening one to read is refused. It holds no
    READ_CONTROL and no WRITE_DAC (an entry that does blocks its own removal). The give-back is registered before the
    first change, so a planting that fails half way is undone too, and it reads the result: every file readable again,
    and on Windows no deny entry left. A folder a test moved away is not given back (as unreadable())."""
    folder = os.fspath(folder)
    files = [os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs]
    modes = [(p, os.stat(p).st_mode & 0o7777) for p in files]

    def undo():
        if os.name != "nt":
            for p, m in modes:
                os.chmod(p, m)
            return
        subprocess.run(["icacls", folder, "/remove:d", "*S-1-1-0"], check=True, capture_output=True)
        r = subprocess.run(["icacls", folder, "/T"], capture_output=True, text=True, errors="replace")
        assert r.returncode == 0 and "(DENY)" not in r.stdout, "a deny entry is left in the version's folder"

    def give_back():
        if give_back in _UNREADABLE:
            _UNREADABLE.remove(give_back)
            if os.path.lexists(folder):                                        # a test may have moved it away
                undo()
                for p in files:
                    with open(p, "rb"):
                        pass
    _UNREADABLE.append(give_back)
    if os.name != "nt":
        for p in files:
            os.chmod(p, 0o000)
    else:
        subprocess.run(["icacls", folder, "/deny", "*S-1-1-0:(OI)(IO)(RD)"], check=True, capture_output=True)
        for p in files:                                                        # the world is there, or the test stops
            os.stat(p)
            try:
                with open(p, "rb"):
                    pass
            except PermissionError:
                continue
            raise AssertionError(f"{p} was to be closed to reading, and it opens")
    return give_back


# What Windows' own error names a refusal with, where Linux and macOS have a word of their own. `open` of a folder is
# refused there as any closed file is; a look or a listing that is refused carries Windows' words, not the C library's.
A_FOLDER_OPENED = "PermissionError" if os.name == "nt" else "IsADirectoryError"
NOT_CLOSED = "the world was not made: this Windows account goes past the access list the test planted"


def _icacls(*what):
    subprocess.run(["icacls", *what], check=True, capture_output=True)


def refused_look():
    """The system's own words when it refuses a look at a path (OSError.strerror)."""
    if os.name != "nt":
        return "Permission denied"
    import ctypes
    return ctypes.FormatError(5).rstrip(". \r\n")                             # ERROR_ACCESS_DENIED


def _goes_past(path, mode, inside):
    """On Windows: what can still be done to a path shut() closed, in words, or None when it is closed as `mode` says."""
    def refused(call):
        try:
            call()
        except PermissionError:
            return True
        return False
    if not os.path.isdir(path):
        return None if refused(lambda: open(path, "rb").close()) else f"{path} opens"
    if mode & 0o500 != 0o500:
        if not refused(lambda: os.listdir(path)):
            return f"{path} is listed"
        if not mode & 0o100:
            for p in inside:
                if not refused(lambda: os.lstat(p)):
                    return f"{p} can be looked at"
        return None
    probe = os.path.join(path, "pb-probe")
    for make, take in ((lambda: open(probe, "xb").close(), os.remove), (lambda: os.mkdir(probe), os.rmdir)):
        if not refused(make):
            take(probe)
            return f"a file or a folder is made in {path}"
    for p in inside:
        if not refused(lambda: os.rename(p, p)):                               # it asks for the right to remove, and
            return f"{p} can be taken away"                                    # onto itself it changes nothing
    return None


def closed_or_skip(path, mode=0o000, inside=()):
    """Skip the test by name, in words, where the world it needs was not made: on Windows an account with the backup or
    the restore privilege on (an elevated one, CI's) goes past an access list. Never passed on an open world."""
    past = _goes_past(os.fspath(path), mode, [os.fspath(p) for p in inside]) if os.name == "nt" else None
    if past:
        pytest.skip(f"{NOT_CLOSED}: {past}")


def given_back(path, mode=None):
    """Register, before the change, what opens `path` again at the test's end, and return it: on Linux and macOS its
    mode (`mode`, or the one it has now), on Windows every deny entry for Everyone taken off it, the folder first and
    then what is in it. It reads the result: no deny entry is left. For what shut() closes, and for a path a child of
    the test closes with SHUT_IN_A_CHILD."""
    path = os.fspath(path)
    mode = os.stat(path).st_mode & 0o7777 if mode is None else mode

    def give_back():
        if give_back not in _UNREADABLE:
            return
        _UNREADABLE.remove(give_back)
        if not os.path.lexists(path):                                          # a test may have moved it away
            return
        if os.name != "nt":
            os.chmod(path, mode)
            return
        _icacls(path, "/remove:d", "*S-1-1-0")                                 # the folder first: only then can what
        folder = os.path.isdir(path)                                           # is in it be listed
        if folder and os.listdir(path):
            _icacls(os.path.join(path, "*"), "/remove:d", "*S-1-1-0")
        r = subprocess.run(["icacls", path] + ["/T"] * folder, capture_output=True, text=True, errors="replace")
        assert r.returncode == 0 and "(DENY)" not in r.stdout, f"a deny entry is left under {path}"
    _UNREADABLE.append(give_back)
    return give_back


def shut(path, mode=0o000):
    """Close a file or a folder to this account as `mode` closes it on Linux and macOS, and return what opens it again
    (also done at the test's end, failed or not). There: os.chmod(path, mode), nothing else. Windows' os.chmod sets only
    the read-only mark, which stops no read, so there an access list closes it, a deny entry for Everyone:
      a file: its data cannot be read;
      a folder with no search bit (000, 600): it cannot be listed, and nothing in it can be looked at or read. Both are
        needed: a file's attributes may be read by who may list its folder, and in a folder that cannot be listed a
        file still answers for itself;
      a folder with the search bit alone (300): it cannot be listed, and what is in it answers by its name;
      a folder that can only be read (500, 555): nothing can be made in it, and what is in it cannot be taken away.
    No entry holds READ_CONTROL or WRITE_DAC (it would block its own removal). Each world is looked at before the test
    goes on (closed_or_skip)."""
    path = os.fspath(path)
    back = given_back(path)                                                    # before the first change
    if os.name != "nt":
        os.chmod(path, mode)
        return back
    inside = []
    if not os.path.isdir(path):
        _icacls(path, "/deny", "*S-1-1-0:(RD)")
    elif not mode & 0o100:
        inside = [os.path.join(d, n) for d, dirs, files in os.walk(path) for n in dirs + files]
        _icacls(path, "/deny", "*S-1-1-0:(OI)(CI)(RD,RA,REA)")
    elif not mode & 0o400:
        _icacls(path, "/deny", "*S-1-1-0:(RD)")
    else:
        inside = [os.path.join(path, n) for n in os.listdir(path)]
        for p in inside:
            _icacls(p, "/deny", "*S-1-1-0:(DE)")
        _icacls(path, "/deny", "*S-1-1-0:(WD,AD,DC)")
    closed_or_skip(path, mode, inside)
    return back


def still_shut(path):
    """A file shut() closed is closed as it was left: not opened by the run, and not replaced by another file."""
    if os.name != "nt":
        return os.stat(path).st_mode & 0o777 == 0
    return _goes_past(os.fspath(path), 0, ()) is None


# For a stand-in program that closes a path itself: its text, with `os` imported. The test calls given_back(path, mode)
# before the program runs, and closed_or_skip(path) after it.
SHUT_IN_A_CHILD = '''
def shut(path):
    if os.name != "nt":
        os.chmod(path, 0)
        return
    import subprocess
    what = "(OI)(CI)(RD,RA,REA)" if os.path.isdir(path) else "(RD)"
    subprocess.run(["icacls", path, "/deny", "*S-1-1-0:" + what], check=True, stdout=subprocess.DEVNULL)
'''


@pytest.fixture(autouse=True)
def _unreadable_given_back():
    """P193: every file unreadable() made (and every folder code_unreadable() made, P234) is readable again when its
    test ends, failed or not."""
    yield
    while _UNREADABLE:
        _UNREADABLE[-1]()


_TILDE_PATH = re.compile(r"(?<![\w/~.:-])~/[^\s'\"()<>,;]*")


def native(text, sep=None):
    """P193 (SEP): an expected line written with "~/..." paths, in the form Pit Board shows on this system: on Windows
    each path token that begins with "~/" is spelled with backslashes, as Pit Board prints it there; on Linux and macOS
    the text is unchanged. Only such tokens turn: a URL, a "/" in ordinary words, a --flag/value and an absolute POSIX
    path stay as written. Never for a line a person is told to type or paste: that line stays literal, so a form that
    fails in the person's shell shows red (its shell is read on its own)."""
    sep = os.sep if sep is None else sep
    if sep == "/":
        return text
    return _TILDE_PATH.sub(lambda m: m.group(0).replace("/", sep), text)


def typed_in_the_shell(step):
    """The line of a printed step that claude_code_shell()'s shell takes, as printed. On Linux and macOS, and where the
    step is the same in every shell, the step itself. On Windows a step said in each shell's own form holds a line for
    Git Bash, under a label that names it: that line, and an assert when there is none."""
    lines = step.split("\n")
    if os.name != "nt" or lines[0] != "In PowerShell:":
        return step
    at = [i for i, ln in enumerate(lines) if ln in ("In Command Prompt or Git Bash:", "In Git Bash:")]
    assert len(at) == 1 and at[0] + 1 < len(lines), f"no one line for Git Bash in the step: {step!r}"
    return lines[at[0] + 1]


def a_path_alone(line):
    """A line that holds one path and nothing else: it stays whole past any width (P339), so a long temp folder makes it
    wider than the width with no fault of the words around it."""
    path = line.strip()
    return os.path.isabs(path) and os.path.isdir(os.path.dirname(path))


def before_windows_lines(text):
    """P298, P295 (c) (the maintainer's ruling of 2026-12-15): on Windows a message that names `pitboard` to type ends
    with PowerShell's lines (leave.ps_beside), asserted whole by P298's and P295 (c)'s own tests. A test of the text
    every system prints reads, on Windows, the text before the FIRST of those lines, and fails when the text holds
    none: it never passes on a text cut at nothing. Off Windows the text must hold none, and comes back whole. P304:
    the sentence is found by its words, however the message's width wraps it; up to 0.1.7 it holds its line itself, at
    "{}", and is found by the words before that."""
    from pitboard import leave
    said = r"\s+".join(map(re.escape, leave.PS_IN_PLACE.split("{}")[0].split()))
    found = re.search(f"^(?:{said}|{re.escape(leave.WORDS_SAY)})", text, re.M)
    lines = text.split("\n")
    at = None if found is None else text.count("\n", 0, found.start())
    if not leave._windows():
        assert at is None, f"PowerShell's lines off Windows: {text!r}"
        return text
    assert at is not None, f"asked to read the text before PowerShell's lines, and it holds none: {text!r}"
    return "\n".join(lines[:at]) + ("\n" if text.endswith("\n") else "")


def claude_code_shell(today):
    """The shell a test takes a printed line in, the way Claude Code runs it: on Windows, Git Bash found as Claude Code
    finds it (winline.git_bash; a bare "bash" there can be WSL's launcher, and there is no /bin/sh), and an assert
    when there is none, never a skip; on Linux and macOS `today`, exactly what the calling test named before."""
    if os.name != "nt":
        return today
    from pitboard import winline
    sh = winline.git_bash()
    assert sh, "no Git Bash on this Windows machine: Claude Code takes its lines there, so this test cannot run"
    return sh


def with_python(env):
    """Opt-in, per call, never for the made world as a whole: on Windows the made world's PATH holds no Python (its
    system folder is built from /usr/bin and /bin), where a person's holds one as the README needs; so the child's
    PATH gains the running Python's own folder. `env` None stands for this process's own environment. On Linux and
    macOS `env` is returned as it is. Never for a test about no Python on the PATH."""
    if os.name != "nt":
        return env
    env = dict(os.environ if env is None else env)
    env["PATH"] = env.get("PATH", "") + os.pathsep + os.path.dirname(sys.executable) + (
        os.pathsep + _PY3 if _PY3 else "")
    return env


def as_agent(argv, env=None):
    """(argv, env) for Pit Board's sh launcher (bin/pitboard, or a home's copy of it) run the way an agent runs it:
    on Linux and macOS as a program, as before; on Windows, where Windows itself starts no #!/bin/sh file, by the Git
    Bash Claude Code's Bash tool runs in (claude_code_shell), with the running Python on the PATH. Both SKILL.md files
    hand an agent ~/.pitboard/bin/pitboard on every system. `env` None is this process's own environment."""
    argv = [os.fspath(a) for a in argv]
    if os.name != "nt":
        return argv, env
    return [claude_code_shell(None)] + argv, with_python(env)


def stand_in_claude(folder, text):
    """A stand-in for Claude Code's `claude` in `folder`, found on the PATH as the real one is, and the path found.
    On Linux and macOS the file `claude`, mode 755, is `text` (a Python script). Windows finds a program on the PATH
    only by an extension PATHEXT names, and starts no script: there `claude.cmd` runs this Python on `text`, kept
    beside it."""
    folder = os.fspath(folder)
    os.makedirs(folder, exist_ok=True)
    if sys.platform == "win32":
        script = os.path.join(folder, "claude_stand_in.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(text)
        found = os.path.join(folder, "claude.cmd")
        with open(found, "w", encoding="ascii") as f:
            f.write('@"%s" "%s" %%*\r\n' % (sys.executable, script))
        return found
    found = os.path.join(folder, "claude")
    with open(found, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(found, 0o755)
    return found


def _libraries():
    out = [sys.prefix, sys.base_prefix, sys.exec_prefix, getattr(sys, "base_exec_prefix", sys.exec_prefix),
           *sysconfig.get_paths().values(),
           sys.pycache_prefix]                               # Apple's Python keeps what it compiles under the home
    try:
        out.append(site.getusersitepackages())
    except AttributeError:
        pass
    return out + [x for x in sys.path if x and ("site-packages" in x or "dist-packages" in x)]


# Left out of the watch: this checkout, the run's own folder, Python's own libraries, and a --basetemp the run was given
# (pytest_configure below, P265). A place left out is never the
# home itself or a folder above it, nor one that holds the home's .pitboard, .claude, .config or Library/LaunchAgents.
_KEPT = [os.path.join(REAL_HOME, x) for x in (".pitboard", ".claude", ".config", os.path.join("Library", "LaunchAgents"))]


def _may_leave_out(r):
    return (r != REAL_HOME and not REAL_HOME.startswith(r + os.sep)
            and not any(k == r or k.startswith(r + os.sep) for k in _KEPT))


_ALLOWED = sorted({r for r in map(os.path.realpath, [ROOT, _SESSION_TMP] + [p for p in _libraries() if p])
                   if _may_leave_out(r)})
# The run's own temp areas, where a test's stand-in for one of _SYSTEM may sit. A run given --basetemp adds that base
# (pytest_configure below): its tests' folders, and the stand-ins they make, are there.
_TEMP = sorted({os.path.realpath(tempfile.gettempdir()), "/tmp", os.path.realpath("/tmp"), _SESSION_TMP})
_seen = {"test": None, "hits": [], "umask": None, "made": []}


def _umask_now():
    m = os.umask(0)
    os.umask(m)
    return m


def _umask_says(found, left):
    return (f"P116: this test left the process umask changed: it found {oct(found)} and left {oct(left)} "
            "(put back for the next test)")


# G20.3: paths whose real path could not be read, each with why. Windows refuses to follow a link a standard account
# made in its own temp folder (OSError 22, Windows error 448, "an untrusted mount point"). The guard cannot tell where
# such a path leads (a link under the test's own folder may lead to the real home): a read or a listing through it is
# let through, named at the run's end; a change through it, or a program started from it, is refused (_audit).
_UNRESOLVED = {}


def _resolve(p):
    """(the real path of p, None), or, where it cannot be read, (p as written made absolute, why), kept for the summary."""
    try:
        return os.path.realpath(p), None
    except OSError as e:
        a, why = os.path.abspath(p), f"{type(e).__name__} {e.errno}: {e.strerror or e}"
        _UNRESOLVED.setdefault(a, why)
        return a, why


def _real(p):
    return _resolve(p)[0]


def _unresolved(p):
    """Why the real path of p cannot be read, or None (also for what is no path)."""
    try:
        return _resolve(os.fsdecode(p))[1]
    except (TypeError, ValueError):
        return None


def _under(p, roots):
    try:
        p = _real(os.fsdecode(p))
    except (TypeError, ValueError):
        return False
    return any(p == r or p.startswith(r + os.sep) for r in roots)


# Where a width-bound test makes its short folder: /tmp on Unix (short, and any account can pass it). Windows has no
# /tmp, and its temp folder is inside the home, which the watch guards (P193): there, this run's own folder.
SHORT_TMP = "/tmp" if os.name != "nt" else _SESSION_TMP


_READS = ("os.listdir", "os.scandir", "glob.glob")
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC


def _changes(event, args, i):
    """G20.3: whether the event changes what its i-th path names: an open for writing, or anything else in the watch
    but a listing, and the source of a copy."""
    if event in _READS or (event in ("shutil.copyfile", "shutil.copytree") and i == 0):
        return False
    if event == "open":
        mode, flags = (args[1:3] + (None, None))[:2]
        return bool((isinstance(mode, str) and set(mode) & set("wax+"))
                    or (isinstance(flags, int) and flags & _WRITE_FLAGS))
    return True


def _is_link(p):
    """A symlink, or on Windows a junction (Python 3.9 has no isjunction: its reparse tag is read)."""
    try:
        st = os.lstat(p)
    except (OSError, TypeError, ValueError):
        return False
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", -1)


def _entry_only(event, path, i):
    """G20.3 (the owner's ruling, 2026-12-16): calls that change an entry of the parent folder and never follow the
    path: unlink and remove, rename and replace (both sides), mkdir, the new end of a symlink or link, and rmdir of a
    path that is itself a link or junction. rmtree, an open for writing, chmod, utime and truncate follow it."""
    return (event in ("os.remove", "os.unlink", "os.rename", "os.replace", "os.mkdir")
            or (event in ("os.symlink", "os.link") and i == 1)
            or (event == "os.rmdir" and _is_link(path)))


def _audit(event, args):
    if event in ("tempfile.mkdtemp", "tempfile.mkstemp"):
        _seen["made"].append(os.path.abspath(os.fsdecode(args[0])) if isinstance(args[0], (str, bytes)) else "")
    if not _seen["test"]:
        return
    if event in ("open", "os.listdir", "os.scandir", "glob.glob", "os.chmod", "os.chown", "os.remove", "os.mkdir",
                 "os.rmdir", "shutil.rmtree", "os.utime", "os.truncate", "os.rename", "os.replace", "os.symlink",
                 "os.link", "shutil.copyfile", "shutil.copytree", "shutil.move", "os.unlink"):
        two = event in ("os.rename", "os.replace", "os.symlink", "os.link", "shutil.copyfile", "shutil.copytree",
                        "shutil.move")
        for i, a in enumerate(args[:2] if two else args[:1]):   # a rename or copy INTO the home counts as much as out
            if not isinstance(a, (str, bytes, os.PathLike)):
                continue
            why, where = _unresolved(a), a
            if why and _entry_only(event, a, i):          # G20.3: the call changes an entry and never follows the path:
                parent = os.path.dirname(os.path.abspath(os.fsdecode(a)))   # its parent, resolved, and the name
                p_real, why = _resolve(parent)
                where = os.path.join(p_real, os.path.basename(os.fsdecode(a)))
            if why:                                      # where it leads cannot be told: a read goes on, a change is
                if _changes(event, args, i):             # refused
                    _seen["hits"].append(f"{event} {os.fsdecode(a)} (could not resolve: {why})")
            elif _under(where, [REAL_HOME]) and not _under(where, _ALLOWED):
                _seen["hits"].append(f"{event} {os.fsdecode(a)}")
    elif event == "subprocess.Popen":
        _exe, argv, _cwd, env = args
        env = os.environ if env is None else {os.fsdecode(k): os.fsdecode(v) for k, v in env.items()}
        argv = [os.fsdecode(a) for a in (argv or [])] if not isinstance(argv, (str, bytes)) else [os.fsdecode(argv)]
        for a in [a for a in (argv[:1] + [_cwd]) if isinstance(a, (str, bytes, os.PathLike)) and os.sep in os.fsdecode(a)]:
            why = _unresolved(a)                         # G20.3: a program, or a folder to start in, that cannot be
            if why:                                      # told: refused
                _seen["hits"].append(f"a child started from {os.fsdecode(a)} (could not resolve: {why})")
        home = env.get("HOME")
        if not home or _real(home) == REAL_HOME:
            _seen["hits"].append(f"a child with {'no HOME' if not home else 'the real HOME'}: {' '.join(argv)[:100]}")
        if argv and os.path.basename(argv[0]) in _SYSTEM:
            found = argv[0] if os.sep in argv[0] else shutil.which(argv[0], path=env.get("PATH"))
            if found and not _under(found, _TEMP):
                _seen["hits"].append(f"this machine's own {os.path.basename(argv[0])}: {' '.join(argv)[:100]}")
        for n in _SYSTEM:      # what the child itself may start: its PATH must not reach this machine's own copy
            found = shutil.which(n, path=env.get("PATH") or os.defpath)
            if found and not _under(found, _TEMP):
                _seen["hits"].append(f"a child whose PATH reaches this machine's own {n} ({found}): {' '.join(argv)[:80]}")


sys.addaudithook(_audit)


def _guard_says(hits):
    hits = list(dict.fromkeys(hits))
    return ("rule 17: this test reached the home or the tools of the account running the suite: "
            + "; ".join(hits[:5]) + (f"; and {len(hits) - 5} more" if len(hits) > 5 else ""))


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    """The short base: made here, before pytest's own temp folders are, unless the run was given --basetemp. Windows
    keeps the temporary folder inside the home (AppData\\Local\\Temp), which the watch above guards: there the base
    goes under this run's folder, which the watch leaves out. One hook: a second def of the same name replaces the first."""
    if config.option.basetemp:
        base = _real(config.option.basetemp)
        if _may_leave_out(base):        # P265: pytest's own folders, also where the account keeps its temp in the home
            _TEMP.append(base)
            _ALLOWED.append(base)
        return
    if _under(tempfile.gettempdir(), [REAL_HOME]):
        config.option.basetemp = os.path.join(_SESSION_TMP, "pytest")
        return
    config.option.basetemp = os.path.join(tempfile.mkdtemp(prefix="pb", dir=_short_root()), "b")
    _seen["made_base"] = os.path.dirname(config.option.basetemp)


def pytest_report_header(config):
    """Where this run's temporary files go, and that the temp folder it was given was passed over: on a machine several
    accounts share, a full /tmp makes tests red that are not wrong, and the log of such a run must name the folder."""
    base, given = str(config.option.basetemp or ""), os.path.realpath(tempfile.gettempdir())
    line = f"temporary files: {base}"
    if _seen.get("made_base") and not _under(base, [given]) and not _under(given, [REAL_HOME]):
        line += (f" (not in {given}, the temp folder this run was given: its path is over {SHORT_BASE - 13} characters, too "
                 "long for the lines the tests hold to a width)")
    return line


@pytest.fixture(autouse=True)
def _no_runners_width(monkeypatch):
    monkeypatch.delenv("COLUMNS", raising=False)


@pytest.fixture(autouse=True)
def _no_machines_claude(monkeypatch):
    """P58: which programs the machine has in its system places, and whether the suite runs inside a Claude Code
    session, are never a test's input (P51)."""
    for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(name, raising=False)
    try:
        import pitboard.leave
    except ModuleNotFoundError:                               # a planted folder of a nested run holds no Pit Board
        return
    monkeypatch.setattr(pitboard.leave, "SYSTEM_PLACES", ())


@pytest.fixture(autouse=True)
def _own_home_only(request):
    _seen.update(test=request.node.nodeid, hits=[], umask=None)
    found = _umask_now()
    yield
    hits, _seen["test"] = _seen["hits"], None
    left = _umask_now()
    if left != found:                                   # a fixture put back another umask than it found
        os.umask(found)
        pytest.fail(_umask_says(found, left), pytrace=False)
    if hits:
        pytest.fail(_guard_says(hits), pytrace=False)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    before = _umask_now()                               # after the fixtures: one of them may set its own, and undo it
    yield
    left = _umask_now()
    if left != before:
        os.umask(before)
        _seen["umask"] = (before, left)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    if call.when == "call" and _seen["hits"] and rep.passed:
        rep.outcome, rep.longrepr = "failed", _guard_says(_seen["hits"])
        _seen["hits"] = []                              # said once, in the test's own result
    if rep.failed and call.when == "call":
        base = _real(str(item.config.option.basetemp or ""))
        if len(base) > SHORT_BASE:
            rep.sections.append(("the temp path", f"this run's base temp path is {len(base)} characters long, over "
                                 f"the {SHORT_BASE} the suite is written for: a line held to a width may be cut by "
                                 "the path alone"))
    if call.when == "call" and _seen["umask"]:
        if rep.passed:
            rep.outcome, rep.longrepr = "failed", _umask_says(*_seen["umask"])
        _seen["umask"] = None


OWED_SAID = []                                  # P320: the promise gate's block of what is owed, once it has run


SAY_NOW = []                                    # lines the promise gate wants seen before the suite's end
_terminal = []


def pytest_runtest_logreport(report):
    """A suite that is ended from outside never prints its failures: what stands in SAY_NOW goes out with the next report."""
    if SAY_NOW and _terminal:
        _terminal[0].write_line("")
        while SAY_NOW:
            _terminal[0].write_line(SAY_NOW.pop(0))


def pytest_sessionstart(session):
    _terminal[:] = [t for t in [session.config.pluginmanager.get_plugin("terminalreporter")] if t]


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """P320: what is owed and is no fault, as the promise gate read it, in a block of its own. G20.3: each path the guard
    could not resolve, and why; it was compared as written. Nothing to say: nothing."""
    if OWED_SAID:
        terminalreporter.write_sep("-", OWED_SAID[0])
        for line in OWED_SAID[1:]:
            terminalreporter.write_line(line)
    if not _UNRESOLVED:
        return
    n = len(_UNRESOLVED)
    terminalreporter.write_sep("-", f"the guard could not resolve {n} path{'s' if n != 1 else ''}; each was compared "
                                    "as written")
    for p, why in sorted(_UNRESOLVED.items())[:20]:
        terminalreporter.write_line(f"{p}: {why}")
    if n > 20:
        terminalreporter.write_line(f"and {n - 20} more")


def _left_behind(config):
    """What this run made in a temporary folder and did not take away: what its own process made with tempfile, and all
    that is in a temp folder that was empty when the run started. A --basetemp the run was given is the runner's."""
    given = [] if _seen.get("made_base") else [_real(str(config.option.basetemp))]
    made = {p for p in _seen["made"] if p} | (
        {os.path.join(_STARTED_IN, n) for n in set(os.listdir(_STARTED_IN)) - _THERE} if _OWN_TEMP and os.path.isdir(_STARTED_IN)
        else set())
    return sorted(p for p in made if os.path.lexists(p) and not _under(p, given)
                  and not any(_under(g, [p]) for g in given))


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION_TMP, ignore_errors=True)
    if _seen.get("made_base"):
        shutil.rmtree(_seen["made_base"], ignore_errors=True)
    left = _left_behind(session.config)
    if left:
        session.exitstatus = session.exitstatus or 1
        print(f"\nrule 92 (d): this run left {len(left)} behind in the temporary folder, so it is not green: "
              + "; ".join(left[:10]), file=sys.stderr)


if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def as_person(home, args, env=None):
    """(argv, env) for a home's own command as a person types it at a terminal of their own: on Linux and macOS the
    home's sh launcher, <home>/bin/pitboard, as before; on Windows, where no shell of a person's runs that file, the
    README's Windows line: Python on the home's own launch.py with PYTHON_MANAGER_AUTOMATIC_INSTALL set to 0 (the
    running Python by its path, so the line never leans on which python the PATH finds first)."""
    home, args = os.fspath(home), [os.fspath(a) for a in args]
    if os.name != "nt":
        return [os.path.join(home, "bin", "pitboard")] + args, env
    env = dict(os.environ if env is None else env, PYTHON_MANAGER_AUTOMATIC_INSTALL="0")
    return [sys.executable, "-I", os.path.join(home, "pitboard", "launch.py")] + args, env
