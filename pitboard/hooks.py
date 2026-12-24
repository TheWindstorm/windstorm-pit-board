"""Pit Board hooks (plan G7): `pitboard hook <name>` with the hook JSON on stdin.

Every handler is wrapped so that any exception means no output and exit 0 (INV6).
Each handler appends one line to logs/pitboard.log: time, hook name, lane key, what it
did (never ask text). An `add` that is refused writes one line there too (P124, in cli.py: `add`, the lane
key, `refused=` and a short code). Milestone 1 handles session-start (G7.1 steps 1 to 3, and from 0.1.2 step 5),
user-prompt-submit (G7.2), stop (only the idle mark, G16.4) and cwd-changed (G7.8). In a session with no person in
it (P201) every handler only logs its line, and session-start refreshes the home's launcher copy (P256).
Standard library only.
"""
import errno
import json
import os
import re
import textwrap

from . import __version__, contract, lane, render, stablecopy, store, timefmt

BOARD_PROMPTS = {"pb": False, "pb all": True, "/board": False, "/board all": True}
APPROVE = re.compile(r"^\s*(ok|yes|approve|approved)\s+(all|(A\d+)([\s,]+A\d+)*)\s*[.!]?\s*$", re.I)
DECLINE = re.compile(r"^\s*(no|decline|declined)\s+(A\d+)([\s,]+A\d+)*\s*[.!]?\s*$", re.I)
ASK_IDS = re.compile(r"\bA\d+\b", re.I)                        # P282: A0 and A01 too: refused as no ask ID, and said
MENTION = re.compile(r"\bA[1-9][0-9]*\b", re.I)                    # P361: a3 as A3, as an ok alone reads it
STALE_SOURCES = ("permission", "question-box")
PB_LINE = re.compile(r"^\s*pb\s+(\S.*?)\s*$", re.I | re.S)     # P98: pb, and more in the same message
WRAPPER = re.compile(r"^\s*<([A-Za-z][\w-]*)[\s/>]")           # P83: a prompt that opens with a tag is not typed text
NOT_OPERATORS = {"cross-session-message": "another session", "task-notification": "a background task's notice"}
PB_ID = re.compile(r"^A[1-9][0-9]*$", re.I)
SCHEDULERS = ("CronCreate", "ScheduleWakeup")              # P136: the tools that hand this session a prompt later
NOT_SCHEDULED = ("Pit Board refused this {tool} call: its prompt reads as the operator's answer to an ask, and an "
                 "answer is the operator's only when the operator typed it. Nothing was scheduled. To come back to an "
                 "open ask later, schedule a prompt that says to run: pitboard board --plain")
PB_FORMS = ('After "pb", Pit Board records only a whole answer: ok or no, each followed by IDs of this lane\'s open '
            'asks, or "ok all" (pb ok A3 A4; pb no A4; pb ok A3 no A4; pb ok all); or, before any ok or no, an ID and '
            "the number of its option (pb A3 2).")
PB_PLAIN = ('If the operator\'s meaning is plain, record it: pitboard answer <ID> --by operator --answer '
            '"<their words>". If it is not, ask them.')


# ---------------------------------------------------------------- P201 (G7.7): a session with no person in it

PRINT_FLAGS = ("-p", "--print")


def no_person_in_it(env=None, proc="/proc"):
    """P201: the fact that tells this hook's session has no person in it, as a short word for the log; None for a
    person's session. Facts of the process only, never the name of whatever started Claude Code: Claude Code's
    entrypoint begins "sdk-" (sdk-cli under -p and stream-json; sdk-ts, sdk-py from the SDKs; a desktop or editor host
    has a name of its own and is a person's), CLAUDE_CODE_SESSION_ATTENDED is 0, or the session's own process
    (CLAUDE_PID) was started with -p, --print or --print=, read where the system shows a process's arguments as a file.
    A fact that cannot be read leaves the session a person's. Having no terminal is not taken alone: a desktop or
    editor host has none, and is a person's session."""
    env = os.environ if env is None else env
    entry = env.get("CLAUDE_CODE_ENTRYPOINT")
    if isinstance(entry, str) and entry.startswith("sdk-"):
        return "entrypoint=" + re.sub(r"[^0-9A-Za-z_-]", "_", entry[:20])
    if env.get("CLAUDE_CODE_SESSION_ATTENDED") == "0":
        return "attended=0"
    pid = env.get("CLAUDE_PID")
    if not (isinstance(pid, str) and pid.isdigit()):
        return None
    try:
        with open(os.path.join(proc, pid, "cmdline"), "rb") as f:
            args = f.read().split(b"\0")[1:]
    except OSError:
        return None
    if any(a.decode("utf-8", "replace") in PRINT_FLAGS or a.startswith(b"--print=") for a in args):
        return "print-mode"
    return None


# ---------------------------------------------------------------- plumbing

LOG_MAX = 1024 * 1024      # P33: logs/pitboard.log is rotated when a writer finds it at this size or over
FULL = (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))
LOG_KEPT = 3               # and this many files before it are kept: pitboard.log.1 (the newest) to .3


def _rotate(path):
    """P33: pitboard.log becomes pitboard.log.1, each older file moves one up, and the one past LOG_KEPT goes.
    One writer at a time, under a lock on the logs folder itself (no lock file is left): the size is read again
    under the lock, so a file another writer has just rotated is not rotated twice. A writer that holds the older
    file open writes its line there: every line is one write, so none is lost or split. A lock that is not free
    within a moment leaves the rotation to the next writer. On Windows (P212), where a folder cannot be opened to
    lock, the lock is a byte of the lane map's lock file (_win_rotate)."""
    if os.name == "nt":
        return _win_rotate(path)
    import fcntl
    import time
    d = os.open(os.path.dirname(path), os.O_RDONLY)
    try:
        for _ in range(50):
            try:
                fcntl.flock(d, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.01)
        else:
            return
        _shift(path)
    finally:
        os.close(d)                                         # closing the folder lets the lock go


ROTATE_BYTE = 1     # P212: on Windows the rotation locks this byte of the lane map's lock file; the map locks byte 0


def _win_rotate(path):
    """P212: the rotation under store.LaneLock on the lane map's lock file (lanes.json.lock, which every copy of Pit
    Board knows and uninstall removes), at byte ROTATE_BYTE: msvcrt.locking locks a byte range, so a map held long
    (a busy add) never stops a rotation and a rotation never stops the map. It waits as long as the flock loop does
    (0.5 s); not free, the next writer rotates. The lock is a byte range held by the open file in the system, not by
    a sign-in, so every sign-in of the person meets the same lock and two never shift at once. Read in the system's
    documentation, not seen with two sign-ins. A home that cannot hold the lock file is an OSError: no rotation,
    which log() catches."""
    try:
        with store.LaneLock(None, timeout=0.5, path=lane.map_lock_path(), offset=ROTATE_BYTE):
            _shift(path)
    except store.LaneBusy:
        return


def _shift(path):
    """P33, under the rotation lock: the size read again; then the log moves to .1 and each older file one up.
    P212: the move is os.rename, which on Windows refuses a target that is there (no file is ever moved over
    another), and the shift fills the lowest free number first: only with .1 to .LOG_KEPT all there does the oldest
    go (with any past it). So a rotation that a failed move ended partway (on Windows a reader that does not share
    delete refuses the move; the OSError ends the rotation) leaves a gap the next one fills, never deleting a kept
    file early. P288: a move Windows refuses is tried again for less than half a second in all; the next writer waits
    as long for the lock, then leaves the turn to a later one."""
    from . import leave
    try:
        if os.stat(path).st_size < LOG_MAX:
            return
    except FileNotFoundError:
        return
    have = {int(n.rsplit(".", 1)[1]) for n in os.listdir(os.path.dirname(path))
            if n.startswith("pitboard.log.") and n.rsplit(".", 1)[1].isdigit()}
    free = next((n for n in range(1, LOG_KEPT + 1) if n not in have), None)
    if free is None:                                        # .1 to .LOG_KEPT all there: the oldest goes, and any past it
        for n in sorted((n for n in have if n >= LOG_KEPT), reverse=True):
            os.remove(f"{path}.{n}")
        free = LOG_KEPT
    for n in range(free - 1, 0, -1):
        leave._move(f"{path}.{n}", f"{path}.{n + 1}", how=os.rename)
    leave._move(path, f"{path}.1", how=os.rename)


def _kernel32():
    """P212: the kernel32 call the log needs on Windows, with its argument and result types set (a HANDLE is as wide
    as a pointer; ctypes' default int would cut it). Imported here only, never on Linux or macOS."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL
    return ctypes, k


def _open_log(path):
    """The log, opened for one line. On Windows (P212) through CreateFileW with FILE_APPEND_DATA, so the system adds
    each write at the end in one step (the C runtime's O_APPEND seeks, then writes: two writers can meet), and
    sharing delete, so a rotation can move the file while another writer holds it. A failed open raises OSError, as
    os.open does on Linux and macOS: log()'s `except OSError` (the last lines of log()) drops the line, never
    raises out of a hook."""
    if os.name != "nt":
        return os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    import msvcrt
    ctypes, k = _kernel32()
    h = k.CreateFileW(path, 0x0004 | 0x0080, 0x1 | 0x2 | 0x4, None, 4, 0x80, None)
    # FILE_APPEND_DATA | FILE_READ_ATTRIBUTES (fstat reads the size); share read, write, delete; OPEN_ALWAYS; normal
    if h is None or h == ctypes.c_void_p(-1).value:         # NULL or INVALID_HANDLE_VALUE
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return msvcrt.open_osfhandle(h, 0)                  # the fd owns the handle from here: os.close closes it
    except BaseException:
        k.CloseHandle(h)
        raise


_LOST = []                 # P279: the first error that kept a line of this hook's out of the log


def log(hook, key, what):
    """One line per handler run in logs/pitboard.log (no ask text). It ends with the version of the code that ran
    and the G21.4 step that picked its folder (P15, plan 1.25); `?` when a launcher before 0.1.3 picked it."""
    try:
        path = os.path.join(store.home(), "logs", "pitboard.log")
        store.own_dir(os.path.dirname(path))
        fd = _open_log(path)
        if os.fstat(fd).st_size >= LOG_MAX:                 # P33: rotated before this line, never in the middle of one
            os.close(fd)
            try:
                _rotate(path)
            except (OSError, ImportError):
                pass
            fd = _open_log(path)
        try:
            step = os.environ.get("PITBOARD_LAUNCH_STEP") or "?"
            unread = os.environ.get("PITBOARD_LAUNCH_UNREAD")       # P19: the launcher could not read this
            tail = f" unread={unread}" if unread else ""
            os.write(fd, f"{contract.now_ts()} {hook} {key or '-'} {what} v={__version__} step={step}{tail}\n".encode("utf-8"))
        finally:
            os.close(fd)
    except OSError as e:
        _LOST[:] = _LOST or [e]


def _with_log_lost(out, sid):
    """P279: the session start's answer with one line above it that says the log could not be written; once per session,
    where the lane map can hold that it was said."""
    e = _LOST[0]
    if sid and not lane.first_told(sid, "log_unwritten"):
        return out
    step = ("make room on that disk" if e.errno in FULL else "give your user write on that file and its folder"
            if isinstance(e, PermissionError) else "")
    why = type(e).__name__ + (f", {e.strerror}" if type(e) is OSError and e.strerror else "")
    line = (f"Pit Board's log could not be written ({why}: "
            f"{lane._short(os.path.join(store.home(), 'logs', 'pitboard.log'))}), so what its hooks did, or could not "
            "do, is not kept there. Tell the operator this once, in your next message"
            + (f", with the step: {step}." if step else "."))
    try:                                                    # P389: where a link on the way is not followed, that is why
        from . import leave
        told = leave.not_followed("The log is behind a link", "then start a new session.",
                                  leave.ways([store.home()])[0])
        line += " " + " ".join(leave.tell_lines(told, in_sentence=True)) if told else ""
    except Exception:  # noqa: BLE001 - INV6: the line above stands
        pass
    out = out or {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": ""}}
    said = out["hookSpecificOutput"]
    said["additionalContext"] = "\n".join(filter(None, (line, said["additionalContext"])))
    return out


def _row(inp, refresh=False, reminded=None):
    """The lane map's row for the hook's session: lanes.json, else first sight (G3.4). None with no session id."""
    sid = inp.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    row = lane.read_map().get(sid)
    if refresh or not (isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", "")))):
        name = lane.lane_name(inp.get("session_title"), inp.get("transcript_path"))
        row = lane.resolve(sid, name, lock_timeout=store.LOCK_WAIT_HOOK, reminded=reminded)
    elif lane.may_move(row, inp.get("session_title")):              # P299: its name may give another lane now
        name = lane.lane_name(inp.get("session_title"), inp.get("transcript_path"))
        if name:
            row = lane.resolve(sid, name, lock_timeout=store.LOCK_WAIT_HOOK)
        else:
            lane.settle_unnamed(sid, row.get("lane_name"))
    return lane.mended(sid, row, lock_timeout=store.LOCK_WAIT_HOOK)


def _lane(inp, refresh=False, reminded=None):
    """(key, lane_name) for the hook's session."""
    row = _row(inp, refresh, reminded)
    return (None, None) if row is None else (row["lane"], row.get("lane_name") or row["lane"])


def _win_line():
    """P295: on Windows, PowerShell's line for Python by its full path on the home's launch.py (P200's form, P184's
    road), else on the running copy; None elsewhere."""
    if os.name != "nt":
        return None
    from . import leave
    return leave.ps_pitboard(store.home())


def _win_words(key):
    """P295 (c): on Windows, the note's form of `pitboard add` in PowerShell, its words on standard input; None
    elsewhere."""
    if os.name != "nt":
        return None
    from . import leave
    return leave.WORDS_SAY + "\n" + leave.ps_words(_win_line(), ["add", "--lane", key], [
        ("title", "the question or action, one line"), ("suggested", "the answer you recommend and why, short")])


def _log_unread(key, width):
    """P126: the line for asks shown to a session from the state file while the lane's log cannot be read; else None."""
    if store.can_read(store.log_path(key)):
        return None
    from . import cli
    return cli._log_unread_line(key, width)               # None too where the lane has no log yet (P81 says that)


def _reminder(key, name, cfg, sid=None):
    """(G7.7's reminder for the model, the count of open asks in it); with the lane busy, the rules alone."""
    try:
        asks = store.read_state(key, cfg, lock_timeout=store.LOCK_WAIT_HOOK)["asks"]
    except store.LaneBusy:
        asks = []
    notes = [ln for ln in (store.home_note(), _log_unread(key, 10 ** 4)) if ln]                    # P39, P126
    names = render.names_line(lane.other_names(key, name, sid, asks))     # P358
    return (render.reminder_text(key, name, cfg["machine"], asks, timefmt.zone(cfg["display_tz"]), cfg=cfg,
                                 home_note="\n".join(notes), win_line=_win_line(), win_words=_win_words(key),
                                 no_log=not os.path.lexists(store.log_path(key)))      # P81: no log of its own yet
            + ("\n" + names if names else ""),
            sum(a["status"] == "open" for a in asks))


def _doubled_line(e):
    return ("Pit Board: the operator's message was not recorded. " + str(e).replace("pitboard: ", "", 1)
            + "\nAsk the operator which one they mean, then run the command with its uid.")


def _ctx(key, name, sid, cfg):
    from . import cli
    return cli._Ctx(key=key, name=name, session_id=sid, cfg=cfg, lock_timeout=store.LOCK_WAIT_HOOK)


def env_line(key):
    return f"export PITBOARD_LANE={key}"


def add_env_line(key):
    """G7.1 step 2 / G7.8: append the export line to CLAUDE_ENV_FILE unless it is already there.
    Never overwrite the file: other plugins write to it too."""
    path = os.environ.get("CLAUDE_ENV_FILE")
    if not path:
        return "no env file"
    line = env_line(key)
    try:
        with open(path, encoding="utf-8") as f:
            if line in (ln.rstrip("\n") for ln in f):
                return "env line already there"
    except FileNotFoundError:
        pass
    with open(path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return "env line added"


def mark_activity(key, word):
    """G16.4: state/<key>.activity = 'busy <ts>' or 'idle <ts>'."""
    path = store.activity_path(key)
    store.own_dir(os.path.dirname(path))
    from . import leave                                  # P41: opened new, 600 (it was 666 under umask 000)
    leave.write_atomic(path, f"{word} {contract.now_ts()}\n", 0o600)


def _context(event, lines):
    if not lines:
        return None
    from . import leave                                  # P298: PowerShell's line in place of `pitboard`, once
    return {"hookSpecificOutput": {"hookEventName": event,
                                   "additionalContext": leave.ps_beside("\n".join(lines), store.home())}}


# ---------------------------------------------------------------- P338: an answer recorded outside the lane's sessions

TOLD = "pitboard-told"          # in a hook's answer: (lane, end) for the mark; cli.main takes it out and writes it last
ENDS = {"answered": "answered_at", "done": "done_at", "withdrawn": "withdrawn_at"}
OUTSIDE = "outside this lane's sessions"
OLDER_SHOWN, WHOLE_SHOWN, ANSWER_SHOWN = 5, 10, 300


def _standing(key, sid, start, older):
    """(the events from byte `start` of the lane's log that were recorded outside its sessions and still stand, the
    lane's asks by uid, the log's end). Its sessions: this one, and each the lane map gives this lane. Of older ones
    (before the mark) also the session that asked: it recorded the answer itself."""
    events, _, end = store.read_from(key, start)
    try:
        own = {s for s, r in lane.read_map().items() if isinstance(r, dict) and r.get("lane") == key} | {sid}
    except lane.MapUnread:
        own = {sid}
    found = [e for e in events if contract.is_valid(e) and e["type"] in ENDS and e["by"] != "hook"
             and e["session_id"] not in own]
    if not found:
        return [], {}, end
    asks = store.all_asks(key)
    out, seen = [], set()
    for e in found:
        a = asks.get(e["uid"])
        if not a or a[ENDS[e["type"]]] != e["ts"] or e["event_id"] in seen:
            continue                                       # taken back, replaced, or never took hold
        if older and (a["status"] != "answered" or (e["session_id"] and e["session_id"] == a["session_id"])):
            continue
        seen.add(e["event_id"])
        out.append(e)
    return out, asks, end


def _one_line(text):
    return " ".join(str(text or "").split())


def _outside_line(e, a, state, tz):
    from . import cli
    d, name = e["data"], cli._label(a, state)
    what, words = {"answered": ("answered", d.get("answer")), "done": ("marked done", d.get("note")),
                   "withdrawn": ("withdrawn", d.get("reason"))}[e["type"]]
    words = _one_line(words)
    more = ""
    if len(words) > ANSWER_SHOWN:
        words, more = words[:ANSWER_SHOWN].rstrip() + "…", f" The whole text: `pitboard show {a['ask']}`."
    how = ("by a command run in another Claude Code session. Pit Board's log does not show whether a person typed it, "
           "so do not take it as the operator's word" if e["session_id"] else
           "by a command run in no Claude Code session (a terminal or a script). Pit Board's log does not show whether "
           "a person typed it")
    return (f'Pit Board: {name} ("{_one_line(a["title"])}") was {what} {OUTSIDE}' + (f': "{words}"' if words else "")
            + f", {timefmt.show(e['ts'], tz)}, {how}.{more}")


def _from_outside(key, sid, cfg):
    """P338: (the lines that tell this lane what was recorded outside its sessions since it was last told, the mark
    to write once they have left, or None)."""
    size = store.log_size(key)
    if not size:
        return [], None
    list_all = "`pitboard list --all` shows every ask with its answer"
    try:
        mark = store.told_to(key)
        if mark is not None and mark > size:
            raise store.Unread("mark of what this lane was told", store.told_path(key), "past the log's end")
        if mark and not store.at_a_line_end(key, mark):
            raise store.Unread("mark of what this lane was told", store.told_path(key), "not at a line's end")
    except store.Unread as e:                              # never "nothing was told", never "all was told"
        found, _, end = _standing(key, sid, 0, older=True)
        n = len(found)
        return [f"Pit Board: {e}. So it is not known which answers recorded {OUTSIDE} you were told: "
                f"{n} answer{'' if n == 1 else 's'} recorded there stand{'s' if n == 1 else ''} and "
                f"{'is' if n == 1 else 'are'} not marked done. {list_all}."], end
    if mark == size:
        return [], None
    older = mark is None
    found, asks, end = _standing(key, sid, mark or 0, older)
    if not found:
        return [], None if end == mark else end
    rest = found[:-OLDER_SHOWN] if older else found[WHOLE_SHOWN:]
    shown = found[-OLDER_SHOWN:] if older else found[:WHOLE_SHOWN]
    state, tz = store.peek_state(key, cfg), timefmt.zone(cfg["display_tz"])
    lines = [_outside_line(e, asks[e["uid"]], state, tz) for e in shown]
    if older and rest:
        lines.append(f"Pit Board: {len(rest)} more answer{'' if len(rest) == 1 else 's'} recorded {OUTSIDE}, older "
                     f"than these, {'is' if len(rest) == 1 else 'are'} not marked done. {list_all}.")
    elif rest:
        from . import cli
        lines.append(f"Pit Board: also recorded {OUTSIDE}: " + ", ".join(
            f"{cli._label(asks[e['uid']], state)} {e['type']}" for e in rest) + f". {list_all}.")
    if any(asks[e["uid"]]["status"] == "answered" for e in shown + rest):
        lines.append("When you have acted on an answer, run: pitboard done <ID>.")
    return lines, end


def _with_outside(event, key, sid, cfg, lines):
    """The hook's context with what was recorded outside under its own lines, and the mark for cli.main to write after
    it has been printed. With nothing to tell, the mark is written here. A failure costs neither the other lines nor
    the answer: it is logged, the mark stays where it was, and the next prompt tries again."""
    more, end = [], None
    try:
        more, end = _from_outside(key, sid, cfg)
        if end is not None and not more:
            store.tell_mark(key, end)
    except Exception as e:  # noqa: BLE001 - not marked: told at the next prompt or start
        log(event, key, f"answers from outside not told this time: {type(e).__name__}")
        more = []
    out = _context({"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit"}[event], lines + more)
    if more and end is not None:
        log(event, key, f"told {len(more)} line(s) recorded outside")
        out[TOLD] = (key, end)
    return out


# ---------------------------------------------------------------- G7.1 SessionStart

def _map_unread(event, e, more):
    """P103: the lane map is there and could not be read. Logged, and said to the model; nothing is written to it."""
    log(event, None, f"map-unread {type(e).__name__}")
    from . import winline
    if winline.on_windows() and winline.shut(store.home()):   # P330: the status line's own files may be closed with it
        more = f"{more} {winline.closed_words(store.home())}"
    return _context({"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit"}[event],
                    [f"Pit Board: {e}. The file is left as it is: it holds which session is which lane, and a new "
                     f"one written over it would lose that. {more}"])


def _map_busy(event, more):
    """P220: the lane map's lock was still held when the hook's wait ran out. Logged, and said to the model, as an
    unread map is (P103); nothing is written to it."""
    log(event, None, "map-busy")
    return _context({"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit"}[event],
                    ["Pit Board: the lane map (lanes.json) was in use by another Pit Board command, and the wait for "
                     f"it ran out. {more}"])


def _home_closed(key):
    """P330: on Windows, this window may not open the home, nor its lanes folder or this lane's log: nothing can be
    kept there. A file missing in a closed folder is "not there" to Windows, never "refused", so the lane map alone
    cannot tell."""
    from . import winline
    home = store.home()
    if not (winline.on_windows() and winline.refused(home)):
        return False
    try:
        there = key + ".jsonl" in os.listdir(os.path.join(home, "lanes"))
        return there and not store.can_read(store.log_path(key))
    except OSError:
        return True


def _closed(event, key, more):
    """P330: said to the model in place of what the hook gives, where nothing of Pit Board's can be read or kept."""
    log(event, key, "home closed to this window")
    from . import winline
    return _context({"session-start": "SessionStart", "user-prompt-submit": "UserPromptSubmit"}[event],
                    [f"{more} {winline.closed_words(store.home())}"])


def _not_saved_line(e, key):
    """P287: said to the model where a session's row was not in the lane map and could not be put there."""
    return (f"Pit Board: {e}. This session's lane is {key} all the same, and its asks are kept as always; only "
            "which session is which lane is not kept yet, and the session's next message tries to save it again.")


def _unwritten(e):
    """P287: why an answer was not recorded when the lane's own files could not be written (a home that cannot be
    written, a full disk), and its next step."""
    path = getattr(e, "filename", None)
    if getattr(e, "errno", None) in FULL:                 # P126 (a)
        return (f"Pit Board could not write this lane's files: the disk that holds them is full"
                + (f" ({lane._short(path)})" if path else "") + ". Tell the operator so, and that it can be typed "
                "again once there is room: make room on that disk first.")
    return (f"Pit Board could not write this lane's files ({type(e).__name__}"
            + (f": {lane._short(path)}" if path else "") + "). Tell the operator so, and that it can be typed again "
            "once Pit Board's home can be written.")


def _not_known(e):
    """P289: a write to the lane's log failed and the log could not be cut back: the answer may or may not be in it.
    Never said as not recorded."""
    return (f"Pit Board could not tell whether it was recorded: a write to this lane's log failed and the log could "
            f"not be cut back ({e}: {lane._short(e.path)}). Tell the operator so: `pitboard board` shows whether "
            "it still waits, and if it does it can be typed again once Pit Board's home can be written.")


def _refresh_copy(key, cfg, tell):
    """G7.1 step 5: the home's launcher copy brought to this version. It never stops the reminder (INV6). Returns P409's
    line for the operator or None: made first, for the refresh writes the version it reads."""
    line = None
    try:
        from . import updated
        line, what = updated.at_start(store.home(), tell is not None)
    except Exception as e:  # noqa: BLE001
        what = f"the version that ran here before was not read ({type(e).__name__})"
    if what:
        log("session-start", key, what)
    try:
        what = stablecopy.refresh(store.home(), cfg, tell=tell)
    except Exception as e:  # noqa: BLE001
        what = f"stable launcher: this hook left the copy as it was ({type(e).__name__})"
    if what:
        log("session-start", key, what)
    return line


def session_start(inp, cfg):
    unsaved = None
    try:
        key, name = _lane(inp, refresh=True, reminded=True)
    except lane.MapNotSaved as e:                         # P287: the lane is known: the reminder all the same
        unsaved = e
        key, name = e.row["lane"], e.row.get("lane_name") or e.row["lane"]
        if not e.had_row and _home_closed(e.row["lane"]):   # P330: before the reminder, which reads what is closed
            return _closed("session-start", key, "Pit Board can record no ask from this window and cannot say what "
                           "waits. Tell the operator this once, in your next message, with the command below as it is; "
                           "until it has been run, ask in the chat as usual.")
    except lane.MapUnread as e:
        return _map_unread("session-start", e, "Until it can be read Pit Board does not know this session's "
                           "lane and shows no reminder. Tell the operator this once, in your next message. "
                           "Until then ask in the chat as usual.")
    except store.LaneBusy:                                # P220: a busy map is said, never silent
        return _map_busy("session-start", "So Pit Board does not know this session's lane yet and shows no "
                         "reminder now; the session's next message names the lane and gives the reminder.")
    if key is None:
        log("session-start", None, "no session id")
        return None
    came = _follow("session-start", inp.get("session_id"), cfg) if unsaved is None else None       # P442
    if came:
        key, name = came[0], (lane.read_map().get(inp.get("session_id")) or {}).get("lane_name") or came[0]
    env = add_env_line(key)
    text, n_open = _reminder(key, name, cfg, inp.get("session_id"))
    sid8 = re.sub(r"[^0-9A-Za-z_-]", "_", str(inp.get("session_id"))[:8])    # P27: which session, as one word
    nosave = "" if unsaved is None else f" map-not-saved {type(unsaved.cause).__name__}" + (
        " (row kept, last seen not)" if unsaved.had_row else "")
    log("session-start", key, f"source={inp.get('source')} {env} reminder={n_open} open sid={sid8}{nosave}")
    told = []
    moved = _refresh_copy(key, cfg, told)                                    # P317: told gets the person's line
    out = _with_outside("session-start", key, inp.get("session_id"), cfg,
                        [text] + (came[1] if came else []) + ([_not_saved_line(unsaved, key)] if unsaved and not unsaved.had_row else [])
                        + told + _alarm_line(key))
    if moved:                                                # P409: the operator's own line, never the model's
        out["systemMessage"] = moved
    try:                                                     # P276: so is this one, under it
        from . import leave, newer
        line = newer.at_start(inp.get("session_id"), cfg)
        if line:
            out["systemMessage"] = "\n".join(filter(None, (moved, leave.ps_beside(line, store.home()))))
    except Exception as e:  # noqa: BLE001 - INV6
        log("session-start", key, f"catalog not read ({type(e).__name__})")
    from . import cli, leave                                 # P396: a file this start did its work without
    bad = [f"pitboard/{n}.py" for n in cli.CODE if not cli._file_whole(n)]
    if bad:
        out["systemMessage"] = "\n".join(filter(None, (out.get("systemMessage"), leave.file_gone(cli.ROOT, bad))))
    return out


def _alarm_line(key):
    """P340 (b), (d), (h): what waits on the person outside this lane, or that the alarm has not run, in one line; and a
    higher copy of the alarm in place of a lower one, where setup joined it. Never stops the reminder; makes no timer."""
    try:
        from . import alarm
        alarm.refresh()
        said = alarm.staying()[0]
        return [f"{said}. Tell the operator this once, in your next message. To see all of it: {alarm.see()}"] if said else []
    except Exception as e:  # noqa: BLE001 - INV6
        log("session-start", key, f"alarm not read ({type(e).__name__})")
        return []


# ---------------------------------------------------------------- G7.2 UserPromptSubmit

def _board(key, name, every, cfg, sid=None):
    tz = timefmt.zone(cfg["display_tz"])
    plain = True              # P244: an answer for a session, never a terminal: the flag's mark and word, no colour code
    note = store.home_note()                                              # P39: as `pitboard board` says it
    note = "\n" + "\n".join(render.wrap_whole(note, render.DEFAULT_WIDTH)) if note else ""
    unread = _log_unread(key, render.DEFAULT_WIDTH)                       # P126: as `pitboard board` says it
    note = "\n" + unread + note if unread else note
    from . import newer, oldwrapper
    above = "".join(ln + "\n" for ln in newer.on_the_board(cfg, render.DEFAULT_WIDTH)                    # P276
                    + oldwrapper.on_the_board(store.home(), render.DEFAULT_WIDTH))                       # P362
    if every:
        return above + render.board_history(list(store.all_asks(key).values()), name, tz, plain=plain, cfg=cfg) + note
    st = store.read_state(key, cfg, lock_timeout=store.LOCK_WAIT_HOOK)
    damage = store.damage(key, st)
    if damage and not any(a["status"] == "open" for a in st["asks"]):       # P354: never "nothing waits" for such a log
        from . import cli
        said = cli._log_said_lines(key, render.DEFAULT_WIDTH, damage)
        note = "\n" + said + note
    note = _notes(key, tz) + note
    return above + render.board_open(st["asks"], name, tz, plain=plain, cfg=cfg, every_lane=True,
                                     elsewhere=lane.elsewhere(key, name, cfg),                             # P297
                                     also=lane.also(key, name, sid, cfg) if sid else None, whole=not damage,    # P299
                                     names=lane.other_names(key, name, sid, st["asks"]) if sid else (),         # P358
                                     shared=lane.shared_once(sid) if sid else 0) + note


def _notes(key, tz):
    """P156: what a typed pb shows under the list: the lane's newest notes, each with its time; "" where there are
    none. They never cost the person the board: a log that could not be read is said there by P126's line."""
    try:
        found = store.notes(key)[-store.NOTES_SHOWN:]
        return "".join("\n" + ln for ln in [render.NOTES_HEAD] + render.note_lines(found, tz)) if found else ""
    except Exception as e:  # noqa: BLE001 - INV6
        log("user-prompt-submit", key, f"notes not read ({type(e).__name__})")
        return ""


def _close_stale(ctx, sid):
    """G7.2 step 5: this session's open permission and question-box asks are withdrawn."""
    def build(view):
        return [ctx.event("withdrawn", a, "hook", {"reason": "prompt closed"})
                for a in sorted(view.asks.values(), key=lambda a: contract.ask_number(a["ask"]))
                if a["status"] == "open" and a.get("source") in STALE_SOURCES and a.get("session_id") == sid]
    written, _ = store.append(ctx.key, build, mode="cut", cfg=ctx.cfg, lock_timeout=store.LOCK_WAIT_HOOK)
    return [e["ask"] for e in written]


def _typed_ids(text):
    """The IDs of a typed ok or no, each once, as typed but for their case: which of them is none is the command's to
    say (P282: A01 is refused, never passed over)."""
    return list(dict.fromkeys(i.upper() for i in ASK_IDS.findall(text)))


def _elsewhere(ask_id, key, cfg):
    """P82: the other lanes of this machine that hold an open ask under this ID, [(key, name)], and how many lanes
    could not be read (never taken for "none there"). Nothing is written and no lane's lock is taken."""
    from . import cli
    found, unread = [], 0
    for k, name in cli.lane_names().items():
        if k == key:
            continue
        try:
            if not store.can_read(store.log_path(k)):                # P313: by opening it, never os.access
                raise OSError("no read permission")
            st = store.peek_state(k, cfg)
            if any(a["ask"] == ask_id and a["status"] == "open" for a in st["asks"]):
                found.append((k, name))
        except Exception:  # noqa: BLE001
            unread += 1
    return found, unread


def _not_here(prompt, ids, key, name, cfg):
    """P82: an ok or a no for an ID this lane does not hold is never silent. Returns (the lines for the agent, the
    IDs this lane does not hold); ([], []) when it holds them all. Nothing is written by the message or by this."""
    held = {a["ask"] for a in store.all_asks(key).values()}
    missing = [i for i in dict.fromkeys(ids) if i not in held]
    if not missing:
        return [], []
    mine = [i for i in dict.fromkeys(ids) if i in held]
    text = [f'Pit Board: nothing was recorded for the operator\'s "{prompt.strip()}". No ask of this lane ("{name}", '
            f"key {key}) has the ID{'' if len(missing) == 1 else 's'} {', '.join(missing)}."
            + (f" Nothing was written, for {', '.join(mine)} neither." if mine else "")]
    for i in missing:
        found, unread = _elsewhere(i, key, cfg)
        if found:
            text.append(f"An open {i} waits in: " + "; ".join(f'"{n}" (key {k})' for k, n in found)
                        + (f" ({unread} could not be read)." if unread else "."))
        elif unread:
            text.append(f"No other lane on this machine that could be read holds an open {i} "
                        f"({unread} could not be read).")
        else:
            text.append(f"No other lane on this machine holds an open {i}.")
    text.append("Tell the operator both, and do not act on that message here: an answer is typed in the lane it is "
                "for.")
    return ["\n".join(text)], missing


def _was(ids, key, cfg):
    """P442: a typed number that an ask had in the lane it came from never counts for that ask by itself: it is named,
    with the command that records the answer, should the operator have meant it."""
    st = store.read_state(key, cfg, lock_timeout=store.LOCK_WAIT_HOOK)
    return [f'Pit Board: {a["was"]} was the number of "{a["title"]}" before it moved to this lane. It is {a["ask"]} now, '
            "and nothing was recorded for it. If the operator meant that one (ask when it is not plain), run: "
            f'pitboard answer {a["ask"]} --by operator --answer "<the operator\'s words>"'
            for a in st["asks"] if a["status"] == "open" and a.get("was") and a["was"] in ids]


TELL = "Tell the operator that the board does not hold that message."
SAY_WHICH = "Say in your reply which question was answered."      # P427: a number read on another lane's list answers here


def _why_not(a):
    """P119: why an ask takes no answer of the operator's, as (the words after its ID, the log's word); None when
    what the ask holds is no reason."""
    if a["status"] in ("done", "withdrawn"):
        return f"is {a['status']}", a["status"]
    if a["status"] == "answered" and a.get("answered_by") == "operator":
        return f'already holds the operator\'s answer, "{a.get("answer")}", and the board still holds it', "answered"
    return None


def _cannot(prompt, ids, key, where):
    """P119: an ok or a no for an ask of this lane that cannot take it is never silent. Returns (the lines for the
    agent, the log's words, one for each such ID); ([], []) when no ID is of that kind (an ID the lane does not hold
    is P82's, one that names two asks is P75's). Nothing is written by the message or by this."""
    by_id = {}
    for a in store.all_asks(key).values():
        by_id.setdefault(a["ask"], []).append(a)
    ids = list(dict.fromkeys(ids))
    why = {i: _why_not(by_id[i][0]) for i in ids if len(by_id.get(i) or []) == 1}
    why = {i: w for i, w in why.items() if w}
    if not why:
        return [], []
    fine = [i for i in ids if i not in why]
    text = (f'{where}: nothing was recorded for the operator\'s "{prompt.strip()}": '
            + "; ".join(f"{i} {words}" for i, (words, _) in why.items()) + "."
            + (f" Nothing was written, for {', '.join(fine)} neither." if fine else "") + " " + TELL)
    for i, (_, word) in why.items():
        if word == "answered":
            text += (f' To change it: pitboard reopen {i}, then pitboard answer {i} --by operator --answer '
                     '"<the operator\'s words>".')
    return [text], [f"{i}:{word}" for i, (_, word) in why.items()]


def _cause(e):
    """P282: a refusal's own words, on one line, for a sentence of a hook's."""
    return str(e).split("\n")[0].replace("pitboard: ", "", 1).rstrip(".:")


def _on(ids):
    """P126: what a typed ok or no was for, so that the line for the agent names the ask."""
    return " on every open ask" if ids == ["all"] else " on " + ", ".join(ids)


def _not_recorded(e, word, prompt, ids, key, name, where, cfg):
    """P282: a typed ok or no (`word`) that was not recorded, whatever stopped it. Returns (the lines for the agent,
    the log's words, whether step 4 may still name the asks the message mentions). A refusal says that nothing was
    recorded, its cause and to tell the operator; an error that leaves it open says that it is not known. Never
    ([], ...), and nothing is written by this."""
    from . import cli
    if isinstance(e, cli.Doubled):                         # P75: which of two asks is meant is asked, with their uids
        return [_doubled_line(e)], "doubled", True
    if isinstance(e, cli.Fail):
        try:
            if e.code == 4 and word != "choice":           # P82: an ID this lane does not hold. P91: said in one
                lines, missing = _not_here(prompt, ids, key, name, cfg)      # sentence of an ID and a number, which may
                if lines:                                                    # be no answer: the agent is not held back
                    return lines, "not-found " + ",".join(missing), False
            elif e.code == 5:                              # P119: one that cannot take the answer
                lines, logged = _cannot(prompt, ids, key, where)
                if lines:
                    return lines, "refused " + ",".join(logged), False
        except Exception:  # noqa: BLE001 - the longer words could not be made: the refusal's own are said
            pass
        more = (" Nothing was written for any ask." if ids == ["all"] else
                f" Nothing was written for any of {', '.join(ids)}." if len(ids) > 1 else "")
        return ([f'{where}: nothing was recorded for the operator\'s "{prompt.strip()}": {_cause(e)}.{more} {TELL}'],
                f"refused {','.join(ids)}:{e.refusal or 'exit-%d' % e.code}", isinstance(e, cli.NoOption))
    if isinstance(e, store.NotKnown):                      # P289: it may be in the log: never "not recorded"
        return ([f"{where}: it is not known whether the operator's {word}{_on(ids)} was recorded: {_not_known(e)}"],
                f"not-known {word}", False)
    if isinstance(e, OSError) and e.filename:              # P287: the lane's files could not be written (P417: one
                                                           # that names no file may have come after the write)
        return ([f"{where}: the operator's {word}{_on(ids)} was not recorded: {_unwritten(e)}"],
                f"not-recorded {word} {type(e).__name__}", False)
    return [_unforeseen(e, prompt, where)], f"not-known {word} {type(e).__name__}", False


def _unforeseen(e, prompt, where):
    """P282: an error no part of Pit Board foresaw: where it stopped is not known, so no more than that is said."""
    return (f'{where}: it is not known whether the operator\'s "{prompt.strip()}" was recorded: Pit Board met an error '
            f"of its own ({type(e).__name__}). Tell the operator so: `pitboard board` shows what still waits, and an "
            "answer that is not there can be typed again.")


def _left_out(prompt, ids, asks, where):
    """P282: the IDs an ok named and passed over, an ask with no suggested answer to approve: (the line for the agent,
    the log's words). The ask's own reason (P119) comes first."""
    why = {}
    for i in ids:
        a = next((a for a in asks if a["ask"] == i), None)
        why[i] = a and _why_not(a) or ("has no suggested answer to approve", "no-suggested-answer")
    named = ", ".join(ids)
    return (f'{where}: nothing was recorded for {named} from the operator\'s "{prompt.strip()}": '
            + "; ".join(f"{i} {words}" for i, (words, _) in why.items())
            + f". Tell the operator that the board holds nothing for {named} from that message."
            + "".join(f" {i} is for the operator's own hands, and they may mean that it is done: look, or ask them. Where "
                      f'it is, run: pitboard answer {i} --by operator --answer "<the operator\'s words>"'
                      for i in ids if any(a["ask"] == i and a["kind"] == "hand" and a["status"] == "open" for a in asks)),
            "refused " + ",".join(f"{i}:{word}" for i, (_, word) in why.items()))


def _pb_groups(rest):
    """P98: what follows pb, read as a whole answer: ("all", None), or ([(verb, [IDs])], None), or (None, why it is
    not one). P91: an ID and a number before any ok or no takes that option: its verb is the number. One word
    that is no verb and no ID where it stands, and nothing of the line is read: never a guess."""
    words = [w for w in re.split(r"[\s,]+", rest) if w]
    if [w.lower() for w in words] == ["ok", "all"]:
        return "all", None
    groups, seen, picks = [], [], 0
    while re.fullmatch("[0-9]{1,2}", (words[picks + 1:] or [""])[0]) and PB_ID.match(words[picks]):          # P91
        seen.append("A" + words[picks][1:])
        groups.append((int(words[picks + 1]), seen[-1:]))
        picks += 2
    for w in words[picks:]:
        if w.lower() in ("ok", "no"):
            groups.append((w.lower(), []))
        elif PB_ID.match(w) and len(groups) > picks // 2:
            i = "A" + w[1:]
            if i in seen:
                return None, f"{i} stands twice"
            seen.append(i)
            groups[-1][1].append(i)
        elif PB_ID.match(w):
            return None, f'"{w}" stands before any ok or no'
        else:
            return None, f'"{w[:40]}" is neither ok, no nor an ID'
    for verb, ids in groups:
        if not ids:
            return None, f'"{verb}" is followed by no ID'
    return groups, None


def _chose(where, asks, state):
    """P91: the line for the agent: the option the operator took for each ask, by its number and its own words."""
    from . import cli
    return (f"{where}: the operator chose "
            + "; ".join(f'{cli._label(a, state)}: option {a["option"]}, "{a["answer"]}"' for a in asks)
            + ". Carry them out now. When each is finished, run: pitboard done <ID>.")


def _pb_answer(prompt, rest, key, name, sid, cfg, where):
    """P98: a message that starts with pb and goes on. A whole answer is recorded whole, in one write, and the
    hook's answer is returned: the board in place of a model turn, with what was recorded under it; the agent is told
    with the session's next message (lane.untold). Anything else records nothing and returns (the lines for the
    agent, the log's words): the message reaches the agent with them, never silently."""
    from . import cli
    typed = prompt.strip()
    said = f'{where}: nothing was recorded for the operator\'s "{typed}": '
    groups, why = _pb_groups(rest)
    if groups is None:
        return [f"{said}{why}. {PB_FORMS} {PB_PLAIN}"], "pb not-whole"
    ctx = _ctx(key, name, sid, cfg)
    ids = [] if groups == "all" else [i for _, g in groups for i in g]
    skipped = []
    try:
        if groups == "all":
            _, skipped, state, asks = cli.approve(ctx, ["all"])
            done = [("ok", a) for a in asks]
        else:
            state, done = cli.answer_line(ctx, groups)
    except cli.Doubled as e:                                                # P75
        return [_doubled_line(e) + "\n" + PB_FORMS], "pb doubled"
    except cli.Fail as e:
        if e.code == 4:                                                     # P82: an ID this lane does not hold
            lines, missing = _not_here(prompt, ids, key, name, cfg)
            if lines:
                return lines + [PB_FORMS], "pb not-found " + ",".join(missing)
        elif e.code == 5:                                                   # P119: one that cannot take the answer
            lines, logged = _cannot(prompt, ids, key, where)
            if lines:
                return lines + [PB_FORMS], "pb refused " + ",".join(logged)
        if e.code == 6:                                                     # P282: the answer was whole; the lane's
            lines, logged, _ = _not_recorded(e, "answer", prompt, ids or ["all"], key, name, where, cfg)  # log refused
            return lines, "pb " + logged                                    # it, and would refuse the command too
        return [f"{said}{_cause(e)}. {TELL} {PB_FORMS} {PB_PLAIN}"], f"pb refused exit-{e.code}"
    except store.NotKnown as e:                                             # P289: never "nothing was recorded"
        return [f'{where}: it is not known whether the operator\'s "{typed}" was recorded: {_not_known(e)}'], \
            "pb not-known"
    except Exception as e:  # noqa: BLE001 - P282: an error nobody foresaw: said, never dropped
        if isinstance(e, OSError) and e.filename:                           # P287: said, never dropped
            return [said + _unwritten(e)], f"pb not-recorded {type(e).__name__}"
        return [_unforeseen(e, prompt, where)], f"pb not-known {type(e).__name__}"

    _AT["recorded"] = bool(done)
    ok = [a for verb, a in done if verb == "ok"]
    no = [a for verb, a in done if verb == "no"]
    chose = [a for verb, a in done if isinstance(verb, int)]
    tell, under, did = [], [], []
    if chose:                                                               # P91
        tell.append(_chose(where, chose, state))
        under.append(", ".join(f"{cli._label(a, state)} option {a['option']}" for a in chose))
        did.append("chose " + ",".join(a["ask"] for a in chose))
    if ok:
        tell.append(f"{where}: the operator approved "
                    + "; ".join(f'{cli._label(a, state)}: "{a["answer"]}" {cli.asked(a)}' for a in ok)
                    + f". Carry them out now. When each is finished, run: pitboard done <ID>. {SAY_WHICH}")
        under.append(", ".join(cli._label(a, state) for a in ok) + " approved")
        did.append("approved " + ",".join(a["ask"] for a in ok))
    if no:
        tell.append(f"{where}: the operator declined " + ", ".join(f"{cli._label(a, state)} {cli.asked(a)}" for a in no)
                    + f". Do not do them. Ask what to do instead only if you are blocked. {SAY_WHICH}")
        under.append(", ".join(cli._label(a, state) for a in no) + " declined")
        did.append("declined " + ",".join(a["ask"] for a in no))
    left = ""
    if skipped:
        one = len(skipped) == 1
        left = (f'"ok all" left {", ".join(skipped)} open: {"it has" if one else "they have"} no suggested answer '
                "to approve.")
        did.append("left " + ",".join(skipped))
    if not done:                                           # ok all, and nothing to approve: the board says so
        foot = ["Nothing was recorded: " + (left or "no ask is open.")]
        did.append("none")
    else:
        foot = [f"Recorded in lane {key}: " + "; ".join(under) + ".",
                *(f"{cli._label(a, state)}: {cli.question(a)}" for a in ok + no), left,      # P427: which question
                "No turn ran for this message: the agent is told with your next one in this session."]
    try:
        board = _board(key, name, False, cfg, sid)
        if done:
            when = timefmt.show(contract.now_ts(), timefmt.zone(cfg["display_tz"]))
            lane.untold(sid, add=[f'Pit Board: before this message the operator typed "{typed}" ({when}). It was '
                                  "recorded and showed them the board, with no turn of yours:"] + tell)
    except Exception:  # noqa: BLE001 - recorded, and no board or no note kept: the agent is told now, by this turn
        return tell + ([f"{where}: {left}"] if left else []), "pb " + " ".join(did) + " told-now"
    text = "\n".join(ln for part in foot if part for ln in textwrap.wrap(part, render.DEFAULT_WIDTH))
    log("user-prompt-submit", key, "pb " + " ".join(did) + " board")
    return {"decision": "block", "reason": board + "\n\n" + text,
            "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "suppressOriginalPrompt": True}}


def reads_as_an_answer(prompt):
    """P136: whether the prompt hook would record this text as the operator's own answer: an approval, a decline, an
    option taken by its number (P91), or a whole pb answer. The same readers the prompt hook uses, so the two cannot
    come apart."""
    if not isinstance(prompt, str):
        return False
    from . import leave
    if APPROVE.match(prompt) or DECLINE.match(prompt) or leave.picks(prompt):
        return True
    pb = PB_LINE.match(prompt)
    return bool(pb) and _pb_groups(pb.group(1))[0] is not None


def pre_tool_use(inp, cfg):
    """P136: a prompt that would be read as the operator's answer is not scheduled. Claude Code hands a scheduled
    prompt to the prompt hook as plain text, as it does typing, so it is refused here, before it exists. The refusal
    never repeats the prompt's text. Anything this cannot read stops no tool."""
    tool, given = inp.get("tool_name"), inp.get("tool_input")
    if tool not in SCHEDULERS or not isinstance(given, dict) or not reads_as_an_answer(given.get("prompt")):
        return None
    try:                                                   # the lane only for the log's line: read, never made here
        row = lane.read_map().get(inp.get("session_id"))
        key = row.get("lane") if isinstance(row, dict) else None
    except Exception:  # noqa: BLE001 - the refusal does not wait on the map
        key = None
    log("pre-tool-use", key, f"refused {tool}: its prompt reads as an answer")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": NOT_SCHEDULED.format(tool=tool)}}


def _not_typed(tag, ids):
    """P83: the line for a prompt that opens with a wrapper and names open asks of this lane. Read on Claude Code
    2.1.332: the hook's input has no field for who wrote a prompt; another session's message and a background task's
    notice open with Claude Code's own wrapper, typed text does not. A wrapper Pit Board does not know is "not read".
    Nothing here leads to an answer by the operator, and nothing of the message is repeated."""
    who, one = NOT_OPERATORS.get(tag), len(ids) == 1
    return ("Pit Board: this message " + (f"came from {who}, not from the operator" if who else
                                          "opens with a wrapper Pit Board does not know, so who wrote it was not read")
            + f". It names {', '.join(ids)}, and this lane has "
            f"{'an open ask with that ID' if one else 'open asks with those IDs'}; the writer may mean "
            f"{'an ask' if one else 'asks'} of another lane. Record no answer by the operator from it.")


def _is_typed(prompt):
    """An answer or a board word typed for Pit Board."""
    from . import leave
    return bool(APPROVE.match(prompt) or DECLINE.match(prompt) or PB_LINE.match(prompt) or leave.picks(prompt)
                or prompt.strip().lower() in BOARD_PROMPTS)


def user_prompt_submit(inp, cfg):
    from . import cli, leave
    prompt = inp.get("prompt") if isinstance(inp.get("prompt"), str) else ""
    unsaved = None
    typed = _is_typed(prompt)
    try:
        row = _row(inp)
    except lane.MapNotSaved as e:                         # P287: the lane is known: an answer is recorded all the same
        if not e.had_row and _home_closed(e.row["lane"]):   # P330: but not in a home closed to this window
            if not typed:
                raise
            return _closed("user-prompt-submit", e.row["lane"], "The operator's message was not recorded by Pit Board, "
                           "and no board was shown. Tell the operator so, with the command below as it is, and take the "
                           "message as it reads.")
        unsaved, row = e, e.row
    except lane.MapUnread as e:                           # P103: an answer or a board word is never dropped in silence
        if not typed:
            raise
        return _map_unread("user-prompt-submit", e, "So the operator's message was not recorded by Pit Board, and "
                           "no board was shown. Tell the operator so, and take the message as it reads.")
    except store.LaneBusy:                                # P220: so is a map whose lock the wait did not get
        if not typed:
            raise
        return _map_busy("user-prompt-submit", "So the operator's message was not recorded by Pit Board, and no "
                         "board was shown. Tell the operator so, and ask them to type it again.")
    except Exception as e:  # noqa: BLE001 - P282: so is any other cause that leaves the lane unknown
        if not typed:
            raise
        log("user-prompt-submit", None, f"lane-not-known {type(e).__name__}")
        return _context("UserPromptSubmit", [
            f"Pit Board: this session's lane could not be worked out ({type(e).__name__}). So the operator's message was "
            "not recorded by Pit Board, and no board was shown. Tell the operator so, and take the message as it reads."])
    key, name = (None, None) if row is None else (row["lane"], row.get("lane_name") or row["lane"])
    if key is None:
        log("user-prompt-submit", None, "no session id")
        return None
    sid = inp.get("session_id")

    every = BOARD_PROMPTS.get(prompt.strip().lower())
    if every is not None:                                                   # step 1
        log("user-prompt-submit", key, "board" + (" all" if every else ""))
        return {"decision": "block", "reason": _board(key, name, every, cfg, sid),
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "suppressOriginalPrompt": True}}

    where = f'Pit Board (lane "{name}", key {key})'      # P82: an approval or a decline names the lane it was acted in
    pb = PB_LINE.match(prompt)
    pb_lines, pb_did = [], ""
    _AT["begun"] = bool(pb)
    if pb:                                                                  # P98: pb, then an answer
        out = _pb_answer(prompt, pb.group(1), key, name, sid, cfg, where)
        if isinstance(out, dict):
            return out
        pb_lines, pb_did = out
        _AT["said"] = True

    ctx = _ctx(key, name, sid, cfg)
    lines, did, by_prompt = [], [], ""
    if unsaved is not None:                 # P287: the map had no row for this session and could not be given one
        lines.append(_not_saved_line(unsaved, key))
        did.append(f"map-not-saved {type(unsaved.cause).__name__}")
    if row.get("reminded") is False:        # P35: session-start never ran here (a reload loads too): its reminder, once
        try:
            text, n_open = _reminder(key, name, cfg, sid)
        except Exception as e:  # noqa: BLE001 - P282: it never stops a typed answer; not marked, so still owed
            if not typed:
                raise
            did.append(f"reminder not made {type(e).__name__}")
        else:
            lines.append(text)              # said in this prompt's one log line
            by_prompt = f"reminder={n_open} open by the prompt hook (the start hook never ran in this session)"
            did.append(by_prompt)
            try:
                lane.resolve(sid, None, lock_timeout=store.LOCK_WAIT_HOOK, reminded=True)
            except Exception:  # noqa: BLE001 - not marked: the next prompt gives it once more, never none
                pass
    told = [x for x in row.get("untold") or [] if isinstance(x, str)] if isinstance(row.get("untold"), list) else []
    if told:                                # P98: what a pb line recorded with no turn is told now, once; it is taken
        lines += told                       # out of the map last (_hand), once this turn's lines are made
        did.append("told-pb")
    if pb:
        lines += pb_lines
        did.append(pb_did)
    unrecorded = of = ""                    # a typed ok or no that met a busy lane: said, never dropped
    not_again = []                          # P282: the IDs that line was said for: step 4 does not name them again
    hint = not pb                           # step 4 names the open asks the message mentions; not after a pb line,
                                            # whose own note says what to do (P98), nor after a refusal (P282)
    m = d = p = None
    try:
        m = APPROVE.match(prompt)
        d = DECLINE.match(prompt) if not m else None
        p = leave.picks(prompt)
        if m:                                                               # step 2
            ids = ["all"] if m.group(2).lower() == "all" else _typed_ids(m.group(2))
            of = _on(ids)
            _AT["begun"] = True
            try:
                picked, skipped, state, asks = cli.approve(ctx, ids)
                _AT["recorded"] = bool(picked)
            except Exception as e:  # noqa: BLE001 - P282: whatever the cause, it is said
                if isinstance(e, cli.Fail) and e.code == 7:
                    unrecorded = "ok"
                    raise store.LaneBusy(str(e))
                picked, skipped, state = [], [], None
                more, word, hint = _not_recorded(e, "ok", prompt, ids, key, name, where, cfg)
                lines += more
                did.append(word)
            else:
                if ids == ["all"] and not picked and not skipped:            # P282: nothing there to approve
                    lines.append(f'{where}: nothing was recorded for the operator\'s "{prompt.strip()}": Pit Board '
                                 "found no open ask in this lane. Tell the operator so, and take the message as it reads.")
                    did.append("refused all:none-open")
            if picked:                                     # P75: each approved ask by its uid, with its own answer
                said = "; ".join(f'{cli._label(a, state)}: "{a["answer"]}" {cli.asked(a)}' for a in asks)
                lines.append(f"{where}: the operator approved {said}. Carry them out now. "
                             f"When each is finished, run: pitboard done <ID>. {SAY_WHICH}")
                did.append("approved " + ",".join(picked))
            if ids == ["all"] and skipped:                 # P119: what "ok all" left open is named
                one = len(skipped) == 1
                lines.append(f'{where}: "{prompt.strip()}" left {", ".join(skipped)} open: '
                             f"{'it has' if one else 'they have'} no suggested answer to approve. "
                             f"Tell the operator {'it still waits' if one else 'they still wait'}.")
                did.append("left " + ",".join(skipped))
            elif skipped:                                  # P282: so is each ID an ok named and could not approve
                line, word = _left_out(prompt, skipped, state["asks"], where)
                not_again = skipped
                lines.append(line)
                did.append(word)
        elif d:                                                             # step 3
            ids = _typed_ids(prompt)
            of = _on(ids)
            _AT["begun"] = True
            try:
                done_ids, state, asks = cli.decline(ctx, ids)
                _AT["recorded"] = bool(done_ids)
            except Exception as e:  # noqa: BLE001 - P282: whatever the cause, it is said
                if isinstance(e, cli.Fail) and e.code == 7:
                    unrecorded = "no"
                    raise store.LaneBusy(str(e))
                done_ids = []
                more, word, hint = _not_recorded(e, "no", prompt, ids, key, name, where, cfg)
                lines += more
                did.append(word)
            if done_ids:
                said = ", ".join(f"{cli._label(a, state)} {cli.asked(a)}" for a in asks)
                lines.append(f"{where}: the operator declined {said}. Do not do them. "
                             f"Ask what to do instead only if you are blocked. {SAY_WHICH}")
                did.append("declined " + ",".join(done_ids))
        elif p:                                                             # P91: options taken by their numbers
            ids = list(dict.fromkeys(i for i, _ in p))
            of = _on(ids)
            _AT["begun"] = True
            try:
                state, done = cli.answer_line(ctx, [(n, [i]) for i, n in p])
                _AT["recorded"] = True
            except Exception as e:  # noqa: BLE001 - P282: whatever the cause, it is said
                if isinstance(e, cli.Fail) and e.code == 7:
                    unrecorded = "choice"
                    raise store.LaneBusy(str(e))
                more, word, hint = _not_recorded(e, "choice", prompt, ids, key, name, where, cfg)
                lines += more
                did.append(word)
            else:
                lines.append(_chose(where, [a for _, a in done], state))
                did.append("chose " + ",".join(ids))
        if m or d or p:
            lines += _was(ids, key, cfg)                                    # P442
        _AT["said"] = True

        st = store.read_state(key, cfg, lock_timeout=store.LOCK_WAIT_HOOK)    # step 4
        open_ids = {a["ask"] for a in st["asks"] if a["status"] == "open"} if hint else set()
        mentioned = []
        for i in map(str.upper, MENTION.findall(prompt)):
            if i in open_ids and i not in mentioned and i not in not_again:
                mentioned.append(i)
        wrap = WRAPPER.match(prompt)                      # P83: whose message, from what the hook is handed
        if mentioned and wrap:
            lines.append(_not_typed(wrap.group(1), mentioned))
            did.append("not-operator mentions " + ",".join(mentioned))
        elif mentioned:
            choice = [a["ask"] for a in st["asks"] if a["ask"] in mentioned and a.get("options")]      # P91
            lines.append(f"Pit Board: this message answers or mentions {', '.join(mentioned)}. If it answers one, "
                         "record it as the operator's answer only if the operator typed this message themselves; if "
                         "they did not, record nothing. To record it, run:\n"
                         "pitboard answer <ID> --by operator --answer \"<the operator's answer in a few words>\""
                         + (f"\nWhere it names an option of {', '.join(choice)}: pitboard answer {choice[0]} "
                            "--by operator --option <its number>" if choice else ""))
            did.append("mentions " + ",".join(mentioned))

        closed = _close_stale(ctx, sid)                                     # step 5
        if closed:
            did.append("closed " + ",".join(closed))
    except store.LaneBusy:
        if unrecorded:
            lines.append(f"{where}: the operator's {unrecorded}{of} was not recorded: another Pit Board command was "
                         "writing this lane's log, and the wait for it ran out. Ask the operator to type it once more.")
        log("user-prompt-submit", key,
            f"lane-busy user-prompt-submit {key} {by_prompt}{' not-recorded ' + unrecorded if unrecorded else ''}"
            .rstrip())
        return _hand(key, sid, told, lines, cfg)
    except Exception as e:  # noqa: BLE001 - lines this turn already holds are handed on; with none, as before
        if not lines or (m or d or p) and not _AT.get("said"):       # P417: the answer's own line is not among them
            raise
        log("user-prompt-submit", key, f"error {type(e).__name__} after: " + (" ".join(did) or "nothing"))
        return _hand(key, sid, told, lines, cfg)
    log("user-prompt-submit", key, " ".join(did) or "nothing")                 # step 6 in _hand
    return _hand(key, sid, told, lines, cfg)


def _follow(event, sid, cfg):
    """P442: the session goes to the lane of the name a person gave it, with its asks. What stops it is logged, and
    the next hook tries again: until then the asks stay where they are."""
    try:
        from . import follow
        came = follow.follow(sid, cfg)
        if came:
            log(event, came[0], "followed its name here")
        return came
    except Exception as e:  # noqa: BLE001 - INV6
        log(event, None, f"did not follow its name ({type(e).__name__})")
        return None


def _hand(key, sid, told, lines, cfg):
    """P98: the prompt hook's last act. The lane is marked busy and the lines told now are taken out of the map, each
    on its own: a failure of either keeps this turn's lines, and a line not taken out is told once more, never none."""
    try:
        mark_activity(key, "busy")
    except Exception:  # noqa: BLE001 - the mark is not what the agent needs to hear
        pass
    if told:
        try:
            lane.untold(sid, told=told)
        except Exception:  # noqa: BLE001 - not taken out: the next prompt tells it once more, never none
            pass
    came = _follow("user-prompt-submit", sid, cfg)             # P442: last, so an answer counts for the number as read
    if came:
        key, lines = came[0], lines + came[1]
    return _with_outside("user-prompt-submit", key, sid, cfg, lines)


# ---------------------------------------------------------------- G7.6 (M1 part) and G7.8

def stop(inp, cfg):
    """Milestone 1: only the idle mark (G16.4). The catcher and the rest of G7.6 come in M2."""
    key, _ = _lane(inp)
    if key is None:
        return None
    mark_activity(key, "idle")
    log("stop", key, "idle")
    return None


def cwd_changed(inp, cfg):
    key, _ = _lane(inp)
    if key is None:
        return None
    log("cwd-changed", key, add_env_line(key))
    return None


def session_end(inp, cfg):
    """P31 (G3.3): a session that recorded nothing leaves nothing of its own behind (lane.leave_nothing); its kept
    status-line segment goes in every case. A session the lane map holds no row for gets no log line either: Claude
    Code sends this event for sessions that never started here (seen on 2.1.332), and those write nothing."""
    sid = inp.get("session_id")
    if not isinstance(sid, str) or not sid:
        return None
    from . import cli
    cli.drop_segment(sid)
    try:
        key, what = lane.leave_nothing(sid)
    except lane.MapUnread as e:
        log("session-end", None, f"nothing taken out: the lane map could not be read ({e.why})")
        return None
    except store.LaneBusy:
        log("session-end", None, "nothing taken out: the lane map is in use")
        return None
    if key is not None:
        reason = re.sub(r"[^0-9A-Za-z_-]", "_", str(inp.get("reason"))[:20])
        sid8 = re.sub(r"[^0-9A-Za-z_-]", "_", sid[:8])
        log("session-end", key, f"reason={reason} {what} sid={sid8}")
    return None


HANDLERS = {"session-start": session_start, "user-prompt-submit": user_prompt_submit, "stop": stop,
            "cwd-changed": cwd_changed, "session-end": session_end, "pre-tool-use": pre_tool_use}


# P302 (b): the hooks with a line to the agent, and what each did not do for want of its input
UNREAD = {"session-start": ("SessionStart", "it does not know this session's lane and shows no reminder"),
          "user-prompt-submit": ("UserPromptSubmit", "it did not look at the message that came in: an ok or a no in it "
                                 "for an ask was not recorded")}


def not_read(name, logged, why):
    """P302 (b): a hook that could not read its input says so to the agent, with why and what to do until it can, never
    nothing; the session goes on. A hook with no line to the agent (stop, cwd-changed, session-end, pre-tool-use)
    writes the log line alone. Never the input's own words."""
    try:
        log(name, None, logged)
    except Exception:  # noqa: BLE001 - a log that cannot be written takes no word away
        pass
    if name not in UNREAD or no_person_in_it() is not None:                                             # P201
        return None
    event, so = UNREAD[name]
    return _context(event, [f"Pit Board could not read what Claude Code handed it ({why}), so {so}. Until it can, ask "
                            "in the chat as usual. If you have not told the operator this yet, do so in your next "
                            "message."])


def _away(name, raw):
    """P411: Pit Board's home is a link to a folder that is not there: as _part_home, in one line. None: go on."""
    from . import leave
    if name not in UNREAD or not leave.away(store.home(), "", "") or no_person_in_it() is not None:
        return None
    if name == "session-start":
        did, more = ("Pit Board could not read its asks, and can record none in this session",
                     "start a new session. Tell the operator this once, in your next message; until then, ask in the "
                     "chat as usual.")
    else:
        did, more = ("The operator's message was not recorded by Pit Board, and no board was shown",
                     "the operator types it once more. Tell the operator so, and take the message as it reads.")
        if not _is_typed(_prompt(raw)):
            return None
    told = leave.away(store.home(), did, f"{leave.OR_WITHOUT} {more}")
    return _context(UNREAD[name][0], [" ".join(leave.tell_lines(told, in_sentence=True))])


def _prompt(raw):
    got = json.loads(raw)
    return got.get("prompt") if isinstance(got.get("prompt"), str) else ""


def _part_home(name, raw):
    """P397: PITBOARD_HOME is not a full path: a hook does nothing and makes nothing. The start of a session, and a
    typed answer or board word, get the reason and the one step; the others say nothing."""
    from . import leave
    if name not in UNREAD or no_person_in_it() is not None:
        return None
    if name == "session-start":
        head = ("Pit Board can record no ask in this session. Tell the operator the words below once, in your next "
                "message, with the line as it is. Until that is done, ask in the chat as usual.")
    else:
        if not _is_typed(_prompt(raw)):
            return None
        head = ("The operator's message was not recorded by Pit Board, and no board was shown. Tell the operator so, "
                "with the words and the line below as they are, and take the message as it reads.")
    told = leave.part_told("Pit Board records nothing in this session")
    return _context(UNREAD[name][0], [head] + leave.tell_lines(told))


_AT = {}                                                    # P417: how far this prompt's typed answer came


def to_say(e, name, raw):
    """P396, P417: whether cli.main is to say this error on the person's screen: a file of the code that is not there or
    damaged, or a typed answer that would be lost, or not told, without a word. How far it came goes with the error."""
    from . import cli, leave
    if name == "user-prompt-submit":
        e.raw = raw
        e.at = ("recorded" if _AT.get("recorded") else
                "not known" if _AT.get("begun") and not _AT.get("said") else "nothing")
    return bool(cli._lost(e)) or name == "user-prompt-submit" and leave.is_answer(raw)


def handle(name, raw):
    """Run one hook. Returns the JSON object to print, or None. Raises only where a file of the code is not
    there or damaged, and where a typed answer would be lost without a word."""
    del _LOST[:]
    _AT.clear()
    out, inp = None, {}
    try:
        fn = HANDLERS.get(name)
        if fn is None:
            return None
        from . import leave
        if leave.part_home():
            return _part_home(name, raw)
        out = _away(name, raw)
        if out:
            return out
        why = no_person_in_it()
        if why is not None:                     # P201: nothing into the context, nothing kept; the log line stays
            log(name, None, f"no person in this session ({why}): nothing said, nothing kept")
            if name == "session-start":         # P256: but the home's launcher copy is refreshed as at a person's start
                _refresh_copy(None, store.config(), None)
            return None
        bad = None
        try:
            got = json.loads(raw if raw or name in UNREAD else "{}")
            if not isinstance(got, dict):
                bad = "error not a JSON object", "it is not a JSON object"
        except (ValueError, RecursionError) as e:
            bad = f"error {type(e).__name__}", "it is not JSON" if raw else "it is empty"
        if bad:
            out = not_read(name, *bad)
        else:
            inp = got
            out = fn(inp, store.config())
    except Exception as e:  # noqa: BLE001 - INV6
        try:
            log(name, None, f"error {type(e).__name__}")
        except Exception:  # noqa: BLE001
            pass
        if to_say(e, name, raw):                          # P396: cli.main says which file is not there
            raise
    if name == "session-start" and _LOST:                 # P279
        try:
            out = _with_log_lost(out, inp.get("session_id"))
        except Exception:  # noqa: BLE001 - INV6: what the hook gives goes on without the line
            pass
    return out if isinstance(out, dict) else None
# P417: the last line of hooks.py.
