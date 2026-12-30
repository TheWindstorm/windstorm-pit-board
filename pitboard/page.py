"""Pit Board's page (plan G10.2, P88): every lane's open asks on this computer as one file a browser shows.

The count in the status line links to it. One file of mode 600 in Pit Board's own home, with no script and no
outside address; it shows, and answers nothing. Every value an agent or another program wrote (a title, a step, a
why, a lane's name) goes onto it only as text, and the page's own path goes into the link only encoded.
Standard library only.
"""
import os
import re
import socket
import time
from datetime import datetime, timezone

from . import contract, flags, leave, render, store, timefmt

PLACE = (leave.VIEWS, "asks.html")   # P120: the one place the page's name is said (the maintainer's ruling)
LOCK_WAIT = 0.5                  # a writer waits this long for another writer of the page, then leaves it to that one
ROUNDS = 3                       # the lanes are read once more after the page is written, at most this often
NAMES = 5                        # a write tries this many names of its own before it gives up
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_PLAIN = re.compile(r"(?:[A-Za-z]:)?[A-Za-z0-9_.~/\\-]+")        # a path in which a link has nothing to encode
_HOST = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?")

STYLE = """
body { font: 16px/1.45 system-ui, sans-serif; margin: 1.5rem auto; max-width: 60rem; padding: 0 1rem;
  color: #1c1c1c; background: #fafafa; }
h1 { font-size: 1.3rem; } h2 { font-size: 1.1rem; margin-top: 2rem; border-bottom: 2px solid #888; }
h3 { font-size: 1rem; margin: 0; }
.when, .home { color: #555; } .warn { color: #a40000; font-weight: bold; }
.ask { background: #fff; border: 1px solid #ccc; border-left: 6px solid #888; margin: 1rem 0; padding: .6rem .9rem; }
.ask.red, .ask.blinking-red { border-left-color: #c62828; } .ask.blue { border-left-color: #1565c0; }
.ask.yellow { border-left-color: #f9a825; }
.id, .flag { font-weight: bold; } .flag, .age, .stops { margin-left: .6rem; }
.title { font-size: 1.1rem; font-weight: bold; margin: .3rem 0 .5rem; overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: 9rem 1fr; gap: .2rem .8rem; margin: 0; }
dt { color: #555; } dd { margin: 0; overflow-wrap: anywhere; white-space: pre-wrap; }
ol { margin: 0; padding-left: 1.4rem; white-space: normal; } li { white-space: pre-wrap; }
@media (prefers-color-scheme: dark) { body { color: #e6e6e6; background: #161616; }
  .ask { background: #222; border-color: #444; } .when, .home, dt { color: #aaa; } .warn { color: #ff8a80; } }
"""


def path():
    return os.path.join(store.home(), *PLACE)


class NotOurs(OSError):
    """The page's place holds something Pit Board cannot show to be its own: nothing is written there. `what` says
    it, `where` is its path, and `step` the one step before `pitboard page` once more: move it somewhere else, or,
    where it could not be read (P375), what lets it be read."""

    def __init__(self, what, where, step="Move it somewhere else"):
        super().__init__(what)
        self.what, self.where, self.step = what, where, step


def ours():
    """True when the page there is one Pit Board wrote: its folder is a folder, not a link, and the file is a plain
    file that begins with the page's own first line."""
    p = path()
    return not leave._linked(os.path.dirname(p)) and leave.page_file(p)       # P326: a junction too


class _Turn:
    """One writer of the page at a time: a lock on the folder itself, so no lock file ever lies among the pages.
    Waits up to `wait` seconds, then store.LaneBusy. Where a folder cannot be locked (no fcntl), no turn is kept."""

    def __init__(self, folder, wait):
        self.folder, self.wait, self.fd = folder, wait, None

    def __enter__(self):
        if leave.fcntl is None:  # pragma: no cover
            return self
        self.fd = os.open(self.folder, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
        end = time.monotonic() + self.wait
        while True:
            try:
                leave.fcntl.flock(self.fd, leave.fcntl.LOCK_EX | leave.fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= end:
                    os.close(self.fd)
                    self.fd = None
                    raise store.LaneBusy("the page is being written")
                time.sleep(0.02)

    def __exit__(self, *exc):
        if self.fd is not None:
            try:
                leave.fcntl.flock(self.fd, leave.fcntl.LOCK_UN)
            finally:
                os.close(self.fd)
                self.fd = None
        return False


def _clear_cut_writes(folder):
    """What a write cut before its rename left in views/: `<name>.<process id>.tmp`, older than a minute, and shown
    to be a page by its first line. Anything else there is not Pit Board's to remove."""
    cut = time.time() - store.TMP_LEFT_SECONDS
    try:
        with os.scandir(folder) as it:
            found = [e.path for e in it if store._TMP_LEFT.fullmatch(e.name)]
    except OSError:
        return
    for p in found:
        try:
            if os.lstat(p).st_mtime < cut and leave.page_file(p):
                os.unlink(p)
        except OSError:
            continue


def _nameless(folder, raw, name):
    """The page's bytes in a file made WITHOUT a name in `folder`, written whole, and only then given `name`: so a
    write cut before its last byte leaves nothing with a name. False where the system has no such file, or no way to
    name one afterwards: the caller then writes by name. A name that is taken is never written over
    (FileExistsError)."""
    flag = getattr(os, "O_TMPFILE", None)
    if flag is None:
        return False
    try:
        fd = os.open(folder, flag | os.O_WRONLY, 0o600)
    except OSError:
        return False
    try:
        # as leave.write_new: no POSIX mode bits on Windows, and os.fchmod there only from Python 3.13
        if os.name != "nt" and os.fstat(fd).st_mode & 0o777 != 0o600:
            os.fchmod(fd, 0o600)
        left = memoryview(raw)
        while left:
            left = left[os.write(fd, left):]
        os.fsync(fd)
        try:
            os.link(f"/proc/self/fd/{fd}", name, follow_symlinks=True)
        except FileExistsError:
            raise
        except OSError:
            return False
    finally:
        os.close(fd)
    return True


def _write(p, text_, left=None):
    """The page at `p`: whole or not at all, mode 600. Each write has a name of its own beside the page (this
    process's id and the clock's nanoseconds), never a fixed one; a name that is taken is left as it is and another
    is tried. The page is renamed into place from it. Only the name this write made is ever removed here.
    P288: `left`, as leave._move takes it."""
    raw = text_.encode("utf-8")
    for _ in range(NAMES):
        tmp = f"{p}.{os.getpid()}.{time.time_ns()}.tmp"
        try:
            if not _nameless(os.path.dirname(p), raw, tmp):
                leave.write_new(tmp, raw, 0o600)
            break
        except FileExistsError:
            continue
    else:
        raise FileExistsError(f"{NAMES} names for a write of the page were all taken")
    try:
        leave._move(tmp, p, left)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def strangers():
    """What lies directly in the page's folder and is not shown to be Pit Board's own: [(name, what it is)]. A file of
    the person's, or what a write of the page left when it was cut before its first byte (an empty file: nothing in
    it says whose it is). Never removed here; the doors name it. A file with a write's name younger than a minute
    may be a writer's at work, and is not named yet."""
    folder = os.path.dirname(path())
    if leave._linked(folder) or not os.path.isdir(folder):                       # P326
        return []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    out, young = [], time.time() - store.TMP_LEFT_SECONDS
    for n in names:
        full = os.path.join(folder, n)
        if leave.page_file(full):
            continue
        try:
            st = os.lstat(full)
        except OSError:
            continue
        if store._TMP_LEFT.fullmatch(n) and st.st_mtime > young:
            continue
        out.append((n, leave.entry_word(full)))
    return out


def stranger_lines(found, width):
    """What `pitboard page` says of them: each by its path with what it is, and the one step."""
    if not found:
        return []
    one = len(found) == 1
    folder = os.path.dirname(path())
    return (render.wrap(f"Beside the page, {len(found)} entr{'y' if one else 'ies'} not known as Pit Board's own "
                        "(a file of yours, or a page write that was cut):", width)
            + [f"  {os.path.join(folder, n)} ({what})" for n, what in found[:NAMES]]
            + ([f"  and {len(found) - NAMES} more"] if len(found) > NAMES else [])
            + render.wrap(f"Pit Board leaves {'it as it is' if one else 'them as they are'}. Next step: look at "
                          f"{'it' if one else 'each'}, then move it somewhere else.", width))


def url(p=None):
    """The page's address for a link: file://<this computer's name><the path, encoded>. The name lets a terminal on
    another computer (over SSH) tell that the file is not its own; a name of an unusual shape is left out. P198: on
    Windows the address is the system's own form, file:///C:/<the path, encoded, with "/">, and carries no name:
    there a name before the path names another computer's share."""
    p = os.path.abspath(p or path())
    plain = _PLAIN.fullmatch(p)                           # P86: nothing to encode: what encodes is not loaded
    if store.IS_WINDOWS:
        if plain and p[1:2] == ":":
            return "file:///" + p.replace("\\", "/")
        from pathlib import PureWindowsPath
        return PureWindowsPath(p).as_uri()
    host = socket.gethostname() or ""
    if not plain or not p.startswith("/") or "\\" in p:
        from urllib.parse import quote
        p = quote(os.fsencode(p), safe="/")
    return "file://" + (host if _HOST.fullmatch(host) else "") + p


def text(value):
    """A value somebody else wrote, as text for the page: escaped, and a control character shown as a mark."""
    import html                                           # P86: here, for a redraw writes no page
    return html.escape(_CONTROL.sub("�", str(value)), quote=True)


def _stamp(dt):
    return contract.ts_of(dt)


def collect(cfg):
    """({lane key: name}, every lane's open asks, the keys of the lanes that could not be read, {lane key:
    store.damage} of those whose log could not be read whole (P354)). Each lane is read without its lock and without
    a write, as the list of every lane reads it."""
    from . import cli                                   # the one place that names the lanes; cli imports this module
    names, asks, unread, damaged = cli.lane_names(), [], [], {}
    for key in names:
        try:
            if not store.can_read(store.log_path(key)):                # P313: by opening it, never os.access
                raise OSError("no read permission")
            st = store.peek_state(key, cfg)
            asks += [a for a in st["asks"] if a["status"] == "open"]
            if store.damage(key, st):
                damaged[key] = store.damage(key, st)
        except Exception:  # noqa: BLE001 - named on the page, never left out in silence
            unread.append(key)
    return names, asks, unread, damaged


def _step(*words):
    """P422: a command on the page is typed in a terminal of the reader's own, so it is always the home's own copy; on
    Windows its whole step (P200)."""
    return str(leave.home_steps(store.home(), *words) if os.name == "nt" else leave.own_line(*words))


def _log_said(key, damage):
    """P354: the page's words for a lane whose log could not be read whole: the count, the lane, the file; and, until
    the person has seen it, the step that says so."""
    said = f"{render.log_said(key, damage)}: {leave._short(store.log_path(key))}"
    if damage["seen"]:
        return said
    return f"{said}\n{render.SEEN_ASK}\n" + _step("list", "--lane", key, "--seen")


def says(words):
    """P354: whether the page that stands now holds these words of a damaged log. A log is damaged, and a half line
    grows old, with no write of Pit Board's, so the page is then behind though no file is newer."""
    try:
        with open(path(), encoding="utf-8", errors="replace") as f:
            return text(words) in f.read()
    except OSError:
        return False


def _to_answer(a, shared):
    ref = a["ask"]
    if ref in shared:
        return (f"{ref} names more than one ask in this lane (an older copy gave the number twice). In a terminal, "
                "this tells them apart:\n" + _step("show", ref, "--lane", str(a.get("lane"))))
    if a.get("kind") == "hand":
        return f"Do it, then say so in this lane's own session, naming {ref}."
    if a.get("options"):                                      # P91
        return (f"In this lane's own session, pb ok {ref} takes option 1, pb {ref} 2 takes option 2 and pb no {ref} "
                f"declines; or reply there in your own words, naming {ref}.")
    if a.get("suggested"):
        return (f"In this lane's own session, pb ok {ref} takes the suggested answer and pb no {ref} declines it; "
                f"or reply there in your own words, naming {ref}.")
    return f"Reply in this lane's own session in your own words, naming {ref}."


def _ask(a, names, tz, now, cfg, shared):
    f = flags.flag(a, now, escalate_after_hours=cfg.get("escalate_after_hours", 24),
                   urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))
    name = names.get(a.get("lane")) or a.get("lane_name") or a.get("lane") or ""
    title = ("PERMISSION: " if a.get("kind") == "permission" else "") + (a.get("title") or "")
    rows = []
    if a.get("kind") == "hand" and a.get("yours"):
        rows.append(("needs", text(render.YOURS_SAID.get(a["yours"], a["yours"][len("other: "):]))))
    elif render.yours_said(a):                                # P93: an open hand ask that does not say why says so
        rows.append(tuple(text(part) for part in render.YOURS_NOT_SAID.split(": ")))
    if a.get("held_for"):
        rows.append(("held for", text(a["held_for"])))        # P85
    if a.get("deadline"):
        rows.append(("due", text(timefmt.whole(a["deadline"], tz))))
    if a.get("why"):
        rows.append(("why", text(a["why"])))
    if a.get("steps"):
        rows.append(("steps", "<ol>" + "".join(f"<li>{text(s)}</li>" for s in a["steps"]) + "</ol>"))
    if a.get("options"):                                      # P91: numbered by the list itself
        said = [o.split(" ", 1)[1] for o in render.options_said(a)[:-1]]
        rows.append(("options", "<ol>" + "".join(f"<li>{text(o)}</li>" for o in said) + "</ol>"
                     + text(render.SOMETHING_ELSE)))
    elif a.get("suggested"):
        rows.append(("suggested answer", text(a["suggested"])))
    if a.get("detail"):
        rows.append(("detail", text(a["detail"])))
    rows.append(("asked", text(f"{timefmt.whole(a['asked_at'], tz)} · {a.get('kind')} · {a.get('severity')}")))
    rows.append(("lane", text(f"{name} ({a.get('lane')}) on {a.get('machine')}")))
    rows.append(("to answer", text(_to_answer(a, shared))))
    return (f'<section class="ask {f}">\n<h3><span class="lane">{text(name)}</span> · <span class="id">{text(a["ask"])}'
            f'</span><span class="flag">{flags.WORD[f]}</span><span class="age">waiting '
            f'{timefmt.waited(a["asked_at"], now)}</span><span class="stops">{text(contract.stops_said(a))}</span></h3>\n'
            f'<p class="title">{text(title)}</p>\n<dl>\n'
            + "".join(f"<dt>{k}</dt><dd>{v}</dd>\n" for k, v in rows) + "</dl>\n</section>\n")


def build(now=None, cfg=None, seen=None):
    """The page's whole text, read from every lane now. Nothing is written. `seen`, a dict: given the lanes' names and
    the keys of the lanes that could not be read, and of those not read whole, from this same read."""
    cfg = cfg or store.config()
    now = now or datetime.now(timezone.utc)
    tz = timefmt.zone(cfg["display_tz"])
    names, asks, unread, damaged = collect(cfg)
    if seen is not None:
        seen.update(names=names, unread=unread, damaged=damaged)
    ordered, _ = render.every_lane(asks, names, tz, now=now, cfg=cfg)      # P84's order: one view, built once
    word, hands = render.two_lists(ordered)                                 # P92: two lists, never mixed
    shared = {}
    for a in ordered:
        shared.setdefault(a.get("lane"), []).append(a)
    shared = {k: set(contract.doubled_ids(v)) for k, v in shared.items()}
    n, lanes = len(ordered), len(names)
    read = lanes - len(unread) - len(damaged)               # P23, P354: "0 open" and "nothing waits" are said of these alone
    not_read = f" · {len(unread)} lane{'' if len(unread) == 1 else 's'} not read" if unread else ""
    not_read += f" · {len(damaged)} lane{'' if len(damaged) == 1 else 's'} not read whole" if damaged else ""      # P354
    out = [leave.PAGE_MARK + "\n"                           # the page's own first line: how a copy knows a page
           '<meta http-equiv="refresh" content="60">\n<meta name="referrer" content="no-referrer">\n'
           '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
           f"<title>Pit Board · {n} open ask{'' if n == 1 else 's'}{not_read}</title>\n"
           f"<style>{STYLE}</style>\n</head>\n<body>\n"
           f"<h1>PIT BOARD · every lane on {text(cfg.get('machine', ''))} · {n} open{not_read}</h1>\n"
           f'<p class="when">Written {text(timefmt.whole(_stamp(now), tz))}. Waiting times are counted to that moment. '
           "Pit Board writes this page anew whenever an ask changes, and a browser loads it once a minute. "
           "The page shows; it answers nothing.</p>\n"]
    if store.home_note():
        out.append(f'<p class="home">{text(store.home_note())}</p>\n')
    if unread:
        one = len(unread) == 1
        out.append(f'<p class="warn">{len(unread)} lane{"" if one else "s"} could not be read: '
                   f'{text(", ".join(names.get(k) or k for k in unread))}. {"Its" if one else "Their"} asks are not '
                   "shown here.</p>\n")
    out += [f'<p class="warn" style="white-space: pre-wrap">{text(_log_said(k, d))}</p>\n' for k, d in damaged.items()]
    if not ordered and not unread and not damaged:
        out.append(f"<p>Nothing waits on you in {lanes} lane{'' if lanes == 1 else 's'}.</p>\n")
    elif not ordered:
        if read:
            out.append(f"<p>Nothing waits on you in the {read} lane{'' if read == 1 else 's'} "
                       f"that could be read{' whole' if damaged else ''}.</p>\n")
    else:
        for heading, part in ((f"{render.YOUR_WORD} · {len(word)} · the lane goes to work the moment you answer", word),
                              (f"{render.YOUR_HANDS} · {len(hands)} · only you can do these", hands)):
            out.append(f"<h2>{text(heading)}</h2>\n")
            out += [_ask(a, names, tz, now, cfg, shared.get(a.get("lane"), ())) for a in part]
    out += _holds(now)
    out.append("</body>\n</html>\n")
    return "".join(out)


HOLDS = '<h2 id="holds">'


def holds_shown():
    """Whether the page that stands now shows hold files: then it is written anew when they end."""
    try:
        with open(path(), encoding="utf-8", errors="replace") as f:
            return HOLDS in f.read()
    except OSError:
        return False


def _holds(now):
    """P340 (b): what other tools of the family wait for on this computer, until it ends; nothing where nothing waits."""
    from . import alarm
    rows, unread = alarm.others(now.timestamp())
    if not rows and not unread:
        return []
    out = [f"{HOLDS}ALSO WAITING ON YOU · other tools on this computer</h2>\n"]
    for line, more in rows:
        out.append(f"<p>{text(line)}</p>\n" + "".join(f"<p>{text(d)}</p>\n" for d in more))
    return out + [f'<p class="warn">Could not be read: {text(u)}</p>\n' for u in unread]


def _lanes_now():
    """What a write to any lane changes: each lane log's size and time, and the lane map's time. P23: None when the
    lanes are there and could not be looked at, which is never "nothing changed"."""
    folder = os.path.join(store.home(), "lanes")
    seen = []
    try:
        for n in sorted(os.listdir(folder)):
            if n.endswith(".jsonl"):
                st = os.stat(os.path.join(folder, n))
                seen.append((n, st.st_size, st.st_mtime_ns))
    except FileNotFoundError:
        pass
    except OSError:
        return None
    try:
        seen.append(("", 0, os.stat(os.path.join(store.home(), "lanes.json")).st_mtime_ns))
    except OSError:
        pass
    return seen


def rebuild(wait=LOCK_WAIT, seen=None, left=None):
    """Write the page anew: whole or not at all, mode 600, one writer at a time. The lanes are read once more after
    the page is written, and it is written once more when a lane changed meanwhile: so a writer that finds another
    one at it leaves the page to that one (None is returned), and its own change is still on the page. Returns the
    page's path. Whatever stops the write is raised: the caller decides who hears of it. Nothing is written through
    a link named views, nor over a file there that is not a page Pit Board wrote (NotOurs). `seen`: as build's, from
    the read of the page that was written last. `left`: as _write's."""
    p = path()
    folder = os.path.dirname(p)
    if os.path.lexists(folder) and (leave._linked(folder) or not os.path.isdir(folder)):     # P326
        raise NotOurs(f"{leave.VIEWS} in Pit Board's home is {leave.entry_word(folder)}, not a folder Pit Board made",
                      folder)
    store.own_dir(folder)
    known, why = leave.page_read(p) if os.path.lexists(p) else (True, None)
    if why:                                               # P375: not read is never "not known"
        raise NotOurs(f"{'/'.join(PLACE)} in Pit Board's home could not be read ({type(why).__name__}), so it is not "
                      "known whether Pit Board wrote it", p, leave.or_held("Give yourself read permission on that file")
                      if isinstance(why, PermissionError) else "Put right what stops that file being read")
    if not known:
        raise NotOurs(f"{'/'.join(PLACE)} in Pit Board's home is {leave.entry_word(p)} that is not known as a page "
                      "Pit Board wrote", p)
    try:
        with _Turn(folder, wait):
            _clear_cut_writes(folder)
            for _ in range(ROUNDS):
                before = _lanes_now()
                _write(p, build(seen=seen), left)
                if _lanes_now() == before:
                    break
    except store.LaneBusy:
        return None
    return p


def rebuild_quietly(wait=LOCK_WAIT):
    """For a write to a lane and for the status line: a page that cannot be written never fails either. False when it
    could not be written; the page that is there stays, and the doors say how old it is."""
    try:
        rebuild(wait)
        return True
    except Exception:  # noqa: BLE001
        return False


def seen():
    """Three answers (P23): (when the page there was written, None); (None, None) when there is none that Pit Board
    wrote; (None, why) when its place could not be looked at."""
    try:
        st = os.lstat(path())
    except (FileNotFoundError, NotADirectoryError):
        return None, None
    except OSError as e:
        return None, type(e).__name__
    return (st.st_mtime if ours() else None), None


def written():
    """When the page there was written (seconds since 1970), or None when there is none that Pit Board wrote."""
    return seen()[0]


def behind():
    """True when there is no page, or a lane log or the lane map changed after the page was written."""
    try:
        mine = os.lstat(path()).st_mtime_ns if ours() else None
    except OSError:
        mine = None
    now = _lanes_now()
    return mine is None or now is None or any(t > mine for _, _, t in now)


def age_text(now=None):
    """How old the page there is, as the board says an age (3h); None when there is none."""
    at = written()
    if at is None:
        return None
    return timefmt.age(_stamp(datetime.fromtimestamp(at, timezone.utc)), now)


def not_anew():
    """P281: for the board, one sentence where the page is behind the lanes and cannot be written anew now, else None;
    and whether that is because what is in the page's place is not Pit Board's: `pitboard page` has a step for it.
    A page that is behind is written anew here first; where no lane has a log, no page is made."""
    now = _lanes_now()
    if (now is not None and not any(name for name, _, _ in now)) or not behind():
        return None, False
    try:
        rebuild()
        return None, False
    except Exception as e:  # noqa: BLE001 - whatever stopped the write is named; the old page stays
        theirs = isinstance(e, NotOurs)
        why = e.what if theirs else f"{type(e).__name__}: {getattr(e, 'strerror', None) or e}"
    old, unseen = age_text(), seen()[1]                    # P23: could not be looked at is not "no page"
    return (f"The page of every lane's open asks could not be written anew ({why}): "
            + (f"the page there is {old} old." if old else
               f"whether a page is there could not be seen ({unseen})." if unseen else
               "there is no page Pit Board wrote.")), theirs


def door(write=True):
    """For the status line: (the page's address, or None when there is no page; a few words when the page is behind
    the lanes and could not be written anew, else None). A page that is behind is written anew here first; with
    `write` false (P346: a session not recorded yet writes nothing) it gets no link and no words."""
    note, late = None, behind()
    if late and not write:
        return None, None
    if late and not rebuild_quietly():
        old = age_text()
        note = (f"asks page not written anew, {old} old" if old else
                _page_step("asks page could not be looked at") if seen()[1] else
                _page_step("asks page not written"))
    n = len(strangers()) if note is None else 0
    if n:
        note = _page_step(f"{n} entr{'y' if n == 1 else 'ies'} beside the asks page not known as Pit Board's own")
    return (url() if written() is not None else None), note


def _page_step(head):
    """P200: a door's note with the page's step, by the status line's rule (on Windows ruling B: PowerShell's whole
    line where it fits, else the pointer; a Windows terminal has no bare `pitboard`)."""
    if os.name == "nt":
        return leave.launcher_step(head, "page", store.home())
    return f"{head}: {leave.typed('page')}"


TMUX_LINE = 'set -as terminal-features ",*:hyperlinks"'
_NAMED_YES = {"iTerm.app": "iTerm2", "WezTerm": "WezTerm"}


TYPE_PB = "type pb"      # P88 (b): it runs in every session, on every system, and takes no turn of the agent


def named_yes(env=None):
    """The name of a terminal Claude Code's documentation names as one that passes links, or None."""
    env = os.environ if env is None else env
    return "Kitty" if env.get("KITTY_WINDOW_ID") else _NAMED_YES.get(env.get("TERM_PROGRAM") or "")


def click_known(env=None):
    """P88 (b): whether a click on the count is known to open the page: in a terminal named so, outside tmux. Read
    from the environment alone: a status line asks tmux nothing at each redraw."""
    env = os.environ if env is None else env
    return bool(named_yes(env)) and not env.get("TMUX_PANE")


def passing(env=None, tmux=None):
    """P88 (c): for setup's plan, what was read here about a link's way from the status line to a click, as lines.
    Read only: tmux is asked, by its own formats, for its version and for the features of the terminal attached to
    this pane now; nothing of tmux's or a terminal's is ever changed. What Pit Board has not seen is said so."""
    env = os.environ if env is None else env
    lines = ["the count in the status line is a link to this page: in a terminal that passes links,",
             "a click opens it (Ctrl+click, or Cmd+click on a Mac)"]
    pane = env.get("TMUX_PANE")
    if pane:
        if tmux is None:
            from . import cli
            tmux = cli._tmux
        version, feats = tmux(pane, "#{version}"), tmux(pane, "#{client_termfeatures}")
        m = re.search(r"(\d+)\.(\d+)", version or "")
        if not m or feats is None:
            lines.append("here: inside tmux, and tmux could not be asked whether it passes a link to the terminal")
        elif (int(m.group(1)), int(m.group(2))) < (3, 4):
            lines += [f"here: tmux {text_plain(version)} passes no link to the terminal; 3.4 is the first tmux that can",
                      "(read in tmux's own list of changes, not tried by Pit Board)"]
        elif "hyperlinks" in feats.split(","):
            lines += [f"here: tmux {text_plain(version)} passes a link to the terminal attached now",
                      "(its features hold hyperlinks)"]
        else:
            lines += [f"here: tmux {text_plain(version)} does not pass a link to the terminal attached now",
                      "(its features do not hold hyperlinks)",
                      "the one line that turns it on, for tmux's own settings file; yours or this computer's",
                      "keeper's to add (setup changes no setting of tmux or of a terminal):",
                      "  " + TMUX_LINE,
                      "seen with tmux 3.4: with that line a link passes, without it none does"]
        lines.append("not seen by Pit Board: Claude Code's status line inside tmux, and the terminal outside tmux")
    else:
        prog = env.get("TERM_PROGRAM") or ""
        named = named_yes(env)
        if named:
            lines.append(f"here: {named}, which Claude Code's documentation names as a terminal that passes links")
        elif prog == "Apple_Terminal":
            lines.append("here: Terminal.app, which Claude Code's documentation names as a terminal that passes none")
        else:
            lines += ["here: a terminal Claude Code's documentation names neither way; for one it does not detect,",
                      "that documentation gives a setting of Claude Code's own (not tried by Pit Board):",
                      "  FORCE_HYPERLINK=1"]
    if not click_known(env):
        lines.append(f"so the count says {TYPE_PB} beside it: pb, typed in a session, shows its asks")
    return lines + printed_by("without a link, the page's address for a browser is printed by", "page")


def printed_by(words, sub):
    """In setup's plan: `words`, then the line of the home's own copy with `sub`. P200: on Windows that home's own
    step, whole; P378: also where setup is still to make that copy, never the copy this plan runs from (for an
    installed Pit Board the version folder Claude Code takes away after an update)."""
    step, when = leave.own_step("pitboard " + sub, store.home(), sub), ""
    if os.name == "nt":
        copy = os.path.join(store.home(), "pitboard", "launch.py")
        if not os.path.isfile(copy):
            step, when = leave._python_on(copy, sub), " (it works once setup has run with --apply)"
    return [words + when + ":"] + leave.indented(step, "  ").split("\n")


def shortcut_named():
    """P95: setup's plan names the command that gives a key."""
    return printed_by("a key that opens the asks, and what a click opens in each view", "shortcut")


def text_plain(value):
    """Another program's short answer inside a line of ours: a control character or a line end in it is shown as a
    mark (it never makes a line), and it is cut at 20."""
    return re.sub("[\x00-\x1f\x7f-\x9f\u2028\u2029]", "\ufffd", str(value))[:20]


def link(shown, address):
    """`shown` as an OSC 8 link to `address`: a terminal that passes links makes it one, another shows `shown`."""
    return f"\x1b]8;;{address}\x07{shown}\x1b]8;;\x07"
# P417: the last line of page.py.
