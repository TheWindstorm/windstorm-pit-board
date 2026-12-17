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
"""
import os
import re
import shutil
import site
import stat
import subprocess
import sys
import sysconfig
import tempfile
import warnings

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
_SESSION_TMP = os.path.realpath(tempfile.mkdtemp(prefix="pitboard-tests-"))
os.environ.update(HOME=os.path.join(_SESSION_TMP, "home"), TMUX_TMPDIR=os.path.join(_SESSION_TMP, "tmux"),
                  GIT_CONFIG_NOSYSTEM="1")
for _k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "TMUX", "TMUX_PANE", "PITBOARD_HOME", "PITBOARD_LANE",
           "PITBOARD_MACHINE", "PITBOARD_TZ", "PITBOARD_SELF_UPDATE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_PLUGIN_ROOT",
           "CLAUDE_CONFIG_DIR", "GIT_CONFIG_GLOBAL"):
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


# A standard Windows user (a lab seat, a person's own account) may not make links: os.symlink raises WinError 1314
# (the privilege to make them is not held). GitHub's runner account holds it, so CI never meets this. The suite's
# own stand-ins are copied where they cannot be linked (a copy is found on PATH as a link is), and a test that itself
# needs a real link makes it with make_link below, which skips that test by name, never passes it on a copy. A 1314
# from Pit Board's own code is never turned into a skip. Run it as CI does, with no --basetemp: a base under the account's home folder
# is read by the guard that keeps tests out of the account's own home as that home, and every test there fails by it.
_NO_LINKS = 1314


def _link_or_copy(src, dst):
    """The suite's own stand-in at dst: a link to src, or a copy of it where this account may not make links."""
    try:
        os.symlink(src, dst)
    except OSError as e:
        if getattr(e, "winerror", None) != _NO_LINKS:
            raise
        shutil.copy2(src, dst)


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
            _link_or_copy(os.path.join(_d, _n), os.path.join(_SYSBIN, _n))
_NOCLAUDE = os.path.join(_SESSION_TMP, "stubs-no-claude")
os.makedirs(_NOCLAUDE)
for _n in _SYSTEM[1:]:
    _link_or_copy(os.path.join(_STUBS, _n), os.path.join(_NOCLAUDE, _n))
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


def make_link(to, at, target_is_directory=False):
    """os.symlink(to, at), or a skip named NO_LINK_HERE where Windows refuses this account a link (WinError 1314)."""
    try:
        os.symlink(to, at, target_is_directory=target_is_directory)
    except OSError as e:
        if getattr(e, "winerror", None) == 1314:
            pytest.skip(f"{NO_LINK_HERE} (WinError 1314: {e.strerror})")
        raise
# P193: os.geteuid is Unix only. Windows' Python has none, and a test file that calls it as it is read is not collected
# there at all: so the files ask this instead.
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
# The sh wrapper (statusline.sh) and its setting are written on Linux and macOS only: on Windows setup writes
# statusline.py and statusline.cmd beside it, and the one-line setting names statusline.cmd; P191's tests hold them.
# A case that opens or runs the sh wrapper is not run there (the Windows leg, 2026-12-06).
SH_WRAPPER_ONLY = ("the sh wrapper is written on Linux and macOS only; on Windows setup writes statusline.py and "
                   "statusline.cmd, and the setting names statusline.cmd (P191)")
NOT_ON_WINDOWS_SH = pytest.mark.skipif(sys.platform == "win32", reason=SH_WRAPPER_ONLY)
# On Windows an account is its SID, not a POSIX number, and setup does not read an owner there yet (P268, due 0.1.7).
# A test that reads an owner or a group by its POSIX number (os.getuid, pwd, grp) is not run there, by name.
OWNER_BY_NUMBER_ONLY = "an owner is read by its POSIX number on Linux and macOS only; on Windows, by its SID (P268)"
NOT_ON_WINDOWS_OWNER = pytest.mark.skipif(sys.platform == "win32", reason=OWNER_BY_NUMBER_ONLY)
# Windows gives a file or folder no POSIX mode: what keeps Pit Board's own home and files the account's own there is
# their access list, and Pit Board reads none yet (P267, due 0.1.7). A test that checks only Pit Board's own modes, and
# the sibling named ..._mode that holds a test's mode checks, is not run there, by name: never by a condition inside it.
OWN_MODES_BY_POSIX_ONLY = ("Pit Board's own modes are POSIX modes, on Linux and macOS only; on Windows its home and "
                           "files are the account's own by their access list, which Pit Board does not read yet (P267)")
NOT_ON_WINDOWS_MODE = pytest.mark.skipif(sys.platform == "win32", reason=OWN_MODES_BY_POSIX_ONLY)
# Windows gives a file or folder no POSIX mode: os.chmod there only sets or clears the read-only mark, so a read a
# test makes fail by a mode (000 on a file) cannot be made there; the read succeeds. The failure Windows has for a
# file is a folder where the file should be, and opening a folder as a file there is PermissionError (Errno 13),
# where Linux and macOS say IsADirectoryError (seen on a Windows 11 seat, 2026-12-13).
NO_POSIX_MODES = sys.platform == "win32"
FOLDER_AS_FILE = "PermissionError" if sys.platform == "win32" else "IsADirectoryError"


BACKUP_PRIVILEGES = ("SeBackupPrivilege", "SeRestorePrivilege")


def _token_api():
    """advapi32 and kernel32 by ctypes, typed for a 64-bit handle (Windows only)."""
    import ctypes
    from ctypes import wintypes

    class LUID(ctypes.Structure):
        _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]

    class LUID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Luid", LUID), ("Attributes", wintypes.DWORD)]

    class ONE_PRIVILEGE(ctypes.Structure):
        _fields_ = [("PrivilegeCount", wintypes.DWORD), ("Privileges", LUID_AND_ATTRIBUTES * 1)]

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.LookupPrivilegeValueW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(LUID)]
    adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                        ctypes.POINTER(wintypes.DWORD)]
    adv.AdjustTokenPrivileges.argtypes = [wintypes.HANDLE, wintypes.BOOL, ctypes.c_void_p, wintypes.DWORD,
                                          ctypes.c_void_p, ctypes.c_void_p]
    return ctypes, wintypes, adv, k32, LUID, LUID_AND_ATTRIBUTES, ONE_PRIVILEGE


def _own_token(access):
    ctypes, wintypes, adv, k32 = _token_api()[:4]
    h = wintypes.HANDLE()
    if not adv.OpenProcessToken(k32.GetCurrentProcess(), access, ctypes.byref(h)):
        raise ctypes.WinError(ctypes.get_last_error())
    return h


def _luid(name):
    ctypes, _, adv, _, LUID = _token_api()[:5]
    luid = LUID()
    if not adv.LookupPrivilegeValueW(None, name, ctypes.byref(luid)):
        raise ctypes.WinError(ctypes.get_last_error())
    return luid.LowPart, luid.HighPart


def token_privileges(names=BACKUP_PRIVILEGES):
    """This process's own token, read in this process (GetTokenInformation, TokenPrivileges): for each name True
    (present and enabled), False (present, disabled) or None (not in the token). OSError when it cannot be read."""
    ctypes, wintypes, adv, k32, _, LUID_AND_ATTRIBUTES, _ = _token_api()
    h = _own_token(0x0008)                                # TOKEN_QUERY
    try:
        need = wintypes.DWORD()
        adv.GetTokenInformation(h, 3, None, 0, ctypes.byref(need))       # 3: TokenPrivileges; the size first
        buf = ctypes.create_string_buffer(need.value)
        if not adv.GetTokenInformation(h, 3, buf, need, ctypes.byref(need)):
            raise ctypes.WinError(ctypes.get_last_error())
        count = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0]
        rows = ctypes.cast(ctypes.addressof(buf) + ctypes.sizeof(wintypes.DWORD), ctypes.POINTER(LUID_AND_ATTRIBUTES))
        held = {(rows[i].Luid.LowPart, rows[i].Luid.HighPart): bool(rows[i].Attributes & 0x2)   # SE_PRIVILEGE_ENABLED
                for i in range(count)}
    finally:
        k32.CloseHandle(h)
    return {name: held.get(_luid(name)) for name in names}


def set_token_privilege(name, enabled):
    """One privilege of this process's own token turned on or off (AdjustTokenPrivileges). OSError when the call
    fails, and when it returns true but did not assign it (ERROR_NOT_ALL_ASSIGNED, 1300)."""
    ctypes, _, adv, k32, LUID, LUID_AND_ATTRIBUTES, ONE_PRIVILEGE = _token_api()
    lo, hi = _luid(name)
    one = ONE_PRIVILEGE(1, (LUID_AND_ATTRIBUTES * 1)(LUID_AND_ATTRIBUTES(LUID(lo, hi), 0x2 if enabled else 0)))
    h = _own_token(0x0020 | 0x0008)                       # TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY
    try:
        ctypes.set_last_error(0)
        ok = adv.AdjustTokenPrivileges(h, False, ctypes.byref(one), 0, None, None)
        err = ctypes.get_last_error()
    finally:
        k32.CloseHandle(h)
    if not ok:
        raise ctypes.WinError(err)
    if err == 1300:
        raise OSError(f"{name}: AdjustTokenPrivileges did not assign it (ERROR_NOT_ALL_ASSIGNED)")


class WinWorld:
    """Windows' own failures of a read, for the worlds a test makes on Linux and macOS by chmod (measured on a Windows 11
    seat, 2026-12-13). Each is an access-list entry that denies the running account (as whoami names it) one right, on a
    path under this test's own temp folder, or a handle held open. Each world is proven before it counts: a world not
    made fails the test. Each is taken back when the test ends, or at reopen(), and read again after: a take-back that
    fails is an error naming the path. Choose by the call the product makes (a listing, open, stat, remove)."""

    def __init__(self, top):
        self.top = os.path.realpath(top)
        self.who = subprocess.run(["whoami"], capture_output=True, text=True, check=True).stdout.strip()
        self.back = []                                    # what to undo, the last made first
        self.backup_was = None                            # the backup privileges as read before without_backup
        self.before = {}                                  # each denied path's access list before its first deny

    def _path(self, path):
        path = os.path.realpath(os.fspath(path))
        if os.path.commonpath([self.top, path]) != self.top:
            raise ValueError(f"a Windows world is made only under this test's temp folder, not at {path}")
        return path

    def _icacls(self, path, *args):
        """icacls by its argument list: (exit code, its last words)."""
        r = subprocess.run(["icacls", path, *args], capture_output=True, text=True)
        return r.returncode, (r.stdout + r.stderr).strip()

    def _deny(self, path, right):
        self.before.setdefault(path, self._icacls(path)[1])
        code, said = self._icacls(path, "/deny", f"{self.who}:({right})")
        if code != 0:
            pytest.fail(f"icacls /deny {right} on {path}: exit {code}: {said}")

    def _take_back(self, paths, again):
        """Each path's deny removed, in the order given, each tried even when one before it failed; then `again`."""
        bad = []
        for path in paths:
            code, said = self._icacls(path, "/remove:d", self.who)
            if code != 0:
                bad.append(f"{path}: exit {code}: {said}")
        if bad:
            raise AssertionError("a deny could not be taken back (the seat is wiped before its next use): " + "; ".join(bad))
        again()

    @staticmethod
    def _probe(folder, kind):
        """One try at making a file ("xb") or a folder in `folder`: "refused" (PermissionError), "made" (and removed
        again, read gone), or "could not be tried (...)" for any other error, which deletes nothing."""
        probe = os.path.join(folder, "pb-world-probe" + (".tmp" if kind == "file" else ".d"))
        try:
            if kind == "file":
                open(probe, "xb").close()
            else:
                os.mkdir(probe)
        except PermissionError:
            return "refused"
        except OSError as e:
            return f"could not be tried ({type(e).__name__}: {e}); nothing deleted"
        try:
            os.remove(probe) if kind == "file" else os.rmdir(probe)
        except OSError as e:
            return f"made, and not removed ({type(e).__name__}: {e})"
        return "made" if not os.path.lexists(probe) else "made, and still there after its removal"

    @staticmethod
    def _refused(probe):
        try:
            probe()
        except PermissionError:
            return True
        return False

    def _made(self, what, path, probe):
        if not self._refused(probe):
            pytest.fail(f"world not made: {what} at {path}\n" + self._read_of(path))

    def _read_of(self, path):
        """What a world not made is read with, said in its failure so that the machine's own answer is in its log: the
        access list of the path and of its folder, before the deny and now; the drive and its file system; and the
        account's privileges with their state (whoami /priv names no account)."""
        lines = []
        for p in (path, os.path.dirname(path)):
            if p in self.before:
                lines.append(f"icacls before the deny: {self.before[p]}")
            lines.append(f"icacls now: {self._icacls(p)[1]}")
        drive = os.path.splitdrive(path)[0]
        try:
            import ctypes
            fs = ctypes.create_unicode_buffer(64)
            ok = ctypes.windll.kernel32.GetVolumeInformationW(drive + "\\", None, 0, None, None, None, fs, 64)
            lines.append(f"drive {drive}: file system {fs.value if ok else 'not read'}")
        except Exception as e:  # noqa: BLE001 - the read is said whatever part of it fails
            lines.append(f"drive {drive}: file system not read ({type(e).__name__})")
        try:
            lines.append(f"this process's token, read in it: {token_privileges()}")
        except OSError as e:
            lines.append(f"this process's token could not be read ({e})")
        r = subprocess.run(["whoami", "/priv"], capture_output=True, text=True)
        lines.append(f"whoami /priv (exit {r.returncode}):\n{(r.stdout + r.stderr).strip()}")
        return "\n".join(lines)

    def without_backup(self):
        """While this test's worlds stand, SeBackupPrivilege and SeRestorePrivilege are off in this process's own
        token, where a read in this process finds one enabled; elsewhere nothing changes. Nothing else is touched: no
        other privilege, no account, nothing machine-wide.
        Why: an open with backup semantics passes any access list while the backup privilege is enabled, and os.lstat
        and a folder's listing open that way (read on GitHub's Windows runner, 2026-12-13: both enabled there, the
        deny entries in place, and the world not made). An elevated administrator's token has these privileges
        present but disabled by default, and a UAC-filtered or standard token has none (a Windows 11 seat's standard
        account, the same day: none, and every world made). With them off, the runner has what a person's own account
        has. The worlds themselves are the same either way.
        Each change is read back in this process; a state that cannot be read is a world not made. The take-back
        sets each privilege to the state it was read to have before, and reads it again; a privilege that cannot be
        put back stops this process's run (every later test in it would be suspect)."""
        if self.backup_was is not None:
            return                                        # already off for this test
        try:
            was = token_privileges()
        except OSError as e:
            pytest.fail(f"world not made: this process's privileges could not be read ({e})")
        on = [name for name, state in was.items() if state]
        if not on:
            return
        self.backup_was = was
        self.back.append(self._backup_back)               # taken back last: after the worlds made under it
        for name in on:
            try:
                set_token_privilege(name, False)
            except OSError as e:
                pytest.fail(f"world not made: {name} could not be turned off in this process ({e})")
        try:
            now = token_privileges()
        except OSError as e:
            pytest.fail(f"world not made: this process's privileges could not be read again ({e})")
        if any(now[name] for name in on):
            pytest.fail(f"world not made: the backup privileges are still on in this process: {now}")

    def _backup_back(self):
        was, self.backup_was = self.backup_was, None
        bad = []
        for name, state in was.items():
            if state is not None:
                try:
                    set_token_privilege(name, state)
                except OSError as e:
                    bad.append(f"{name}: {e}")
        try:
            now = token_privileges()
            bad += [f"{name}: {now[name]} now, {was[name]} before" for name in was if now[name] != was[name]]
        except OSError as e:
            bad.append(f"the token could not be read again ({e})")
        if bad:
            pytest.exit("a privilege of this process could not be put back as it was; every later test in this "
                        "process is suspect: " + "; ".join(bad), returncode=3)

    def shut_folder(self, path):
        """POSIX: a folder with no read bit (chmod 300, or 000 where only its listing is read). Windows: a deny of RD
        (list folder) on it. It stops os.listdir and os.scandir there, and nothing else: Windows lets every account
        pass through a folder, so a file in it is still read by name (for that, shut_file or hide_file). Made
        without_backup: a listing passes any access list while the backup privilege is on."""
        path = self._path(path)
        self.without_backup()
        self._deny(path, "RD")
        self.back.append(lambda: self._take_back([path], lambda: os.listdir(path)))
        self._made("a folder that cannot be listed", path, lambda: os.listdir(path))

    def shut_file(self, path):
        """POSIX: a file at mode 000, or a file in a folder at 000 or 600, read by open(). Windows: a deny of RD (read
        data) on the file. It stops open() for reading; stat and lstat still answer. Never R: R holds READ_CONTROL,
        and the account could not take that entry back (seen)."""
        path = self._path(path)
        self._deny(path, "RD")
        self.back.append(lambda: self._take_back([path], lambda: open(path, "rb").close()))
        self._made("a file that cannot be opened", path, lambda: open(path, "rb").close())

    def hide_file(self, path):
        """POSIX: a file in a folder at mode 000 or 600, looked at by name (os.stat, os.lstat). Windows: a deny of RA
        (read attributes) on the file and of RD on its folder; stat and lstat raise PermissionError, exists() says
        False. One take-back: the folder first, then the file (the other order is refused while the folder denies).
        Made without_backup: os.lstat opens with backup semantics, which pass any access list while that is on."""
        path = self._path(path)
        folder = os.path.dirname(path)
        self.without_backup()
        self._deny(path, "RA")
        self.back.append(lambda: self._take_back([path], lambda: os.lstat(path)))
        self._deny(folder, "RD")
        self.back[-1] = lambda: self._take_back([folder, path], lambda: os.lstat(path))
        self._made("a file that cannot be looked at", path, lambda: os.lstat(path))

    def deny_create(self, path):
        """POSIX: a folder at mode 555, whose files are read and written but where nothing new is made. Windows: a deny
        of WD (create files) and AD (create folders) on it. It stops making a file in it (open: Errno 13) and a folder
        (mkdir, makedirs: WinError 5), and a rename in place there, as 555 does; a listing, a read and a write of a file
        already there still work, and os.access(path, W_OK) still says True (seen on a Windows 11 seat, 2026-12-13).
        Made without_backup. Both are tried twice, before and after it, and the four reads are said (a warning, also when
        the world is made): it counts only when the file and the folder are both refused after. A probe that was made
        is removed and read gone; one that could not be tried deletes nothing and says so."""
        path = self._path(path)
        self._deny(path, "WD,AD")

        def made_again():                                 # after the take-back: a file and a folder are made again
            got = {kind: self._probe(path, kind) for kind in ("file", "folder")}
            if got != {"file": "made", "folder": "made"}:
                raise AssertionError(f"after the take-back at {path}: {got}")
        self.back.append(lambda: self._take_back([path], made_again))
        mine = len(self.back) - 1
        reads = {f"{kind} {when}": None for when in ("before", "after") for kind in ("file", "folder")}
        for kind in ("file", "folder"):
            reads[f"{kind} before"] = self._probe(path, kind)
        self.without_backup()
        if len(self.back) > mine + 1:                     # the privileges' take-back comes after this deny's
            self.back.append(self.back.pop(mine))
        for kind in ("file", "folder"):
            reads[f"{kind} after"] = self._probe(path, kind)
        said = "; ".join(f"{k}: {v}" for k, v in reads.items())
        warnings.warn(f"deny_create at {path}: {said}")
        if not (reads["file after"] == "refused" and reads["folder after"] == "refused"):
            pytest.fail(f"world not made: a folder where nothing new can be made at {path}\n{said}\n" + self._read_of(path))

    def hold_open(self, path):
        """POSIX: a file in a folder at mode 500, seen and read but not removed. Windows: the file held open as
        Python's open() holds it, with no sharing of delete. It stops os.remove and os.rename of it (WinError 32); a
        second open still reads it. The handle is closed in a finally, and then the file must move again."""
        path = self._path(path)
        h = open(path, "rb")

        def moved():
            os.rename(path, path + ".aside")
            os.rename(path + ".aside", path)

        def let_go():
            try:
                h.close()
            finally:
                moved()                                   # an OSError here: the file still cannot be moved
        self.back.append(let_go)
        self._made("a file held open that can still be moved", path, moved)

    def reopen(self):
        """Take every world back now, the last made first, and read each path again; each is tried even when one
        before it failed, and the failures are raised together at the end."""
        errors = []
        while self.back:
            try:
                self.back.pop()()
            except pytest.exit.Exception:                 # a privilege not put back: this process's run stops
                raise
            except Exception as e:  # noqa: BLE001 - every take-back is tried; each failure is named below
                errors.append(f"{type(e).__name__}: {e}")
        if errors:
            raise AssertionError("taking a Windows world back failed: " + " | ".join(errors))


def win_world_in(request, top):
    """A WinWorld under `top`, a temp folder this test made its own (its tmp_path, or a short folder a fixture made
    for it); Windows only. Whatever happens, every world is taken back at the test's end."""
    if sys.platform != "win32":
        pytest.fail("win_world makes Windows' own failures; on Linux and macOS a test shuts a path by chmod")
    w = WinWorld(str(top))
    request.addfinalizer(w.reopen)
    return w


@pytest.fixture
def win_world(request, tmp_path):
    """A WinWorld for this test's tmp_path (Windows only); every world is taken back at the test's end."""
    return win_world_in(request, tmp_path)


@pytest.fixture
def win(request):
    """This test's WinWorld on Windows; None on Linux and macOS, where a test shuts a path by chmod."""
    return request.getfixturevalue("win_world") if NO_POSIX_MODES else None


def after_install(monkeypatch, then):
    """`then()` once `setup --folder`'s run of Claude Code's install (a test's stand-in) has returned. For Windows,
    where a stand-in cannot make the world a test's WinWorld makes (on Linux and macOS it changes a mode itself)."""
    from pitboard import folder
    real = folder._claude

    def claude(args, where, run=None):
        got = real(args, where, run)
        if args[1:2] == ["install"]:
            then()
        return got
    monkeypatch.setattr(folder, "_claude", claude)
# Windows refuses a C0 control character in a file's or a folder's name, so no path there holds one. A case named C0
# that makes such a path is not run there, by name; its DEL and C1 cases are (P123).
C0_IN_A_NAME = "Windows refuses a C0 control character in a file's or folder's name: no path there holds one (P123)"


def c0_cases(names):
    return [pytest.param(n, marks=pytest.mark.skipif(sys.platform == "win32" and n.startswith("C0"), reason=C0_IN_A_NAME))
            for n in names]


def _zone_list():
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("America/New_York")
        return True
    except Exception:                                      # no zoneinfo, or no tzdata under it
        return False


# The Windows legs' Python was seen with no time zone list (no tzdata, run 48986988541), and CI does not add one.
# There a zone named by TZ, PITBOARD_TZ or display_tz is not read: times are shown in Windows' own zone and the board says the name was not
# read (P185). A test of how a named zone is shown is not run where this Python has no list, by name; P185's own tests
# are the Windows road. A test that does not read times names its zone only where it is read (display_zone).
ZONE_LIST = _zone_list()
NO_ZONE_LIST = ("this Python has no time zone list (no tzdata), as seen on the Windows legs' Python (run 48986988541): "
                "a zone named here is not read and times are shown in Windows' own zone (P185)")
NEEDS_ZONE_LIST = pytest.mark.skipif(not ZONE_LIST, reason=NO_ZONE_LIST)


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
    are. On Windows: a deny for Everyone on reading data, attributes and extended attributes, inherited by every file
    and folder in it, and a deny on listing its parent: CI's runner and an elevated account have the backup privilege
    on, which lets a look at a folder (os.stat, os.listdir) past both, while opening a file to read is refused. No
    entry holds READ_CONTROL or WRITE_DAC (one that does blocks its own removal), and the parent's is given back
    first. The give-back is registered before the first change, so a planting that fails half way is undone too, and
    it reads the result: every file readable again, and on Windows no deny entry left. A folder a test moved away is
    not given back (as unreadable())."""
    folder = os.fspath(folder)
    parent = os.path.dirname(folder)
    files = [os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs]
    modes = [(p, os.stat(p).st_mode & 0o7777) for p in files]

    def undo():
        if os.name != "nt":
            for p, m in modes:
                os.chmod(p, m)
            return
        for p in (parent, folder):                                             # the parent first
            subprocess.run(["icacls", p, "/remove:d", "*S-1-1-0"], check=True, capture_output=True)
        r = subprocess.run(["icacls", parent, "/T"], capture_output=True, text=True, errors="replace")
        assert r.returncode == 0 and "(DENY)" not in r.stdout, "a deny entry is left in the version's folders"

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
        subprocess.run(["icacls", folder, "/deny", "*S-1-1-0:(OI)(CI)(RD,RA,REA)"], check=True, capture_output=True)
        subprocess.run(["icacls", parent, "/deny", "*S-1-1-0:(RD)"], check=True, capture_output=True)
    return give_back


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


def same_path(got, want, sep=None):
    """P193 (SEP): one path Pit Board printed (got) against the path a test wrote with "/" (want), read the way the
    person reads it on that system: on Windows want is spelled with backslashes, native()'s one swap, and then the two
    must be equal; on Linux and macOS they must be equal as written, and a "\\" stays a "\\". Nothing else turns: no
    case folding, no dropping of the home part, no trimming. For a whole expected line of "~/" paths use native()."""
    sep = os.sep if sep is None else sep
    return got == (want if sep == "/" else want.replace("/", sep))


def before_windows_lines(text):
    """P298, P295 (c) (the maintainer's ruling of 2026-12-15): on Windows a message that names `pitboard` to type ends
    with PowerShell's lines (leave.ps_beside), asserted whole by P298's and P295 (c)'s own tests. A test of the text
    every system prints reads, on Windows, the text before the FIRST of those lines, and fails when the text holds
    none: it never passes on a text cut at nothing. Off Windows the text must hold none, and comes back whole."""
    from pitboard import leave
    heads = (leave.PS_IN_PLACE.split("{}")[0], leave.WORDS_SAY)
    lines = text.split("\n")
    at = next((i for i, ln in enumerate(lines) if ln.startswith(heads)), None)
    if not leave._windows():
        assert at is None, f"PowerShell's lines off Windows: {text!r}"
        return text
    assert at is not None, f"asked to read the text before PowerShell's lines, and it holds none: {text!r}"
    return "\n".join(lines[:at]) + ("\n" if text.endswith("\n") else "")


_TILDE_BACK = re.compile(r"(?<![\w\\~.:-])~\\[^\s'\"()<>,;]*")


def slashed(text):
    """SEP: a line as Pit Board printed it, read in one form on every system: each path token that begins with "~\\"
    (Windows' form, P189) is spelled with "/", and nothing else turns. The reverse of native(), for a check that picks
    lines out of what was printed: a filter written in "/" alone picks nothing on Windows, and a check that nothing of
    a kind is there then passes there unseen."""
    return _TILDE_BACK.sub(lambda m: m.group(0).replace("\\", "/"), text)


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
           *sysconfig.get_paths().values()]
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
_seen = {"test": None, "hits": [], "umask": None}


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


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    """G20.3: each path the guard could not resolve, and why; it was compared as written. Nothing to say: nothing."""
    if not _UNRESOLVED:
        return
    n = len(_UNRESOLVED)
    terminalreporter.write_sep("-", f"the guard could not resolve {n} path{'s' if n != 1 else ''}; each was compared "
                                    "as written")
    for p, why in sorted(_UNRESOLVED.items())[:20]:
        terminalreporter.write_line(f"{p}: {why}")
    if n > 20:
        terminalreporter.write_line(f"and {n - 20} more")


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SESSION_TMP, ignore_errors=True)
    if _seen.get("made_base"):
        shutil.rmtree(_seen["made_base"], ignore_errors=True)


if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
