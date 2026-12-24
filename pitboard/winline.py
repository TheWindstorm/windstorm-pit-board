"""Pit Board's status line wrapper on Windows (W-SEGMENT, plan G10.5): the same work as statusline.sh, in Python.

setup writes this file's text, whole, into the home's statusline.py, after two lines of its own (the MARK line holds
the person's own command) and before the call at the end, so the wrapper needs nothing of Pit Board's to run: when the
home's copy of Pit Board is gone, the person's own line still prints. Standard library only.

Claude Code runs the setting's one line, `python -I "<home>/statusline.py"`, in Git Bash when it finds it and in
PowerShell when it does not (read in Claude Code 2.1.336's own program, not yet seen run); the line is written to mean
the same in both. The person's own command is run in the shell Claude Code would pick, by the same rule, read on each
run, so a Git for Windows that comes or goes later changes nothing here.

What it does, in order, as the sh wrapper:
1. reads the input whole, and hands it on byte for byte;
2. runs the person's own command, if there is one;
3. shows the segment Pit Board kept for this session when it is still true (P54), else runs Pit Board's `status`
   under a cap of STATUS_CAP_SECONDS (P52), in a Windows job object that is closed at the cap with every process in
   it, so a child left behind cannot hold the line either; no console control event is ever sent (W-KILL);
   A read that is not done at the cap goes on by itself, at most one in a home at a time, and leaves its answer; until
   then the last count that was read stands in its place, with the time of that read (P351);
4. prints the segment first: before a one-line status line, joined with " · ", or on its own line above one of
   several lines (G10.5). Where Pit Board's part cannot be shown (past the cap, its run failed, or it could not be
   started), NOT_READ stands in its place, joined the same way (G10.4, P231); a part that read and found nothing
   open prints nothing. Where the home is closed to this window, closed_words does (P330): no later read would work.
"""
import errno
import ntpath
import os
import re
import shutil
import subprocess
import sys
import threading
import time

STATUS_CAP_SECONDS = 1
READ_LIMIT_SECONDS = 20   # P351: a read that goes on past the cap is ended this long after its start
NOT_READ = "Pit Board: not read this time"   # P231 (G10.4): the wrapper's own mark, never kept as a segment
CLOSED = "closed to this window"
SEG_MARK = "pitboard-seg 1"
_SID_OK = re.compile(r"[a-z0-9-]+")
_SID_KEY, _NAME_KEY = '"session_id":"', '"session_name":"'


# ------------------------------------------------------------------ the session id and name, cut as the sh wrapper cuts
def cut_id_and_name(text):
    """(sid, name, name_ok) as statusline.sh cuts them from the input's text: the id is the text after the one
    '"session_id":"' up to the next quote, kept only when it holds a-z, 0-9 and - alone; the name is the JSON text of
    the one '"session_name":"' up to its first quote not escaped, kept escaped as it came. name_ok is False when the
    name key is there in any other form (null, a space after the colon), more than once, or its closing quote is
    missing: a name it cannot tell. No key at all is a name of "" that it can tell."""
    sid = ""
    if text.count(_SID_KEY) == 1:
        sid = text.split(_SID_KEY, 1)[1].split('"', 1)[0]
        if not _SID_OK.fullmatch(sid):
            sid = ""
    if text.count(_NAME_KEY) == 1:
        rest, name = text.split(_NAME_KEY, 1)[1], ""
        while '"' in rest:
            piece, rest = rest.split('"', 1)
            name += piece
            slashes = len(piece) - len(piece.rstrip("\\"))
            if slashes % 2 == 0:
                return sid, name, True
            name += '"'
        return sid, name, False
    if text.count(_NAME_KEY) > 1 or '"session_name"' in text:
        return sid, "", False
    return sid, "", True


def kept_segment(home, sid, name, now=None, plain=None):
    """P54: the segment Pit Board kept for this session (state/<sid>.seg), when every check of statusline.sh holds;
    else None. The first line: the mark, the version, the time the text stays true until, the moment Pit Board
    started, NO_COLOR as it was, the number of files named; then the name it was kept for, the segment, and one line
    for each file: "+ path" (there, and strictly older than the kept file) or "- path" (not there)."""
    now = int(time.time()) if now is None else now
    plain = ("NO_COLOR" in os.environ) if plain is None else plain
    path = os.path.join(home, "state", sid + ".seg")
    try:
        with open(path, "rb") as f:
            raw = f.read()
        mine = os.stat(path).st_mtime_ns
    except OSError:
        return None
    lines = raw.split(b"\n")[:-1]                   # a last line with no line feed is not read, as `read` does not
    if len(lines) < 3:
        return None
    try:
        head, knm, seg = (x.decode("utf-8") for x in lines[:3])
        deps = [os.fsdecode(x) for x in lines[3:]]
    except UnicodeDecodeError:
        return None
    for d in deps:
        if d.startswith("+ "):
            try:
                if not os.stat(d[2:]).st_mtime_ns < mine:
                    return None
            except OSError:
                return None
        elif d.startswith("- "):
            if os.path.exists(d[2:]):
                return None
        else:
            return None
    w = head.split()
    if len(w) < 7 or f"{w[0]} {w[1]}" != SEG_MARK or w[5] != ("1" if plain else "0") or w[6] != str(len(deps)) \
            or knm != name:
        return None
    try:
        if not int(w[4]) <= now < int(w[3]):
            return None
    except ValueError:
        return None
    return seg


# ------------------------------------------------------------------ P351: a count not read within the cap
# last_read and file_turn use only os and time: setup puts their text into statusline.sh's few lines of Python too.
def last_read(home, sid, name, now=None, plain=None):
    """P351: the last answer Pit Board read for this session, with the time of that read in its words, as bytes; None
    when there is none that can be trusted. `status` keeps it in state/<sid>-last.seg: a first line (the mark, the
    version, 0, the moment of the read, NO_COLOR as it was, 0, and the first and last second of that day), the
    session's name as the wrapper cut it, the words for the day of the read (3 asks, read 4:12 PM ET) and the words
    for any other day, which name the day and the year. An answer from after now (a clock that went back) is none."""
    now = int(time.time()) if now is None else now
    plain = ("NO_COLOR" in os.environ) if plain is None else plain
    try:
        with open(os.path.join(home, "state", sid + "-last.seg"), "rb") as f:
            lines = f.read().split(b"\n")
        w = lines[0].split()
        if len(lines) != 5 or lines[4] or w[:2] != [b"pitboard-seg", b"1"] or lines[1] != name \
                or w[5] != (b"1" if plain else b"0") or not int(w[4]) <= now:
            return None
        return lines[2 if int(w[7]) <= now <= int(w[8]) else 3] or None
    except (OSError, ValueError, IndexError):
        return None


def file_turn(home, sid, end):
    """P351: the one turn in this home to go on past the cap, taken before the read starts. [fd]: ours, for as long as
    any process holds fd (a lock of the system's, gone with its holder). None: another session's read has it, or it
    cannot be taken, so this read ends at the cap. False: this session's own read has it and still ran at `end`."""
    import fcntl
    mine = ('"%s"' % sid).encode("ascii", "replace")
    try:
        fd = os.open(os.path.join(home, "state", "status-turn.json"),
                     os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    except OSError:
        return None
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                same = os.pread(fd, 200, 0) == mine
                if not same or time.monotonic() >= end:
                    os.close(fd)
                    return False if same else None
                time.sleep(0.03)
        os.ftruncate(fd, 0)
        os.pwrite(fd, mine, 0)
    except OSError:                              # no lock here, or a full disk: no turn, and nothing held
        os.close(fd)
        return None
    return [fd]


def event_turn(home, sid, end):
    """file_turn on Windows, by two named events that hold nothing: one for the home, one for this session in it. Such
    a name is there while any process holds it, so it goes with the read, and no file is written for it."""
    k, _, _, ctypes = _job_api()
    base = "Local\\pitboard-read-" + re.sub(r"[^a-z0-9]+", "-", ntpath.normcase(ntpath.abspath(home)).lower())[-150:]

    def make(name):                              # the new event; 0 where Windows makes none, None where it is there
        ctypes.set_last_error(0)
        h = k.CreateEventW(None, True, False, name)
        if h and ctypes.get_last_error() == _ALREADY_EXISTS:
            k.CloseHandle(h)
            return None
        return h or 0
    while True:
        own = make(base + "-" + sid[:64])
        if own is not None:
            break
        if time.monotonic() >= end:
            return False
        time.sleep(0.03)
    one = make(base) if own else None
    if not one:
        if own:
            k.CloseHandle(own)
        return None
    return [own, one]


def let_go(turn):
    """This process's hold on the turn ends; the read's own, handed to it at its start, stays."""
    for h in turn or ():
        if sys.platform == "win32":
            _job_api()[0].CloseHandle(h)
        else:
            os.close(h)


def input_file(home, sid, data):
    """P351: the input for a read that may outlive this process, as an open file: a pipe would end in the middle when
    the wrapper ends. Private, and gone as soon as the last process that holds it is (Windows' O_TEMPORARY; elsewhere
    at once). Where a computer lost power in between, store.clear_leftovers knows the name and takes it away."""
    path = os.path.join(home, "state", f"{sid}-last.seg.{os.getpid()}.tmp")
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_TEMPORARY", 0)
                 | getattr(os, "O_NOINHERIT", 0), 0o600)
    try:
        if not hasattr(os, "O_TEMPORARY"):
            os.unlink(path)
        with os.fdopen(os.dup(fd), "wb") as f:
            f.write(data)
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        os.close(fd)
        raise
    return fd


# Runs a program file as its own Python would, and ends the process at the limit, whatever it is doing then: Python's
# own timer for this needs no turn of the interpreter's. The job (below) then takes whatever the read had started.
LIMITED = ("import faulthandler, sys; faulthandler.dump_traceback_later(float(sys.argv[1]), exit=True); "
           "sys.argv = sys.argv[2:]; f = open(sys.argv[0], 'rb'); s = f.read(); f.close(); "
           "m = type(sys)('__main__'); m.__file__ = sys.argv[0]; sys.modules['__main__'] = m; "
           "exec(compile(s, sys.argv[0], 'exec'), m.__dict__)")


# ------------------------------------------------------------------ the shell Claude Code would pick, and the own line
GIT_BASH_PLACES = ("C:\\Program Files\\Git\\bin\\bash.exe", "C:\\Program Files (x86)\\Git\\bin\\bash.exe")
BASH_NAMES = ("bash.exe", "sh.exe", "bash", "sh")
ABSOLUTE = re.compile(r"[\\/]|[A-Za-z]:[\\/]")     # absolute as Node's path.win32.isAbsolute reads it, on any Python
FROM_A_ROOT = re.compile(r"[A-Za-z]:[\\/]|[\\/]{2}[^\\/]")     # P294: a drive's root (C:\) or a share (\\server\...)
NO_CURRENT = "NoDefaultCurrentDirectoryInExePath"               # P294: Windows, Command Prompt, Python 3.12+ read it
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


def git_bash(environ=None, which=on_path, isfile=os.path.isfile):
    """The Git Bash Claude Code would run a command in, found in the order Claude Code's own code finds it (read in
    the programs of 2.1.280 and 2.1.336 on a Linux machine, 2026-12-05; a reading, not yet seen on Windows):
    CLAUDE_CODE_GIT_BASH_PATH when its file is named bash.exe, sh.exe, bash or sh, is an absolute path (2.1.336; not
    asked in 2.1.280) and is there, and otherwise on to the next; then Git for Windows' two standard places; then
    bin\\bash.exe two folders above the git on the PATH; None when none of them is there."""
    environ = os.environ if environ is None else environ
    given = environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    if given and ntpath.basename(given).lower() in BASH_NAMES and ABSOLUTE.match(given) and isfile(given):
        return given
    for place in GIT_BASH_PLACES:
        if isfile(place):
            return place
    git = which("git")
    if git:
        bash = ntpath.join(ntpath.dirname(ntpath.dirname(git)), "bin", "bash.exe")       # <Git>\cmd\git.exe -> <Git>
        if isfile(bash):
            return bash
    return None


def _followed(path, isfile, readlink):
    """A Store alias followed to its file, as Claude Code does; one Python cannot follow (os.readlink reads symlinks
    and junctions only) is run itself, which starts the same pwsh. Whether Bun's readlink follows one was not read."""
    try:
        target = readlink(path)
    except (OSError, ValueError, NotImplementedError):
        return path if isfile(path) else None
    return target if ABSOLUTE.match(target) and isfile(target) else None


def _store_alias(path):
    parts = [p for p in re.split(r"[\\/]+", path.lower()) if p]
    return len(parts) >= 3 and parts[-2] == "windowsapps" and parts[-3] == "microsoft"


def power_shell(environ=None, which=on_path, isfile=os.path.isfile, readlink=os.readlink):
    """The PowerShell Claude Code would run a command in, in its order (Claude Code 2.1.336's m(), read in its
    program on a Linux machine, 2026-12-05; not seen on Windows): pwsh on the PATH, a Store alias followed; then pwsh 7
    in Program Files, the WindowsApps pwsh followed, and .dotnet\\tools; then Windows PowerShell 5.1 in System32;
    then powershell on the PATH; None when there is none."""
    environ = os.environ if environ is None else environ
    pwsh = which("pwsh")
    if pwsh and _store_alias(pwsh):
        pwsh = _followed(pwsh, isfile, readlink)
    if pwsh:
        return pwsh

    def under(name, *rest):
        root = environ.get(name)
        return ntpath.join(root, *rest) if root and ABSOLUTE.match(root) else None
    seven = under("ProgramFiles", "PowerShell", "7", "pwsh.exe")
    store = under("LOCALAPPDATA", "Microsoft", "WindowsApps", "pwsh.exe")
    dotnet = under("USERPROFILE", ".dotnet", "tools", "pwsh.exe")
    for found in ((seven if seven and isfile(seven) else None), (store and _followed(store, isfile, readlink)),
                  (dotnet if dotnet and isfile(dotnet) else None)):
        if found:
            return found
    five = ntpath.join(environ.get("SYSTEMROOT") or "C:\\Windows", "System32", "WindowsPowerShell", "v1.0",
                       "powershell.exe")
    if isfile(five):
        return five
    return which("powershell") or None


def _first_word(command):
    """The first word as Claude Code's _Ts reads it: through quotes and backslashes, to the first white space."""
    n, word, i = command.strip(), "", 0
    while i < len(n):
        c = n[i]
        if c in "\"'":
            end = n.find(c, i + 1)
            if end == -1:
                word += n[i + 1:]
                break
            word, i = word + n[i + 1:end], end + 1
        elif c == "\\" and i + 1 < len(n):
            word, i = word + n[i + 1], i + 2
        elif c.isspace():
            break
        else:
            word, i = word + c, i + 1
    return word


# Claude Code's three ${NAME} placeholders, written ${env:NAME} on the PowerShell road (its rJs). Text in the
# person's command, not a name Pit Board reads: the values come to that command from Claude Code, untouched.
PS_PLACEHOLDER = re.compile(r"\$\{((?:CLAUDE_PROJECT_DIR|CLAUDE_PLUGIN_ROOT|CLAUDE_PLUGIN_DATA))\}")
PS_EXIT_LINE = "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }"


def own_argv(command, bash=None, powershell=None, environ=None):
    """The person's own command as Claude Code 2.1.336 runs a status line (read in its program, 2026-12-05): in Git
    Bash when there is one, with "bash " before a first word ending in .sh (its _Ts); else in PowerShell with
    -NoProfile -NonInteractive, -ExecutionPolicy Bypass unless CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY is set,
    and -Command with ${NAME} of its three placeholders written ${env:NAME} (its rJs) and the line that sets the exit
    code after it. None when there is neither shell: Claude Code then shows no own line."""
    if bash:
        return [bash, "-c", "bash " + command if _first_word(command).endswith(".sh") else command]
    if not powershell:
        return None
    environ = os.environ if environ is None else environ
    command = PS_PLACEHOLDER.sub(lambda m: "${env:" + m.group(1) + "}", command)
    policy = [] if environ.get("CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY") else ["-ExecutionPolicy", "Bypass"]
    return [powershell, "-NoProfile", "-NonInteractive"] + policy + ["-Command", command + PS_EXIT_LINE]


def _trim(b):
    """As the shell's $( ) does: the line feeds at the end go (and a carriage return before each, on Windows)."""
    while b.endswith(b"\n"):
        b = b[:-2] if b.endswith(b"\r\n") else b[:-1]
    return b


def run_own(command, data, bash=None, run=subprocess.run, powershell=None):
    if not bash and powershell is None:
        powershell = power_shell()
    argv = own_argv(command, bash, powershell)
    if argv is None:
        return b""
    try:
        r = run(argv, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except (OSError, ValueError):
        return b""
    return _trim(r.stdout or b"")


# ------------------------------------------------------------------ the cap: a job object, closed at the cap (W-KILL)
_CREATE_SUSPENDED, _CREATE_NO_WINDOW = 0x00000004, 0x08000000
_JOB_EXTENDED_LIMITS, _KILL_ON_JOB_CLOSE = 9, 0x00002000
_ALREADY_EXISTS, _DUPLICATE_SAME_ACCESS = 183, 2


def _job_api():
    import ctypes
    from ctypes import wintypes

    class IO(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("Basic", BASIC), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    nt = ctypes.WinDLL("ntdll")
    k.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    k.SetInformationJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k.TerminateJobObject.restype = wintypes.BOOL
    k.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    k.CreateEventW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    k.CloseHandle.restype = wintypes.BOOL
    nt.NtResumeProcess.argtypes = (wintypes.HANDLE,)
    nt.NtResumeProcess.restype = ctypes.c_long
    info = EXTENDED()
    info.Basic.LimitFlags = _KILL_ON_JOB_CLOSE
    return k, nt, info, ctypes


def _hand_over(p, handles):
    """P351: the child, before it runs, gets its own hold on each handle: its job and the turn. So both last as long
    as the child does and end with it, whoever started it. False when Windows refused one."""
    import _winapi
    try:
        for h in handles:
            _winapi.DuplicateHandle(_winapi.GetCurrentProcess(), h, int(p._handle), 0, False, _DUPLICATE_SAME_ACCESS)
    except OSError:
        return False
    return True


def _start_in_job(argv, env, stdin=subprocess.PIPE, turn=None):
    """The child, started suspended, put in a job of its own and then let run, so nothing it starts is outside the
    job. Windows 8 and later nest jobs, so this holds when Pit Board itself already runs in one. (proc, job); job is
    None when Windows refused it, and then only the child itself can be stopped at the cap. `turn` (P351) is emptied
    where the child could not be given its hold on it and on its job: it then ends at the cap as any other."""
    k, nt, info, ctypes = _job_api()
    p = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                         creationflags=_CREATE_SUSPENDED | _CREATE_NO_WINDOW)
    job = k.CreateJobObjectW(None, None)
    if job and not (k.SetInformationJobObject(job, _JOB_EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info))
                    and k.AssignProcessToJobObject(job, int(p._handle))):
        k.CloseHandle(job)
        job = None
    if turn and not (job and _hand_over(p, [job] + turn)):
        let_go(turn)
        turn.clear()
    nt.NtResumeProcess(int(p._handle))
    return p, job, k


def capped(argv, data, seconds=STATUS_CAP_SECONDS, env=None, turn=None):
    """(exit code, output) of argv given data, or (124, b"") when it runs past the cap. On Windows every process in
    its job is stopped at the cap; elsewhere (only the tests run this there) the child alone. With a `turn` (P351),
    `data` is an open file, and a child that runs past the cap is left to go on; the turn is let go here."""
    job = k = None
    stdin = data if turn else subprocess.PIPE
    try:
        if sys.platform == "win32":
            p, job, k = _start_in_job(argv, env, stdin, turn)
        else:
            p = subprocess.Popen(argv, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 env=env, pass_fds=turn or ())
    except (OSError, ValueError):
        let_go(turn)
        return 127, b""
    goes_on = bool(turn)
    let_go(turn)
    got = {}

    def talk():
        try:
            got["out"] = p.communicate(None if p.stdin is None else data)[0]
        except (OSError, ValueError):
            got["out"] = b""
    t = threading.Thread(target=talk, daemon=True)
    t.start()
    t.join(max(0, seconds))
    try:
        if t.is_alive():
            if goes_on:
                pass                             # P351: its own limit ends it, and it leaves its answer
            elif job is not None:
                k.TerminateJobObject(job, 124)
            else:
                p.kill()                         # TerminateProcess on Windows: no console event
            return 124, b""
        return p.returncode, got.get("out", b"")
    finally:
        if job is not None:
            k.CloseHandle(job)                   # kill-on-close: whatever is left in the job goes with it, unless the
                                                 # child has its own hold on it (P351)


# ------------------------------------------------------------------ P330: a home this window may not open
def on_windows():
    return sys.platform == "win32"


def _look(path):
    if os.path.isdir(path):
        os.listdir(path)
    elif sys.platform == "win32" and "_winapi" in sys.builtin_module_names:     # open() gives errno 13 for a lock and
        import _winapi                                                          # for a refusal alike; this, 32 and 5
        _winapi.CloseHandle(_winapi.CreateFile(path, 0x80000000, 7, 0, 3, 0, 0))    # read it, all sharing, as it is
    else:
        open(path, "rb").close()


def refused(path, look=_look, nt=None):
    """True where this account is not allowed to read the path: Windows' error 5, never 32 (another program holds
    it), and met twice, since a file that is being replaced answers 5 for a moment. Not there is not refused."""
    for n in range(2):
        try:
            look(path)
            return False
        except OSError as e:
            if (getattr(e, "winerror", None) != 5) if (os.name == "nt" if nt is None else nt) else e.errno != errno.EACCES:
                return False
        time.sleep(0.05 * (1 - n))
    return True


def shut(home, also=None):
    """Whether this window may not open the home, a part of it every run reads, or the file `also`."""
    parts = ("", "lanes.json", "lanes", "state", "pitboard", os.path.join("pitboard", "launch.py"))
    return any(refused(p) for p in [os.path.join(home, p) if p else home for p in parts] + [also] * bool(also))


def open_step(home):
    """The command that opens it again (walked 2026-12-18, issue 487): each list becomes the one its folder hands down."""
    return f'icacls "{os.path.normpath(home)}" /reset /t /c'


def closed_words(home):
    return f'Pit Board: its home is {CLOSED}. In a Command Prompt opened with "Run as administrator", run: ' + open_step(home)


# ------------------------------------------------------------------ the whole wrapper
def join(own, pb):
    if own and pb:
        return pb + (b"\n" if b"\n" in own else " · ".encode("utf-8")) + own
    return own + pb


def whole(home):
    """P360: does the home's launch.py end as every version's ends, with the line that runs it? A damaged one can end 0
    and print nothing, which would read as nothing open. Read only where a run printed nothing."""
    try:
        with open(os.path.join(home, "pitboard", "launch.py"), "rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 400))
            last = f.read().rstrip().rsplit(b"\n", 1)[-1].strip()
    except OSError:
        return False
    return last.startswith(b"# P129: the last line of launch.py") or (last.startswith(b"sys.exit(") and b"main()" in last)


def read_count(home, sid, name, data, env, python):
    """P351: (exit code, output) of one read by Pit Board's `status`, under the cap from this moment. The read that has
    the turn goes on past the cap, to its own limit; where this session's own read still goes on, no other is started,
    and its end is waited for no longer than the cap."""
    end, turn, fd = time.monotonic() + STATUS_CAP_SECONDS, None, None
    if sid:
        turn = (event_turn if sys.platform == "win32" else file_turn)(home, sid, end)
    if turn is False:
        return 124, b""
    if turn:
        try:
            fd = input_file(home, sid, data)
        except OSError:
            let_go(turn)
            turn = None
    try:
        return capped([python, "-I", "-c", LIMITED, str(READ_LIMIT_SECONDS), os.path.join(home, "pitboard", "launch.py"),
                       "status"], data if fd is None else fd, end - time.monotonic(), env, turn)
    finally:
        if fd is not None:
            os.close(fd)


def main(home, original, stdin=None, stdout=None, bash=None, python=None):
    data = (stdin or sys.stdin.buffer).read()
    out = stdout or sys.stdout.buffer
    if bash is None:
        bash = git_bash() or ""
    own = run_own(original, data, bash or None) if original else b""
    sid, name, name_ok = cut_id_and_name(data.decode("utf-8", "replace"))
    pb = None
    if sid and name_ok:
        seg = kept_segment(home, sid, name)
        pb = seg.encode("utf-8") if seg is not None else None
    if pb is None:
        env = dict(os.environ, PITBOARD_HOME=home)
        if os.name == "nt":             # P294: what Pit Board starts is never looked for in the current folder
            env = {k: v for k, v in env.items() if k.upper() != NO_CURRENT.upper()}
            env[NO_CURRENT] = "1"
        if sid and name_ok:
            env.update(PITBOARD_WRAPPER_SID=sid, PITBOARD_WRAPPER_NAME=name)
        known = sid if name_ok else ""
        code, got = read_count(home, known, name, data, env, python or sys.executable)
        if code == 0 and (_trim(got) or whole(home)):
            pb = _trim(got)
        elif shut(home):                              # P231: a cut or a failure is said, never nothing
            pb = closed_words(home).encode("utf-8", "replace")
        else:                                         # P351: past the cap, the last count read, with its time
            pb = (last_read(home, known, name.encode("utf-8", "replace")) if known and code == 124 else None) \
                or NOT_READ.encode("utf-8")
    out.write(join(own, pb))
    out.flush()
    return 0
# P417: the last line of winline.py.
