"""Pit Board store (plan G2): files, locks, the state cache, and config.

Lane logs are append-only (INV1) and the only truth (INV2); the state cache
is rebuilt from the log after every write and whenever it looks stale.
Standard library only.
"""
import errno
import json
import os
import re
import socket
import stat
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import contract, flags

IS_WINDOWS = os.name == "nt"
if IS_WINDOWS:  # pragma: no cover - exercised on Windows only
    import msvcrt
else:
    import fcntl

LOCK_WAIT_COMMAND = 3.0
LOCK_WAIT_HOOK = 1.0
BIG_LOG_BYTES = 20 * 1024 * 1024
LIVE = ("open", "answered")
READER = 5   # P75: the reader that built a cache; one without this mark (an older copy's) is rebuilt on first read
             # P127: 3 keeps max_given, lost and the count of lines that are not events; P85: 4 keeps held_for;
             # P442: 5 keeps was, the number an ask had in the lane it came from; P91: and the options

DEFAULTS = {
    "machine": None,              # filled from the host name
    "operator_name": "you",
    "display_tz": None,           # None = system local zone
    "escalate_after_hours": 24,
    "urgent_deadline_hours": 24,
    "stop_catch": True,
    "hub_url": None,
    "wake": "off",
    "reminder_max_items": 20,
    "self_update": True,
    "update_check_hours": 6,
}
ENV_OVERRIDES = {"PITBOARD_MACHINE": "machine", "PITBOARD_TZ": "display_tz"}   # P38: no hub setting until a hub exists
NUMBERS = ("escalate_after_hours", "urgent_deadline_hours", "update_check_hours")


def setting_kind(key):
    """P66: the kind a setting's value must be of, in words: by its default, and a number may have a fraction."""
    d = DEFAULTS[key]
    return ("a number" if key in NUMBERS else "true or false" if isinstance(d, bool)
            else "a whole number" if isinstance(d, int) else "text")


def setting_ok(key, value):
    """P66: a value of another kind than its setting's is not used (no version changed a setting's kind). null is
    "not set" where that is the default."""
    kind = setting_kind(key)
    if value is None:
        return DEFAULTS[key] is None
    if kind == "true or false":
        return isinstance(value, bool)
    if isinstance(value, bool):
        return False
    return isinstance(value, {"a number": (int, float), "a whole number": int, "text": str}[kind])


class Recorded(Exception):
    """P179: the events are in the lane's log, and a step after the write failed. `state` is the lane as folded in
    memory when that was done, else None."""

    def __init__(self, written, state, what, cause):
        super().__init__(f"recorded; then {what} failed: {type(cause).__name__}")
        self.written, self.state, self.what, self.cause = written, state, what, cause


class NotKnown(OSError):
    """P289: a write to a lane's log failed and the log could not be cut back to the length it had, so a part of the
    lines may be in it. Said as not known whether it was recorded, never as not recorded. An OSError, so no caller
    that does not know it takes it for a success."""

    def __init__(self, path, cause, cut):
        super().__init__(f"{type(cause).__name__}, then {type(cut).__name__} cutting it back")
        self.path, self.cause, self.cut = path, cause, cut


class LaneBusy(RuntimeError):
    """The lane lock was not free in time (exit code 7)."""


class Unread(Exception):
    """P66: a read a decision hangs on could not be made: the thing is there, or may be, and could not be read.
    Never an OSError, so no reader takes it for "not there". Its text is a whole sentence for a command's own line."""

    def __init__(self, what, path, why):
        from . import leave
        super().__init__(f"the {what} could not be read ({why}): {leave._short(path)}")
        self.what, self.path, self.why = what, path, why


AGAIN_SECONDS = 0.05


def twice(read, also=()):
    """P66: a read that fails once is made again before anything is said, so a file caught mid-write is not shown as
    could-not-read. "Not there" is an answer and is raised at once; the second failure is raised as it came."""
    try:
        return read()
    except FileNotFoundError:
        raise
    except (OSError,) + tuple(also):
        time.sleep(AGAIN_SECONDS)
        return read()


# ---------------------------------------------------------------- paths (G2.1, G2.2)

def home():
    return os.environ.get("PITBOARD_HOME") or os.path.join(os.path.expanduser("~"), ".pitboard")


def home_note():
    """P39: one line that names Pit Board's home when a setting made it another folder than ~/.pitboard; else None.
    The board and the reminder say it: asks recorded under another home are on no other board."""
    h = home()
    if os.path.abspath(h) == os.path.abspath(os.path.join(os.path.expanduser("~"), ".pitboard")):
        return None
    from . import leave
    if IS_WINDOWS or sys.platform == "win32":             # P189: in one form there, from ~ (Git Bash exports the
        h = leave._short(h)                                # variable with forward slashes)
    return f"Pit Board's home here: {leave.told(h)} (set by PITBOARD_HOME)"


def _mkdir(path):
    """P34: a folder of Pit Board's home, 700, and so is each folder made on the way down from the home, the home
    itself too (os.makedirs gives its mode to the last folder only: the home came out with the process's default
    when a folder under it was made first). A folder that is there is left as it is."""
    top, todo, p = os.path.abspath(home()), [], os.path.abspath(path)
    while not os.path.isdir(p) and (p == top or p.startswith(top + os.sep)):
        todo.append(p)
        p = os.path.dirname(p)
    if todo:
        from . import leave
        if leave.part_home():                            # P397: never made in whichever folder this runs in
            raise OSError(errno.EINVAL, "PITBOARD_HOME is not a full path", path)
    if not os.path.isdir(p):
        os.makedirs(p, exist_ok=True)                    # above the home: not Pit Board's to choose a mode for
    for d in reversed(todo):
        try:
            if os.name == "nt":                          # P329: no mode there. Python with the CVE-2024-4030 fix
                os.mkdir(d)                              # turns 700 into a protected access list, which an elevated
            else:                                        # window's folder closes to the same person's ordinary ones
                os.mkdir(d, 0o700)
        except FileExistsError:
            pass
    return path


own_dir = _mkdir                                           # for the other modules: every folder under the home


def ensure_home():
    h = _mkdir(home())
    for sub in ("lanes", "state", "logs"):
        _mkdir(os.path.join(h, sub))
    return h


def log_path(key):
    return os.path.join(home(), "lanes", key + ".jsonl")


def lock_path(key):
    return os.path.join(home(), "lanes", key + ".lock")


def state_path(key):
    return os.path.join(home(), "state", key + ".json")


def activity_path(key):
    return os.path.join(home(), "state", key + ".activity")


def told_path(key):
    return os.path.join(home(), "state", key + ".page-told")


def seen_path(key):
    """P354: the damaged lines of the lane's log the person has seen (a name every uninstall knows)."""
    return os.path.join(home(), "state", key + "-log-seen.reminded")


_TOLD = re.compile(r"told ([0-9]{1,15})\n")


def told_to(key):
    """P338: how many bytes of the lane's log its agent has been told of; None where there is no mark (a lane from
    before 0.1.7). Unread for a mark that is there and cannot be read or is not whole: never 0 and never the end."""
    path = told_path(key)
    try:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read(64)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Unread("mark of what this lane was told", path, type(e).__name__)
    m = _TOLD.fullmatch(text)
    if not m:
        raise Unread("mark of what this lane was told", path, "not whole")
    return int(m.group(1))


def at_a_line_end(key, at):
    """P338: whether byte `at` of the lane's log is just after a line feed, so reading from it starts a line. A log
    cut back under a mark and grown past it again leaves the mark inside a line. Unread where it cannot be read."""
    path = log_path(key)
    try:
        with open(path, "rb") as f:
            f.seek(at - 1)
            return f.read(1) == b"\n"
    except OSError as e:
        raise Unread("lane's log", path, type(e).__name__)


def tell_mark(key, end):
    from . import leave                                  # P41: opened new, 600
    leave.write_atomic(told_path(key), f"told {end}\n", 0o600)


# ---------------------------------------------------------------- config (G2.10)

def clean_machine(name):
    name = re.sub(r"[^a-z0-9-]+", "-", (name or "").lower()).strip("-")
    name = re.sub(r"^-+", "", name)[:63]
    return name if contract.MACHINE.match(name or "") else "machine"


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:          # P302: a byte order mark a person's editor put first
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json_atomic(path, obj):
    from . import leave                                  # P41: one way to write a private file (opened new, 600)
    leave.write_atomic(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")), 0o600)


TMP_LEFT_SECONDS = 60
_TMP_LEFT = re.compile(r"(.+)\.[0-9]+\.tmp")


def clear_leftovers():
    """P62: a run cut between its write and its rename (Claude Code cancels a status line run still going) leaves
    `<name>.<pid>.tmp`. Nothing reads such a file; this takes away those older than a minute, in the two folders the
    status line writes (the home and state/). Only a plain file whose name is one Pit Board gives a file there, with a
    process id before `.tmp`; never a link, never a folder. A younger one may be a writer's at work: it stays (a writer
    held longer than that loses its rename, and its run prints nothing, as any failed run does)."""
    cut, gone = time.time() - TMP_LEFT_SECONDS, []
    for sub in ("", "state"):
        d = os.path.join(home(), sub) if sub else home()
        try:
            with os.scandir(d) as it:
                found = [e for e in it if e.name.endswith(".tmp")]
        except OSError:
            continue
        if not found:
            continue
        from . import leave                              # its table of Pit Board's own names; read only when needed
        for e in found:
            m = _TMP_LEFT.fullmatch(e.name)
            try:
                st = e.stat(follow_symlinks=False)
                if m and leave.OWN_NAMES[sub].fullmatch(m.group(1)) and stat.S_ISREG(st.st_mode) and st.st_mtime < cut:
                    os.unlink(e.path)
                    gone.append(e.path)
            except OSError:
                continue
    return gone


def config_fault(path=None):
    """P107: why a config file that is there cannot be used, in a word or two; None when it is read, or not there.
    config() goes on with the defaults either way (an ask is never lost to a config fault); this is what says so."""
    try:
        with open(path or os.path.join(home(), "config.json"), encoding="utf-8-sig") as f:    # P302
            d = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        return type(e).__name__
    return None if isinstance(d, dict) else "not a JSON object"


def config_wrong(path=None):
    """P66: the settings of a config file that was read whose value is of another kind than the setting's, as
    [(setting, the kind it wants)]. config() leaves each out, so its default is in use; this is what says so."""
    d = read_json(path or os.path.join(home(), "config.json"), {})
    return [(k, setting_kind(k)) for k in sorted(d) if k in DEFAULTS and not setting_ok(k, d[k])] \
        if isinstance(d, dict) else []


def config():
    cfg = dict(DEFAULTS)
    user = read_json(os.path.join(home(), "config.json"), {})
    if isinstance(user, dict):
        for k, v in user.items():
            if k in DEFAULTS and setting_ok(k, v):        # P66: a value of the wrong kind is never in use
                cfg[k] = v
    for env, key in ENV_OVERRIDES.items():
        if os.environ.get(env):
            cfg[key] = os.environ[env]
    sup = os.environ.get("PITBOARD_SELF_UPDATE")
    if sup in ("0", "1"):
        cfg["self_update"] = sup == "1"
    cfg["machine"] = clean_machine(cfg["machine"] or socket.gethostname().split(".")[0])
    return cfg


# ---------------------------------------------------------------- lock (G2.3)

class LaneLock:
    """Exclusive lock on lanes/<key>.lock; waits up to `timeout` seconds, then LaneBusy.

    `offset` (P212) is the byte that is locked on Windows, where msvcrt.locking locks a byte range from the file's
    position: the lane map's lock holds byte 0 of lanes.json.lock and the log's rotation byte 1 of the same file, so
    the two never stop each other, and every sign-in of the person meets the same byte. Byte 1 of an empty file is
    past its end, which Windows allows: "You can lock bytes that are beyond the end of the current file." (LockFile,
    https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-lockfile). Off Windows the offset does
    nothing (flock locks the whole file); there the rotation uses flock on the logs folder, never this file."""

    def __init__(self, key, timeout=LOCK_WAIT_COMMAND, path=None, offset=0):
        self.path = path or lock_path(key)
        self.timeout = timeout
        self.offset = offset
        self.fd = None

    def _at_path(self):
        """P31: the file this holds is the one at the path. A lock file goes with a session that recorded nothing;
        a program that waited for it would else hold a file no other program can find."""
        try:
            a, b = os.fstat(self.fd), os.stat(self.path)
        except OSError:
            return False
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)

    def __enter__(self):
        _mkdir(os.path.dirname(self.path))
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                if IS_WINDOWS:  # pragma: no cover
                    os.lseek(self.fd, self.offset, 0)
                    msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
                    return self
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if self._at_path():
                    return self
            except OSError:
                if time.monotonic() >= deadline:
                    os.close(self.fd)
                    self.fd = None
                    raise LaneBusy(f"lane busy: {os.path.basename(self.path)}")
                time.sleep(0.02)
                continue
            os.close(self.fd)                          # P31: taken away while this waited: lock the file at the path
            self.fd = None
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)

    def __exit__(self, *exc):
        if self.fd is not None:
            try:
                if IS_WINDOWS:  # pragma: no cover
                    os.lseek(self.fd, self.offset, 0)       # the same byte it locked: nothing is written in between
                    msvcrt.locking(self.fd, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(self.fd, fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
                self.fd = None
        return False


# ---------------------------------------------------------------- reading (G2.8)

def _open_log(path, start):
    with open(path, "rb") as f:
        f.seek(start)
        return f.read()


def read_from(key, start=0):
    """Complete lines of the log from byte `start`: (events, bad_count, end), where `end`
    is the offset just after the last complete line (a torn last line is left for later).
    P66: a log that is not there is an empty one; one that is there and cannot be read is Unread."""
    path = log_path(key)
    try:
        raw = twice(lambda: _open_log(path, start))
    except FileNotFoundError:
        return [], 0, start
    except OSError as e:
        raise Unread("lane's log", path, type(e).__name__)
    cut = raw.rfind(b"\n") + 1
    events, bad = contract.read_events(raw[:cut])
    return events, bad, start + cut


def read_log(key):
    """(events, bad_line_count). A torn last line is ignored, not counted."""
    events, bad, _ = read_from(key)
    return events, bad


def log_size(key):
    """P66: 0 for a log that is not there; Unread, never 0, for one whose size could not be read."""
    path = log_path(key)
    try:
        return twice(lambda: os.path.getsize(path))
    except FileNotFoundError:
        return 0
    except OSError as e:
        raise Unread("lane's log", path, type(e).__name__)


def log_there(key):
    """P31: whether a lane has a log, in three answers: True, False (not there), Unread (could not be read)."""
    path = log_path(key)
    try:
        twice(lambda: os.lstat(path))
        return True
    except FileNotFoundError:
        return False
    except OSError as e:
        raise Unread("lane's log", path, type(e).__name__)


def lane_keys():
    """P66: no lane for a lanes folder that is not there; Unread, never "none", for one that could not be read."""
    path = os.path.join(home(), "lanes")
    try:
        names = twice(lambda: os.listdir(path))
    except FileNotFoundError:
        return []
    except OSError as e:
        raise Unread("lanes folder", path, type(e).__name__)
    return sorted(n[:-6] for n in names if n.endswith(".jsonl"))


def big_logs():
    """G2.9: lanes whose log passed 20 MB (doctor warns)."""
    return [k for k in lane_keys() if log_size(k) > BIG_LOG_BYTES]


# ---------------------------------------------------------------- the state cache (G2.6, G2.7, G2.11)

class View:
    """What a writer's build function sees (G2.5).

    asks: uid -> state. Live asks only (open or answered) when full is False;
          every ask when full is True (and then events holds every event).
    """

    def __init__(self, asks, max_ask, events=None, full=False, doubled=None):
        self.asks, self.max_ask, self.events, self.full = asks, max_ask, events, full
        self.given = 0                    # P127: the highest number the state file knew as given
        # P75: IDs that name two asks; a full view counts them itself, a cache view takes the cache's list
        self.doubled = contract.doubled_ids(asks.values()) if full else list(doubled or [])

    def next_ask_id(self):
        return f"A{max(self.max_ask, self.given) + 1}"

    def find(self, ask_id):
        for a in self.asks.values():
            if a["ask"] == ask_id:
                return a
        return None

    def matching(self, ref):
        """P75: every ask an ID names, or the one ask a uid names."""
        return matching(self.asks.values(), ref)


def is_uid(ref):
    return isinstance(ref, str) and contract.HEX32.fullmatch(ref) is not None


def matching(asks, ref):
    key = "uid" if is_uid(ref) else "ask"
    return [a for a in asks if a[key] == ref]


def _key(ev):
    return (ev["ts"], ev["event_id"])


def _state(key, asks, stats, size, cfg, now=None, carried=None):
    live = [a for a in asks.values() if a["status"] in LIVE]
    open_rows = [a for a in live if a["status"] == "open"]
    st = {
        "v": contract.V, "lane": key, "lane_name": stats.get("lane_name") or key,
        "machine": cfg["machine"], "built_at": contract.now_ts(), "log_bytes": size,
        "open": len(open_rows),
        "oldest_open_at": min((a["asked_at"] for a in open_rows), default=None),
        "worst_flag": flags.worst(open_rows, now, escalate_after_hours=cfg["escalate_after_hours"],
                                  urgent_deadline_hours=cfg["urgent_deadline_hours"]),
        "max_ask": stats.get("max_ask", 0), "last_applied": stats.get("last_applied"),
        "reader": READER, "doubled": list(stats.get("doubled") or []),
        "stats": {k: v for k, v in stats.items()
                  if k in ("duplicate", "invalid", "skipped", "ignored", "applied", "bad")},
        "asks": live,
    }
    st["max_given"], st["lost"] = _memory(key, asks, stats, carried)
    torn = _torn(key, size) if carried is None else None
    if torn:
        st["torn"] = torn                 # such a cache is never fresh (log_bytes), so this is worked out at each read
    if (contract.damage(st) or {}).get("not_events"):
        st["hurt"] = _hurt(key, size) if carried is None else list(carried[2])
    return st


TORN_SECONDS = 60                         # a write of a line takes far less: a half line older than this is a cut one


def _torn(key, end):
    """P354: the time from which a half line at the log's end (after byte `end`) counts as damage: a write that is
    going on is never called damage. None where the log ends whole, or cannot be looked at."""
    try:
        st = os.stat(log_path(key))
        return st.st_mtime + TORN_SECONDS if st.st_size > end and _open_log(log_path(key), end).strip() else None
    except OSError:
        return None


def _hurt(key, end):
    """P354: a sum of each line of the log that is no event, sorted: which lines are damaged, by content and by count,
    so that a mark (mark_seen) holds for these and no further one. Read only for a log that holds such a line."""
    import hashlib                                       # P86: a sound log loads none of it
    try:
        raw = twice(lambda: _open_log(log_path(key), 0))
    except OSError:
        return []
    out, ids = [], set()
    for line in raw[:end].split(b"\n"):
        events, bad = contract.read_events(line + b"\n")
        ev = events[0] if events else None
        if ev is not None and (contract.is_valid(ev) or contract.fold([ev])[1]["skipped"]):
            ids.add(ev["event_id"] if isinstance(ev.get("event_id"), str) else None)
        elif bad or (ev is not None and not (isinstance(ev.get("event_id"), str) and ev["event_id"] in ids)):
            out.append(line)
    if raw[end:].strip() and (_torn(key, end) or time.time()) < time.time():
        out.append(raw[end:])                             # its sum is the same once a write has closed it
    return sorted(hashlib.sha256(line.strip()).hexdigest()[:16] for line in out)


def damage(key, state):
    """P354: contract.damage, with "seen": whether the person has said `--seen` (mark_seen) of all of it. A mark that
    is not there or cannot be read marks nothing."""
    found = contract.damage(state)
    if not found:
        return None
    mark = read_json(seen_path(key))
    mark = mark if isinstance(mark, dict) else {}
    lines, lost = (mark[k] if isinstance(mark.get(k), list) else [] for k in ("lines", "lost"))
    now = which(state)
    return dict(found, seen=not (Counter(now["lines"]) - Counter(map(str, lines)) or set(now["lost"]) - set(map(str, lost))
                                 or (found["not_events"] and not now["lines"])))


def which(state):
    """P354: the damaged lines (their sums) and the lost asks of a lane's state."""
    return {"lines": list(state.get("hurt") or []), "lost": list(state.get("lost") or [])}


def mark_seen(key, state):
    """P354: the person has seen the damage `state` holds; written whole or not at all, mode 600, never in the log."""
    write_json_atomic(seen_path(key), which(state))


def remembered(key, top):
    """P127: what the lane's state file last held: (the highest ask number given, the asks named as lost, the IDs of
    the asks it held). Nothing when there is no state file, or one that cannot be read. `top` is the highest number
    the log itself holds: a number given more than LOST_RANGE past it is a state file set by hand, and is not read
    here, so every road (the next ID, the cache carried, the state made anew) reads the same figure."""
    old = read_json(state_path(key))
    if not isinstance(old, dict):
        return 0, [], []
    given = max([v for v in (old.get("max_given"), old.get("max_ask")) if isinstance(v, int) and v > 0] or [0])
    given = given if given - top <= LOST_RANGE else 0
    lost = [x for x in old.get("lost") or [] if contract.ask_number(x)] if isinstance(old.get("lost"), list) else []
    held = ([a.get("ask") for a in old["asks"] if isinstance(a, dict) and contract.ask_number(a.get("ask"))]
            if isinstance(old.get("asks"), list) else [])
    return given, lost, held




def _memory(key, asks, stats, carried=None):
    """P127: (max_given, lost). The state file keeps the highest number ever given, so no number is given twice; and
    before it is made anew from a log, the asks the old state file knew that the log no longer holds are named, until
    the log holds them again. `carried`: (max_given, lost) of a cache still true for the log it was built from."""
    top = stats.get("max_ask", 0)
    if carried is not None:
        return max(carried[0], top), list(carried[1])
    given, lost, held = remembered(key, top)
    have = {a.get("ask") for a in asks.values()}
    lacking = set(lost) | set(held) | {f"A{n}" for n in range(top + 1, given + 1)}
    return max(given, top), sorted(lacking - have, key=contract.ask_number)


def _cache_fresh(cache, size):
    return (isinstance(cache, dict) and cache.get("v") == contract.V and cache.get("log_bytes") == size
            and isinstance(cache.get("max_ask"), int) and isinstance(cache.get("asks"), list)
            and "last_applied" in cache and cache.get("reader") == READER and isinstance(cache.get("doubled"), list))


def _fresh(key, cache):
    """_cache_fresh for the lane's log as it is now. P354: the log's size alone does not show a repair that leaves it
    as long as it was, so a cache that calls the log damaged holds only while the log is older than the cache."""
    if not _cache_fresh(cache, log_size(key)):
        return False
    damage = contract.damage(cache)
    if not damage:
        return True
    if damage["not_events"] and "hurt" not in cache:                  # an older copy's cache does not say which lines
        return False
    try:
        log = os.stat(log_path(key))
        return max(log.st_mtime_ns, log.st_ctime_ns) < os.stat(state_path(key)).st_mtime_ns
    except OSError:
        return False


class _Fold:
    """A whole-log fold that can be extended by the lines added after it (G2.11)."""

    def __init__(self, key):
        self.key = key
        self.events, self.bad, self.end = read_from(key)
        self.asks, self.stats = contract.fold(self.events)
        self.stats["bad"] = self.bad                                  # P127: lines that are no event, counted

    def catch_up(self):
        """Inside the lock: apply only lines added since the first read; refold if one sorts earlier."""
        more, bad, end = read_from(self.key, self.end)
        self.bad += bad
        self.stats["bad"] = self.bad
        self.end = end
        if not more:
            return
        self.events += more
        last = self.stats.get("last_applied")
        valid = [e for e in more if contract.is_valid(e)]
        seen = {e.get("event_id") for e in self.events[: len(self.events) - len(more)]}
        if all(e["event_id"] not in seen and (last is None or list(_key(e)) > last) for e in valid) \
                and len(valid) == len(more):
            for ev in sorted(valid, key=_key):
                self._apply(ev)
        else:
            self.asks, self.stats = contract.fold(self.events)
            self.stats["bad"] = self.bad

    def _apply(self, ev):
        k = "applied" if contract.apply_event(self.asks, ev) else "ignored"
        self.stats[k] = self.stats.get(k, 0) + 1
        self.stats["last_applied"] = list(_key(ev))
        self.stats["lane_name"] = ev["lane_name"]
        if ev["type"] == "asked":
            self.stats["max_ask"] = max(self.stats.get("max_ask", 0), contract.ask_number(ev["ask"]))
            self.stats["doubled"] = contract.doubled_ids(self.asks.values())


def rebuild_state(key, cfg=None, lock_timeout=LOCK_WAIT_COMMAND):
    """Fold the log outside the lock, then lock, catch up and write the cache (G2.11)."""
    cfg = cfg or config()
    fold = _Fold(key)
    with LaneLock(key, timeout=lock_timeout):
        fold.catch_up()
        st = _state(key, fold.asks, fold.stats, fold.end, cfg)
        _mkdir(os.path.dirname(state_path(key)))
        write_json_atomic(state_path(key), st)
    return st


def read_state(key, cfg=None, lock_timeout=LOCK_WAIT_COMMAND):
    """G2.7: the cache, rebuilt first when its log_bytes differs from the log on disk.
    If the lock is busy, fold without writing (readers never fail on a busy lane). P66: nor on a cache or a lock
    that cannot be written: the log is read and its asks are the answer. A log that cannot be read is Unread."""
    cfg = cfg or config()
    st = read_json(state_path(key))
    if _fresh(key, st):
        return st
    try:
        return rebuild_state(key, cfg, lock_timeout)
    except (LaneBusy, OSError):
        fold = _Fold(key)
        return _state(key, fold.asks, fold.stats, fold.end, cfg)


def can_read(path):
    """P313: whether a file can be read, answered by opening it for reading, never by os.access: on Windows os.access
    does not read an access list, so a lane's log whose reading was denied passed as read and the lane was answered
    from its cache. False when it is not there, as os.access said, or when it could not be opened."""
    try:
        with open(path, "rb"):
            return True
    except OSError:
        return False


def try_state(folder):
    """P274: whether state/ can be written, answered by making a file there and taking it away, never by os.access: on
    Windows that does not read an access list, so a folder that refused every new file passed as writable. (True, None);
    (False, None) when no file could be made; (True, (its name, the error's)) when it could not be taken away: it
    carries the name of a cut write (P62), so a later run takes it away as one."""
    p = os.path.join(folder, f"can-make.json.{os.getpid()}.tmp")
    try:
        os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except FileExistsError:                              # one of this process id is there already: it was made
        pass
    except OSError:
        return False, None
    try:
        os.remove(p)
    except OSError as e:
        return True, (os.path.basename(p), type(e).__name__)
    return True, None


def peek_state(key, cfg=None):
    """P82: a lane's state read without a write and without its lock: the cache when it is fresh, else the log
    folded here. For a reader that looks into lanes that are not its own."""
    cfg = cfg or config()
    st = read_json(state_path(key))
    if _fresh(key, st):
        return st
    fold = _Fold(key)
    return _state(key, fold.asks, fold.stats, fold.end, cfg)


NOTE_DAYS, NOTES_SHOWN = 14, 3               # P156: how long a note is shown, and how many under a typed pb


def notes(key, now=None):
    """P156 (G1.14): the lane's notes of the last NOTE_DAYS days, the newest last, read from its log alone: only the
    lines that can be a note are parsed. An older one stays in the log and is not shown. A note whose time is no time
    is passed over. No log, no notes; Unread for a log that is there and could not be read."""
    path = log_path(key)
    try:
        raw = twice(lambda: _open_log(path, 0))
    except FileNotFoundError:
        return []
    except OSError as e:
        raise Unread("lane's log", path, type(e).__name__)
    since = (now or datetime.now(timezone.utc)) - timedelta(days=NOTE_DAYS)
    lines = [ln for ln in raw[:raw.rfind(b"\n") + 1].split(b"\n") if b'"note"' in ln]
    found = {}
    for ev in contract.read_events(b"\n".join(lines + [b""]))[0]:
        try:
            if ev.get("type") == "note" and contract.is_valid(ev) and contract.parse_ts(ev["ts"]) >= since:
                found.setdefault(ev["event_id"], ev)
        except ValueError:
            continue
    return sorted(found.values(), key=_key)


def all_asks(key):
    """Every ask of a lane, closed ones too (history, show, export fold the log)."""
    events, _ = read_log(key)
    return contract.fold(events)[0]


LOST_RANGE = 100000                       # a number past this over the log's own is a state file set by hand: not read


# ---------------------------------------------------------------- writing (G2.3 to G2.5, G2.11)

def _write_lines(key, lines):
    """P289: the lines go into the lane's log whole or not at all (called under the lane's lock). A write may put
    down a part of what it was given and say so only by the number it returns (a disk that fills inside a line): the
    lines are one piece, written in a loop that reads each answer. On any error of a write or of fsync the log is cut
    back to the length it had and the error is raised, with the log's path; a log that cannot be cut back raises
    NotKnown. A log whose last byte is not a line feed (a half line an earlier version left) gets one first, so the
    half line never takes the new one with it. P127: returns True when it closed such a half line (the log then holds
    one more line than the writer read: the state is made from the whole log)."""
    path = log_path(key)
    fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        size = os.fstat(fd).st_size
        torn = False
        if size:
            os.lseek(fd, size - 1, os.SEEK_SET)
            torn = os.read(fd, 1) != b"\n"
        left = memoryview((b"\n" if torn else b"") + b"".join(lines))
        try:
            while left:
                n = os.write(fd, left)
                if n <= 0:                                  # never a loop that does not move
                    raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
                left = left[n:]
            os.fsync(fd)
        except OSError as e:
            try:
                os.ftruncate(fd, size)
            except OSError as cut:
                raise NotKnown(path, e, cut) from e
            if e.filename is None and e.errno:              # said with the log's path, as every other refusal
                raise OSError(e.errno, e.strerror, path) from e
            raise
    finally:
        os.close(fd)
    return torn


TIE_WINDOW = timedelta(seconds=1)
ONE_MS = timedelta(milliseconds=1)


def _no_ties(events, last_applied):
    """G2.12: this writer's events sort after the lane's newest event and after each other,
    so a `done` then `reopened` in one millisecond keep their order. A gap over 1 s is
    another machine's clock and is left alone; hub events keep their ts."""
    floor = None
    if last_applied:
        try:
            floor = contract.parse_ts(last_applied[0])
        except ValueError:
            floor = None
    for ev in events:
        if not isinstance(ev, dict) or ev.get("origin") != "lane":
            continue
        try:
            ts = contract.parse_ts(ev.get("ts"))
        except ValueError:
            continue                       # validation refuses it next
        if floor is not None and ts <= floor and floor - ts <= TIE_WINDOW:
            ts = floor + ONE_MS
            ev["ts"] = contract.ts_of(ts)
        floor = ts if floor is None or ts > floor else floor


def append(key, build, mode="refuse", lock_timeout=LOCK_WAIT_COMMAND, cfg=None, full=False):
    """Append events to a lane log under its lock (INV1).

    `build(view)` gets a View (G2.5: it takes the next short ID inside the lock) and
    returns one event or a list. Each is prepared (masked, cut in mode "cut",
    validated) before anything is written; one bad event means nothing is written.
    full=True gives build every ask and event (for reopen, inbox and duplicate checks).
    Returns (written, state)."""
    ensure_home()
    cfg = cfg or config()
    pre = None
    if full or not _fresh(key, read_json(state_path(key))):
        pre = _Fold(key)  # outside the lock (G2.11)
    with LaneLock(key, timeout=lock_timeout):
        cache = None if full else read_json(state_path(key))
        if not full and _fresh(key, cache):
            asks = {a["uid"]: dict(a) for a in cache["asks"]}
            stats = dict(cache["stats"], max_ask=cache["max_ask"], last_applied=cache["last_applied"],
                         lane_name=cache["lane_name"], doubled=cache["doubled"])
            view = View(asks, cache["max_ask"], doubled=cache["doubled"])
            carried = (max(remembered(key, cache["max_ask"])[0], cache["max_ask"]), cache.get("lost") or [],
                       cache.get("hurt") or [])
            end = cache["log_bytes"]
        else:
            if pre is None:
                pre = _Fold(key)
            pre.catch_up()
            asks, stats = pre.asks, pre.stats
            view = View(asks, stats.get("max_ask", 0), events=pre.events, full=True)
            carried = None
            end = pre.end
        view.given = remembered(key, view.max_ask)[0]   # P127: a number the state file knew is never given again
        new = build(view)
        if isinstance(new, dict):
            new = [new]
        _no_ties(new, stats.get("last_applied"))
        prepared = [contract.prepare(ev, mode=mode) for ev in new]
        lines = [contract.serialize(ev) for ev in prepared]
        if lines and not os.path.lexists(log_path(key)):     # P338: a log that begins here has told nothing yet, so
            try:                                             # no answer in it is ever taken for one from before 0.1.7
                _mkdir(os.path.dirname(told_path(key)))
                tell_mark(key, 0)
            except OSError:                                  # the ask is what matters; the lane is then read as older
                pass
        closed = bool(lines) and _write_lines(key, lines)
        state = None
        try:
            end = log_size(key)
            known = set(asks)
            last = stats.get("last_applied")
            incremental = not closed and all(
                (last is None or list(_key(ev)) > last) and (ev["type"] in ("asked", "note") or ev["uid"] in known)
                for ev in prepared)
            if incremental:
                for ev in sorted(prepared, key=_key):
                    k = "applied" if contract.apply_event(asks, ev) else "ignored"
                    stats[k] = stats.get(k, 0) + 1
                    stats["last_applied"] = list(_key(ev))
                    stats["lane_name"] = ev["lane_name"]
                    if ev["type"] == "asked":
                        stats["max_ask"] = max(stats.get("max_ask", 0), contract.ask_number(ev["ask"]))
            else:  # rare: an old timestamp, or an event for a closed ask the cache does not hold
                events, bad, end = read_from(key)
                asks, stats = contract.fold(events)
                stats["bad"], carried = bad, None
            state = _state(key, asks, stats, end, cfg, carried=carried)
            _mkdir(os.path.dirname(state_path(key)))
            write_json_atomic(state_path(key), state)
            if lines:                                    # P88: the page of every lane's open asks is written anew on
                from . import page                       # every write, still under this lane's lock (a leave that
                page.rebuild_quietly()                   # waits for the lock waits for the page too); a page that
        except Exception as e:                           # the lines are in the log: what failed after them is said
            if not lines:                                # with them, never as a bare failure (P179)
                raise
            raise Recorded(prepared, state, "writing the lane's state file" if state is not None
                           else "working out the lane's state", e) from e
    return prepared, state                               # cannot be written never fails the write
# P417: the last line of store.py.
