"""Pit Board lane identity (plan G3): one key per lane across restarts, compactions and resumes.

Standard library only.
"""
import json
import os
import re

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

def key_of(name, session_id):
    """G3.1: lower-case, every run of other characters becomes '-', trim '-', cut to 64.
    Empty → 'session-' + the first 8 characters of the session ID."""
    k = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:64].rstrip("-")
    if k:
        return k
    short = re.sub(r"[^a-z0-9]+", "", (session_id or "").lower())[:8] or "unknown"
    return "session-" + short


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


def resolve(session_id, name=None, lock_timeout=store.LOCK_WAIT_COMMAND, reminded=None):
    """G3.4/G3.5: the lane key for a session. First sight computes and stores the key;
    after that the key never changes and a new name updates lane_name only.
    Returns the map row {"lane", "lane_name", "first_seen", "last_seen", "reminded"}.
    P35: `reminded` says whether the session's model was given the reminder. reminded=True (session-start, or the
    prompt hook once it gave it) sets it; a row made at first sight by anything else holds False, which the first
    prompt hook reads; a row an older version wrote has no mark, and its session-start did run."""
    if not session_id:
        raise ValueError("session_id is required")
    store.ensure_home()
    now = contract.now_ts()
    with store.LaneLock(None, timeout=lock_timeout, path=map_lock_path()):
        m = read_map()
        row = m.get(session_id)
        if isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", ""))):
            row["last_seen"] = now
            if name:
                row["lane_name"] = name
            if reminded:
                row["reminded"] = True
        else:
            row = {"lane": key_of(name, session_id), "lane_name": name, "first_seen": now, "last_seen": now,
                   "reminded": bool(reminded)}
        m[session_id] = row
        store.write_json_atomic(map_path(), m)
    return dict(row)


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
    has = f"{n} lane{'' if n == 1 else 's'}" if n else "no lane yet"
    return (f"pitboard: which lane? Pass --lane KEY. This computer has {has}.\n"
            'Your own key: this session\'s first Pit Board line says it (you are lane "..." (key ...)),\n'
            "and the session start set it as PITBOARD_LANE. `pitboard lanes` names them all: the person's to ask.")


def find(flag=None, environ=None):
    """G3.7: --lane, then PITBOARD_LANE, then CLAUDE_CODE_SESSION_ID in lanes.json; else NoLane."""
    env = os.environ if environ is None else environ
    for value in (flag, env.get("PITBOARD_LANE")):
        if value:
            if not contract.LANE_KEY.match(value):
                raise NoLane(f"pitboard: not a lane key: {value}")
            return value
    sid = env.get("CLAUDE_CODE_SESSION_ID")
    if sid:
        try:
            row = read_map().get(sid)
        except MapUnread as e:                            # P103: said in the command's own line; short lines
            raise NoLane(f"pitboard: {e}\nThe file is left as it is, so this session's lane is not known.\n"
                         + which()) from e
        if isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", ""))):
            return row["lane"]
    raise NoLane(which())
