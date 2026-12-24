"""Pit Board lane identity (plan G3): one key per lane across restarts, compactions and resumes.

Standard library only.
"""
import json
import os
import re
import sys
from datetime import datetime, timezone

from . import contract, store

# G3.2 step 1: check C3 (docs/CONTRACTS.md) confirmed that SessionStart's session_title
# is only ever the /rename or --name name; a never-named session has none, headless or
# interactive. A --name session can lack the transcript record at its first SessionStart,
# so session_title comes first. Set False to fall back to the transcript alone.
SESSION_TITLE_IS_RENAME = True

TITLE_MARK = b'"custom-title"'
CHUNK = 1 << 20


class NoLane(Exception):
    """G3.7 step 4: the caller exits with code 3 and prints the message."""

    exit_code = 3


def map_path():
    return os.path.join(store.home(), "lanes.json")


def map_lock_path():
    return os.path.join(store.home(), "lanes.json.lock")


# ---------------------------------------------------------------- G3.1

KEY_MAX = 64


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _from_name(name):
    """The key a name gives, "" where it gives none: G3.1's form, from the start of the kept name (P358), so that a long
    name gives one key whole and as it is kept. A long name with no letter a to z and no digit in that start gives
    `name-` and the eight characters of the cut's mark, which is made from the whole name. A name that fits has no such
    mark of its own: one that only ends like it is shorter than a cut name, and keeps the key it had."""
    kept = contract.kept_name(name or "")
    start = contract.name_start(kept)
    return _slug(start)[:KEY_MAX].rstrip("-") or (
        "name-" + kept[-8:] if start != kept and len(kept) == contract.LANE_NAME_MAX else "")


def key_of(name, session_id):
    """G3.1: lower-case, every run of other characters becomes '-', trim '-', cut to 64.
    Empty → 'session-' + the first 8 characters of the session ID."""
    k = _from_name(name)
    if k:
        return k
    short = re.sub(r"[^a-z0-9]+", "", (session_id or "").lower())[:8] or "unknown"
    return "session-" + short


def name_key(name):
    """The key a lane's name gives, or None where it gives none (no name, or a short one with no letter or digit)."""
    return _from_name(name) or None


def _twin(key, name, other):
    """P358: `other` as an event holds it, where it is another name than `name` and both give `key` only because a key
    holds the start of a name; else None. A name kept before the cut had a mark cannot be told from one that starts as
    it does: not another."""
    if len(key) < KEY_MAX - 1 or not isinstance(other, str) or name_key(other) != key:
        return None
    a, b = contract.logged_name(name or ""), contract.logged_name(other)
    sa, sb = contract.name_start(a), contract.name_start(b)
    if sa == a and sb == b:
        same = _slug(a) == _slug(b)
    elif sa != a and sb != b:
        same = a[len(sa):] == b[len(sb):]
    else:
        same = a.startswith(sb) if sb != b else b.startswith(sa)
    return None if same else b


def other_names(key, name, session_id, asks):
    """P358: the other names that give this lane too, by the start they share with `name`: those of the lane's asks that
    wait, asked by another session, and those of the other sessions the map gives it. Said, since their asks and this
    session's stand in one list."""
    if len(key) < KEY_MAX - 1:
        return []
    names = [a.get("lane_name") for a in asks if a.get("status") in OPEN and a.get("session_id") != session_id]
    try:
        names += [r.get("lane_name") for s, r in read_map().items()
                  if s != session_id and isinstance(r, dict) and r.get("lane") == key and not r.get("ended")]
    except MapUnread:                                      # said by whoever needs the map; the asks' names stand
        pass
    out = []
    for n in names:
        n = _twin(key, name, n)
        if n and not any(_twin(key, o, n) is None for o in out):
            out.append(n)
    return out


def recorded(key, session_id):
    """P299: whether this session recorded anything in the lane's log. None when that cannot be told (a log that could
    not be read whole): the caller then moves nothing."""
    try:
        if not store.log_there(key):
            return False
        events, bad = store.read_log(key)
    except (store.Unread, OSError, ValueError):
        return None
    if any(isinstance(e, dict) and e.get("session_id") == session_id for e in events):
        return True
    return None if bad else False


def also(key, name, session_id, cfg=None):
    """P299: for a session that recorded under its key and whose name now gives another lane that has a log: (that
    key, its open count; None when it could not be read); else None. Its own asks stay on its board."""
    other = name_key(name)
    if not other or other == key or not recorded(key, session_id):
        return None
    try:
        if not store.log_there(other):
            return None
        st = store.read_state(other, cfg, lock_timeout=store.LOCK_WAIT_HOOK)
        return other, sum(1 for a in st["asks"] if a.get("status") == "open")
    except Exception:  # noqa: BLE001 (a read that fails is said as that, never as nothing)
        return other, None


def of_its_name(key, name, cfg=None):
    """P299 (G10.2), for the status line of a session the map holds: (the other lane its name gives, that lane's state:
    no asks where it has no log, None where it could not be read), or None where the name gives no other lane. Read
    without a write and without that lane's lock."""
    other = name_key(name)
    if not other or other == key:
        return None
    try:
        st = store.peek_state(other, cfg) if store.log_there(other) else {"asks": []}
        return other, dict(st, asks=[a for a in st["asks"] if a.get("status") == "open"])     # P354: with its damage
    except Exception:  # noqa: BLE001 (a read that fails is said as that, never as nothing)
        return other, None


def elsewhere(key, name, cfg=None):
    """P297's floor: where nothing is recorded under this key and the lane's name gives another key whose log is
    there, (that key, its open count; None when its asks could not be read); else None. A session keyed at first
    sight from a temporary name (a branched session, or one moved to another login) keeps that key after a rename
    (G3.4), so its board would else say nothing waits while the lane of its name holds open asks."""
    other = key_of(name, "") if name else ""
    if not other or other == key or other.startswith("session-"):
        return None
    try:
        if os.path.lexists(store.log_path(key)) or not os.path.isfile(store.log_path(other)):
            return None
    except (OSError, ValueError):
        return None
    try:
        st = store.read_state(other, cfg, lock_timeout=store.LOCK_WAIT_HOOK)
        return other, sum(1 for a in st["asks"] if a.get("status") == "open")
    except Exception:  # noqa: BLE001 (a read that fails is said as that, never as nothing)
        return other, None


# ---------------------------------------------------------------- G3.2

def title_from_transcript(path):
    """G3.2 step 2: the newest custom-title record's customTitle, read from the end of the file."""
    if not path:
        return None
    try:
        f = open(path, "rb")
    except OSError:
        return None
    with f:
        f.seek(0, os.SEEK_END)
        pos = f.tell()
        tail = b""
        while pos > 0:
            step = min(CHUNK, pos)
            pos -= step
            f.seek(pos)
            buf = f.read(step) + tail
            lines = buf.split(b"\n")
            tail = lines[0] if pos > 0 else b""  # a line cut by the chunk edge waits for the next chunk
            for raw in reversed(lines[1:] if pos > 0 else lines):
                if TITLE_MARK not in raw:
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(rec, dict) and rec.get("type") == "custom-title":
                    t = rec.get("customTitle")
                    if isinstance(t, str) and t.strip():
                        return t.strip()
    return None


def lane_name(session_title=None, transcript_path=None):
    """G3.2: the lane's name, or None (the key then falls back to session-<8>)."""
    if SESSION_TITLE_IS_RENAME and isinstance(session_title, str) and session_title.strip():
        return session_title.strip()
    return title_from_transcript(transcript_path)


# ---------------------------------------------------------------- G3.3 to G3.5

class MapUnread(Exception):
    """P103: the lane map is there and could not be read. Never an empty map: a write over it would lose every
    session's row, and a session's key is promised never to change. `why` is the reason alone (P66)."""

    def __init__(self, why, path):
        super().__init__(f"the lane map could not be read ({why}): {_short(path)}")
        self.why = why


class MapNotSaved(OSError):
    """P287: the lane map could not be written (any OSError of the write: refused, disk full). `row` is the session's
    row as this call would have written it, so its lane is known and a hook goes on with it; `had_row`: the map
    already held the session's row, so only what this call changed in it (last seen, a new name) is lost."""

    def __init__(self, cause, row, had_row):
        super().__init__(f"the lane map could not be saved ({type(cause).__name__}): {_short(map_path())}")
        self.cause, self.row, self.had_row = cause, row, had_row


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def read_map():
    """The lane map; {} when the file is not there. P103: MapUnread when it is there and is not a JSON object that
    can be read. Whoever would write the map reads it first, so an unread map is never written over. P66: a read
    that fails is made once more before that is said."""
    path = map_path()
    try:
        m = store.twice(lambda: _load(path), (ValueError,))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise MapUnread("not JSON" if isinstance(e, ValueError) else type(e).__name__, path)
    if not isinstance(m, dict):
        raise MapUnread("not an object", path)
    return m


def _short(path):
    from . import leave
    return leave._short(path)


def may_move(row, title):
    """P299: whether a hook has to ask if this session's lane is still its name's. `title`: the name in the hook's own
    input, which a person gave; without it the row's lane_name, which the status line keeps and Claude Code may have
    made up (G3.2), so the transcript is then read for a name a person gave. What was settled once for a name ("stays")
    is not asked again at every prompt."""
    name = title if isinstance(title, str) and title.strip() else None
    want = name_key(name or row.get("lane_name"))
    if not want or want == row["lane"]:
        return False
    stays = row.get("stays") if isinstance(row.get("stays"), dict) else {}
    if stays.get("key") != want:
        return True
    return name is not None and stays.get("why") == "no name given"


def _move(m, session_id, row, name):
    """P299 (G3.4): a session whose key came from a name it no longer has, and that recorded nothing under that key,
    takes its present name's key. One that recorded there keeps it. A log that could not be read moves nothing and
    settles nothing. The agent was told the first key, so its reminder is owed again. Where other running sessions
    recorded under the new key, their number is kept for the board to say once (shared)."""
    want = name_key(name)
    if not want or want == row["lane"]:
        return
    had = recorded(row["lane"], session_id)
    if had is None:
        return
    if had:
        row["stays"] = {"key": want, "why": "recorded", "name": name}      # P442: follow.py takes it there
        return
    row["lane"] = want
    row["reminded"] = False
    row.pop("stays", None)
    n = _sharing(m, session_id, want, name)
    if n:
        row["shared"] = n


def moved(session_id, old, new, lock_timeout=store.LOCK_WAIT_HOOK):
    """P442: the session's row goes to its name's lane, once its asks are there. A row changed meanwhile stays."""
    with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
        m = read_map()
        row = m.get(session_id)
        if isinstance(row, dict) and row.get("lane") == old:
            row["lane"], row["reminded"] = new, False
            row.pop("stays", None)
            store.write_json_atomic(map_path(), m)


def _sharing(m, session_id, key, name):
    """How many other running sessions of this name recorded under the key (P358: other_names says those of another
    name). Running by Claude Code's own list where it can be read
    (Linux); elsewhere a session whose end was not seen and that was seen in the last hour."""
    others = {s: r for s, r in m.items() if s != session_id and isinstance(r, dict) and r.get("lane") == key
              and not r.get("ended")}
    others = {s: r for s, r in others.items() if not _twin(key, name, r.get("lane_name")) and recorded(key, s)}
    if not others:
        return 0
    try:
        return len(running(os.path.join(_config_dir(), "sessions"), set(others)))
    except _Unread:
        now, n = datetime.now(timezone.utc), 0
        for r in others.values():
            try:
                n += (now - contract.parse_ts(r.get("last_seen"))).total_seconds() < FLOOR_SECONDS
            except ValueError:
                pass
        return n


def mended(session_id, row, lock_timeout=store.LOCK_WAIT_HOOK):
    """P358: the session's row with its name as it is kept. An older version kept a long name whole, which no event
    takes: the first hook that meets it writes the row anew. Where the map cannot be written now, this hook goes on
    with the kept name all the same, and the next one writes it."""
    kept = contract.kept_name(row.get("lane_name"))
    if kept == row.get("lane_name"):
        return row
    try:
        return resolve(session_id, None, lock_timeout=lock_timeout)
    except (OSError, store.LaneBusy, MapUnread):
        return dict(row, lane_name=kept)


def shared_once(session_id, lock_timeout=store.LOCK_WAIT_HOOK):
    """P299: the number _move kept for the board, taken out of the row: said once. Where the map cannot be written the
    number stays and is said again: twice may happen, never is a fault."""
    row = read_map().get(session_id)
    n = row.get("shared") if isinstance(row, dict) else None
    if not isinstance(n, int) or n < 1:
        return 0
    try:
        with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
            m = read_map()
            if isinstance(m.get(session_id), dict):
                m[session_id].pop("shared", None)
                store.write_json_atomic(map_path(), m)
    except (OSError, store.LaneBusy, MapUnread):
        pass
    return n


def first_told(session_id, what, lock_timeout=store.LOCK_WAIT_HOOK):
    """P279: whether the session was not told `what` yet; its row holds from now on that it was. Where the map cannot
    be read or written it counts as not told: twice may happen, never may not."""
    try:
        with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
            m = read_map()
            row = m.get(session_id)
            if isinstance(row, dict):
                if row.get(what):
                    return False
                row[what] = True
                store.write_json_atomic(map_path(), m)
    except (OSError, store.LaneBusy, MapUnread):
        pass
    return True


def settle_unnamed(session_id, name, lock_timeout=store.LOCK_WAIT_HOOK):
    """P299: the transcript holds no name a person gave: the row's name is Claude Code's own, and the transcript is not
    read again for it. A map that cannot be written now is asked again at the next prompt."""
    try:
        with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
            m = read_map()
            if isinstance(m.get(session_id), dict):
                m[session_id]["stays"] = {"key": name_key(name), "why": "no name given"}
                store.write_json_atomic(map_path(), m)
    except (OSError, store.LaneBusy, MapUnread):
        pass


def resolve(session_id, name=None, lock_timeout=store.LOCK_WAIT_COMMAND, reminded=None, given=True):
    """G3.4/G3.5: the lane key for a session. First sight computes and stores the key;
    after that the key changes only as P299 says (_move), and only for a name a person gave: `given` is False for the
    status line's name, which updates lane_name only.
    Returns the map row {"lane", "lane_name", "first_seen", "last_seen", "reminded"}.
    P35: `reminded` says whether the session's model was given the reminder. reminded=True (session-start, or the
    prompt hook once it gave it) sets it; a row made at first sight by anything else holds False, which the first
    prompt hook reads; a row an older version wrote has no mark, and its session-start did run.
    P80: a session seen again loses the "ended" mark its end wrote; a row records the config folder it was seen
    under only when CLAUDE_CONFIG_DIR names one other than the default. At a first sight, the rows of sessions that
    have ended are taken out (sweep) before the map is written."""
    if not session_id:
        raise ValueError("session_id is required")
    store.ensure_home()
    now = contract.now_ts()
    mark = _config_mark()
    lock = store.LaneLock(None, timeout=lock_timeout, path=map_lock_path())
    try:
        lock.__enter__()
    except OSError as e:          # P287: the map's lock cannot be made or opened (a home that cannot be written):
        row, first = _seen(read_map(), session_id, name, reminded, now, mark, given)  # the lane, from the map as read
        raise MapNotSaved(e, dict(row), not first) from e
    try:
        m = read_map()
        row, first = _seen(m, session_id, name, reminded, now, mark, given)
        if first:
            sweep(m)                                      # before the new row is in the map: never judged
        m[session_id] = row
        try:
            store.write_json_atomic(map_path(), m)
        except OSError as e:                              # P287: the lane is known; the caller goes on with it
            raise MapNotSaved(e, dict(row), not first) from e
    finally:
        lock.__exit__(None, None, None)
    return dict(row)


def lane_of(m, session_id, name=None):
    """G3.4, read only: (the session's own row in the map `m`, or None where it holds none that names a lane; the lane
    key: that row's, else the one a first sight gives from the name). P346: the session-start hook (through resolve)
    and the status line both ask this, so they never differ."""
    row = m.get(session_id)
    if isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", ""))):
        return row, row["lane"]
    return None, key_of(name, session_id)


def not_yet_recorded(m, session_id, name):
    """P346: for the status line of a session the map `m` does not hold yet: the key the session's start is about to
    record, or None where nothing may be shown for it: no name, a name whose lane this computer does not know, or a
    name that fits more than one lane (another lane has a session of that name: one renamed after it recorded, P299).
    store.Unread where the lane's log could not be looked up. Writes nothing."""
    if not name_key(name):
        return None
    key = lane_of(m, session_id, name)[1]
    rows = [r for r in m.values() if isinstance(r, dict)]
    if any(r.get("lane") != key and isinstance(r.get("lane_name"), str) and name_key(r["lane_name"]) == key
           for r in rows):
        return None
    return key if any(r.get("lane") == key for r in rows) or store.log_there(key) else None


def _seen(m, session_id, name, reminded, now, mark, given=True):
    """(the session's row as resolve writes it, whether this is its first sight). The map's own row is changed in
    place; a first sight's row is new."""
    row, key = lane_of(m, session_id, name)
    first, name = row is None, contract.kept_name(name)
    if not first:
        row["last_seen"] = now
        row["lane_name"] = contract.kept_name(row.get("lane_name"))          # P358: one from before is mended here
        if name:
            row["lane_name"] = name
            if given:
                _move(m, session_id, row, name)
        if reminded:
            row["reminded"] = True
        row.pop("ended", None)
        if mark:
            row["claude_config"] = mark
        else:
            row.pop("claude_config", None)
    else:
        row = {"lane": key, "lane_name": name, "first_seen": now, "last_seen": now,
               "reminded": bool(reminded)}
        if mark:
            row["claude_config"] = mark
    return row, first


# ---------------------------------------------------------------- P80: an ended session's row does not stay

FLOOR_SECONDS = 3600            # a row seen in the last hour is never judged by Claude Code's list
OPEN = ("open", "answered")     # an answered ask the agent has not yet marked done still waits
_PID_FILE = re.compile(r"([0-9]{1,10})\.json")
_KEY_FILE = re.compile(r"([0-9]{1,10})\.[0-9a-f]{64}\.key")   # C19: a key beside each session's file; never opened
_DIGITS = re.compile(r"[0-9]+")


class _Unread(Exception):
    """P80: Claude Code's list of running sessions could not be read whole, or is not of a recorded form."""


def _default_config():
    return os.path.join(os.path.expanduser("~"), ".claude")


def _config_dir():
    """The Claude Code config folder this process runs under: CLAUDE_CONFIG_DIR, else ~/.claude."""
    d = os.environ.get("CLAUDE_CONFIG_DIR")
    return os.path.abspath(os.path.expanduser(d)) if d else _default_config()


def _config_mark():
    """What a row records of its config folder: the folder CLAUDE_CONFIG_DIR names, when it is not the default."""
    d = _config_dir()
    return None if d == _default_config() else d


def _proc_start(pid):
    """Linux: field 22 of /proc/<pid>/stat, the process's start in clock ticks after boot, as text (what C19 found
    in procStart). None when no process has the number. Any other failure is raised."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return None
    return raw.rsplit(b")", 1)[1].split()[19].decode("ascii")


def running(folder, wanted):
    """P80 (contract C19): which of the session ids in `wanted` Claude Code's list in `folder` says are running: a
    file names the id with a process that is alive and started at the time the file says. _Unread unless the list
    was read whole, every file in it is of the recorded form (`<pid>.json`, a JSON object whose `sessionId` is text,
    whose `pid` is that number and whose `procStart` is digits; beside it `<pid>.<64 hex>.key`, a key, passed over
    by its name and never opened) and the process table answered, and no such key is alone (no `<pid>.json`) while
    its process lives: that session may run and not be listed. Only those three fields are read; nothing of a
    file is printed or logged. The one form recorded is Linux's."""
    if not sys.platform.startswith("linux"):
        raise _Unread("no form recorded for this platform")
    if not os.path.isdir("/proc/self"):
        raise _Unread("no process table")
    try:
        names = os.listdir(folder)
    except OSError as e:
        raise _Unread(type(e).__name__)
    files, keyed = [], []
    for n in names:
        key = _KEY_FILE.fullmatch(n)
        if key:
            keyed.append(int(key.group(1)))
            continue
        got = _PID_FILE.fullmatch(n)
        p = os.path.join(folder, n)
        if not got or os.path.islink(p):
            raise _Unread("a file not of the recorded form")
        try:
            with open(p, encoding="utf-8") as f:
                obj = json.load(f)
        except (OSError, ValueError) as e:
            raise _Unread(type(e).__name__)
        sid, pid, start = (obj.get(k) for k in ("sessionId", "pid", "procStart")) if isinstance(obj, dict) else (
            None, None, None)
        if not (isinstance(sid, str) and sid and type(pid) is int and pid == int(got.group(1))
                and isinstance(start, str) and _DIGITS.fullmatch(start)):
            raise _Unread("a file not of the recorded form")
        files.append((sid, pid, start))
    out, listed = set(), {pid for _, pid, _ in files}
    try:
        for sid, pid, start in files:
            if sid in wanted and _proc_start(pid) == start:
                out.add(sid)
        if any(_proc_start(pid) is not None for pid in keyed if pid not in listed):
            raise _Unread("a key with no session file, of a process that lives")
    except (OSError, IndexError, UnicodeDecodeError) as e:
        raise _Unread(type(e).__name__)
    return out


def sweep(m):
    """P80 (G3.3): take out of the map `m` (held under its lock) the rows of sessions that have ended. resolve runs it
    at a first sight, before the new session's row is in the map. Ended has three answers and only yes takes anything out. Yes: the row holds the "ended" mark its
    session's end wrote (A), or Claude Code's list, read whole, names no running process for it (B). B judges only a
    row seen more than FLOOR_SECONDS ago under this process's config folder. A row holding lines owed to its agent
    (untold) is never judged. Returns how many rows went."""
    now = datetime.now(timezone.utc)
    here = _config_dir()
    marked, asked = [], []
    for sid, row in m.items():
        if not isinstance(row, dict) or not contract.LANE_KEY.match(str(row.get("lane", ""))):
            continue
        if row.get("untold"):
            continue
        if row.get("ended"):
            marked.append(sid)
            continue
        try:
            age = (now - contract.parse_ts(row.get("last_seen"))).total_seconds()
        except ValueError:
            continue
        if age >= FLOOR_SECONDS and (row.get("claude_config") or _default_config()) == here:
            asked.append(sid)
    ended = list(marked)
    if asked:
        try:
            alive = running(os.path.join(here, "sessions"), set(asked))
            ended += [sid for sid in asked if sid not in alive]
        except _Unread:
            pass
    return sum(1 for sid in ended if _take_out(m, sid))


def _no_open_ask(key):
    """True only when the lane's log was read whole and holds no open ask. Unread is the caller's."""
    events, bad = store.read_log(key)
    if bad:
        return False
    asks, stats = contract.fold(events)
    if stats.get("invalid") or stats.get("skipped"):
        return False
    return not any(isinstance(a, dict) and a.get("status") in OPEN for a in asks.values())


def _take_out(m, sid):
    """An ended session's row goes unless its lane holds an open ask. A lane with a log keeps its files; a lane with
    none loses its lock and state files with the row, unless another row names it (as P31). Nothing goes when a read
    fails or the lane is in use. No lane log is touched."""
    key = m[sid]["lane"]
    try:
        if store.log_there(key):
            if not _no_open_ask(key):
                return False
            del m[sid]
            return True
        last = False
        with store.LaneLock(key, timeout=0):
            if store.log_there(key):
                return False
            del m[sid]
            if not any(isinstance(r, dict) and r.get("lane") == key for r in m.values()):
                _lane_files_out(key)
                last = True
        if last:
            _lock_file_out(key)                       # P223: on Windows, once the lock is let go; one that stays is
                                                      # a program's that waits for the lane
        return True
    except (store.Unread, store.LaneBusy, OSError):
        return False


def _lane_files_out(key):
    """The lane's state files, inside the lane's lock. Off Windows its lock file goes too, while it is held (P31: a
    program waiting for the lock then finds the file at the path is another and locks that one). Windows cannot remove
    a file that is open: there the lock file goes once the lock is let go (_lock_file_out, P223)."""
    out = 0
    for p in (store.state_path(key), store.activity_path(key), store.told_path(key), store.seen_path(key)) + (
            () if store.IS_WINDOWS else (store.lock_path(key),)):
        try:
            os.unlink(p)
            out += 1
        except OSError:
            pass
    return out


def _lock_file_out(key):
    """P223: on Windows, the lane's lock file after the lock is let go. Windows removes a file only when no program has
    it open, so a program that opened it to wait for the lane keeps it there (the removal fails, the file stays), and
    no two programs ever hold two files of one lane. (1, "") when it went; (0, "") when it was not there or off
    Windows (it went while held); (0, the words for the log) when it stays."""
    if not store.IS_WINDOWS:
        return 0, ""
    try:
        os.unlink(store.lock_path(key))
        return 1, ""
    except FileNotFoundError:
        return 0, ""
    except OSError as e:
        return 0, f"; the lock file stays ({type(e).__name__}: another program may have it open)"


def untold(session_id, add=None, told=None, lock_timeout=store.LOCK_WAIT_HOOK):
    """P98: what a session's agent has still to be told with its next message: the lines of an answer the prompt hook
    recorded while it showed the person the board in place of a model turn. `add` puts lines into the session's row,
    `told` takes those lines out. KeyError when the map holds no row for the session: nothing is kept then."""
    with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
        m = read_map()
        row = m.get(session_id)
        if not isinstance(row, dict):
            raise KeyError(session_id)
        have = row.get("untold") if isinstance(row.get("untold"), list) else []
        have = [t for t in have if isinstance(t, str) and t not in (told or [])] + list(add or [])
        if have:
            row["untold"] = have
        else:
            row.pop("untold", None)
        store.write_json_atomic(map_path(), m)


def leave_nothing(session_id, lock_timeout=store.LOCK_WAIT_HOOK):
    """P31 (G3.3): at its end a session that recorded nothing leaves nothing of its own. Returns (key, words for the
    hook log), or (None, None) when the map holds no row for the session: nothing is written then, not even the home.
    Whether the session's lane has a log has three answers. There: the lane keeps all it has, as before. Could not be
    read: nothing goes. Not there: the row goes out of the map, and the lane's lock file and its two state files with
    it unless another session's row names the lane. The lane's lock is held while that is done, taken in one try: a
    lane in use just then keeps everything. MapUnread and LaneBusy (the map's lock) are the caller's to say."""
    if not os.path.lexists(map_path()):
        return None, None
    with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
        m = read_map()
        row = m.get(session_id)
        if not (isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", "")))):
            return None, None
        key = row["lane"]
        try:
            if not store.log_there(key):
                out = None
                with store.LaneLock(key, timeout=0):
                    if not store.log_there(key):         # else recorded while this waited for the map
                        del m[session_id]
                        _save_at_end(m, row)
                        if any(isinstance(r, dict) and r.get("lane") == key for r in m.values()):
                            return key, "no ask recorded: row out, the lane's files stay (another session's too)"
                        out = _lane_files_out(key)
                if out is not None:                      # P223: on Windows the lock file once the lock is let go
                    n, stays = _lock_file_out(key)
                    return key, f"no ask recorded: row out, {out + n} file(s) out{stays}"
            row["ended"] = contract.now_ts()              # P80 (A): the next first sight judges it by its asks
            _save_at_end(m, row)
            return key, "lane kept (it has a log)"
        except store.Unread as e:
            return key, f"nothing taken out: the {e.what} could not be read ({e.why})"
        except store.LaneBusy:
            return key, "nothing taken out: the lane is in use"
        except MapNotSaved as e:                          # P227: an OSError too, so before the lock's own words
            return key, f"nothing taken out: the lane map could not be saved ({type(e.cause).__name__})"
        except OSError as e:
            return key, f"nothing taken out: the lane's lock could not be opened ({type(e).__name__})"


def _save_at_end(m, row):
    """P227: the map's write at a session's end. Its error is said as the map's, never as the lane's lock."""
    try:
        store.write_json_atomic(map_path(), m)
    except OSError as e:
        raise MapNotSaved(e, dict(row), True) from e


# ---------------------------------------------------------------- G3.7

def which():
    """P24: the stop of a command with no lane. It says how many lanes this computer has and names none: their keys
    are made from other sessions' names and folders, and this line lands in the transcript of whichever agent ran the
    command. The next step leads the agent to its own key, from where it was told it. Short lines: none is cut.
    P66: a lanes folder that could not be read is said as that, never as "no lane yet"."""
    try:
        n = len(store.lane_keys())
    except store.Unread as e:
        return (f"pitboard: which lane? Pass --lane KEY. The lanes folder could not be read ({e.why}):\n"
                f"  {_short(e.path)}\n"
                'Your own key: this session\'s first Pit Board line says it (you are lane "..." (key ...)),\n'
                "and the session start set it as PITBOARD_LANE.")
    from . import leave
    has = f"{n} lane{'' if n == 1 else 's'}" if n else "no lane yet"
    return (f"pitboard: which lane? Pass --lane KEY. This computer has {has}.\n"
            'Your own key: this session\'s first Pit Board line says it (you are lane "..." (key ...)),\n'
            f"and the session start set it as PITBOARD_LANE. `{leave.typed('lanes')}` names them all: the "
            "person's to ask.")


def known(key):
    """P337: whether this computer has the lane: a log, or a session in the lane map that has the key. store.Unread or
    MapUnread where that could not be looked up, never False."""
    return store.log_there(key) or any(isinstance(row, dict) and row.get("lane") == key
                                       for row in read_map().values())


def find(flag=None, environ=None):
    """G3.7: --lane, then the map's row for CLAUDE_CODE_SESSION_ID, then PITBOARD_LANE; else NoLane. P299: the variable
    is set at the session's start and cannot follow a later move, so it counts only where the map has no row."""
    env = os.environ if environ is None else environ
    if flag:
        return _a_key(flag)
    sid = env.get("CLAUDE_CODE_SESSION_ID")
    if sid:
        try:
            row = read_map().get(sid)
        except MapUnread as e:                            # P103: said in the command's own line; short lines
            raise NoLane(f"pitboard: {e}\nThe file is left as it is, so this session's lane is not known.\n"
                         + which()) from e
        if isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", ""))):
            return row["lane"]
    if env.get("PITBOARD_LANE"):
        return _a_key(env["PITBOARD_LANE"])
    raise NoLane(which())


def _a_key(value):
    if not contract.LANE_KEY.match(value):
        raise NoLane(f"pitboard: not a lane key: {value}")
    return value
# P417: the last line of lane.py.
