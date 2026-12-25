"""Pit Board text views (plan G11 board and list; G10 status joins later).

Every view is plain text cut to a width counted in terminal columns (an emoji
flag takes two). Colour is added last, to the flag only, so cutting never
breaks an ANSI code. Standard library only.
"""
import os
import re
import sys
import unicodedata
import math
from datetime import datetime, timedelta, timezone

from . import contract, flags, timefmt

DEFAULT_WIDTH = 100
OPEN_MAX = 30
HISTORY_LIMIT = 50
CUT = contract.CUT_MARK
HELD = "\ufdd0"          # P422: leave.SPACE, a space of a command to type or of a path while its line is wrapped


def cols(text):
    """Terminal columns: wide and emoji characters take two, joiners and marks none."""
    n = 0
    for ch in text:
        if unicodedata.combining(ch) or ch in "‍️":
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def cut(text, width):
    """Cut to `width` columns, ending with '…' when anything was cut."""
    if cols(text) <= width:
        return text
    out, used = [], 0
    for ch in text:
        w = cols(ch)
        if used + w > width - 1:
            break
        out.append(ch)
        used += w
    return "".join(out) + CUT


def wrap_whole(text, width):
    """P39: `text` over as many lines as it needs at `width` columns, broken anywhere: no line is wider than the
    board's width and nothing of it is cut (a path that is cut says less than no path). P420: a text with a path that
    holds a space is broken between words instead, and that path is whole on its line."""
    if HELD in _held(text):
        return wrap(text, width)
    out, line = [], ""
    for ch in text:
        if line and cols(line + ch) > width:
            out.append(line)
            line = ""
        line += ch
    return out + ([line] if line else [])


def _held(text):
    """P422, P420: `text` with each command to type and each path in it held whole (leave.hold); as it is where none
    was made."""
    leave = sys.modules.get(__package__ + ".leave")
    return leave.hold(text) if leave else text


def _hands(text):
    leave = sys.modules.get(__package__ + ".leave")
    return bool(leave) and leave.hands(text)


def _typed(*words, lane=None, other=None):
    """P422: `pitboard ...` as this reader types it. P425: `other`, the key of a lane that is not the reader's own, is
    named in it always; `lane`, only where the reader's terminal has no lane."""
    from . import leave
    return leave.typed(*words, *(("--lane", other) if other else ()), lane=lane)


def wrap(text, width, indent=""):
    """P89: `text` over as many lines as it needs at `width` columns, broken between words, every word kept and none
    cut; only a word wider than a line is broken, where the line ends. Lines after the first begin with `indent`.
    P422, P420: a command to type is one word here, and so is a path that holds a space: neither is ever broken."""
    out, text = [], _held(str(text))
    for part in text.split("\n"):
        lead = part[: len(part) - len(part.lstrip(" "))]     # the spaces a line begins with are its own
        line = ""
        for n, word in enumerate(part.lstrip(" ").split(" ")):
            word = word if n else lead + word
            both = word if not n or not line else line + " " + word
            if cols(both) <= width - (cols(indent) if out else 0):
                line = both
                continue
            if n:
                out.append(((indent if out else "") + line).rstrip(" "))
            room = width - (cols(indent) if out else 0)
            while cols(word) > room and HELD not in word:
                piece = wrap_whole(word, room)[0]
                out.append((indent if out else "") + piece)
                word = word[len(piece):]
                room = width - cols(indent)
            line = word
        out.append(((indent if out else "") + line).rstrip(" "))
    return [ln.replace(HELD, " ") for ln in out]


TITLE_ROOM = 30      # P155: a cut ask keeps this many columns of its own words, or the way goes under the line
WORDS_ALONE = 20     # P155: fewer than this even so, and the words stand whole on their own indented line
WORDS_INDENT = "    "


def cut_show(text, width, way, keep=0, words=None):
    """P89: as cut, and a line that is cut ends with the way to read its ask whole. Where the width has no room for
    the way after the cut, the way stands whole on the line or lines under it. P155: the first `keep` characters (an
    item's ID, flag, date and wait) are never cut to make room for the way: the title is cut, and where the way would
    reach into them, or leave the ask's own words (from `words` on, after any fixed label: what it stops, YOUR HAND,
    PERMISSION) fewer than TITLE_ROOM columns, it goes under the line. Where the words would get fewer than
    WORDS_ALONE columns even so, they stand whole on the lines under it, indented: nothing is cut, so no way is needed
    (ruled by the skill's owner 2026-12-07). Where the width cannot hold even those first characters, they are cut as
    P89 cuts."""
    if cols(text) <= width:
        return text
    room = width - cols(way) - 1
    head, own = cols(text[:keep]), cols(text[:keep if words is None else max(keep, words)])
    if room >= 1 and (not keep or room >= own + TITLE_ROOM or head > width):
        return cut(text, room) + " " + way
    if keep and words is not None and own < width and width - own < WORDS_ALONE:
        return "\n".join([text[:words].rstrip(" ")] + wrap(WORDS_INDENT + text[words:], width, WORDS_INDENT))
    return "\n".join([cut(text, width)] + wrap(way, width))


def width_of(flag_value=None, environ=None):
    """G11.4: --width, else COLUMNS, else 100."""
    if flag_value:
        return max(20, int(flag_value))
    env = os.environ if environ is None else environ
    try:
        c = int(env.get("COLUMNS", ""))
        if c > 0:
            return max(20, c)
    except ValueError:
        pass
    return DEFAULT_WIDTH


def plain_wanted(plain_flag=False, environ=None, out=None):
    """G5.3: NO_COLOR (any value) or --plain. P301: and an `out` that is no terminal (a pipe, a file, an agent's
    captured output). `status` gives none: Claude Code reads it through a pipe and draws its colour (G10.2)."""
    env = os.environ if environ is None else environ
    if plain_flag or "NO_COLOR" in env:
        return True
    try:
        return out is not None and not out.isatty()
    except (OSError, ValueError, AttributeError):          # a stream that is closed, or cannot say: no terminal
        return True


class _Row:
    """One output line: plain text, plus the flag label to colour once the line is cut."""

    def __init__(self, text, label=None, f=None, way=None, keep=0, words=None):
        self.text, self.label, self.f, self.way = contract.shown(text), label, f, way   # P123: shown before colour; P89
        self.keep = keep                                                                # P155: never cut for the way
        self.words = keep if words is None else words                                   # P155: where its own words start

    def out(self, width, plain):
        t = (cut_show(self.text, width, self.way, self.keep, self.words) if self.way else
             self.text if _hands(self.text) else cut(self.text, width))           # P422: a command is never cut
        if self.label and not plain and self.label in t:
            t = t.replace(self.label, flags.paint(self.label, self.f), 1)
        return t


def _flag(a, now, cfg):
    return flags.flag(a, now, escalate_after_hours=cfg.get("escalate_after_hours", 24),
                      urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))


def _title(a, tz, now, lists=False):
    """An ask's title as a line shows it. In one flat list a hand ask is marked line by line; under the two headings
    of P92 (`lists`) its heading says it, and a permission ask is marked as one inside the first list. P94: an ask
    that still waits leads with what it stops, in the lane's few words."""
    t = _label(a, lists) + (a.get("title") or "")
    if yours_said(a):                                        # P93: why it is the person's, on the ask's own line
        t += " · " + yours_said(a)
    if a.get("held_for"):                                    # P85: whose ask it is, where the lane holds it for another
        t += " · held for " + a["held_for"]
    if a.get("deadline"):
        t += " · due " + timefmt.show(a["deadline"], tz, now)
    return t


def _label(a, lists=False):
    """What a line says before the ask's own words (P155 counts its room after it): what it stops (P94), then YOUR
    HAND in one flat list or PERMISSION under P92's headings."""
    t = ""
    if a.get("kind") == "permission" and lists:
        t = "PERMISSION: "
    if a.get("kind") == "hand" and not lists:
        t = "YOUR HAND: "
    if a.get("status") == "open":
        t = contract.stops_said(a) + " · " + t
    return t


SOMETHING_ELSE = "something else: type it in your own words"


def options_said(a, other=SOMETHING_ELSE):
    """P91: an ask's options as every view lists them, by their numbers, the first marked as the lane's own
    recommendation, and after them that the person's own words are an answer too. [] for an ask with none."""
    said = [f"{i}. {'(recommended) ' if i == 1 else ''}{o}" for i, o in enumerate(a.get("options") or [], 1)]
    return said + [other] if said else []


def _under(a, lead):
    """The lines under an ask's title on the open board: `lead` columns in; its options near the edge, each on a line
    of its own, so that a choice can be read (P91)."""
    if a.get("options"):
        return [" " * (len(a["ask"]) + 1) + o for o in options_said(a)]
    if a.get("kind") == "hand" and a.get("steps"):
        return [" " * lead + "  ".join(f"{i}. {s}" for i, s in enumerate(a["steps"], 1))]
    return [" " * lead + "→ " + a["suggested"]] if a.get("suggested") else []


def yours_said(a):
    """P93: why a hand ask is the person's, as its line shows it. An open one that does not say it (an older copy's,
    or an add without the option: recorded all the same, by the maintainer's ruling) says so; its place on the
    hands list is the same."""
    if a.get("kind") != "hand":
        return ""
    if a.get("yours"):
        return "needs " + YOURS_SAID.get(a["yours"], a["yours"][len("other: "):])
    return YOURS_NOT_SAID if a.get("status") == "open" else ""


YOURS_NOT_SAID = "why yours: not said"
YOUR_WORD, YOUR_HANDS = "YOUR WORD", "YOUR HANDS"
YOURS_SAID = {"card": "your card or money", "signature": "your signature or consent", "login": "your own login",
              "device": "your own device or presence", "account": "a new account in your name"}      # P93


def two_lists(asks):
    """P92: (the asks that wait on a word: question, decision, permission; the asks that wait on a person's hands:
    hand), each in the order given. An ask is in one of the two, and there are never more than two."""
    return [a for a in asks if a.get("kind") != "hand"], [a for a in asks if a.get("kind") == "hand"]


_LANES = re.compile(r"pitboard (?:show (?:A\d+|<ID>)|list|board) --lane [a-z0-9-]+")


def _rows(text, width):
    """P422: the rows of a line that ends with a command: one row, as it was; where the command names its copy by the
    full path, the line is wrapped and the command stays whole. P425: so it is where a command names a lane, which is
    then on one line wherever the width has room for it: its first half alone would be another command."""
    ways = _LANES.findall(text)
    for way in ways:
        text = text.replace(way, way.replace(" ", HELD)) if cols(way) <= width else text
    return [_Row(ln) for ln in (wrap(text, width) if ways or _hands(text) else [text])]


def shared_line(asks, show=None, lane=None):
    """P76: one line for the rows above it when two of them share an ID (only an older copy of Pit Board can have
    given a number out twice): the ID, and the command that tells the asks apart. None when no ID is shared. `lane`: the
    key of a lane that is not the reader's own (P425)."""
    ids = contract.doubled_ids(asks)
    if not ids:
        return None
    show = show or (lambda i: _typed("show", i, lane=asks[0].get("lane"), other=lane))
    if len(ids) > 1:
        return f"{', '.join(ids)} each name more than one ask: {show('<ID>')} tells them apart"
    n = sum(a["ask"] == ids[0] for a in asks)
    return f"{ids[0]} names {n} asks (an older copy gave the number twice): {show(ids[0])} tells them apart"


def _answer_hint(asks):
    shared = contract.doubled_ids(asks)                       # P76: an ID two asks share is never offered
    with_suggested = [a["ask"] for a in asks if a.get("suggested") and a["ask"] not in shared]
    parts = []
    if with_suggested:
        parts.append("ok " + " ".join(with_suggested))
        parts += [f"{a['ask']} 2 = option 2" for a in asks if a.get("options") and a["ask"] not in shared][-1:]    # P91
        parts.append("no " + with_suggested[-1])
    parts.append("or just reply" if parts else "just reply")
    parts.append("pb all = history")
    return "Answer: " + " · ".join(parts)


EVERY_LANE_WAY = (("Every lane's open asks:", "list", "--all-lanes"),
                  ("As a page in a browser:", "page"))        # each command last on a line of its own


def every_lane_way(width=DEFAULT_WIDTH):
    """P88: one step from the count, for a terminal that passes no link: the two commands that show every lane's
    open asks (on the open board, above the line that says how to answer). P422: they are for another terminal, so they
    always name the home's own copy, as that terminal runs it, and each command is whole on its line."""
    from . import leave
    out = []
    for words, *command in EVERY_LANE_WAY:
        step = str(leave.own_line(*command))
        out += wrap(words + ("\n" + leave.indented(step, "  ") if "\n" in step else " " + step), width)
    return "\n".join(out)


def names_line(names):
    """P358: that other names give this lane too, in one line; "" where none does."""
    if not names:
        return ""
    more = f" and {len(names) - 3} more" if len(names) > 3 else ""
    said = contract.shown(", ".join(f'"{n}"' for n in names[:3]) + more)
    return (f"{'Another name gives' if len(names) == 1 else 'Other names give'} this lane too: {said}. A lane is made "
            "from the start of a name, 64 characters at most, so their asks and this session's stand in one list. For a "
            "lane of its own, rename a session before its first ask, so that its name starts with other words.")


def session_lines(also, shared, width, names=()):
    """P299: what a session's own board says of its name: the other lane its name now gives, with that lane's open
    count and its board's command; and, once, that other running sessions share this lane. P358: names_line."""
    out = []
    if also:
        other, n = also
        held = "its open asks could not be read" if n is None else f"{n} open"
        out += wrap(contract.shown(f"This session recorded in this lane and keeps it. Its name now gives another lane, "
                                   f"{other}: {held}."), width) + wrap("Its board: " + _typed("board", "--lane", other),
                                                                       width)
    if shared:
        out += wrap(f"This session took its name's lane, and shares it with {shared} other running "
                    f"session{'' if shared == 1 else 's'}: one name, one lane.", width)
    return out + (wrap(names_line(names), width) if names else [])


NAME_ROOM = 12       # P386: the least a cut lane name keeps on the board's one-line header


def _header(lane_name, rest, width):
    """P386: the board's header as lines: the lane's name, then `rest`, what it says of the lane and the time. Too long
    for the width, the name is cut, never the rest. Where the name would keep fewer than NAME_ROOM columns, nothing of
    the rest is cut either: the header goes over as many lines as it needs, the name as in the list of every lane."""
    name = contract.shown(lane_name)
    room = width - cols(f"PIT BOARD ·  · {rest}")
    if cols(name) > room >= NAME_ROOM:
        name = cut(name, room)
    elif cols(name) > room:
        return wrap(f"PIT BOARD · {cut(name, LANE_COLUMN)} · {rest}", width)
    return [f"PIT BOARD · {name} · {rest}"]


def board_open(asks, lane_name, tz, now=None, width=DEFAULT_WIDTH, plain=False, cfg=None, every_lane=False,
               lane=None, elsewhere=None, also=None, shared=0, whole=True, names=(), named=None):
    """G11.1, G11.2, G11.4: the open view. `every_lane` (P88): with the line that names the two commands for every
    lane's open asks, as the board command and the reminder show it. `lane`: the key of a lane that is not the
    reader's own, so that every command about its asks names it (P89, P425). `named` (P426): the key of the lane that
    --lane named, the reader's own or not: its board offers no answer to type. `also`, `shared`, `names`:
    session_lines. `whole` (P354): false for a lane whose log could not be read whole: then never "nothing waits"."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    own = session_lines(also, shared, width, names)
    clock = timefmt.asked(contract.ts_of(now_dt), tz)                # P155: the header's time with its date
    open_asks = [a for a in asks if a.get("status") == "open"]
    if not open_asks and elsewhere:                           # P297: never "nothing waits" for a lane its name is not
        other, n = elsewhere
        held = "its open asks could not be read" if n is None else f"{n} open"
        return "\n".join(wrap(contract.shown(
            f"PIT BOARD · {lane_name} · not this name's lane: this session's lane holds nothing, and the lane its "
            f"name gives, {other}, has {held} · {clock}"), width) + wrap(
                "Its board: " + _typed("board", "--lane", other), width) + own)
    if not open_asks:                                         # P88: the way to every lane's asks, here too
        nothing = "nothing waits on you" if whole else "no open ask in what could be read"
        return "\n".join(_header(lane_name, f"{nothing} · {clock}", width)) + (
            "\n" + every_lane_way(width) if every_lane else "") + "".join("\n" + ln for ln in own)
    ordered = flags.sort_asks(open_asks, "stopped", now_dt, escalate_after_hours=cfg.get("escalate_after_hours", 24),
                              urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))      # P94: by what is stopped
    word, hands = two_lists(ordered)                          # P92: never mixed in one list
    n_word = min(len(word), max(OPEN_MAX // 2, OPEN_MAX - len(hands)))
    n_hands = min(len(hands), OPEN_MAX - n_word)
    shown = word[:n_word] + hands[:n_hands]
    fl = {a["uid"]: _flag(a, now_dt, cfg) for a in shown}
    id_w = max(len(a["ask"]) for a in shown)
    word_w = max(len(flags.word(fl[a["uid"]])) for a in shown)
    whens = {a["uid"]: timefmt.asked(a["asked_at"], tz) for a in shown}          # P155: the day and time asked,
    waits = {a["uid"]: timefmt.waited(a["asked_at"], now_dt) for a in shown}     # and how long it has waited
    when_w, wait_w = max(len(x) for x in whens.values()), max(len(x) for x in waits.values())
    rows = [_Row(ln) for ln in _header(lane_name, f"{len(open_asks)} open · {clock}", width)]
    for heading, every, part in ((f"{YOUR_WORD} · {len(word)} · the lane goes to work the moment you answer", word,
                                  word[:n_word]),
                                 (f"{YOUR_HANDS} · {len(hands)} · only you can do these", hands, hands[:n_hands])):
        rows.append(_Row(heading))
        for a in part:
            f = fl[a["uid"]]
            lab = flags.label(f)
            head = (f"{a['ask']:<{id_w}} {flags.SYMBOL[f]} {flags.word(f):<{word_w}}  {whens[a['uid']]:<{when_w}}  "
                    f"{waits[a['uid']]:<{wait_w}}  ")
            way = _typed("show", a["ask"], lane=a.get("lane"), other=lane)
            # P89: a cut line ends with `way`
            rows.append(_Row(head + _title(a, tz, now_dt, lists=True), lab, f, way, keep=len(head),
                             words=len(head) + len(_label(a, lists=True))))
            rows += [_Row(ln, way=way) for ln in _under(a, cols(head))]
        if len(every) > len(part):
            more = _typed("list", lane=every[0].get("lane"), other=lane)
            rows += _rows(f"(+{len(every) - len(part)} more: {more})", width)
    if every_lane:                                            # P88: above the answer line
        rows += [_Row(ln) for ln in every_lane_way(width).split("\n")]
    rows += [_Row(ln) for ln in own]                          # P299
    if shared_line(open_asks):                                # P76: said for every open ask, shown or not
        rows += _rows(shared_line(open_asks, lane=lane), width)
    if named:                                                 # P426: `ok A1` counts for the session it is typed in
        rows += [_Row(ln) for ln in wrap(f"Answer in lane {named}'s own session, not in another one.", width)]
    else:
        rows.append(_Row(_answer_hint([a for a in shown if a["ask"] not in contract.doubled_ids(open_asks)])))
    return "\n".join(r.out(width, plain) for r in rows)


NOTES_HEAD = "This lane's newest notes of what it did:"


def note_lines(notes, tz, width=DEFAULT_WIDTH):
    """P156: each note with its time in the board's own form (P155), whole within the width, further lines set in."""
    return [ln for n in notes for ln in wrap(
        contract.shown(f"  {timefmt.asked(n['ts'], tz)}  {n['data']['text']}"), width, "      ")]


def _closed_tail(a):
    if a.get("status") == "withdrawn":
        reason = a.get("withdrawn_reason")
        return f" → withdrawn: {reason}" if reason else " → withdrawn"
    if a.get("option"):                                       # P91
        return f" → {a['answer']} (option {a['option']})"
    if a.get("answer"):
        return f" → {a['answer']} ({a.get('answered_via')})" if a.get("answered_via") else f" → {a['answer']}"
    return ""


def _waited(a, now_dt):
    """P155: how long an ask has waited; a closed one, until it closed. A closed ask with no time of its closing (an
    older copy's record) shows no wait rather than one that is not true."""
    if a.get("status") == "open":
        return timefmt.waited(a["asked_at"], now_dt)
    closed = a.get("done_at") or a.get("withdrawn_at") or a.get("answered_at")
    return timefmt.waited(a["asked_at"], contract.parse_ts(closed)) if closed else ""


def history_rows(asks, tz, now_dt, cfg, lane=False):
    """One line per ask (G11.3): ID, flag, status word, when it was asked, how long it waited, title, answer. P89: a
    line that is cut ends with the command that shows its ask whole, with the ask's lane in it when `lane` (a list of
    more than one lane, or of one that is not the reader's own, P425). P155: the date and time it was asked (01DEC26
    7:04 PM ET) and how long it has waited (6 days 4 h); a closed ask, how long it waited until it closed. The title is
    cut before either."""
    if not asks:
        return []
    fl = {a["uid"]: _flag(a, now_dt, cfg) for a in asks}
    id_w = max(len(a["ask"]) for a in asks)
    word_w = max(len(flags.word(fl[a["uid"]], a.get("status"))) for a in asks)
    whens = {a["uid"]: timefmt.asked(a["asked_at"], tz) for a in asks}           # P155: the day and time asked,
    waits = {a["uid"]: _waited(a, now_dt) for a in asks}                          # and how long it has waited
    when_w, wait_w = max(len(x) for x in whens.values()), max(len(x) for x in waits.values())
    rows = []
    for a in asks:
        f, own = fl[a["uid"]], a.get("lane")
        way = _typed("show", a["ask"], lane=own, other=str(own) if lane else None)
        lab = flags.label(f, a.get("status"))
        word = flags.word(f, a.get("status"))
        head = (f"{a['ask']:<{id_w}} {flags.SYMBOL[f]} {word:<{word_w}}  {whens[a['uid']]:<{when_w}}  "
                f"{waits[a['uid']]:<{wait_w}}  ")
        rows.append(_Row(head + f"{_title(a, tz, now_dt)}{_closed_tail(a)}", lab, f,
                         way, keep=len(head), words=len(head) + len(_label(a))))
    return rows


def board_history(asks, lane_name, tz, now=None, width=DEFAULT_WIDTH, plain=False, limit=HISTORY_LIMIT, cfg=None,
                  lane=None):
    """G11.3, G11.4: every ask, oldest first, the newest `limit` (0 = all); one line each. `lane`: as board_open's."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    clock = timefmt.asked(contract.ts_of(now_dt), tz)                # P155: the header's time with its date
    ordered = sorted(asks, key=lambda a: (a.get("asked_at") or "", contract.ask_number(a["ask"])))
    total = len(ordered)
    if limit and total > limit:
        ordered = ordered[-limit:]
    head = f"history · {total} asks"
    if len(ordered) < total:
        head += f" (newest {len(ordered)})"
    rows = [_Row(ln) for ln in _header(lane_name, f"{head} · {clock}", width)]
    rows += history_rows(ordered, tz, now_dt, cfg, bool(lane))
    if shared_line(ordered):                                  # P76
        rows += _rows(shared_line(ordered, lane=lane), width)
    show = _typed("show", "A1", lane=ordered[0].get("lane") if ordered else None, other=lane)
    board = _typed("board", other=lane) if lane else "pb"     # P425: `pb` is the board of the session it is typed in
    rows += _rows(f"{board} = open asks · {show} = one ask in full", width)
    return "\n".join(r.out(width, plain) for r in rows)


def list_lines(asks, tz, now=None, width=DEFAULT_WIDTH, plain=False, order="stopped", cfg=None,
               lane=None):
    """pitboard list: one line per ask in the chosen G5.4 order (no header, no hint). `lane`: as board_open's."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    ordered = flags.sort_asks(asks, order, now_dt, escalate_after_hours=cfg.get("escalate_after_hours", 24),
                              urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))
    rows, shared = history_rows(ordered, tz, now_dt, cfg, bool(lane)), shared_line(ordered, lane=lane)
    return "\n".join(r.out(width, plain) for r in rows + (_rows(shared, width) if shared else []))


FIRST_MOST, FIRST_DUE_DAYS, FIRST_OLD_DAYS = 10, 2, 14
FIRST_ANSWER = "To answer, in that session: ok A1, no A1, or your own words. Did it yourself: done A1."
_HAND = re.compile(r"\s*your hands?\s*:\s*", re.I)            # a title that says again what "Do:" says
_FEW = frozenset("this that with from your have will once into what which when then than them they does need".split())


def first_ones(asks, now_dt):
    """What a person must do first: the open asks that are due within two days, or that stop work now (urgent or
    blocking). The ones that say what they stop come first, whatever the dates; then the nearest date; then the longest
    wait. An ask past its date, or two weeks old with no date within two days, is not among them: whether it is still
    needed is its own lane's question. An ask that is nearly the same as one before it stands right under that one."""
    got = []
    for a in asks:
        if a.get("status") != "open":
            continue
        due = (contract.parse_ts(a["deadline"]) - now_dt).total_seconds() / 86400 if a.get("deadline") else None
        old = (now_dt - contract.parse_ts(a["asked_at"])).total_seconds() / 86400
        soon = due is not None and 0 <= due <= FIRST_DUE_DAYS
        if soon or ((due is None or due > 0) and old < FIRST_OLD_DAYS and a.get("severity") in ("urgent", "blocking")):
            stops = bool((a.get("stops") or "").strip())
            got.append(((not stops, due is None, due or 0, a["severity"] != "urgent", a["asked_at"]), a))
    out = []
    for _, a in sorted(got, key=lambda x: x[0]):
        at = next((i for i, b in enumerate(out) if _near_same(a, b)), None)
        out.insert(len(out) if at is None else at + 1, a)
    return out


def _near_same(a, b):
    """Two asks whose titles share at least three words of four letters or more, and most of the shorter one's."""
    x, y = ({w for w in re.findall(r"[^\W\d_]{4,}", (t.get("title") or "").lower()) if w not in _FEW} for t in (a, b))
    return len(x & y) >= max(3, 0.6 * min(len(x), len(y)))


def first_when(stored, tz, now_dt):
    """A date to act on: 'today 9:00 PM ET, in 13 h'; 'Sat 12:00 PM ET, in 2 days'."""
    left = timefmt.age(contract.ts_of(now_dt), contract.parse_ts(stored))
    same = contract.parse_ts(stored).astimezone(tz).date() == now_dt.astimezone(tz).date()
    return f"{'today ' if same else ''}{timefmt.show(stored, tz, now_dt)}, in {left}"


def first_rest(asks, now_dt):
    """What the first list does not show, in words that are true of it, each ask counted in one kind: past its date, two
    weeks old and still stopping work, due soon, stopping work too; only what is left "can wait". Returns (the line's
    words, or "" when nothing is left; whether some of it is past its date, or old and still stops work)."""
    n = {"past": 0, "old": 0, "soon": 0, "stops": 0, "wait": 0}
    for a in asks:
        due = (contract.parse_ts(a["deadline"]) - now_dt).total_seconds() / 86400 if a.get("deadline") else None
        old = (now_dt - contract.parse_ts(a["asked_at"])).total_seconds() / 86400 >= FIRST_OLD_DAYS
        presses = a.get("severity") in ("urgent", "blocking")
        n["past" if due is not None and due < 0 else "soon" if due is not None and due <= FIRST_DUE_DAYS else
          "old" if presses and old else "stops" if presses else "wait"] += 1
    said = [f"{n[k]} {one if n[k] == 1 else more}" for k, one, more in (
        ("stops", "stops work too", "stop work too"), ("soon", "is due within two days", "are due within two days"),
        ("past", "is past its date", "are past their date"), ("old", "is older than two weeks", "are older than two weeks"),
        ("wait", "can wait", "can wait")) if n[k]]
    if len(said) == 1:
        count, words = said[0].split(" ", 1)
        said = [f"{count} more {words}"]
    elif said:
        said = [f"{len(asks)} more are open: " + ", ".join(said)]
    return "".join(said), bool(n["past"] or n["old"])


def _one(text):
    """A person's words on one line; a control character is a mark (P123) before str.split takes some for spaces."""
    return " ".join(contract.shown(text or "").split())


def first_list(asks, names, tz, way, now=None, width=DEFAULT_WIDTH, closed=()):
    """The first screen of every lane's asks: at most ten, each beginning with what is wanted (a word, or a person's
    hands) and the ask itself in full words, then its date, what it stops, the suggested answer, and which session
    asked; then one line that counts the rest by what is true of it. `way`: a command as the reader types it. `closed`:
    the lanes that no session runs any more: such an ask names the command that shows it, since no session is there to
    answer in."""
    now_dt = now or datetime.now(timezone.utc)
    top = first_ones(asks, now_dt)[:FIRST_MOST]
    shown, pad = {id(a) for a in top}, "    "
    rest, gone_by = first_rest([a for a in asks if id(a) not in shown], now_dt)
    many = f"{len(asks)} ask{'' if len(asks) == 1 else 's'} open"
    here = now_dt.astimezone(tz)
    out = wrap(f"{many}. Now {timefmt._clock(here)} {timefmt.label(here)} {here.strftime('%a')}.", width)
    if not top:
        new = " new" if gone_by else ""
        out += wrap(f"Nothing{new} stops work now, and nothing{new} is due within two days.", width)
    else:
        out += wrap(FIRST_ANSWER, width) + [""]
    for i, a in enumerate(top, 1):
        want = {"hand": "Do: ", "question": "Answer: "}.get(a.get("kind"), "Yes or no: ")
        title = _one(a.get("title"))
        if a.get("kind") == "hand":
            title = _HAND.sub("", title, count=1) if _HAND.match(title) else title
        lines = [f"{i}.".ljust(4) + want + title]
        if a.get("deadline"):
            lines.append(pad + "Due: " + first_when(a["deadline"], tz, now_dt))
        for word, text in (("Stops: ", a.get("stops")),
                           ("Suggested: ", "" if a.get("options") else a.get("suggested"))):
            if (text or "").strip():
                lines.append(pad + word + _one(text))
        if a.get("options"):                                                  # P91
            lines += [pad + "  " + o for o in options_said(a, "or your own words")]
            lines.append(f"{pad}Type the number after its ID: {a['ask']} 2")
        name = names.get(a.get("lane")) or a.get("lane_name") or a.get("lane") or ""
        gone = a.get("lane") in closed and bool(a.get("session_id"))         # one put there from a terminal had none
        if gone:
            folder = os.path.basename(str((a.get("where") or {}).get("cwd") or "").rstrip("/\\"))
            name = "a session that is closed" + (f" (folder {folder})" if folder else "")
        held = _one(a.get("held_for"))                 # P85: whose ask it is, where another holds it
        lines.append(f"{pad}Asked by: {name}, {a['ask']}" + (f", held for {held}" if held else ""))
        if gone:
            lines.append(f"{pad}See it: " + way("show", a["ask"], "--lane", a["lane"]))
        for n, ln in enumerate(lines):
            out += wrap(contract.shown(ln), width, pad if n == 0 else pad + "  ")
        out.append("")
    if rest:
        out += wrap(f"{rest}. All of them in a browser: {way('page')}", width)
        out += wrap(f"One line for each, here: {way('list', '--all-lanes', '--sort', 'stopped')}", width)
    return top, "\n".join(out).rstrip("\n")


LANE_COLUMN = 24   # P84: a lane's name is cut to this in the list of every lane


def every_lane(asks, names, tz, now=None, width=DEFAULT_WIDTH, plain=False, order=None, cfg=None):
    """P84: the asks of every lane as one list, each line led by its lane's name (`names`: key to name) and the ask's
    ID, with the times of `pitboard list` (the operator's zone). The default order (P94, the owner's word over
    P84's deadline first): by what is stopped, then urgent or due soon, then the longest waiting; then by lane.
    Returns (the asks in that order, the text)."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    kw = {"escalate_after_hours": cfg.get("escalate_after_hours", 24),
          "urgent_deadline_hours": cfg.get("urgent_deadline_hours", 24)}

    def name(a):
        return cut(names.get(a.get("lane")) or a.get("lane_name") or a.get("lane") or "", LANE_COLUMN)

    def by_lane(a):
        return (name(a).lower(), a.get("lane") or "", contract.ask_number(a["ask"]))

    if order is None:
        ordered = flags.sort_asks(sorted(asks, key=by_lane), "stopped", now_dt, **kw)
    elif order == "lane":
        ordered = sorted(asks, key=by_lane)
    else:
        ordered = flags.sort_asks(sorted(asks, key=by_lane), order, now_dt, **kw)     # a stable sort: lane breaks a tie
    if not ordered:
        return [], ""
    lead = max(cols(name(a)) for a in ordered)
    def at(a):
        return len(name(a)) + lead - cols(name(a)) + 2                    # where the history row starts on the line

    rows = [_Row(name(a) + " " * (lead - cols(name(a)) + 2) + r.text, r.label, r.f, r.way,
                 keep=at(a) + r.keep, words=at(a) + r.words)
            for a, r in zip(ordered, history_rows(ordered, tz, now_dt, cfg, lane=True))]
    return ordered, "\n".join(r.out(width, plain) for r in rows)


def log_said(key, damage):
    """P354: `damage` (contract.damage) of a lane's log in a few words, with the lane's key."""
    n, lost = damage["not_events"], len(damage["lost"])
    gone = f"{lost} ask{' is' if lost == 1 else 's are'} gone from "
    if not n:
        return f"{gone}lane {key}'s log"
    return f"{n} line{'' if n == 1 else 's'} of lane {key}'s log could not be read" + (f" and {gone}it" if lost else "")


SEEN_ASK = "Once you have looked, this keeps the status line and the alarm quiet about it:"


def _open(state):
    return [a for a in (state or {}).get("asks", []) if a.get("status") == "open"]


def _worst(asks, now_dt, cfg):
    return flags.worst(asks, now_dt, escalate_after_hours=cfg.get("escalate_after_hours", 24),
                       urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))


def _in_lane(other, own, now_dt, plain, cfg):
    """P299: what the segment says of `other`, the lane the session's name gives (lane.of_its_name): '' where nothing
    is open there; else its count in the colour of its own worst ask, never in that of the session's own count."""
    if not other:
        return ""
    key, state = other
    if state is None:                                         # P66: never as nothing
        return f"lane {key} could not be read" if own else f"Pit Board could not read lane {key}"
    asks = _open(state)
    if not asks:
        return ""
    worst, n = _worst(asks, now_dt, cfg), len(asks)
    word = f"{flags.word(worst)} " if plain else ""
    return flags.paint(f"{word}{n} more in lane {key}" if own else
                       f"{flags.SYMBOL[worst]} {word}{n} ask{'s wait' if n != 1 else ' waits'} in lane {key}",
                       worst, plain)


def status_segment(state, now=None, plain=False, cfg=None, other=None, hurt="", its="", way=""):
    """G10.2: '' when nothing is open; else '<symbol> <n> ask(s) (<w> word, <h> hands) · oldest <age>', coloured
    with the worst flag (a blinking-red ask makes the whole segment blink). `other` (P299): _in_lane, after it.
    `hurt`, `its` (P354): the words for this lane's damaged log and for the other lane's, each after its count.
    `way` (P88): how to see the asks, right beside the count, where it is not known that a click opens them."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    open_asks = _open(state)
    there = _in_lane(other, bool(open_asks), now_dt, plain, cfg)
    if not open_asks:
        return " · ".join(x for x in (hurt, there, its) if x)
    worst = _worst(open_asks, now_dt, cfg)
    n = len(open_asks)
    for_word, for_hands = two_lists(open_asks)                # P92: the board's two lists, both numbers when both hold
    apart = (f"{len(for_word)} word, {len(for_hands)} hands" if for_word and for_hands        # an ask; else which one
             else "word" if for_word else "hands")
    oldest = min(a["asked_at"] for a in open_asks)
    word = f"{flags.word(worst)} " if plain else ""
    text = (f"{flags.SYMBOL[worst]} {word}{n} ask{'s' if n != 1 else ''} ({apart}) · oldest "
            f"{timefmt.age(oldest, now_dt)}{' · ' if way else ''}{way}")
    return " · ".join(x for x in (flags.paint(text, worst, plain), hurt, there, its) if x)


SEGMENT_NEVER = 9999999999   # P54: the time a segment of no open ask stays true until (seconds, year 2286)


def segment_until(state, now=None, cfg=None, other=None, hurt=False):
    """P54: the time (whole seconds since 1970, rounded down) before which status_segment(state, t) is the same text as
    at now: the next change of the oldest ask's age (once a minute under an hour, once an hour under two days, then
    once a day) or of an ask's flag (a deadline coming within urgent_deadline_hours, a can-wait ask reaching
    escalate_after_hours). SEGMENT_NEVER when nothing is open; None when that cannot be worked out. `other` (P299):
    the flags of its asks count, for they colour its words; no age of theirs is shown. P354: with
    words of a damaged log (`hurt`) a minute, for a copy put back in its place can keep an old file time, which ends no
    kept segment; and a half line at a log's end is looked at again when it is too old to be a write going on."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    open_asks, there = _open(state), _open(other[1]) if other else []
    try:
        marks = [now_dt + timedelta(seconds=60)] if hurt else []
        marks += [datetime.fromtimestamp(s["torn"], timezone.utc) for s in (state, other[1] if other else None)
                  if s and s.get("torn")]
        if open_asks:
            oldest = contract.parse_ts(min(a["asked_at"] for a in open_asks))
            secs = max(0.0, (now_dt - oldest).total_seconds())
            step = 60 if secs < 3600 else 3600 if secs < 48 * 3600 else 86400
            marks.append(oldest + timedelta(seconds=(int(secs // step) + 1) * step))
        urgent = float(cfg.get("urgent_deadline_hours", flags.DEFAULT_URGENT_DEADLINE_HOURS))
        escalate = float(cfg.get("escalate_after_hours", flags.DEFAULT_ESCALATE_HOURS))
        for a in open_asks + there:
            if a.get("deadline"):
                marks.append(contract.parse_ts(a["deadline"]) - timedelta(hours=urgent))
            if a.get("severity") == "can-wait":
                marks.append(contract.parse_ts(a["asked_at"]) + timedelta(hours=escalate))
        until = min((m for m in marks if m > now_dt), default=None)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    return SEGMENT_NEVER if until is None else min(SEGMENT_NEVER, math.floor(until.timestamp()))


REMINDER_MAX_CHARS = 3000


def _ended(title):
    """P85 (a): a title with other words after it, as a sentence: a full stop where it has no end mark of its own."""
    title = (title or "").rstrip()
    return title + ("" if title.rstrip("\"')]}\u00bb\u2019\u201d").endswith(tuple(".!?:\u2026\u3002\uff0e\uff01\uff1f"))
                    else ".")


def _reminder_item(a, now_dt, tz, cfg):
    f = _flag(a, now_dt, cfg)
    head = (f"- {a['ask']} [{flags.word(f)}, asked {timefmt.asked(a['asked_at'], tz)}, "     # P155
            f"waiting {timefmt.waited(a['asked_at'], now_dt)}, {contract.stops_said(a)}] ")
    held = f" Held for {a['held_for']}." if a.get("held_for") else ""        # P85
    if a.get("kind") == "hand":                              # P92: its heading says whose hands
        text = _ended(a.get("title")) + held
    else:
        text = ("PERMISSION: " if a.get("kind") == "permission" else "") + (
            _ended(a.get("title")) if held or a.get("suggested") or a.get("deadline") else a.get("title") or "") + held
        if a.get("options"):                                 # P91
            text += " Options: " + " ".join(_ended(o) for o in options_said(a, "Or something else, in their own words"))
        elif a.get("suggested"):
            text += f" Suggested: {a['suggested'].rstrip('.')}."
    if a.get("deadline"):
        text += f" Due {timefmt.show(a['deadline'], tz, now_dt)}."
    return head + text


def reminder_text(key, lane_name, machine, asks, tz, now=None, cfg=None, home_note=None, no_log=False,
                  win_line=None, win_words=None):
    """G7.7: the SessionStart reminder for the model. Under 3 000 characters. P39: home_note, when a setting made
    Pit Board's home another folder than the default, is its second line. P81: no_log, while the lane has no log of
    its own, adds that what already waits on the operator is to be recorded too, not only new asks. P295: win_line,
    on Windows, is PowerShell's line for Python on Pit Board's launch.py, said in place of `pitboard` there."""
    cfg = cfg or {}
    now_dt = now or datetime.now(timezone.utc)
    op = cfg.get("operator_name") or "you"
    if op.lower() == "you":  # the reminder is read by the model: "you" would mean the agent
        op = "the operator"
    limit = int(cfg.get("reminder_max_items") or 20)
    first = f'Pit Board: you are lane "{lane_name}" (key {key}) on {machine}.'
    rules_add = ("Rules: record every new ask with `pitboard add` before you ask it, and start the question with its ID."
                 " Put the ask's words in single quotes, with no backtick and no dollar sign in them. "
                 "Two or three answers to choose from: `--option` for each, the recommended one first. "     # P91
                 f"That includes an ask only {op} can answer that you send to another agent (a coordinator, a reviewer) "
                 "or a shared board instead of the chat. "                              # plan 1.24, P13
                 f"If `pitboard add` itself is refused or fails, ask in the chat as usual and say nothing to {op} "
                 "about the tool.")                                                     # P32
    if win_line:                                    # P295: a line that runs in any PowerShell window
        rules_add += ("\nOn Windows `pitboard` runs in Git Bash (your Bash tool). In PowerShell, in place of "
                      f"`pitboard`, type {win_line}")
        if win_words:                               # P295 (c): there an ask's words go on standard input
            rules_add += "\n" + win_words
    if no_log:                                                                         # P81
        rules_add += (f"\nThis lane has recorded nothing yet. If something already waits on {op} from before now (a "
                      "question, a decision, an approval, or a step only they can take, asked and not yet answered), "
                      "record each with `pitboard add` too: the rule is not only for new asks.")
    rules_more = (f"If {op} has answered one, run `pitboard answer <ID> --by operator --answer '...'` "
                  "(or `--option 2`). If it no longer matters, `pitboard withdraw <ID> --reason '...'`. "
                  "Do not ask again in chat unless it still blocks your next step.")
    open_asks = flags.sort_asks([a for a in asks if a.get("status") == "open"], "stopped", now_dt,
                                escalate_after_hours=cfg.get("escalate_after_hours", 24),
                                urgent_deadline_hours=cfg.get("urgent_deadline_hours", 24))
    page = sorted((a for a in asks if a.get("status") == "answered" and a.get("answered_via") == "page"),
                  key=lambda a: contract.ask_number(a["ask"]))
    note = [home_note] if home_note else []
    if not open_asks and not page:
        return "\n".join([first] + note + [rules_add])
    n = len(open_asks)
    head = f"{first} {n} ask{'s' if n != 1 else ''} wait{'s' if n == 1 else ''} on {op}:" if n else first
    page_lines = [f'Answered on the master list, not done yet: {a["ask"]} → "{a.get("answer")}"' for a in page]
    shared = shared_line(open_asks, "`pitboard show {}`".format)     # P76: under the asks, whatever the count shown
    if shared:
        page_lines.insert(0, shared + "; in a command, give the ask's uid in place of the ID.")
    shown = min(limit, n)
    for_word, for_hands = two_lists(open_asks)                # P92: two lists, each with its count, never mixed
    whose = op[:1].upper() + op[1:]
    while True:
        part = (for_word + for_hands)[:shown]
        items = ([f"{whose}'s word · {len(for_word)} (you go to work the moment they answer):"]
                 + [_reminder_item(a, now_dt, tz, cfg) for a in two_lists(part)[0]]
                 + [f"{whose}'s hands · {len(for_hands)} (only a person can do these):"]
                 + [_reminder_item(a, now_dt, tz, cfg) for a in two_lists(part)[1]]) if n else []
        more = [f"(+{n - shown} more: pitboard list)"] if n > shown else []
        unsaid = sum(1 for a in open_asks if contract.stopped(a) == contract.NOT_SAID)      # P94: counted, never refused
        if unsaid:
            more.append(f"{unsaid} of these do{'es' if unsaid == 1 else ''} not say what work "
                        f"{'it stops' if unsaid == 1 else 'they stop'}. Say it for each: `pitboard update <ID> --stops "
                        "'the piece of work'` (or `--stops-all 'the work'` for all of this lane's work, or "
                        "`--stops-nothing`).")
        no_why = sum(1 for a in open_asks if yours_said(a) == YOURS_NOT_SAID)               # P93: counted, never refused
        if no_why:
            more.append(f"{no_why} of the hand asks do{'es' if no_why == 1 else ''} not say why only a person can do "
                        f"{'it' if no_why == 1 else 'them'}. Say it for each: `pitboard update <ID> --yours login` (or "
                        "card, signature, device, account, or 'other: <a few words>').")
        text = "\n".join([head] + note + items + more + page_lines + [rules_add, rules_more])
        if len(text) < REMINDER_MAX_CHARS or shown == 0:
            break
        shown -= 1
    if len(text) >= REMINDER_MAX_CHARS:                       # P89: what is cut ends with the way to read it whole
        way = " (cut here: `pitboard list` shows every ask, `pitboard show <ID>` one ask whole)"
        text = text[: REMINDER_MAX_CHARS - 2 - len(way)] + CUT + way
    return text
# P417: the last line of render.py.
