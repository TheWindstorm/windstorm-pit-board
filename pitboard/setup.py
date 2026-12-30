"""pitboard setup (plan G18.1): show a numbered plan; change nothing without --apply.

Milestone 1 builds `--minimal`: the config file, the stable launcher copy (G21.4) and the
status line wrapper (G10.5). Every file it changes keeps a `.bak-<timestamp>` copy.
Standard library only.
"""
import errno
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time

from . import __version__, launch, leave, oldwrapper, stablecopy, store, winacl, winline

MARK = "# pitboard-original-command: "
_WINDOWS = os.name == "nt"   # P205: read at each call, so a test can stand Windows' link answers in
STATUS_CAP_SECONDS = 1   # G10.5: past this, the last count read with its time (P351), or the mark (NOT_READ, P231)
READ_LIMIT_SECONDS = winline.READ_LIMIT_SECONDS   # P351: when a read that goes on past the cap is ended
NO_PYTHON = "Pit Board could not start: no python3 on the PATH of the status line"   # P66: the wrapper's own line
NOT_READ = winline.NOT_READ   # P231 (G10.4): in the part's place when it ran past the cap, failed or could not start
# P52: the cap, needing no program the machine may lack. P351: the read has a guard of its own, started first and in no
# session but its own, so neither the wrapper's end nor a redraw that Claude Code cancels leaves a read with no limit.
# The guard ends the read's whole process group: at the cap, or, for the one read that has the turn, at its own limit.
# Each redraw that runs Pit Board pays for these lines, so they start the read themselves: loading subprocess and signal
# took longer than all the rest of them. (_signal is where signal has its calls from; 9 is SIGKILL.)
CAP_RUNNER = '''import os, select, sys, time
from _signal import SIG_DFL, SIGPIPE, SIGXFSZ, signal
start = time.monotonic()
end, limit, home, sid, name, argv = (start + float(sys.argv[1]), start + float(sys.argv[2]),
                                     os.environ["PITBOARD_HOME"], sys.argv[3], os.fsencode(sys.argv[4]), sys.argv[5:])


%s


def guard(data, turn, out):
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for fd in range(3):
        os.dup2(null, fd)
    try:                                           # nothing that waits for the wrapper to end is held open here
        held = [int(fd) for fd in os.listdir("/dev/fd")]
    except OSError:
        held = range(3, 256)
    for fd in held:
        if fd > 2 and fd != out and fd not in (turn or ()):
            try:
                os.close(fd)
            except OSError:
                pass
    theirs, w = os.pipe()
    r, to = os.pipe()
    p = os.fork()
    if p == 0:                                     # the read, in a session of its own; Python's other files close here
        try:
            os.setsid()
            os.dup2(theirs, 0)
            os.dup2(to, 1)
            signal(SIGPIPE, SIG_DFL)               # as a shell would start it: Python leaves these two ignored
            signal(SIGXFSZ, SIG_DFL)
            os.execv(argv[0], argv)
        finally:
            os._exit(127)
    os.close(theirs)
    os.close(to)
    os.set_blocking(w, False)
    got, code, stop, nap = b"", None, end, 0.0005
    while code is None:
        left = stop - time.monotonic()
        if left <= 0:
            if stop == end and turn:               # past the cap, with the turn: it goes on, and its answer is its own
                os.close(out)
                out, stop = None, limit
                continue
            for kill in (os.killpg, os.kill):      # its group; the process alone where it has made none yet
                try:
                    return kill(p, 9)
                except OSError:
                    pass
            return
        if w is not None and not data:
            w = os.close(w)
        if r is None:                              # it closed its output: it ends now, or it is ended as above
            nap = min(2 * nap, 0.05)
        some, room, _ = select.select([] if r is None else [r], [w] if data else [], [], left if r else min(left, nap))
        if room:
            try:
                data = data[os.write(w, data[:65536]):]
            except BlockingIOError:
                pass
            except OSError:                        # it reads no more
                data = b""
        if some:
            part = os.read(r, 65536)
            got += part
            r = r if part else os.close(r)
        if r is None:
            done, how = os.waitpid(p, os.WNOHANG)
            if done:                               # ended by a signal: as a shell counts it
                code = os.WEXITSTATUS(how) if os.WIFEXITED(how) else 128 + os.WTERMSIG(how)
    if out is not None:
        os.write(out, b"%%d " %% code + got)


data = sys.stdin.buffer.read()
turn = file_turn(home, sid, end) if sid else None
got = b""
if turn is not False:                              # False: this session's own read still goes on; no other is started
    r, w = os.pipe()
    if os.fork() == 0:
        try:
            guard(data, turn, w)
        finally:
            os._exit(0)
    os.close(w)
    while True:
        left = end - time.monotonic()
        if left <= 0 or not select.select([r], [], [], left)[0]:
            got = b""
            break
        part = os.read(r, 65536)
        if not part:
            break
        got += part
code, said = got.split(b" ", 1) if got else (b"127", b"")
if not got and time.monotonic() >= end:
    said = last_read(home, sid, name) if sid else None
    code = b"124" if said is None else b"0"
sys.stdout.buffer.write(said or b"")
sys.exit(int(code))'''


def own_text(name):
    """P351: the text of one function of winline.py, for statusline.sh's few lines of Python: one text decides what is
    trusted and whose turn it is, in both wrappers."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "winline.py"), encoding="utf-8") as f:
        text = f.read()
    return text[text.index(f"def {name}("):].split("\n\n\n", 1)[0]


def claude_settings_path():
    return os.path.join(os.path.expanduser("~"), ".claude", "settings.json")


NEXT = "then run setup once more."
PLAN_ANEW = "Run setup once more: its plan then reads that file as it is now."          # P381


class Stop(ValueError):
    """P65: setup cannot go on and has written nothing. The text says what happened; P20: `tell` is the person's one
    next step, the lines of the numbered block printed last."""

    def __init__(self, text, tell=()):
        super().__init__(text)
        self.tell = list(tell)


def told(what, step):
    """P20: the one line the person hears when setup stops: what setup did, then their one next step."""
    return f"Pit Board's setup {what}. {step}, {NEXT}"


class Moved(OSError):
    """P381, P393: a file is not as the plan read it, in a way setup does not decide: nothing was written to it."""

    def __init__(self, what):
        super().__init__(errno.EINVAL, what)


class Stopped(RuntimeError):
    """P65: the system refused a write of the plan. at: the item; done: the items written before it; kept: what the
    refused step itself made first and could not take away (a backup, a folder)."""

    def __init__(self, items, at, done, error, kept=()):
        self.items, self.at, self.done, self.error, self.kept = items, at, list(done), error, list(kept)
        super().__init__(f"could not write {leave._short(at.path)}: {why(error)}")


class CtrlC(Exception):
    """P398: the person's Ctrl-C, met between two steps, so that it gets the undo any other stop gets."""

    def __init__(self):
        super().__init__("stopped by Ctrl-C")


HEARD = []                                 # P398: the Ctrl-C that came since the last between()


def _hear(*_):
    HEARD.append(True)


def hold():
    """P398: from setup's first write on, Ctrl-C waits for the end of the step, so that every file is whole and its
    backup and record are kept in step; let_go() ends it. Only the main thread, and only where Ctrl-C has Python's own
    way: a program that ignores it goes on doing so."""
    if threading.current_thread() is threading.main_thread() \
            and signal.getsignal(signal.SIGINT) is signal.default_int_handler:
        HEARD.clear()
        signal.signal(signal.SIGINT, _hear)


def let_go():
    """Whether hold() was on."""
    held = signal.getsignal(signal.SIGINT) is _hear
    if held:
        signal.signal(signal.SIGINT, signal.default_int_handler)
        HEARD.clear()
    return held


def between():
    """P398: a Ctrl-C that waited stops setup here."""
    if HEARD:
        HEARD.clear()
        raise CtrlC()


def at_once(run):
    """P398: `run` for Claude Code's own command, which can take minutes: a Ctrl-C ends that wait at once."""
    def heard(*a, **k):
        between()
        held = False
        try:
            held = let_go()
            return run(*a, **k)
        except KeyboardInterrupt:
            raise CtrlC() from None
        finally:
            if held:
                hold()
    return heard


def why(e):
    """The system's own words for an error, without its number and without a path (the line above names it). P288: not
    those of Windows' error 32, which say that another program holds the file: a move refused is said by its name."""
    if getattr(e, "winerror", 0) == 32:
        return type(e).__name__
    return getattr(e, "strerror", None) or type(e).__name__


def _can_write(path):
    """Asked of the system for this process, not read from the mode: it also knows a read-only disk and access lists.
    P374: on Windows os.access reads no access list, so Windows is asked by opening the path; None there: no answer."""
    if os.name == "nt":
        from . import winacl
        return winacl.may_write(path)
    return os.access(path, os.W_OK | (os.X_OK if os.path.isdir(path) else 0),
                     effective_ids=os.access in os.supports_effective_ids)


def _mode(path):
    """The mode, for a line that says a file or folder cannot be written. Not on Windows: there Python makes one up (777
    for a folder closed by its access list), so it would say the opposite of the line it ends (P374)."""
    if os.name == "nt":
        return ""
    try:
        return f" (mode {stat.S_IMODE(os.stat(path).st_mode):o})"
    except OSError:
        return ""


def _nearest(d):
    """(the nearest folder above d that is there, the topmost folder on the way that is not)."""
    gone = None
    while not os.path.lexists(d) and os.path.dirname(d) != d:
        gone, d = d, os.path.dirname(d)
    return d or os.curdir, gone                               # P397: a name alone is in this folder


def ask_first(items):
    """P65, P87: what will refuse is asked before the first write, of the plan and of the apply alike. For the
    settings file the plan writes: can the file be written, and can a file be made in its folder (the new file and its
    backup are made there)? For everything else the plan writes (Pit Board's home): can a file be made in each folder,
    or the folder itself where it is not there yet? A no is a Stop, with nothing made. What the plan keeps is not
    asked about. P374: what gave no answer is returned, to be said in the plan; it is never taken for a yes."""
    mine, home, spots, clear = [], {}, [], []             # the settings file's noes; the home's, by folder
    unasked = []

    def shut(path, folder=True):
        may = _can_write(path) if not folder or os.path.isdir(path) else False
        if may is None:
            unasked.append(path)
        return may is False

    for it in items:
        if it.action.startswith("keep") or it.name_only or it.close is not None:
            continue
        d = os.path.dirname(it.path)
        if it.json_obj is None:
            d, gone = _nearest(d)
            if shut(d) and (d not in home or not gone):
                home[d] = (f"{leave._short(gone)} is not there, and it cannot be made: " if gone else "") \
                    + f"no write permission in {leave._short(d)}{_mode(d)}"
        elif os.path.lexists(it.path):
            if leave.read_only_mark(it.path):                         # P370: Windows' mark, never "no permission"
                mine.append(f"the file is read-only: {leave._short(it.path)}")
                clear.append(it.path)
            elif shut(it.path, folder=False):
                mine.append(f"no write permission on the file: {leave._short(it.path)}{_mode(it.path)}")
                spots.append(leave.path_in(it.path))                  # P28: the spots are said in the block only
            if shut(d):
                mine.append(f"no write permission in its folder: {leave._short(d)}{_mode(d)}")
                spots.append(leave.path_in(d))
        else:
            d, gone = _nearest(d)
            if shut(d):
                mine.append(f"{leave._short(gone)} is not there, and it cannot be made: no write permission in "
                            f"{leave._short(d)}{_mode(d)}" if gone else
                            f"no write permission in its folder: {leave._short(d)}{_mode(d)}")
                spots.append(leave.path_in(d))
    if mine or home:
        what = " and ".join((["the settings file"] if mine else []) + (["Pit Board's home"] if home else []))
        spots += [leave.path_in(d) for d in home]
        tell = []
        if clear:                                         # one file, however many items ask it
            tell.append(told(f"changed nothing: {leave.path_in(clear[0])} is {leave.marks(clear[0])}",
                             leave.clear_it(clear[0])) + f"\n{leave.clear_line(clear[0])}")
        raise Stop(f"stopped before any write: {what} cannot be written.\n"      # P349: two items may ask one file
                   + "".join(f"  {n}\n" for n in dict.fromkeys(mine + list(home.values()))) + "Nothing changed.",
                   tell=tell + ([told(f"changed nothing: it cannot write to {' and '.join(dict.fromkeys(spots))}",
                                      "Give yourself write permission there")] if spots else [])
                   + (leave.hide_steps(clear[0], "setup done") if clear else []))         # P376
    return list(dict.fromkeys(unasked))


def unasked_said(paths):
    """P374: the plan's lines for what the system gave no answer about, before its own."""
    return "".join(f"Not known: whether setup can write in {leave._short(p)}; the system gave no answer. If it cannot, "
                   "setup stops there\nand says how to take back what it wrote.\n" for p in paths)


def stopped_text(e, home, made_home=False):
    """P65, P87: the words for a setup that stopped after the plan was read: the step and what the system said, the
    steps done before it by the plan's own numbers, whether the settings file is as it was, and the one next step
    with the one command that takes the done steps back. Short lines: none is cut at the CLI's width."""
    n, rec = e.items.index(e.at) + 1, os.path.join(home, leave.SETUP_RECORD)
    written = e.at in e.done                                  # its own file was written: setup's record was refused
    at = rec if written else e.at.path
    moved_on = isinstance(e.error, Moved)                      # P381: no refusal of the system's
    ctrl_c = isinstance(e.error, CtrlC)                        # P398: its own words, and nothing to put right
    lines = [f"stopped at step {n} of {len(e.items)} ({e.at.name}): "
             + ("the write of setup's record failed." if written else
                "the file changed since the plan was read." if moved_on else "the system refused the write."),
             f"  where: {leave._short(at)}", f"  why: {why(e.error)}"]
    left = [f"  {e.items.index(it) + 1}. {it.name}: {leave._short(it.path)}" for it in e.done]
    own = next((it for it in e.items if it.name == "status line setting"), None)
    if (left or made_home) and os.path.exists(rec):
        left.append(f"  the record of what setup did: {leave._short(rec)}")
    refused = f"stopped at step {n} of {len(e.items)}: " + (
        f"{leave.path_in(at)} changed since the plan was read, and setup did not write it" if moved_on else
        f"the system refused its write to {leave.path_in(at)}")
    if ctrl_c:
        refused = "was stopped by Ctrl-C"
        lines = ["stopped by Ctrl-C " + (f"after step {n}." if written else f"before step {n} ({e.at.name}).")]
    if not left and not e.kept:
        return "\n".join((["stopped by Ctrl-C."] if ctrl_c else lines) + ["Nothing changed."]), [] if ctrl_c else [
            f"Pit Board's setup {refused}. {PLAN_ANEW}" if moved_on else
            told(refused + ", and it changed nothing", "Put that right")]
    if left:
        lines += ["Written before the stop, and left on disk:"] + left
    if e.kept:                                                # never under uninstall's name: no record holds these
        lines += [f"From step {n} on, only this was written; uninstall does not know it (yours to delete):"]
        lines += [f"  {leave._short(p)}" for p in e.kept]
    else:
        lines.append(f"Nothing after step {n} was written." if written else f"Nothing from step {n} on was written.")
    # A write is whole or not at all (leave.write_atomic); two steps write this file (P349).
    if own is not None and not any(it.json_obj is not None for it in e.done):
        lines.append(("Setup wrote nothing to your settings file: " if moved_on else
                      "Your settings file is as it was: ") + leave._short(own.path))
    if not left:
        return "\n".join(lines), [told(refused + ", and it left " + ", ".join(leave.path_in(p) for p in e.kept)
                                         + ", which uninstall does not know (yours to delete)", "Put that right")]
    steps = f"the steps up to {n}" if written else "the steps before it"
    return "\n".join(lines), [f"Pit Board's setup {refused}, and {steps} are left on disk. "
                              + ("To finish it, run setup once more." if ctrl_c else
                                 PLAN_ANEW if moved_on else "Put that right and run setup once more.")
                              + f" To take {'the rest' if e.kept else 'these'} back, run:\n"
                              + (str(leave.home_steps(home, "uninstall", "--apply")) if os.name == "nt"    # P216
                                 else leave.copy_line(home, "uninstall", "--apply"))]    # P162: no bare `pitboard`


NOTED = {}                                 # P391: what this run last wrote as a home's record, by its path


class HomeBefore:
    """P391: Pit Board's home before this run's first write in it. take_back() takes away what this run made there and
    puts back what it replaced. A file that does not hold this run's own bytes any more is another program's and stays;
    so does the whole home where another setup wrote its record meanwhile: that setup uses it."""

    def __init__(self, home, items=()):
        self.home, self.rec = os.path.abspath(home), os.path.join(home, leave.SETUP_RECORD)
        self.items, self.new, self.modes, self.files = [], [], {}, {self.rec}
        self.had = NOTED[self.rec] = leave.read_bytes(self.rec)        # cmd_setup has read it: a fault stops there
        self.watch(items)

    def watch(self, items):
        """What is not there yet, and the modes of what is; a second plan's too (P217), before it is written."""
        self.items = [it for it in items if it.content is not None and not it.action.startswith("keep")]
        self.files.update(it.path for it in items if it.content is not None)
        for p in [self.rec] + [os.path.join(self.home, d) for d in ("lanes", "state", "logs")] + [
                p for it in items for p in ([it.path] if it.content is not None else it.close or [])]:
            if os.path.lexists(p):
                self.modes.setdefault(p, stat.S_IMODE(os.stat(p).st_mode))
            while not os.path.lexists(p) and os.path.dirname(p) != p:
                self.new += [p] if p not in self.new else []
                p = os.path.dirname(p)

    def take_back(self):
        """What of this run stays in the home, the topmost first: [] when it stands as it did."""
        def tried(do, *a):
            try:
                return do(*a)
            except (OSError, leave.Unread):                   # it stays, and is read again below
                return None
        if tried(leave.read_bytes, self.rec) != NOTED[self.rec]:
            return [self.home] if os.path.lexists(self.rec) else [p for p in self.new if os.path.lexists(p)]  # P407
        wrote, left = {it.path: it.content for it in self.items if not it.new}, []    # P393: not made by this run
        for it in self.items:
            if it.bak and tried(leave.read_bytes, it.path) == it.content:
                tried(os.replace, it.bak, it.path)
            left += [it.path] if it.bak and os.path.lexists(it.bak) else []
        for p in sorted(self.new, key=len, reverse=True):     # the deepest first; a folder goes only when it is empty
            if p in wrote and tried(leave.read_bytes, p) == wrote[p]:
                tried(os.unlink, p)
            elif p == self.home and tried(os.listdir, p) == [leave.SETUP_RECORD]:
                tried(os.unlink, self.rec)                    # last: a home that stays keeps it, for uninstall
            if p not in self.files and tried(leave.link_entry, p) is False:    # P393: Windows' rmdir takes a junction
                tried(os.rmdir, p)                            # away: one at a name of ours is another program's
        if self.home not in self.new and NOTED[self.rec] != self.had:
            tried(os.unlink, self.rec) if self.had is None else tried(leave.write_atomic, self.rec, self.had)
        for p, mode in self.modes.items():
            tried(os.chmod, p, mode)
        return sorted([p for p in self.new if os.path.lexists(p)] + left, key=len)


def folder_there(d, who="setup", what="the folder .claude", else_=", or put a folder in the link's place, then"):
    """P391: a .claude that is a link to nothing is a Stop with its step, never read as "no .claude folder"."""
    told_ = leave.away(d, f"Pit Board's {who} changed nothing", f"{else_} run {who} once more.")          # P411
    if os.path.lexists(d) and told_:                          # d itself is that link, not a folder above it
        raise Stop(f"{what} is a link, and the folder it leads to is not there.\n  the link: {leave._short(d)}\n"
                   f"  the folder it leads to: {leave._short(os.path.realpath(d))}\nNothing changed.", tell=[told_])


def home_there(home, who="setup"):
    """P406: the same for Pit Board's home, or a folder above it: a link to nothing is never "no write permission"."""
    home = os.path.abspath(home)
    d = _nearest(home)[0]
    folder_there(d, who, "Pit Board's home" if d == home else "a folder above Pit Board's home", leave.OR_WITHOUT)


def home_stop_text(e, home, left):
    """P65: the home itself could not be made ready. P391: `left`: what of this run could not be taken away."""
    return (("stopped at its first write: Pit Board's home could not be made ready.\n"
             f"  home: {leave._short(home)}\n  why: {why(e)}\n"
             + ("Left on disk: that folder, new and not whole." if left else "Nothing changed.")),
            [told(f"could not make its home ready, {leave.path_in(home)} ({why(e)})"
                  + (", and left that folder there, new and not whole" if left else ", and it changed nothing"),
                  "Put that right")])


def _root():
    """The running version's folder (it holds bin/pitboard and pitboard/launch.py)."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S", time.gmtime())


def wrapper_path(home=None):
    return os.path.join(home or store.home(), leave.wrapper_name())


capped = winline.capped                  # W-KILL: the Windows wrapper's cap, a job object closed at the cap


# ------------------------------------------------------------------ W-SEGMENT: the python the Windows line names
PY_FLOOR = (3, 9)
PROBE_SECONDS = 10
_PY_SAYS = re.compile(r"Python (\d+)\.(\d+)(\.\d+)?\S*")


def python_on_path(which=winline.on_path, run=subprocess.run):     # P294: never the current folder's
    """W-SEGMENT (b), three answers for the python on the PATH: ("yes", path) when it answers with a version at or
    above the floor; ("no", why) when there is none, it is the Microsoft Store's alias with no Python behind it, or its
    version is below the floor; ("could not tell", why) on a timeout, an error, or an answer that is not a version."""
    p = which("python")
    if not p:
        return "no", "there is no python on the PATH"
    store_alias = "\\windowsapps\\" in p.lower().replace("/", "\\")
    try:
        r = run([p, "--version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=PROBE_SECONDS)
    except subprocess.TimeoutExpired:
        return "could not tell", f"python --version did not answer in {PROBE_SECONDS} seconds"
    except OSError as e:
        return "could not tell", f"python could not be started ({why(e)})"
    said = (r.stdout or b"").decode("utf-8", "replace").strip()
    m = _PY_SAYS.fullmatch(said)
    if r.returncode == 0 and m:
        if (int(m.group(1)), int(m.group(2))) < PY_FLOOR:
            return "no", f"the python on the PATH is {m.group(1)}.{m.group(2)}, below Pit Board's 3.9"
        return "yes", p
    if store_alias:
        return "no", "the python on the PATH is the Microsoft Store's alias, with no Python behind it"
    return "could not tell", f"python --version ended with exit {r.returncode} and no version"


def py_runs(which=winline.on_path, run=subprocess.run):
    """P262: the hooks' last try, asked as they ask it: py -3 answers with a Python at or above the floor. The install
    manager's variable is 0, so a py that has no runtime installs none. Anything else is no."""
    p = which("py")
    if not p:
        return False
    try:
        r = run([p, "-3", "--version"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=PROBE_SECONDS, env=dict(os.environ, PYTHON_MANAGER_AUTOMATIC_INSTALL="0"))
    except (subprocess.TimeoutExpired, OSError):
        return False
    m = _PY_SAYS.fullmatch((r.stdout or b"").decode("utf-8", "replace").strip())
    return r.returncode == 0 and bool(m) and (int(m.group(1)), int(m.group(2))) >= PY_FLOOR


def short_path(path):
    """W-SEGMENT (a): Windows' short form of a path (GetShortPathNameW), or None when it gives none."""
    try:
        import ctypes
        from ctypes import wintypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetShortPathNameW.argtypes = (wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD)
        k.GetShortPathNameW.restype = wintypes.DWORD
        buf = ctypes.create_unicode_buffer(1024)
        n = k.GetShortPathNameW(path, buf, len(buf))
        return buf.value if 0 < n < len(buf) else None
    except (OSError, AttributeError, ValueError):
        return None


def _bare(path):
    """A path written as one bare word both shells run as a program, or None."""
    p = path.replace("\\", "/")
    return p if leave._WIN_PY.fullmatch(p) and not p.startswith(("-", "~")) else None


# P273: the check a person (or an agent, whose Bash tool on Windows is Git Bash) runs by hand on Windows: one line
# for each shell, each setting the install manager's variable to 0 first, since a bare python --version there, with
# the manager and no runtime, installs one. Each line names its shell at its end, in a form that shell ignores, so a
# line pasted whole runs exactly its command; no label lines, so the block stays within P20's seven.
PY_CHECK = ("PYTHON_MANAGER_AUTOMATIC_INSTALL=0 python --version  # Git Bash\n"
            "$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python --version  # PowerShell\n"
            'set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0" && python --version & rem Command Prompt')


def _probe_said(detail):
    """P273: the probe's answer in a short form of fixed length for the person's block, whatever the system said
    (its own words can be long); the whole detail stays in the stop's own first line."""
    if "did not answer" in detail:
        return f"it did not answer in {PROBE_SECONDS} seconds"
    return "it could not be started" if "could not be started" in detail else "it gave no version"


PY_FIX = "Put Python on your PATH as python (the installer's \"Add python.exe to PATH\"), then run setup once more."
HOOKS_ITEM = "Pit Board's hooks"


def hooks_text(detail):
    """P210, P262: the hooks and bin/pitboard try python3, then python, then py -3; where setup found that neither the
    PATH's python nor py -3 runs Pit Board, no hook can start it, and setup says so with the one next step."""
    return (f"cannot start Pit Board until a Python 3.9 or newer answers as python on your PATH:\n{detail}.\n"
            "Next step: install Python from python.org (in its full installer, tick\n"
            "\"Add python.exe to PATH\", which is off by default), then start Claude Code again.")


def python_word(probe=None, exe=None, short=None):
    """W-SEGMENT: the word the Windows line starts with. "python" when the PATH's python answers; else the running
    Python's own path, bare, or its short form when the path holds a space; else setup stops and changes nothing.
    A python that could not be told stops setup too, named, and never falls back without a word."""
    said, detail = (probe or python_on_path)()
    if said == "yes":
        return "python"
    if said == "could not tell":
        raise Stop(f"setup could not tell whether the python on your PATH can run Pit Board's status line: {detail}.\n"
                   "Nothing changed.",
                   tell=[told(f"changed nothing: it could not tell whether the python on your PATH can run its "
                              f"status line ({_probe_said(detail)})",
                              "Run the line for your shell below and check that python answers with its version")
                         + "\n" + PY_CHECK])
    exe = leave.told(exe or sys.executable)            # P420
    word = _bare(exe)
    if word is None:
        s = (short or short_path)(exe)
        word = _bare(s) if s else None
    if word is None:                                  # P217: the character it holds, named, never "a space" by default
        where = ", and Windows gives the path no short form" if s is None else ", even in Windows' short form of it"
        raise Stop(f"setup cannot name a python for Pit Board's status line: {detail}, and the path of the Python it "
                   f"runs under holds {odd_said(s or exe)}{where}.\n  python: {exe}\nNothing changed.",
                   tell=[f"Pit Board's setup changed nothing: {detail}, and the Python it runs under cannot be named "
                         f"in the status line setting. {PY_FIX}"])
    return word


def own_python_word(exe=None, short=None):
    """P260: the fallback setting's first word, the Python setup runs under by its own path: a runtime's python.exe,
    which can install nothing, never the bare python (where only python.org's install manager is, a launch of python
    with no runtime installs one and asks nothing, and the fallback's one line, run by Git Bash or PowerShell, cannot
    carry PYTHON_MANAGER_AUTOMATIC_INSTALL in a form both read). Bare, or Windows' short form when the path holds a
    space; refused in words, before any write, for an app execution alias (WindowsApps) or a path neither form names."""
    exe = leave.told(exe or sys.executable)            # P420
    if winline._store_alias(exe):
        raise Stop(f"setup cannot name its own Python for Pit Board's status line: {exe} is an app execution alias "
                   "(WindowsApps), not a Python's own python.exe.\nNothing changed.",
                   tell=["Pit Board's setup changed nothing: the Python it runs under is an app execution alias, not a "
                         f"Python's own python.exe. {PY_FIX}"])
    word, s = _bare(exe), None
    if word is None:
        s = (short or short_path)(exe)
        word = _bare(s) if s else None
    if word is None:
        where = ", and Windows gives the path no short form" if s is None else ", even in Windows' short form of it"
        raise Stop(f"setup cannot name its own Python for Pit Board's status line: the path of the Python it runs "
                   f"under holds {odd_said(s or exe)}{where}.\n  python: {exe}\nNothing changed.",
                   tell=[f"Pit Board's setup changed nothing: the Python it runs under cannot be named in the status "
                         f"line setting. {PY_FIX}"])
    return word


def odd_said(path):
    """P217: the first character of a path that is not one bare word's, as a person reads it."""
    c = next((c for c in path.replace("\\", "/") if not leave._WIN_PY.fullmatch(c)), "?")
    return "a space" if c == " " else repr(c)


# P217: where cmd.exe runs (Windows itself), the setting names statusline.cmd, which says so when no Python starts. A
# Windows stood in for on another system has no cmd.exe: there the line stays `<python> -I "<home>/statusline.py"`.
CMD_RUNS = os.name == "nt"
CMD_NO_PYTHON = "Pit Board could not start: no Python to run its status line"
# P323: what was seen there and what was not, in the README's words; four lines, none cut at the width
WINDOWS_SEEN = ("On Windows, Claude Code was seen to run Pit Board's status line (2026-12-18):\n"
                "in Git Bash, with its count of an open ask; and in PowerShell, with no Git Bash\n"
                "there, with your own line. In PowerShell the count has not yet been seen.\n"
                "Tell us what yours shows (issue #295).")


def speaker_path(home):
    return os.path.join(home, leave.WRAPPER_CMD)


def speaker_word(home, short=None):
    """P217: (the .cmd's path as one bare word, None), else (None, the character that stops it). The long path when it
    is bare; else Windows' short form of the deepest folder of it that is there, with the rest (setup makes the rest),
    when that is bare. Windows keeps & ^ ' in a short name, and a bare word is never cmd /c's to unquote. (None, None)
    when it cannot be told yet: the part that is there can be named, and a folder after it is not made (the
    maintainer's ruling, 2026-12-06: setup makes the home on --apply, then names the .cmd by what Windows gave it)."""
    p = speaker_path(home)
    word = _bare(p)
    if word:
        return word, None
    head, rest = p, []
    while not os.path.isdir(head) and os.path.dirname(head) != head:
        rest.insert(0, os.path.basename(head))
        head = os.path.dirname(head)
    s = (short or short_path)(head) if os.path.isdir(head) else None
    cand = "/".join([s.replace("\\", "/").rstrip("/")] + rest) if s else None
    word = _bare(cand) if cand else None
    if word:
        return word, None
    if len(rest) > 1 and os.path.isdir(head) and _bare((s or head).replace("\\", "/").rstrip("/")):
        return None, None                                     # named once the folder is made (8.3 names may be off)
    return None, odd_said(cand or p)


SPEAKER_LATER = "named by Windows' short form of this folder\nonce setup makes it"   # P217: the dry plan's words


def no_python_line(odd):
    """P217 (the maintainer's ruling, 2026-12-06): what setup says where the .cmd cannot be named: what is not kept, why,
    and the one next step."""
    return (f"With no Python at a redraw, the status line shows nothing in this folder:\nits path holds {odd}, which "
            "Windows shells do not read alike.\nNext step: set PITBOARD_HOME to a folder whose path holds only letters,"
            "\ndigits and . _ -, then run setup once more.\nThe setting names the Python setup ran under by its own path:"
            "\nif that Python is moved or removed, run setup again.")    # short lines: the CLI's width cut never hides them


def speaker_text(word):
    """P217: statusline.cmd, whole. 9009 is what cmd gives when the python word is not found (the Store's alias gives
    it too) and 3 when the folder of a named Python is gone (read on a Windows 11 machine, 2026-12-06); every other
    code is the wrapper's own and passes through. Python's own errors stay on stderr, Claude Code's debug log."""
    return "\r\n".join([
        "@echo off",
        'set "PYTHON_MANAGER_AUTOMATIC_INSTALL=0"',               # P260: no runtime installed by a launch
        'set "NoDefaultCurrentDirectoryInExePath=1"',             # P294: python from the PATH, never the current folder
        "rem Written by pitboard setup (plan G10.5, P217). Claude Code's status line setting names this file.",
        "rem It runs statusline.py beside it, and when no Python starts it says so in one line, never nothing.",
        f'{word} -I "%~dp0statusline.py"',
        "if %errorlevel%==9009 goto nopython",
        "if %errorlevel%==3 goto nopython",
        "exit /b %errorlevel%",
        ":nopython",
        f"echo {CMD_NO_PYTHON}",
        "exit /b 0",
        ""])


SPEAKER, NO_SPEAKER = "status line speaker", "status line with no Python"


def speaker_item(home, word):
    """P217: the .cmd as a step of the plan, or the one line that says why it cannot be named."""
    sw, odd = speaker_word(home)
    if sw:
        return _file_item(SPEAKER, speaker_path(home), speaker_text(word).encode("utf-8"), 0o755)
    return (Item(SPEAKER, speaker_path(home), SPEAKER_LATER, name_only=True) if odd is None else
            Item(NO_SPEAKER, home, no_python_line(odd), name_only=True))


def windows_odd(path):
    """W-SEGMENT: the first character of `path` that neither of Windows' shells passes whole inside double quotes, or
    None. P283: a double quote is also one that no Windows name can hold."""
    return next((c for c in path if c in '"$`' or ord(c) < 32), None)


def odd_words(home, odd, where="in the status line setting on Windows"):
    """A home whose path this version cannot write, refused in one place: W-SEGMENT's (P283: setup's read of its home
    says the same) and P99 (a)'s "as one word". The character comes first and the sentence breaks before `where`, so
    the line a refusal is cut to (100 columns, prefix and all) never cuts the character off."""
    return (f"the path of Pit Board's home holds {odd!r}, a character this version cannot write\n  {where}.\n"
            f"  home: {leave._short(home)}\nNothing changed.")


def windows_setting(home, word=None, seen=None):
    """W-SEGMENT: (the status line setting on Windows, the python word). P217: the .cmd's path as one bare word where
    cmd.exe runs and the path can be named so; else `<python> -I "<home>/statusline.py"`, refused before any write
    when the wrapper's path holds a character neither shell passes whole inside double quotes. seen: python_on_path's
    answer when the caller has it already (P210: asked once per plan)."""
    wpath = wrapper_path(home)
    odd = windows_odd(wpath)
    if odd is not None:
        raise ValueError(odd_words(home, odd))
    word = word or python_word(probe=(lambda: seen) if seen else None)
    sw = speaker_word(home)[0] if CMD_RUNS else None
    if sw:
        return sw, word
    return f'{own_python_word()} -I "{wpath.replace(os.sep, "/").replace(chr(92), "/")}"', word      # P260


def windows_line(home, word=None):
    return windows_setting(home, word)[0]


reads_as = leave.reads_as                # P99: how a shell takes a statusLine.command (True, False, None = unread)
OWN_KEPT = "the backup made beside this file"            # the plan's words; --apply puts the backup's own path here


INSTALL_LINES = ("claude plugin marketplace add TheWindstorm/windstorm-pit-stop",    # P63: the README's two lines
                 "claude plugin install windstorm-pit-board@thewindstorm")


def commands_run(home):
    """P63 (c): setup's last act, the check the commands themselves make: the version the home's launcher copy, which
    the status line setting calls, picks. Three answers: ("found", ""), ("none", ""), or ("unread", what could not be
    read), as that copy itself would read them."""
    root, _ = launch.choose(home=home, own_root=home)
    if root is not None:
        return "found", ""
    unread = "; ".join(dict.fromkeys(f"{leave._short(p)} ({why})" for p, why in launch.UNREAD))
    return ("unread", unread) if unread else ("none", "")


def not_running_text(state, unread):
    """P63 (c): after the steps were applied, why setup does not say Done, and the step; its last line is the same."""
    if state == "unread":
        return ("Setup made its changes, but whether Pit Board's commands will run could not be read:\n"
                f"  {unread}\nPut that right first.\nThen run setup again.")
    return ("Setup made its changes, but Pit Board's commands will not run yet:\nClaude Code has no installed copy of "
            "Pit Board.\n" + "".join(f"  {ln}\n" for ln in INSTALL_LINES) + "Then run setup again.")     # short lines:
    # none is cut at the command line's width


def read_back(settings_path, wpath):
    """P99 (b): the status line setting read again from the file, the way it will be read: True when a shell takes it
    as the wrapper's path, False when it does not, None when the file or the setting could not be read."""
    try:
        d = leave.read_object(settings_path)
    except leave.Unread:
        return None
    sl = (d or {}).get("statusLine")
    cmd = sl.get("command") if isinstance(sl, dict) else None
    return False if cmd is None else leave.reads_as(cmd, wpath)


def wrapper_word(home):
    """P99 (a): the wrapper's path as the one shell word a status line setting holds. Refused before the first write,
    the character named, when this version cannot write the path so that it is read back as that path. On Windows the
    setting is the one line both of its shells read alike (W-SEGMENT)."""
    if sys.platform == "win32":
        return windows_line(home)
    wpath = wrapper_path(home)
    word = leave.one_word(wpath)
    if leave.reads_as(word, wpath) is not True:
        odd = next((c for c in wpath if c not in leave._PLAIN and not c.isalnum() and c not in " '\"$`\\"), "?")
        raise ValueError(odd_words(home, odd, "as one word"))
    return word


def original_from_wrapper(path):
    """The operator's own status line command, as recorded in our wrapper (None if none)."""
    raw = _read(path)
    if raw is None:
        return None
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith(MARK):
            try:
                v = json.loads(line[len(MARK):])
            except ValueError:
                return None
            return v if isinstance(v, str) and v else None
    return None


def segment_read_lines(home):
    """P54 (measured on a real Mac: a redraw with Pit Board took 130 to 150 ms under Apple's python3, the person's own
    script 11 ms): the wrapper shows the segment Pit Board last kept for this session (state/<session id>.seg, written
    by `status`) without starting Python, when all of these hold: the session id and the session name it finds in the
    input are the ones the file was kept for (the id: the text after the one '"session_id":"' up to the next quote; the
    name: the JSON text of the one '"session_name":"' up to its first quote not escaped, kept escaped as it came; a
    name key in any other form, null or with a space after the colon, is a name it cannot tell, and no file is used);
    NO_COLOR is as it was; the clock is before the time the text stays true until; and each file the file names
    is there or not as it was and, if there, strictly older than the file (the file's time is the moment Pit Board started,
    before it read anything; a file of the same time counts as changed); the clock is not before that moment (a clock
    that went back makes it stale). Existence is tested by itself: dash says a file is not newer than a missing one,
    bash says it is. Anything else, a file that is missing, unreadable or not of this shape included, runs Pit Board
    as before, handing it the session id and name it found (PITBOARD_WRAPPER_SID, PITBOARD_WRAPPER_NAME), which the
    file then stores as they are: one text decides. On that road the wrapper starts `date` and nothing more beyond what
    it starts anyway (`cat` for the input, and the person's own status line)."""
    return [
        f"H={shlex.quote(home)}",
        "sid=; nm=; nok=; hit=; ok=; pb=",
        "case $in in *'\"session_id\":\"'*'\"session_id\":\"'*) ;; *'\"session_id\":\"'*) sid=${in#*'\"session_id\":\"'}; "
        "sid=${sid%%'\"'*} ;; esac",
        "case $sid in *[!abcdefghijklmnopqrstuvwxyz0123456789-]*) sid= ;; esac",   # P194: listed, no range
        "case $in in *'\"session_name\":\"'*'\"session_name\":\"'*) ;; *'\"session_name\":\"'*) "
        "r=${in#*'\"session_name\":\"'}",
        "  while c=${r%%'\"'*}; [ \"$c\" != \"$r\" ]; do nm=$nm$c; r=${r#*'\"'}; b=${c##*[!\\\\]}",
        "    [ $((${#b} % 2)) = 1 ] || { nok=1; break; }; nm=$nm'\"'; done ;; *'\"session_name\"'*) ;; *) nok=1 ;; esac",
        'f="$H/state/$sid.seg"',
        'if [ -n "$sid" ] && [ -n "$nok" ] && [ -f "$f" ]; then',
        '  { IFS= read -r h && IFS= read -r knm && IFS= read -r seg && n=0 && ok=1 &&',
        '    while IFS= read -r d; do n=$((n+1)); case $d in',
        "      '+ '*) { [ -e \"${d#+ }\" ] && [ \"$f\" -nt \"${d#+ }\" ]; } || ok= ;;",
        "      '- '*) [ ! -e \"${d#- }\" ] || ok= ;;",
        "      *) ok= ;; esac; done; } < \"$f\" 2>/dev/null",
        '  set -f; set -- $h; set +f; p=0; [ -n "${NO_COLOR+x}" ] && p=1',
        '  if [ -n "$ok" ] && [ "$1 $2" = "pitboard-seg 1" ] && [ "$6" = "$p" ] && [ "$7" = "$n" ] && [ "$knm" = "$nm" ]; then',
        '    now=$(date +%s); [ "$now" -lt "$4" ] 2>/dev/null && [ "$now" -ge "$5" ] 2>/dev/null && pb=$seg && hit=1',
        "  fi",
        "fi",
        '[ -n "$sid" ] && [ -n "$nok" ] && export PITBOARD_WRAPPER_SID="$sid" PITBOARD_WRAPPER_NAME="$nm"',
    ]


def original_from_record(home, settings_path, wpath):
    """P130: the person's own status line command as setup's record holds the settings file before setup: (command,
    True), (None, True) when there was none (no file, or no status line in it), (None, False) when the record does
    not tell (no record, no entry for that file, a before that is not JSON, or one that names Pit Board's wrapper)."""
    try:
        rec = leave.read_object(os.path.join(home, leave.SETUP_RECORD)) or {}
    except leave.Unread:
        return None, False
    want = os.path.normcase(os.path.abspath(settings_path))
    entry = next((e for e in rec.get("files") or [] if isinstance(e, dict) and isinstance(e.get("path"), str)
                  and os.path.normcase(os.path.abspath(e["path"])) == want and "before" in e), None)
    if entry is None:
        return None, False
    if entry["before"] is None:
        return None, True
    try:
        before = json.loads(leave.bare(entry["before"]))
    except (TypeError, ValueError):
        return None, False
    sl = before.get("statusLine") if isinstance(before, dict) else None
    if sl is None:
        return None, True
    cmd = sl.get("command") if isinstance(sl, dict) else None
    if not isinstance(cmd, str) or leave.setting_kind(cmd, wpath) != "other":
        return None, False
    return (cmd, True) if cmd.strip() else (None, True)


def not_shown_lines(settings_path):
    """P130: where setup has neither the old wrapper's line for the person's command nor its record's, the plan and
    the apply say so, and the one way back. Short lines: the CLI's width cut never hides them."""
    return [f"your own status line, {leave.IF_ONE}, is not shown after this:",
            f"put your command back as statusLine.command in {leave._short(settings_path)}, then run setup again"]


def says_none(path):
    """P128: does our wrapper there record that the person had no status line of their own?"""
    try:
        return leave.wrapper_read(path)[0] == "none"
    except leave.Unread:
        return False


def windows_wrapper_text(original, home, known=True):
    """W-SEGMENT: statusline.py, whole: Pit Board's two first lines (the MARK line holds the person's own command, as in
    statusline.sh), pitboard/winline.py's text, and the call. Nothing of Pit Board's is imported at run time."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "winline.py"), encoding="utf-8") as f:
        body = f.read()
    return "\n".join([
        "# Written by pitboard setup (plan G10.5). Runs your own status line and Pit Board's segment; prints the segment "
        "first.",
        MARK + (json.dumps(original or "") if original or known else "null"),
        body.rstrip("\n"),
        "",
        "",
        f"if __name__ == \"__main__\":\n    sys.exit(main({json.dumps(home)}, {json.dumps(original or '')}))",
        "",
    ])


def wrapper_text(original, home, known=True):
    """The wrapper as setup writes it here, its last line the sum of the lines above it (P362)."""
    write = windows_wrapper_text if sys.platform == "win32" else sh_wrapper_text
    return oldwrapper.signed(write(original, home, known))


def sh_wrapper_text(original, home, known=True):
    """G10.5: run the operator's status line and Pit Board's segment with the same input, and
    print the segment first: before a one-line status line, joined with ' · ', or on its own
    first line above a status line of several lines, so it is never pushed past the right edge.
    Pit Board's part runs under a cap (P52): a few lines of python3, the one program Pit Board needs anyway, that start
    it in its own process group and stop the whole group at the cap, so a child it left behind cannot hold the line
    either. Before, the cap was timeout or gtimeout when either existed and none at all on a machine with neither
    (macOS 13 as it comes), and a child left behind held the line past it. P231 (G10.4): where the part's run ends other
    than 0 (an error, the cap's 124, or 127 when it could not start), NOT_READ stands in its place, joined as a segment
    is; a part that ends 0 and prints nothing prints nothing. P351: a part that ran past the cap goes on (one in a home at
    a time) and leaves its answer; the last count read, with its time, stands in its place where there is one. The input is read whole, a trailing newline included (P53), and handed on to both byte for
    byte. P66: when Pit Board must run and the PATH holds no python3, one short line says so in the segment's place,
    never nothing (`command -v` starts no program); a kept segment that is still true is shown as before."""
    launcher = os.path.join(home, "bin", "pitboard")
    runner = CAP_RUNNER % "\n\n\n".join(map(own_text, ("last_read", "file_turn")))
    lines = [
        "#!/bin/sh",
        "# Written by pitboard setup (plan G10.5). Runs your own status line and Pit Board's segment; prints the segment first.",
        MARK + (json.dumps(original or "") if original or known else "null"),   # P128: null = not known
        "in=$(cat; printf x); in=${in%x}",
    ]
    if original:                                     # P55: run as Claude Code runs it (read on 2.1.331: /bin/sh -c)
        lines.append(f"own=$(printf '%s' \"$in\" | /bin/sh -c {shlex.quote(original)} 2>/dev/null)")
    else:
        lines.append("own=")
    lines += segment_read_lines(home) + [
        f"cap() {{ python3 -I -c {shlex.quote(runner)} {STATUS_CAP_SECONDS} {READ_LIMIT_SECONDS} \"${{nok:+$sid}}\" \"$nm\" \"$@\"; }}",
        f"[ -n \"$hit\" ] || pb=$(export PITBOARD_HOME={shlex.quote(home)}; printf '%s' \"$in\" | cap {shlex.quote(launcher)} status 2>/dev/null) || pb=" + shlex.quote(NOT_READ),
        # P360: nothing printed and exit 0 means nothing open only from a launcher that is whole to its last line, which
        # in every version hands "$@" on. Shell words alone, no program, and only where there is nothing to show.
        f"[ -n \"$hit$pb\" ] || {{ l=; while IFS= read -r x; do l=$x; done < {shlex.quote(launcher)}; "
        f"case $l in 'exec \"$P\"'*'\"$@\"') ;; *) pb={shlex.quote(NOT_READ)} ;; esac; }} 2>/dev/null",
        "[ -n \"$hit\" ] || command -v python3 >/dev/null 2>&1 || pb=" + shlex.quote(NO_PYTHON),
        "nl='\n'",
        'if [ -n "$own" ] && [ -n "$pb" ]; then',
        '  case "$own" in *"$nl"*) printf \'%s\\n%s\' "$pb" "$own" ;; *) printf \'%s · %s\' "$pb" "$own" ;; esac',
        "else printf '%s%s' \"$own\" \"$pb\"; fi",
        "",
    ]
    return "\n".join(lines)


class Item:
    def __init__(self, name, path, action, content=None, mode=0o600, json_obj=None, close=None, name_only=False,
                 catalog=None):
        self.name, self.path, self.action = name, path, action
        self.content, self.mode, self.json_obj = content, mode, json_obj
        self.close, self.name_only = close, name_only     # P41: paths to close; a folder only named, never changed
        self.catalog, self.wrote = catalog, None          # P349: the catalog of the switch; the bytes a settings step wrote
        self.bak = None                                   # P391, P394: the backup its write made
        self.read = None                                  # P381: what the plan read there: a link's file, the bytes
        self.was = None                                   # P394: the bytes the plan read of a file of Pit Board's own
        self.own = None                                   # P411: where the person's own command is, a line to tell
        self.new = False                                  # P393: a file never written over one made since

    def as_dict(self):
        return {"item": self.name, "path": self.path, "action": self.action}


def _file_item(name, path, content, mode):
    try:                                        # P23: three answers; there and not read is never "create"
        with open(path, "rb") as f:
            old = f.read()
    except FileNotFoundError:
        old = None
    except OSError as e:
        raise Stop(f"a file of Pit Board's own could not be read: the {name}.\n  file: {leave._short(path)}\n"
                   f"  why: {why(e)}\nSetup writes nothing over a file it could not read. Nothing changed.",
                   tell=[told(f"changed nothing: it could not read a file of its own, {leave.path_in(path)}",
                              leave.or_held("Give yourself read permission on that file")
                              if isinstance(e, PermissionError) else "Put right what stops that file being read")])
    if old == content:
        action = "keep (already up to date)"
    elif old is None:
        action = "create"
    else:
        action = "replace (backup kept)"
    it = Item(name, path, action, content, mode)
    it.was = old                                              # P394: setup for one folder looks again before its write
    return it


def posix_owners():
    """P188: Linux and macOS keep each file's owner and mode bits. Windows keeps who may write in access lists (ACLs),
    and its Python reads every folder as 777 and every file as 666 (444 when read-only), with no owner. There the
    owner and mode checks would say what is not true (every folder open to every account, a chmod that Windows has
    not), so they are not made, and the plan says so once (NOT_READ_ON_WINDOWS)."""
    return sys.platform != "win32"


NOT_READ_ON_WINDOWS = ("Windows keeps who may open a file in its access list (ACL).\n"      # short lines: the CLI
                       "Of its installed copy, and of the folders above it and\n"           # cuts a long one
                       "above your settings file, Pit Board reads who owns each\n"           # P268
                       "and names one that another account owns. It reads and\n"
                       "sets none of their lists, so it does not say whether\n"              # P267: its home's and the
                       "another account can write there. When setup or\n"                    # settings file's are read
                       "uninstall rewrites your settings file, the file and\n"
                       "its backup take its folder's access list in place of a\n"            # P214: a rewrite is a new
                       "list set on the file itself.")                                       # file moved into place


def windows_lists(home, settings_path):
    """P267: who else may write in Pit Board's home and in the settings file, by their access lists, in lines; [] when
    nobody else may, None off Windows. Setup changes no list: the one command that closes it is said."""
    if posix_owners():
        return None
    out = []
    for what, top in (("Pit Board's home", home), ("your settings file", settings_path)):
        paths, who, unread = winacl.others(top)
        if paths:
            out += [f"{what}: others may write, by access list: {len(paths)}", f"  who: {', '.join(map(winacl.name, who))}",
                    "  to close it, in Command Prompt or PowerShell:", "  " + leave.kept(winacl.closing(top, who))]
        if unread:
            out += [f"{what}: access list could not be read: {len(unread)}", f"  the first: {leave._short(unread[0])}"]
    return out


def mode_text(path):
    """P25, P26: what setup does to the settings file's mode and its backup, said before it is done: the file keeps the
    mode it has (P26; until 0.1.5 setup wrote it 600), and a file setup makes new is 600, as each backup is
    (P347). P188: on Windows no mode is read or named; a new file takes its folder's access list.
    Returns (words for the action line, more lines): short lines, so the CLI's width cut never hides them."""
    if not posix_owners():
        if os.path.exists(path):
            return "backup kept", []
        return "no settings file before", ["the file is made new; Windows gives it its folder's access list"]
    try:
        now = os.stat(path).st_mode & 0o777
    except FileNotFoundError:
        return "no settings file before", ["the file is made 600; there is nothing to back up",
                                          "600: your account and this computer's administrators can read and change it"]
    if now == 0o600:
        return "backup kept", []
    return "backup kept", [f"the file keeps its mode ({now:o}); its backup is made 600"]


def _open_mode(path):
    """The mode when another account can write it (group or other write), else None. A link is never followed."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    return st.st_mode & 0o777 if not stat.S_ISLNK(st.st_mode) and st.st_mode & 0o022 else None


def own_open(home):
    """P41: Pit Board's own entries (the home is Pit Board's alone, P40) with group or other write in their mode.
    P188: none on Windows, where no mode says that."""
    if not posix_owners() or not os.path.isdir(home) or os.path.islink(home):
        return []
    found = [home] if _open_mode(home) is not None else []
    for top, dirs, files in os.walk(home):
        found += [p for p in (os.path.join(top, n) for n in sorted(dirs) + sorted(files)) if _open_mode(p) is not None]
    return found


OWN_OPEN = "Pit Board's own, open to other accounts"
OWN_MODE = "Pit Board's own, group or everyone may write by mode"


def own_read(home):
    """P113: own_open's entries by what was read of each, the way a folder that is not Pit Board's is judged:
    (those another account can really reach and write, the rest, those of the rest whose group could not be read).
    The mode alone never says "other accounts": a group of one, or a closed folder above, lets nobody else in."""
    memo, really, rest, unread = {}, [], [], []
    for p in own_open(home):
        why = who_can_write(p, memo)
        (really if why and not why.endswith("could not be read") else rest).append(p)
        if why and why.endswith("could not be read"):
            unread.append(p)
    return really, rest, unread


def _other_members(gid, owner):
    """The accounts other than the owner and root in group `gid`: its member list and every account whose primary group
    it is. None when that cannot be read. Root can write anything; naming a folder for it says nothing (P45, seen on a
    Mac, where a new folder under /tmp takes the group wheel)."""
    import grp
    import pwd
    try:
        uids = {pwd.getpwnam(n).pw_uid for n in grp.getgrgid(gid).gr_mem}
        uids |= {p.pw_uid for p in pwd.getpwall() if p.pw_gid == gid}
    except (KeyError, OSError):
        return None
    return uids - {owner, 0}                              # P45: root (number 0) is the administrator, never "another"


def _groups(uid):
    """The group numbers of account `uid` (unsigned, as stat gives them), or None when they cannot be read. P44: on a
    Mac some accounts carry group 4294967294 ("nobody", -2 without its sign) and os.getgrouplist raises OverflowError
    on it; the same number given signed answers."""
    import pwd
    try:
        p = pwd.getpwuid(uid)
    except (KeyError, OSError):
        return None
    for gid in (p.pw_gid, p.pw_gid - 2 ** 32 if p.pw_gid >= 2 ** 31 else None):
        if gid is None:
            continue
        try:
            return {g % 2 ** 32 for g in os.getgrouplist(p.pw_name, gid)} | {p.pw_gid}
        except (OverflowError, OSError, ValueError):
            continue
    return None


def _passes(uid, groups, st, bits):
    """Account `uid` (None: an account in none of the groups) has `bits` (x=1, wx=3) on the folder `st`."""
    if uid is not None and uid == st.st_uid:
        return st.st_mode >> 6 & bits == bits
    if uid is not None and st.st_gid in groups:
        return st.st_mode >> 3 & bits == bits
    return st.st_mode & bits == bits


def _once(memo, key, ask, *args):
    """One answer for each group and account in a walk over many entries (P113: hundreds of small state files)."""
    if memo is None:
        return ask(*args)
    if key not in memo:
        memo[key] = ask(*args)
    return memo[key]


def who_can_write(path, memo=None):
    """P41, the family's rule 28 (WHEN A PERSON'S FOLDER IS NAMED): why another account can really reach and write
    the folder at `path`, or None. Write: writable by others, or by its group when the group has a member other than
    the owner. Reach: every folder above lets that account pass. A link is never followed. P188: None on Windows."""
    if not posix_owners():
        return None
    try:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)) \
                or not st.st_mode & 0o022:
            return None
        if stat.S_ISDIR(st.st_mode) and st.st_mode & stat.S_ISVTX:   # sticky (/tmp): no other account replaces ours
            return None
        bits = 3 if stat.S_ISDIR(st.st_mode) else 2       # P47: a file is written with w alone
        above, p = [], os.path.dirname(os.path.abspath(path))
        while True:
            above.append(os.stat(p))
            if os.path.dirname(p) == p:
                break
            p = os.path.dirname(p)
    except OSError:
        return None
    if _passes(None, set(), st, bits) and all(_passes(None, set(), a, 1) for a in above):
        return "any account can reach and write it"
    if st.st_mode & 0o020 and (bits == 2 or st.st_mode & 0o010):
        members = _once(memo, ("members", st.st_gid, st.st_uid), _other_members, st.st_gid, st.st_uid)
        if members is None:
            return "its group's members could not be read"
        unread = []
        for uid in sorted(members):
            groups = _once(memo, ("groups", uid), _groups, uid)
            if groups is None:                            # said for that account; the walk goes on (P44)
                unread.append(_name(uid))
                continue
            if _passes(uid, groups, st, bits) and all(_passes(uid, groups, a, 1) for a in above):
                return f"account {_name(uid)} of its group can reach and write it"
        if unread:
            return f"the groups of account {', '.join(unread[:3])} in its group could not be read"
    return None


def _name(uid):
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def owned_by_another(path):
    """P42 (the family's rule 28): the folders from `path` up to the root that an account other than this one and
    root owns, and that account can reach (every folder above lets it pass): (folder, mode, owner's name).
    P188: none on Windows, which has no os.getuid and no POSIX owner."""
    if not posix_owners():
        return []
    try:
        chain, p = [], os.path.abspath(path)
        while True:
            chain.append((p, os.stat(p)))
            if os.path.dirname(p) == p:
                break
            p = os.path.dirname(p)
    except OSError:
        return []
    me, out = os.getuid(), []
    for i, (p, st) in enumerate(chain):
        if st.st_uid in (me, 0):
            continue
        groups = _groups(st.st_uid) or set()
        if all(_passes(st.st_uid, groups, a, 1) for _, a in chain[i + 1:]):
            out.append((p, st.st_mode & 0o777, _name(st.st_uid)))
    return out


def runs_from(home, settings_path):
    """P47 (the family's rule 28, WHAT RUNS INCLUDES WHAT DECIDES WHAT RUNS): outside Pit Board's own home, every
    folder and file whose content decides what Pit Board runs: the settings file (its status line entry) and its
    folder; the folder above a home that is not the default; every installed version folder in Claude Code's plugin
    cache with everything in it (the hooks run from there); and every folder from the person's home folder down to
    each. ([paths], the registry's read when it could not be read, else None)."""
    top = os.path.expanduser("~")
    home = os.path.abspath(home)
    targets = [os.path.abspath(settings_path), os.path.dirname(os.path.abspath(settings_path))]
    if home != os.path.join(top, ".pitboard"):
        targets.append(os.path.dirname(home))
    installs = launch._registry(os.path.dirname(os.path.abspath(settings_path)))
    for path, _ in installs or []:
        if os.path.isdir(path) and not os.path.islink(path):
            targets.append(os.path.abspath(path))
            for d, dirs, files in os.walk(path):
                targets += [os.path.join(d, n) for n in sorted(dirs) + sorted(files)]
    out = []
    for t in targets:
        if t == home or t.startswith(home + os.sep):
            continue                                      # Pit Board's own: closed by own_open
        chain, p = [], t
        while p.startswith(top + os.sep) and p != top:
            chain.append(p)
            p = os.path.dirname(p)
        chain.append(top) if t.startswith(top + os.sep) or t == top else None
        out += [c for c in reversed(chain) if c not in out]
        if t not in out:
            out.append(t)
    return out, ("Claude Code's plugin registry" if installs is None else None)


def way_open(home, settings_path):
    """P41: folders on the way that are not Pit Board's and that it cannot know it made: the folder above the settings
    file, and the folder above a home that is not the default one. Never changed; named only when another account can
    really reach and write it, with the one command; and (P42) any folder on their way up that another account (not
    root) owns and can reach, with no command: only an administrator can hand it back. (path, mode, why, command).
    P268: on Windows the owner alone is read here, by its SID; the lists that are read are P267's."""
    way, unread = runs_from(home, settings_path)
    out, seen = [], set()
    if unread:
        out.append((os.path.join(os.path.dirname(os.path.abspath(settings_path)), "plugins"), 0, f"{unread} could not "
                    "be read, so the installed copy's folders were not walked", None))   # mode 0: nothing read
    if not posix_owners():
        found, dark = winacl.not_mine(way)
        out += [(p, 0, f"owned by account {winacl.name(sid)}; only an administrator can hand it back", None)
                for p, sid in found]
        return out + ([(dark[0], 0, NO_OWNER + (f" (nor of {len(dark) - 1} more)" if dark[1:] else ""), None)] if dark
                      else [])
    for w in way:
        for p, m, owner in owned_by_another(w):
            if p not in seen:
                seen.add(p)
                out.append((p, m, f"owned by account {owner}; only an administrator can hand it back", None))
        why = None if w in seen else who_can_write(w)
        if why:
            seen.add(w)
            st = os.lstat(w)
            if st.st_uid != os.getuid():                  # root's (rule 28): the person cannot run chmod on it
                who = "root" if st.st_uid == 0 else f"account {_name(st.st_uid)}"
                out.append((w, st.st_mode & 0o777, f"owned by {who}, and {why}; only an administrator can close it", None))
            else:
                out.append((w, st.st_mode & 0o777, why, f"chmod go-w {shlex.quote(w)}"))
    return out


NO_OWNER = "who owns it could not be read"                                   # P268: the third answer
READ_FROM = "read from its owner, group and mode; access lists (ACLs) are not read"
READ_FROM_WINDOWS = "read from its owner; its access list (ACL) is not read"


def closing_items(home, settings_path):
    """P41 (the family's rule 28, a file is only as closed as the folders above it). P188: on Windows one item in place
    of them all: what was not read, then what the lists of the home and the settings file say (P267)."""
    if not posix_owners():
        there = [n for n, p in (("Pit Board's home", home), ("your settings file", settings_path)) if os.path.exists(p)]
        read = windows_lists(home, settings_path) or (
            ["In " + " and ".join(there) + ", by their lists,", "only your account and this computer's administrators",
             "may write."] if there else [])
        return [Item("who else can write, on Windows", home, "\n".join([NOT_READ_ON_WINDOWS] + read), name_only=True)
                ] + _way_items(home, settings_path, READ_FROM_WINDOWS)
    items = []
    really, rest, _ = own_read(home)
    for name, own in ((OWN_OPEN, really), (OWN_MODE, rest)):  # P113: named by what was read; closed either way
        if own:
            rel = [f"{os.path.relpath(p, home) if p != home else '.'} ({_open_mode(p):o})" for p in own]
            items.append(Item(name, home, "\n".join(["would close: group and other write taken off"] + rel), close=own))
    return items + _way_items(home, settings_path, READ_FROM)


def _way_items(home, settings_path, read_from):
    items = []
    for w, m, why, fix in way_open(home, settings_path):
        kind = "a file that decides what runs" if os.path.isfile(w) else "a folder on the way"
        items.append(Item(f"{kind}, not Pit Board's", w,
                          "\n".join([(f"{m:o}: " if m else "") + f"{why}; setup does not change it", read_from]
                                    + ([f"to close it: {fix}"] if fix else [])), name_only=True))
    return items


OLD_BACKUPS = "older backups of your settings file"


def backups_text(settings_path, apply):
    """P347: (the item's words, the paths closed or to close) for the backups beside the settings file that are more
    open than 600; the words are "" where there is nothing to say (as on Windows, which has no such modes)."""
    closed, left = leave.close_backups(settings_path, apply) if posix_owners() else ([], [])
    return "\n".join(([f"{'closed' if apply else 'would close'} to 600: {leave._n(len(closed), 'file')} named as setup "
                       "names its backups"] if closed else [])
                     + [f"left as it is, {why}: {leave._short(p)}" for p, why in left]), closed


def backup_items(settings_path):
    said, close = backups_text(settings_path, False)
    return [Item(OLD_BACKUPS, settings_path, said, close=close or None, name_only=not close)] if said else []


UPDATES = "Claude Code's automatic update"
NO_UPDATES = "--no-auto-update"


def _switched_on(d, cat, where):
    """P349: (the settings `d` with the switch of catalog `cat` on, setup's record of it), or None where it is on. An
    entry that is not there, or holds no source, takes the source Claude Code's own list has. updates.Unread where an
    entry is not of the shape Claude Code gives it, or that source cannot be read."""
    from . import updates
    extra = updates._part(d, leave.KNOWN, where)
    was = updates._part(extra, cat, where) if cat in extra else None
    if (was or {}).get("autoUpdate") is True:
        return None
    now = dict(was or {})
    if "source" not in now:
        now = dict({"source": updates.source_of(cat)}, **now)
    now["autoUpdate"] = True
    return dict(d, **{leave.KNOWN: dict(extra, **{cat: now})}), {"catalog": cat, "before": was, "wrote": now,
                                                                 "made_key": leave.KNOWN not in d}


def update_items(settings_path, settings, switch, shared, home):
    """P349 (G18.1): the plan's own line for Claude Code's automatic update of the catalog this install came from:
    P348's answer, and where that is "off", the one switch in the person's settings. [] where Pit Board came from no
    catalog. shared: the status line's step of this setup writes the file first, and its backup holds it as it was."""
    from . import updates
    answer, cat, by, unread = updates.state()

    def left(said):
        return [Item(UPDATES, settings_path, said, name_only=True)]
    if answer is None:
        return []
    if not switch:
        return left(f"left as it is, as {NO_UPDATES} asks")
    if answer == updates.ON:
        return left(f"keep (already on for catalog {cat})")
    if by:
        return left(f"left as it is: updates are off for every plugin: {updates.off_by(by)}")
    if answer == updates.OFF:
        try:                                                  # setup had switched it on: off now is the person's own word
            mine = leave.switches_of(leave.read_object(os.path.join(home, leave.SETUP_RECORD)))
        except leave.Unread:
            mine = []                                         # record_fault stops this setup before any write
        if any((s["path"], s["catalog"]) == (settings_path, cat) for s in mine):
            return left("left as it is: it was switched off after Pit Board's setup had switched it on\n"
                        f'to switch it on: {updates.place(cat)}, choose "Turn on auto-update"')
        if os.path.islink(settings_path):                     # the owner's ruling, 2026-12-22: never through a link
            return left("left as it is: your settings file is a link, and setup does not write this switch through one\n"
                        f'to switch it on: {updates.place(cat)}, choose "Turn on auto-update"')
        try:
            new, rec = _switched_on(settings, cat, settings_path)
        except updates.Unread as e:
            unread = str(e)
        else:
            false = rec["before"] is not None and rec["before"].get("autoUpdate") is False
            return [Item(UPDATES, settings_path, "\n".join([
                f"switch on for catalog {cat} ("
                + ("autoUpdate is false there now, by your choice or left so by an earlier uninstall; " if false else
                   "it is off now; ")
                + ("no settings file before)" if not os.path.exists(settings_path) else
                   "the backup of the step above holds the file as it was)" if shared else "backup kept)"),
                "Claude Code will then install new releases of this catalog's plugins by itself",
                f"{NO_UPDATES} leaves it as it is"]), json_obj=new, catalog=cat)]
    return left(f"left as it is: could not be read: {unread}\nto see the switch: {updates.place(cat)}")


def _unprefixed(target):
    """P205: on Windows os.readlink gives an absolute link's target in the long-path form (\\\\?\\C:\\..., or
    \\\\?\\UNC\\server\\share\\...), a form the person never wrote and that no recorded folder is written in: the
    form Windows' own tools write is read instead. Elsewhere a target starting so is a real relative name: kept."""
    if _WINDOWS and target.startswith("\\\\?\\UNC\\"):
        return "\\\\" + target[8:]
    if _WINDOWS and target.startswith("\\\\?\\"):
        return target[4:]
    return target


def ask_folder(settings_path, home):
    """P144: the account's settings file can be a link into a folder that setup for one folder set up. Where that
    folder's record names another home, setup would put this home's wrapper into it: a Stop, with nothing written; so
    for a record that cannot be read. Each file on the way is asked about, every link followed (through_link has
    refused links that loop): is it its folder's own settings.local.json, and is a record beside it?"""
    at = settings_path
    while True:
        d = os.path.realpath(os.path.dirname(at))
        at, own, rec = (os.path.join(d, n) for n in (os.path.basename(at), "settings.local.json", leave.FOLDER_RECORD))
        # the name as the disk knows it (on a Mac upper case is the same one); a link to nothing is a record too
        if all(map(os.path.lexists, (at, own, rec))) and os.path.samestat(os.lstat(at), os.lstat(own)):
            break
        if not os.path.islink(at):
            return
        at = os.path.join(d, _unprefixed(os.readlink(at)))
    led =f"  the settings file: {leave._short(settings_path)}\n  the folder's file it leads to: {leave._short(at)}\n"
    try:
        its = (leave.read_object(rec) or {}).get("home")      # None: a link to nothing; it is never "no record"
        no = not isinstance(its, str) or not its.strip() or b"\0" in os.fsencode(its)
        bad = "it names no Pit Board home" if no else None
    except leave.Unread as e:
        bad = str(e).replace(rec, "it", 1)
    except ValueError:                                        # letters no path can hold
        bad = "it names no Pit Board home"
    if bad:
        raise Stop("the settings file leads into a folder whose Pit Board record could not be read.\n" + led
                   + f"  the record: {leave._short(rec)}\n  why: {bad}\n"
                   'That is never taken for "not set up there". Nothing changed.',
                   tell=[told(f"changed nothing: your settings file, {leave.path_in(settings_path)}, leads into a folder "
                              f"whose Pit Board record, {leave.path_in(rec)}, could not be read", "Put that right")])
    if os.path.isabs(its) and os.path.realpath(its) == os.path.realpath(home):
        return
    folder, copy = os.path.dirname(d), os.path.join(its, "bin", "pitboard")
    try:                                                      # a .claude that is itself a link: by that home's record
        known = (leave.read_object(os.path.join(its, leave.SETUP_RECORD)) or {}).get("folders")
        folder = next((f for f in (known if isinstance(known, list) else [])
                       if os.path.realpath(os.path.join(str(f), ".claude")) == d), folder)
    except (leave.Unread, ValueError):
        pass
    line = leave.person_step(f"{leave._shell(copy) if os.path.isabs(its) else 'pitboard'} uninstall --folder "  # P216
                             f"{shlex.quote(folder)} --apply",
                             [leave._again_argv([its] if os.path.isabs(its) else []) + ["uninstall", "--folder",
                                                                                         os.path.abspath(folder), "--apply"]])
    raise Stop("the settings file leads into a folder that Pit Board is set up in for another home.\n" + led
               + f"  the folder: {leave._short(folder)}\n  that folder's Pit Board home: {leave._short(its)}\n"
               f"  the home of this setup: {leave._short(home)}\n"
               f"Take Pit Board off that folder first:\n{leave.indented(line, '  ')}\nNothing changed.",
               tell=[f"Pit Board's setup changed nothing: your settings file, {leave.path_in(settings_path)}, leads into "
                     f"{leave.path_in(folder)}, where Pit Board is set up for another home, {leave.path_in(its)}. Take "
                     "Pit Board off that folder with the "
                     + ("line below for your window" if leave.for_windows(line) else "command below")
                     + f", {NEXT}\n{line}"])


def plan_minimal(home=None, settings_path=None, root=None, setting=True, switch=True):
    """The --minimal items, in order (G18.1). setting=False (the one-folder road): the person's own status line
    setting is read for the command the wrapper carries on, and is never an item. switch=False: --no-auto-update."""
    home = home or store.home()
    settings_path = settings_path or claude_settings_path()
    root = root or _root()
    items = []
    wpath = wrapper_path(home)
    seen = python_on_path() if sys.platform == "win32" else None       # P210: asked once, for the line and the hooks
    word, pyw = windows_setting(home, seen=seen) if seen else (wrapper_word(home), None)

    try:                                                      # P34: a home that is there with another mode is named,
        hm = stat.S_IMODE(os.stat(home).st_mode)              # and setup never makes it 700 (it is not setup's to choose)
    except OSError:
        hm = 0o700
    if hm != 0o700 and posix_owners():                       # P188: Windows reads every folder as 777: no mode there
        items.append(Item("Pit Board home", home, f"mode {hm:o}, not the 700 of a home Pit Board makes: "
                          + ("setup does not make it 700" if hm & 0o022 else "left as it is"), name_only=True))

    cfg_path = os.path.join(home, "config.json")
    fault = store.config_fault(cfg_path)
    if fault:                                                 # P107: said in place of "keep"; never written over
        items.append(Item("config file", cfg_path, f"could not be read ({fault}): left as it is; the defaults are in use",
                          name_only=True))
    elif os.path.exists(cfg_path):
        items.append(Item("config file", cfg_path, "keep (already there)"))
    else:
        body = (json.dumps(store.DEFAULTS, indent=2) + "\n").encode("utf-8")
        items.append(Item("config file", cfg_path, "create with the defaults", body, 0o600))
        items[-1].new = True                              # P393

    for rel, mode in stablecopy.FILES:                  # the launcher and leave.py (G21.4, G18.3)
        src = _read(os.path.join(root, rel))
        if src is None:
            raise Stop(f"this copy of Pit Board is not whole: its {rel} could not be read.\n  in: {leave._short(root)}\n"
                       "Nothing changed.",
                       tell=[told(f"changed nothing: the copy of Pit Board it runs from is not whole (its {rel} "
                                  "could not be read)", "Update the plugin or install it anew")])
        items.append(_file_item("stable launcher copy", os.path.join(home, rel), src, mode))
    items.append(_file_item("stable launcher copy", os.path.join(home, stablecopy.MARKER),
                            f"{__version__}\n".encode("utf-8"), 0o644))       # copied-from (G21.4)

    where = f"  file: {leave._short(settings_path)}\n"       # P65: every stop says what happened and the next step
    correct, yours = "Nothing changed.", f"your settings file, {leave.path_in(settings_path)},"   # P28: the block's

    def fix(what):                                            # P20: the person's step, in the block
        return [told(f"changed nothing: {what}", "Correct that file (Claude Code reads it too)")]
    folder_there(os.path.dirname(settings_path))              # P391
    home_there(home)                                          # P406
    if setting:
        named = leave.other_config()          # Claude Code reads another folder's settings: this one's would be unread
        if named:
            raise Stop(f"Claude Code here runs under another config folder: {leave._short(named)} "
                       "(CLAUDE_CONFIG_DIR).\nPit Board does not work there in this version: it works with Claude "
                       f"Code's default one,\n{leave._short(leave.claude_dir())}.\nNothing changed.",
                       tell=["Pit Board's setup changed nothing: Claude Code here runs under another config folder, "
                             f"{leave.path_in(named)}, and Pit Board works only with Claude Code's default one in this "
                             "version. There is no step for Pit Board to name."])
        try:                                                  # P144: a link's file, before anything is written
            leave.through_link(settings_path)
        except leave.LinkStop as e:
            raise Stop(f"{e}\nNothing changed.", tell=[leave.link_told(e)]
                       + (leave.hide_steps(e.target, "setup done") if e.cmd else [])) from None      # P376
        except OSError:                                       # a link not followed (448): the read below says it
            pass
        else:
            ask_folder(settings_path, home)
    link, raw = None, None
    try:
        link = leave.link_target(settings_path) if setting else None      # P381: only the item written asks it again
        with leave.opened(settings_path) as f:               # P285
            raw = f.read()
        settings = json.loads(raw.decode("utf-8-sig"))       # P302: a byte order mark is no part of the JSON
    except FileNotFoundError as e:
        if os.path.islink(settings_path):                     # P391: one folder's setup asks nothing above: a link to
            stop = leave.LinkStop(settings_path, leave.link_target(settings_path), *leave.LINK_FOUND["absent"])
            raise Stop(f"{stop}\nNothing changed.", tell=[leave.link_told(stop)]) from e      # nothing is not "none"
        settings = {}
    except OSError as e:
        raise Stop(f"the settings file could not be read.\n{where}  why: {why(e)}\nNothing changed.",
                   tell=[told(f"changed nothing: it could not read {yours[:-1]}",
                              leave.or_held("Give yourself read permission on that file")
                              if isinstance(e, PermissionError) else "Put right what stops that file being read")])
    except ValueError as e:                                   # never the file's own text: it can hold a secret
        at = f" (line {e.lineno}, column {e.colno})" if isinstance(e, json.JSONDecodeError) else ""
        raise Stop(f"the settings file could not be read as JSON{at}.\n{where}{correct}",
                   tell=fix(f"{yours} could not be read as JSON{at}"))
    if not isinstance(settings, dict):
        raise Stop(f"the settings file is not a JSON object.\n{where}{correct}", tell=fix(f"{yours} is not a JSON object"))
    sl = settings.get("statusLine")
    if sl is not None and not isinstance(sl, dict) and setting:   # P23: there and not read is never "none before"
        raise Stop(f"the settings file's statusLine is not a JSON object.\n{where}Setup cannot tell what status "
                   f"line of yours it holds, and puts nothing in its place.\n{correct}",
                   tell=fix(f"the statusLine in {yours} is not a JSON object"))
    current = sl.get("command") if isinstance(sl, dict) else None
    kind = leave.setting_kind(current, wpath)          # P99 (c): ours in a known form, changed by the person, unread
    if kind == "unread" and setting:
        raise ValueError("statusLine.command could not be read: it is not text, or a quote in it is left open.\n"
                         f"  in: {leave._short(settings_path)}\n"       # short lines: none is cut at the CLI's width
                         "Setup cannot tell whether that line is its own. Nothing changed.")

    def unsure(line, says, at, file):                       # P371: never kept as the person's: it could run itself
        gone = leave.win_gone_cmd(line, wpath)
        raise Stop(f"{says} names a statusline.cmd in a folder Pit Board does not find. It may be\n"
                   f"Pit Board's own, from before that folder went.\n  names: {leave._short(gone)}\n{where}{correct}",
                   tell=[told(f"changed nothing: {at} names {leave.path_in(gone)}, in a folder Pit Board does not "
                              "find, and Pit Board cannot tell whose it is", "Put that folder back if the status line "
                              f"is your own, or take the statusLine entry out of {file} if it is not")])
    if kind == "unsure" and setting:
        unsure(current, "the status line setting", f"the status line in {yours[:-1]}", "that file")
    if kind in ("ours", "changed"):
        original = original_from_wrapper(wpath)       # already wrapped: keep the recorded original
        whose = leave.setting_kind(original, wpath)   # P371: 0.1.6 could keep Pit Board's own line there: never the
        if whose in ("ours", "changed"):              # person's, and what theirs was is not told
            original = None
        elif whose == "unsure" and setting:           # kept as the person's, and not told: nothing is dropped
            unsure(original, "the status line kept as yours", f"the status line kept as yours in {leave.path_in(wpath)}",
                   yours)
        known = bool(original) or says_none(wpath)    # P128: a wrapper that does not tell is never read as "none"
        if not known:                                 # P130: then setup's own record of the file before it
            original, known = original_from_record(home, settings_path, wpath)
    else:
        original, known = (current if isinstance(current, str) and current.strip() else None), True
    wrap = _file_item("status line wrapper", wpath, wrapper_text(original, home, known).encode("utf-8"), 0o755)
    if setting and kind == "other" and wrap.action.startswith("replace"):    # P411: never written over in silence
        got = leave.own_line_of(wpath, settings_path, current, leave._homes(), wpath + LATER, "setup keeps",
                                ", then run setup once more")
        if got:
            wrap.own = got[0]
            wrap.action += "\n" + "\n".join(leave.tell_lines(got[0], 90))
    if not known and not wrap.action.startswith("keep"):     # P130: said before the write, never in silence
        wrap.action += "\n" + "\n".join(not_shown_lines(settings_path))
    items.append(wrap)
    if sys.platform == "win32" and CMD_RUNS:                 # P285: for one folder too
        items.append(speaker_item(home, pyw))
    if not setting:
        return items + [link_item(home)] + closing_items(home, settings_path)
    if seen and seen[0] == "no" and ("below" in seen[1] or not py_runs()):     # P210, P262: what the hooks try
        items.append(Item(HOOKS_ITEM, os.path.join(root, "hooks", "hooks.json"), hooks_text(seen[1]), name_only=True))
    names_cmd = str(current).strip(" \t").lower().endswith(".cmd")            # P271: from ~ too
    older = sys.platform == "win32" and names_cmd != (leave.win_cmd(word) is not None)

    if kind == "ours" and leave.reads_as(current, wpath) is True and not older:
        items.append(Item("status line setting", settings_path, "keep (already points at the wrapper)"))
    elif kind == "changed":
        items.append(Item("status line setting", settings_path, "keep (it names the wrapper in a form setup did not "
                          "write: yours, left as it is)"))
    else:
        new = dict(settings)
        new_sl = dict(sl) if isinstance(sl, dict) else {}
        new_sl.update({"type": "command", "command": word})
        new["statusLine"] = new_sl
        said, more = mode_text(settings_path)           # short lines: the CLI's width cut never hides them
        if older and kind == "ours":                    # P217: an older setup's Windows line, in the other form
            was, more = "in this version's form", [
                "an older setup's line shows nothing when no Python starts" if leave.win_cmd(word)
                else "this folder's path cannot be named in the line that says so when no Python starts"] + more
        elif kind == "ours" and leave.part_wrapper(current):                      # P397
            was, more = "by its full path", ["an older setup wrote it so that it runs from one folder only"] + more
        elif kind == "ours":                            # the plain path an older setup wrote, not one word here
            was, more = "as one word", ["an older setup wrote it in a form that is not read as one path here"] + more
        elif current:                                   # never the person's command itself: it can hold a secret
            was = "your own status line command is kept"
            more = ["the wrapper keeps running your own command; the command itself also stays in", OWN_KEPT] + more
        else:
            was = "no status line before"
        items.append(Item("status line setting", settings_path,      # P144: a link's file is named first
                          "\n".join([f"set statusLine.command to the wrapper ({was}; {said})"]
                                    + leave.link_plan(settings_path) + more), json_obj=new))
        settings = new
    items[-1].read = (link, raw)                          # P405: a line that is kept is asked again too
    items += update_items(settings_path, settings, switch, items[-1].json_obj is not None, home)
    return items + backup_items(settings_path) + [link_item(home)] + closing_items(home, settings_path)


def link_item(home):
    """P88 (c): the plan says whether a link passes here, and the one line that turns it on. Only said: setup changes
    no setting of a terminal or of tmux (as G12.2)."""
    from . import page
    return Item("the count as a link", os.path.join(home, *page.PLACE),
                "\n".join(page.passing() + page.shortcut_named()), name_only=True)


ALARM = "alarm"


def alarm_item():
    """P340 (g): the timer is made only here, in a setup the person agreed to. Nothing in a home that is not the
    account's own: a timer belongs to the account."""
    from . import alarm, cli
    if not alarm.own_home():
        return []
    return [Item(ALARM, alarm.here(), "\n".join(alarm.plan(cli.ALARM_TOOL)))]


def record_fault(home):
    """P128: why setup's own record in this home cannot hold what setup is about to change: "" when it is not there
    or reads as an object; else the reason, a record of 0 bytes included (a whole record is never empty)."""
    path = os.path.join(home, leave.SETUP_RECORD)
    try:
        raw = leave.read_bytes(path)
        if raw is None:
            return ""
        if not raw.strip():
            return "it is empty"
        rec = leave.read_object(path)
    except leave.Unread as e:
        return str(e).replace(path, "it", 1) if str(e).startswith(path) else str(e)
    return _kinds_fault(rec)


def _kinds_fault(rec):
    """P23: a record that reads as an object and holds a value of the wrong kind is not one setup can add to, and is
    never read as empty: "" when each list setup adds to is a list of the kind setup writes (or is not there); else
    which one is not."""
    def texts(v):
        return v is None or (isinstance(v, list) and all(isinstance(x, str) for x in v))
    files = rec.get("files")
    if files is not None and not (isinstance(files, list) and all(isinstance(e, dict) for e in files)):
        return 'its "files" is not a list of objects'
    for e in files or []:
        for key in ("backups", "made_dirs"):
            if not texts(e.get(key)):
                return f'a "{key}" in its "files" is not a list of texts'
    for key in ("made", "folders"):
        if not texts(rec.get(key)):
            return f'its "{key}" is not a list of texts'
    if not (rec.get("auto_update") is None or leave.switches_of(rec) == rec["auto_update"]):    # P349
        return 'its "auto_update" is not a list of what setup writes there'
    return ""


def note(home, settings=None, folder=None, backup=None, made=None, made_dirs=None, made_home=False, switch=None):
    """G18.3: the record of what setup did, `setup-record.json` in the home, for `pitboard uninstall`.
    settings = (path, bytes before or None, mode before or None, bytes after): the earliest `before` stays while the
    file is still what Pit Board last wrote. backup = the name of the backup setup made of it: the census counts only
    the backups listed here, because other tools name theirs the same way (P29). made_home: setup made the home itself
    (P48); once said, it stays. switch (P349): the write was of Claude Code's update switch, and this is what stood
    there and what was written; `before` then never becomes a text that runs Pit Board's own wrapper.
    A record that cannot be read is never written over."""
    path = os.path.join(home, leave.SETUP_RECORD)
    if record_fault(home):                                    # P128: 0 bytes included; setup stops before it gets here
        return
    rec = leave.read_object(path) or {}
    rec["version"] = __version__
    if made_home:
        rec["made_home"] = True
    if settings:
        spath, before, mode, after = settings
        files = [e for e in rec.get("files") or [] if isinstance(e, dict)]
        old = next((e for e in files if e.get("path") == spath), None)
        if old and before is not None and old.get("after_sha256") == leave.sha256(before):
            entry = dict(old, after_sha256=leave.sha256(after))    # unchanged since Pit Board wrote it: the first
        elif switch and old or _runs_wrapper(before, home):        # before stays
            entry = dict(old or {"path": spath})    # P349, P371: no text from before setup but the one it has, or none
        else:
            entry = {"path": spath, "before": None if before is None else before.decode("utf-8"),
                     "before_mode": mode, "after_sha256": leave.sha256(after)}
        dirs = [x for x in (old or {}).get("made_dirs") or [] if isinstance(x, str)]
        if made_dirs or dirs:                                 # P46: folders setup made for this file, deepest first
            entry["made_dirs"] = dirs + [x for x in made_dirs or [] if x not in dirs]
        baks = [b for b in (old or {}).get("backups") or [] if isinstance(b, str)]    # P135: its own name, not "made"
        entry["backups"] = baks + ([os.path.basename(backup)] if backup and os.path.basename(backup) not in baks else [])
        rec["files"] = [e for e in files if e.get("path") != spath] + [entry]
        if switch:                                            # what stood there right before this write, never setup's
            mine = dict(switch, path=spath)                   # own true: setup writes only where it is not on
            rec["auto_update"] = [s for s in leave.switches_of(rec) if (s["path"], s["catalog"]) != (
                spath, switch["catalog"])] + [mine]
    if folder:
        folders = [f for f in rec.get("folders") or [] if isinstance(f, str)]
        rec["folders"] = folders + ([folder] if folder not in folders else [])
    if made:                                                  # P40: what setup made in the home, for uninstall
        had = [m for m in rec.get("made") or [] if isinstance(m, str)]
        rec["made"] = had + [m for m in made if m not in had]
    os.makedirs(home, exist_ok=True)
    text = json.dumps(rec, indent=1, ensure_ascii=False) + "\n"
    leave.write_atomic(path, text)
    NOTED[path] = text.encode("utf-8")


def _runs_wrapper(raw, home):
    """P349: does this text of a settings file run the home's wrapper as its status line, in any form?"""
    try:
        sl = json.loads(raw).get("statusLine") if raw else None
    except (ValueError, AttributeError):
        return True                                           # not told: never kept as a text from before setup
    return isinstance(sl, dict) and leave.setting_kind(sl.get("command"), wrapper_path(home)) != "other"


def apply(items, home=None):
    """Do the plan. Every file that exists and changes keeps a .bak-<timestamp> copy. A changed settings file is
    noted in the home's setup record (G18.3). P65: a write the system refuses is a Stopped that carries the items
    done before it; what the refused step itself made first (its backup, its folders) is taken away."""
    stamp = _stamp()
    done = []
    wrapper = next((it.path for it in items if it.name == "status line wrapper"), None)
    home = home or (os.path.dirname(wrapper) if wrapper else None)
    for it in items:
        if it.action.startswith("keep") or it.name_only:
            continue
        tmp = f"{leave.link_target(it.path) or it.path}.{os.getpid()}.tmp"   # write_atomic's own (P144: where it
        # writes); one found there is not this step's
        fresh = {"files": [] if os.path.lexists(tmp) else [tmp], "dirs": []}
        try:
            between()                                         # P398
            _apply_one(it, stamp, home, done, fresh)
        except (OSError, CtrlC) as e:
            mine = [(p, os.unlink) for p in fresh["files"]] + [(d, os.rmdir) for d in fresh["dirs"]]
            for p, take in mine:
                try:
                    take(p)
                except OSError:
                    pass
            raise Stopped(items, it, done, e, [p for p, _ in mine if os.path.lexists(p)]) from e
    try:
        between()                                             # P398: it came in the last step
    except CtrlC as e:
        if not items:
            raise
        raise Stopped(items, (done or items)[-1], done, e) from None
    return done


LATER = ".bak-DATE-TIME"                                 # P411: a copy's name, until it is made


def _backup(path, stamp, fresh):
    """The backup of a file that is there, beside it: its path."""
    bak, n = f"{path}.bak-{stamp}", 1
    while os.path.lexists(bak):                          # never over an earlier backup
        n += 1
        bak = f"{path}.bak-{stamp}-{n}"
    st = os.stat(path)                                   # P41, P347: opened new at 600 whatever the file's mode, times
    mode = 0o600 if posix_owners() else st.st_mode & 0o777       # kept; Windows has no such modes: as the file's
    fresh["files"].append(bak)
    leave.write_new(bak, leave.read_bytes(path), mode)
    os.utime(bak, ns=(st.st_atime_ns, st.st_mtime_ns))
    return bak


def as_it_stands(it):
    """P381: the settings file as it stands now (its bytes) and the object to write: every key another program put there
    since the plan was read is kept, and setup's own entry goes in. Moved where the status line itself is another one
    now, or the file is gone, empty, leads elsewhere or cannot be read: setup decides nothing over those."""
    link, was = it.read
    try:
        to = leave.link_target(it.path)
    except OSError:                                           # a link Windows does not follow here (error 448)
        to = ""
    try:
        if to != link:
            raise Moved("it is a link now, or leads to another file")
        raw = leave.read_bytes(it.path)
        if raw is None and was is not None:
            raise Moved("it is not there any more")
        if raw is not None and not raw.strip():               # many programs empty a file first and write after
            raise Moved("it is empty now")
        now = leave._object_of(raw, it.path) or {}
    except leave.Unread as e:
        raise Moved(str(e)) from None
    if raw != was and now.get("statusLine") != (leave._object_of(was, it.path) or {}).get("statusLine"):
        raise Moved("another status line is set in it now")
    return raw, dict(now, statusLine=it.json_obj["statusLine"]) if it.json_obj else now     # P405: kept: no entry


THERE_NOW = "it is there now, and was not when the plan was read"      # P393: another program's file


def moved(items):
    """P381: asked right after the person's Enter, before anything is made: the words for a settings file that setup
    does not write as it stands now, or a config file made since (P393), and the person's step; None: the plan holds."""
    for it in items:
        if it.read is not None or it.new:                 # the status line's step, also where its line is kept (P405);
            try:                                          # the switch (P349) reads at its write
                if not it.new:
                    as_it_stands(it)
                elif os.path.lexists(it.path):
                    raise Moved(THERE_NOW)
            except Moved as e:
                return (f"stopped before any write: the {'config' if it.new else 'settings'} file changed since the "
                        "plan was read.\n"
                        f"  file: {leave._short(it.path)}\n  why: {why(e)}\nNothing changed.",
                        [f"Pit Board's setup changed nothing: {leave.path_in(it.path)} changed since its plan was "
                         f"read. {PLAN_ANEW}"])
    return None


def _switch_on(it, stamp, home, done, fresh):
    """P349: the one switch, on the file as it stands now: the status line's step may have written it since the plan, and
    so may another program. What can no longer be read, is gone or is a link now is not written: the step stops."""
    from . import updates
    try:
        if os.path.islink(it.path):
            raise leave.Unread("it is a link now")
        before = leave.read_bytes(it.path)
        if before is None:
            raise leave.Unread("it is not there any more")
        if not before.strip():                                # P381: emptied, to be written anew
            raise leave.Unread("it is empty now")
        got = _switched_on(leave._object_of(before, it.path), it.catalog, it.path)
    except (leave.Unread, updates.Unread) as e:
        raise Moved(str(e)) from None                     # P381: its words
    if got is None:
        it.action = f"keep (on for catalog {it.catalog} since the plan was made)"
        return
    d, rec = got
    first = next((x for x in done if x.path == it.path and x.wrote is not None), None)
    bak = None if first is not None and first.wrote == before else _backup(it.path, stamp, fresh)
    mode = os.stat(it.path).st_mode & 0o777              # P26: the mode it has
    content = (json.dumps(d, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    leave.write_settings(it.path, content, mode)
    fresh["files"] = []                                  # written: the backup stays
    it.wrote = content
    it.action = "\n".join([f"switched on for catalog {it.catalog}" + (f"; the backup: {leave._short(bak)}" if bak else ""),
                           "Claude Code will now install new releases of this catalog's plugins by itself"])
    done.append(it)
    if home:
        note(home, settings=(it.path, before, mode, content), backup=bak, switch=rec)


def _apply_one(it, stamp, home, done, fresh):
    if it.name == ALARM:                                 # P340: its files, its timer and its line are its own to undo
        from . import cli
        it.action = "\n".join(cli.alarm_join())
        done.append(it)
        return
    if it.name == OLD_BACKUPS:                           # P347
        said, it.close = backups_text(it.path, True)
        it.action = said or "keep (closed since the plan)"
        done.append(it)
        return
    if it.close is not None:                             # P41: Pit Board's own, closed where they are
        for p in it.close:
            m = _open_mode(p)
            if m is not None:
                os.chmod(p, m & ~0o022)
        it.action = it.action.replace("would close", "closed", 1)
        done.append(it)
        return
    if it.catalog is not None:
        _switch_on(it, stamp, home, done, fresh)
        return
    made_dirs, d = [], os.path.dirname(os.path.abspath(it.path))
    while not os.path.lexists(d) and os.path.dirname(d) != d:   # P46: the folders this makes, deepest first
        made_dirs.append(d)
        d = os.path.dirname(d)
    fresh["dirs"] = made_dirs
    os.makedirs(os.path.dirname(it.path), exist_ok=True)
    if it.new:                                           # P393: the one write that fails over anything that is
        try:                                              # there by now, a link too; only what it made is recorded
            leave.write_first(it.path, it.content, it.mode)
        except FileExistsError:
            raise Moved(THERE_NOW) from None
        fresh["files"], fresh["dirs"], it.new = [], [], False
        done.append(it)
        if home:
            note(home, made=[os.path.basename(it.path)])
        return
    new_here = not os.path.exists(it.path)
    before, obj = as_it_stands(it) if it.json_obj is not None else (None, None)          # P381
    before_mode = os.stat(it.path).st_mode & 0o777 if before is not None else None
    bak = _backup(it.path, stamp, fresh) if os.path.exists(it.path) else None
    if it.json_obj is not None:
        content = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        mode = before_mode if before_mode is not None else 0o600      # P26: the mode it had; new: private
    else:
        content, mode = it.content, it.mode
    if it.json_obj is not None:                          # P144: a link's file gets it; the link stays
        leave.write_settings(it.path, content, mode)     # P41: opened new at its mode, never narrowed after
        it.wrote = content
    else:
        leave.write_atomic(it.path, content, mode)
    fresh["files"], fresh["dirs"], it.bak = [], [], bak  # written: the backup and the folders stay
    if it.json_obj is not None and before != it.read[1]:
        it.action += "\nthat file changed since the plan was read: what it holds now is kept"
    if bak and OWN_KEPT in it.action:                    # where the person's own command is kept, by its path
        it.action = it.action.replace(OWN_KEPT, f"the backup {leave._short(bak)}", 1)
    if bak and it.own:                                   # P411
        it.action = it.action.replace(LATER, bak[len(it.path):])
    done.append(it)
    if new_here and home and it.json_obj is None and os.path.dirname(it.path) == home:
        note(home, made=[os.path.basename(it.path)])     # P40: the wrapper, by record
    if it.json_obj is not None and home:
        note(home, settings=(it.path, before, before_mode, content), backup=bak, made_dirs=made_dirs)


def must_hear(items, home):
    """P28: what a person must hear before this setup changes anything, each line a fact that stands by itself; the
    last names the way back, its command alone on a line of its own. When no item changes anything, only P210's line
    that the hooks cannot start, or []."""
    changing = [it for it in items if not (it.action.startswith("keep") or it.name_only)]
    hooks = [f"{it.name} {' '.join(it.action.split())}" for it in items if it.name == HOOKS_ITEM]   # P210
    if not changing:
        return hooks
    alarm = next((it for it in changing if it.name == ALARM), None)
    baks = next((it for it in changing if it.name == OLD_BACKUPS), None)
    sw = next((it for it in changing if it.name == UPDATES), None)                         # P349
    changing = [it for it in changing if it is not alarm and it is not baks and it is not sw]
    rows = [] if alarm is None else alarm.action.split("\n")
    none = [ln[len("NO timer: "):] for ln in rows if ln.startswith("NO timer: ")]
    told_alarm = [] if alarm is None else [
        f"Pit Board's setup made no timer, so nothing tells you on your desktop what waits: {none[0]}" if none else
        "Pit Board's setup makes a timer of your account: every 20 minutes a small program looks at what waits on you, "
        "with no agent and no tokens, and once a day it tells you what has waited for 24 hours."] + [
        ln for ln in rows if ln.startswith(("No notice would reach you", "macOS shows a notice"))]
    st = next((it for it in changing if it.name == "status line setting"), None)
    where = leave.path_in(home)                                # P28: these lines are the block's
    if st is None and sw is not None:
        lines = [f"Pit Board's own files, in {where}, change too."] if changing else []
    elif st is None:
        lines = [f"Pit Board's setup changes Pit Board's own files only, in {where}: no setting of Claude Code "
                 "changes."] if changing else []
    else:
        lines = [f"Pit Board's setup sets {'one Claude Code setting' if sw is None else 'two Claude Code settings'} for "
                 f"your account{': ' if sw is None else '. The first is '}the status line, in {leave.path_in(st.path)}. "
                 + ("Your own status line keeps running, with Pit Board's count of open asks in front of it."
                    if "your own status line command is kept" in st.action else
                    "It shows Pit Board's count of open asks."),
                 ("That file is new: there was none to back up." if "no settings file before" in st.action else
                  "A backup of that file is kept beside it.") + f" Pit Board's own files go in {where}."]
    if sw is not None:
        lines.insert(0 if st is None else len(lines),
                     f"Pit Board's setup switches on Claude Code's automatic update for the plugin catalog {sw.catalog}, in "
                     f"{leave.path_in(sw.path)}: Claude Code will then install new releases of this catalog's plugins by "
                     f"itself. With {NO_UPDATES}, setup leaves that switch as it is."
                     + (" A backup of that file is kept beside it." if st is None else ""))
    if baks is not None and baks.close:                        # P347
        lines.append(f"Pit Board's setup closes {leave._n(len(baks.close), 'file')} named as setup names its backups of "
                     f"{leave.path_in(baks.path)} to mode 600: only your account and this computer's administrators "
                     "can read them then.")
    back = leave.person_step(f"{leave._shell(os.path.join(home, 'bin', 'pitboard'))} uninstall --apply",       # P216
                             [leave._python_argv(os.path.join(home, "pitboard", "launch.py")) + ["uninstall", "--apply"]])
    return lines + [it.own for it in changing if it.own] + told_alarm + hooks + [          # P411
        leave.way_back(back, "it takes Pit Board off your account and keeps your asks.")]


def describe(items, applied=None):
    lines = []
    for n, it in enumerate(items, 1):
        path = leave._short(it.path) if sys.platform == "win32" else it.path   # P189: one form there, from ~
        lines.append(f"{n}. {it.name}: {leave.told(path)}")      # P420
        lines.extend(f"   {ln}" for ln in it.action.split("\n"))
    if sys.platform == "win32":                               # P323: what was seen, said by the tool itself
        lines.append(WINDOWS_SEEN)
    if applied is None:
        lines.append("Nothing changed. Run again with --apply to do it.")
    else:
        lines.append(f"Done: {len(applied)} change(s)." if applied else "Nothing to change.")
    return "\n".join(lines)
# P417: the last line of setup.py.
