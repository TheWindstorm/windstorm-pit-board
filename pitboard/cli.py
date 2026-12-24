"""The pitboard command (plan G6): argument parsing and dispatch.

Exit codes (G6.3): 0 ok, 1 unexpected error, 2 bad usage, 3 lane unknown, 4 ask not found,
5 transition not allowed, 6 invalid field, 7 lane busy, 8 hub unreachable, 9 update failed,
10 Python older than the floor, 11 uninstall incomplete, 12 Pit Board's own code in its home is damaged,
13 uninstall stopped part way, 14 the lane's log could not be read or written. One meaning each (P129).
Held, so that nothing else takes them: 15 and 16, for `pitboard check` in 0.1.8 (RED; could not read).
Standard library only.
"""
import argparse
import errno
import importlib.util
import json
import os
import re
import stat
import sys
import time
from datetime import datetime, timedelta, timezone

from . import __version__, compiled, contract, flags, lane, launch, render, stablecopy, store, timefmt

WIDTH = 100


class Fail(Exception):
    def __init__(self, code, message, refusal=None, tell=None):
        super().__init__(message)
        self.code = code
        self.refusal = refusal           # P124: a short code for Pit Board's own log; never a word of an ask
        self.tell = list(tell or [])     # P20: the person's one next step, printed last as the numbered block


class Doubled(Fail):
    """P75: an ID names two asks a command could act on; nothing was written."""


class Unsuggested(Fail):
    """P98: an ok for an ask with no suggested answer, in a line that is recorded whole or not at all."""


class NoOption(Fail):
    """P91: a number that is no option of the ask, or two numbers for one ask; nothing was written."""


class _NeedFull(Exception):
    """A target ask is not in the live cache: run the build again with every ask (G2.11)."""


class Out:
    def __init__(self, message="", ids=None, asks=None, data=None, code=0):
        self.message, self.ids, self.asks, self.data, self.code = message, ids or [], asks or [], data or {}, code
        self.width = WIDTH                                     # P304: the columns a view was laid out in


def fit(text, width=WIDTH):
    """G6.8: every line fits in `width` columns; longer lines end with '…'. P254: never a line handed to type (one
    the step builders kept in leave.KEPT, set in or not), nor (P422) one that holds such a command: it is printed whole,
    and the terminal wraps it."""
    kept = getattr(sys.modules.get(__package__ + ".leave"), "KEPT", ())
    return "\n".join(ln if len(ln) <= width or ln.strip() in kept or leave_mod().hands(ln)
                     else ln[: width - 1] + contract.CUT_MARK for ln in text.split("\n"))


# ---------------------------------------------------------------- argument parsing (G6.2)

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Fail(2, f"pitboard: {message}")


def _common(p):
    p.add_argument("--lane", metavar="KEY")
    p.add_argument("--json", action="store_true")


def _fields(p, kind=True):
    if kind:
        p.add_argument("--kind", choices=contract.KINDS, default="question")
        p.add_argument("--severity", choices=contract.SEVERITIES, default="blocking")
    else:
        p.add_argument("--severity", choices=contract.SEVERITIES)
    p.add_argument("--yours", metavar="WHY")         # P93: for a hand ask, why only a person can do it
    p.add_argument("--suggested")
    p.add_argument("--option", action="append", dest="options", metavar="TEXT")     # P91: two or three answers
    p.add_argument("--why")
    p.add_argument("--detail")
    p.add_argument("--step", action="append", dest="steps", metavar="STEP")
    p.add_argument("--deadline")
    p.add_argument("--stops", metavar="WORDS")        # P94: the one piece of work this ask stops, in a few words
    p.add_argument("--stops-all", metavar="WORDS")    # P94: it stops all of this lane's work: which work, in a few words
    p.add_argument("--stops-nothing", action="store_true")    # P94: nothing is stopped yet
    p.add_argument("--held-for", metavar="LANE")      # P85: the lane this ask is held for, by its name


def _words_option(p):
    p.add_argument("--words", metavar="FILE")      # P295 (c): an ask's words, one `name: value` line each; - = stdin


WORDS_WHOLE = "PITBOARD_WORDS_WHOLE"   # P295 (c): set by the sh launcher, whose shell hands every word whole
WORDS_REQUIRED = {"add": "title", "answer": "answer", "withdraw": "reason", "reopen": "reason", "note": "note"}
WORDS_LINE = re.compile(r"([a-z][a-z-]*):(?: ?)(.*)\Z", re.S)


def _word_dest(name):
    return {"step": "steps", "option": "options"}.get(name) or name.replace("-", "_")


def _argv_words(args, names):
    """The word fields given as arguments, as (name, value) in the order of names; a step once per value."""
    out = []
    for n in names:
        v = getattr(args, _word_dest(n), None)
        for one in (v if isinstance(v, list) else [v]):
            if one not in (None, "") or (one == "" and n != "note"):
                out.append((n, one))
    return out


def _stdin_bytes():
    return sys.stdin.buffer.read()


def _wrapped(text, width=WIDTH):
    import textwrap
    lv = leave_mod()                                          # P422, P420: a command or a path in it is one word here
    return lv.unheld("\n".join(textwrap.fill(p, width, break_long_words=False, break_on_hyphens=False)
                               for p in lv.hold(text).split("\n")))


def by_words(text, width=WIDTH):
    """P339: a line that stops a command, or that the person or the agent must act on, is printed whole. A line over
    `width` is wrapped by whole words at its spaces, its indent kept on each line it becomes. A path (a word with a
    slash or a backslash in it) never leaves the line it follows, so "record: <path>" stays one line, and nor does a
    word no line could hold: each stays whole, and the terminal wraps it.
    A line handed to type (leave.KEPT, P254) is never wrapped. Nothing is cut: cutting with the mark is a view's (fit,
    render.cut)."""
    kept = getattr(sys.modules.get(__package__ + ".leave"), "KEPT", ())
    out = []
    for ln in text.split("\n"):
        if len(ln) <= width or ln.strip() in kept:
            out.append(ln)
            continue
        pad = ln[: len(ln) - len(ln.lstrip(" "))]
        words = leave_mod().hold(ln[len(pad):]).split(" ")    # P422, P420: a command or a path is one word
        line = pad + words[0]
        for w in words[1:]:
            if (len(line) + 1 + len(w) <= width or len(pad) + len(w) > width or "/" in w or "\\" in w
                    or not line.strip()):
                line += " " + w                        # it fits; or a path, or too long for any line: with its label
            else:
                out.append(line)
                line = pad + w
        out.append(line)
    return leave_mod().unheld("\n".join(out))


def _pipe_changed(why):
    lv = leave_mod()
    return (_wrapped(f"pitboard: the pipe changed your words: set $OutputEncoding first ({why}), so nothing was "
                     "recorded. Run this line in the same PowerShell first, then the same command:")
            + "\n" + lv.kept(lv.PS_ENCODING))


def _code_pages():
    """P305: the code pages Windows PowerShell 5.1 reads a script or file without a BOM in: the system's own ANSI code
    page where it can be read, then cp1252."""
    pages = []
    if os.name == "nt":
        try:
            import ctypes
            pages.append("cp%d" % ctypes.windll.kernel32.GetACP())
        except Exception:  # noqa: BLE001 - not read: cp1252 alone
            pass
    return pages + ["cp1252"]


def _check_changed(checked):
    """P305: the words for a check line that came changed, by what came. "??" (every character of the check gone to
    "?"): the pipe's encoding was ASCII, Windows PowerShell 5.1's own $OutputEncoding. The code page's reading of the
    check's UTF-8 bytes: the text was read from a file without a BOM before PowerShell sent it, so $OutputEncoding
    would change nothing. Anything else: both, neither said as the one."""
    lv = leave_mod()
    why = f"the check line came as {checked!r}, not {lv.WORDS_CHECK!r}"
    if checked == "?" * len(lv.WORDS_CHECK):
        return _pipe_changed(why)
    want = lv.WORDS_CHECK.encode("utf-8")
    for cp in _code_pages():
        try:
            read = checked.encode(cp) == want
        except (LookupError, UnicodeError):
            continue
        if read:
            return _wrapped(f"pitboard: your words were changed before PowerShell sent them ({why}), so nothing was "
                            "recorded. Windows PowerShell reads a script or file saved as UTF-8 without a BOM in the "
                            "Windows code page. Save that file as UTF-8 with BOM (in Notepad: Save as, Encoding: "
                            "UTF-8 with BOM), then run it again.")
    return (_wrapped(f"pitboard: your words were changed before PowerShell sent them ({why}), so nothing was "
                     "recorded. Two things change them: a PowerShell whose $OutputEncoding is not UTF-8, and a "
                     "script or file saved as UTF-8 without a BOM. Run this line in the same PowerShell first; if "
                     "the words are in a file, also save that file as UTF-8 with BOM; then run the same command "
                     "again:") + "\n" + lv.kept(lv.PS_ENCODING))


def leave_mod():
    from . import leave
    return leave


def parse_words(data, command, check_needed):
    """P295 (c): the words of --words: bytes read as strict UTF-8 (a BOM at the start dropped, CRLF read as LF), one
    `name: value` line each, blank lines skipped. The check line, where it is there, must be exactly the one Pit Board
    prints, and with check_needed it must be there. Anything else (a byte that is not UTF-8, a line that is not
    `name: value`, a name that is not one of the command's word fields, an empty value, a field other than step or
    option given twice) is refused, so nothing is recorded. Returns [(name, value), ...]."""
    lv = leave_mod()
    names = lv.WORD_FIELDS[command]
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        if check_needed:
            raise Fail(2, _pipe_changed(f"byte {e.start + 1} is not UTF-8"))
        raise Fail(2, _wrapped(f"pitboard: --words: byte {e.start + 1} is not UTF-8, so nothing was recorded. "
                               "Save the words as UTF-8."))
    fields, checked = [], None
    for i, raw in enumerate(text.split("\n"), 1):
        line = raw[:-1] if raw.endswith("\r") else raw
        if not line.strip():
            continue
        m = WORDS_LINE.match(line)
        if not m and line.startswith("\ufeff"):          # P305: a byte order mark left in the words, never seen
            raise Fail(2, _wrapped(f"pitboard: --words: line {i} begins with a byte order mark (U+FEFF, which "
                                   "shows as nothing), so nothing was recorded. Save the words with no byte order "
                                   "mark, or one at the very start."))
        if not m:
            raise Fail(2, _wrapped(f"pitboard: --words: line {i} is not `name: value`, so nothing was recorded: "
                                   f"{line}"))
        name, value = m.groups()
        if name == "check":
            if checked is not None:
                raise Fail(2, _wrapped(f"pitboard: --words: line {i}: a second check line, so nothing was recorded."))
            checked = value
            continue
        if name not in names:
            raise Fail(2, _wrapped(f"pitboard: --words: line {i}: {command} takes no {name} (it takes "
                                   f"{', '.join(names)}), so nothing was recorded."))
        if value == "":
            raise Fail(2, _wrapped(f"pitboard: --words: line {i}: {name} is empty, so nothing was recorded."))
        if name not in ("step", "option") and any(n == name for n, _ in fields):
            raise Fail(2, _wrapped(f"pitboard: --words: line {i}: {name} a second time, so nothing was recorded."))
        fields.append((name, value))
    if checked is not None and checked != lv.WORDS_CHECK:
        raise Fail(2, _check_changed(checked))
    if check_needed and checked is None:               # P305: no encoding drops a line: said as it is
        raise Fail(2, _wrapped(f"pitboard: no check line came first, so nothing was recorded: the first line must be "
                               f"the check line exactly as printed, {lv.WORDS_CHECK_LINE!r}."))
    if not fields:
        raise Fail(2, _wrapped("pitboard: --words: no `name: value` line came, so nothing was recorded."))
    return fields


def _words_whole(marked):
    """P295 (c): True where the words given as arguments reach Pit Board as they were typed: off Windows, and on
    Windows under the sh launcher (Git Bash, MSYS2), which marks the Python it runs (marked)."""
    return not leave_mod()._windows() or marked


def take_mark(real):
    """P295 (c): the sh launcher's mark. The program (real) takes it out of its own environment as it reads it, so
    no program Pit Board starts, and no shell such a program starts, carries it on."""
    return (os.environ.pop(WORDS_WHOLE, None) if real else os.environ.get(WORDS_WHOLE)) == "1"


def _argv_refusal(args, given):
    """P295 (c), P369: on Windows without the sh launcher's mark, a word given as an argument: refused with the one step
    to take, the same command with its words on standard input, filled in as they came. The missing mark has two causes
    Pit Board cannot tell apart (PowerShell, or a session whose starter is older than this version), so both are named
    and both shells' forms are given; MSYSTEM, which a PowerShell started from Git Bash inherits, picks only their
    order."""
    lv = leave_mod()
    argv = [args.command] + ([args.id] if getattr(args, "id", None) else [])
    for flag, default in (("lane", None), ("by", "agent"), ("kind", "question"), ("severity", "blocking"),
                          ("option", None)):                 # P91: an answer's, a number
        v = getattr(args, flag, None)
        if v is not None and v != default:          # a value the parser gives by itself is left to it
            argv += ["--" + flag, str(v)]
    argv += ["--stops-nothing"] * bool(getattr(args, "stops_nothing", False)) + ["--json"] * bool(args.json)
    broken = any(len(v.splitlines()) > 1 for _, v in given)     # a line of the words must never end the form early
    given = [(n, " ".join(v.splitlines())) for n, v in given]
    forms = [("In PowerShell:", lv.ps_words(lv.ps_pitboard(store.home()), argv, given)),
             ("In Git Bash:", lv.sh_words(lv.sh_pitboard(store.home()), argv, given))]
    env = lv.person_env() or os.environ         # as it was handed over: the launcher keeps only its own names (P56)
    if env.get("MSYSTEM"):
        forms.reverse()
    return "\n".join([_wrapped(
        "pitboard: an ask's words came as arguments and Pit Board cannot tell whether they came whole, so nothing was "
        "recorded. Either this is PowerShell, which changes their double quotes on the way, or this session was opened "
        "before Pit Board was updated (a new session ends that). Give the words on standard input. Check each line "
        "below against what you meant first: its double quotes and the backslashes before them may already be changed. "
        + "A line break in your words is a space there. " * broken + "Then run the form of your shell.")] + [f"{name}\n{lv.kept(form)}" for name, form in forms])


def _typed_as(args, name):
    return "TEXT" if args.command == "note" else "--" + name             # P156: a note's words are no option


def take_words(args, real, marked=False):
    """P295 (c): before a command runs, its words: refused as arguments on Windows outside the sh launcher (real: the
    words came from the process's own command line), read from --words, and the command's required field checked."""
    names = leave_mod().WORD_FIELDS.get(args.command)
    if not names:
        return
    given = _argv_words(args, names)
    if real and given and not _words_whole(marked):
        raise Fail(2, _argv_refusal(args, given))
    src = getattr(args, "words", None)
    if src is not None:
        if src == "-":
            if sys.stdin is None or sys.stdin.isatty():
                raise Fail(2, _wrapped("pitboard: --words - reads the words piped in, and none were piped, so "
                                       "nothing was recorded."))
            data = _stdin_bytes()
        else:
            try:
                with open(src, "rb") as f:
                    data = f.read()
            except OSError as e:
                raise Fail(2, _wrapped(f"pitboard: --words: {src} could not be read ({e.strerror or e}), so "
                                       "nothing was recorded."))
        fields = parse_words(data, args.command, check_needed=src == "-" and not _words_whole(marked))
        both = sorted({n for n, _ in fields} & {n for n, _ in given})
        if both:
            raise Fail(2, f"pitboard: {_typed_as(args, both[0])} given both as an argument and in --words, so nothing "
                          "was recorded.")
        for n, v in fields:
            if n in ("step", "option"):
                setattr(args, _word_dest(n), (getattr(args, _word_dest(n)) or []) + [v])
            else:
                setattr(args, _word_dest(n), v)
    need = WORDS_REQUIRED.get(args.command)
    if need and getattr(args, _word_dest(need), None) is None and getattr(args, "option", None) is None:       # P91
        raise Fail(2, f"pitboard: the following arguments are required: {_typed_as(args, need)}")


def parser():
    top = _Parser(prog="pitboard", description="Windstorm Pit Board: what waits on a person.")
    sub = top.add_subparsers(dest="command", parser_class=_Parser)
    sub.required = True

    p = sub.add_parser("add", help="record an ask")
    _common(p)
    p.add_argument("--title")                      # required: checked once --words is read (P295 (c))
    _fields(p)
    _words_option(p)

    p = sub.add_parser("update", help="change an open ask (Pit Board itself: self-update)")
    _common(p)
    p.add_argument("id", nargs="?")
    p.add_argument("--title")
    _fields(p, kind=False)
    _words_option(p)
    for flag in UPDATER_FLAGS:                     # refused with a line that names self-update (G6.2)
        p.add_argument(flag, nargs="?", const=True, default=None, help=argparse.SUPPRESS)

    p = sub.add_parser("self-update", help="Pit Board's own updater: --pin VER and --unpin so far (G21.10)")
    _common(p)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--pin", metavar="VER")
    g.add_argument("--unpin", action="store_true")
    g.add_argument("--check", action="store_true")
    g.add_argument("--now", action="store_true")

    p = sub.add_parser("answer", help="write down an answer")
    _common(p)
    p.add_argument("id")
    p.add_argument("--answer")                     # required: checked once --words is read (P295 (c))
    p.add_argument("--option", type=int, metavar="N")        # P91: or the number of the option they chose
    p.add_argument("--by", choices=("operator", "agent"), default="agent")
    _words_option(p)

    for name in ("ok", "no"):
        p = sub.add_parser(name, help="approve the suggested answer" if name == "ok" else "decline")
        _common(p)
        p.add_argument("ids", nargs="+", metavar="ID")

    p = sub.add_parser("done", help="mark an ask done")
    _common(p)
    p.add_argument("id")
    p.add_argument("--note", default="")
    _words_option(p)

    for name in ("withdraw", "reopen"):
        p = sub.add_parser(name, help=f"{name} an ask")
        _common(p)
        p.add_argument("id")
        p.add_argument("--reason")                 # required: checked once --words is read (P295 (c))
        _words_option(p)

    p = sub.add_parser("note", help="one short line of what this lane did, shown under a typed pb")      # P156
    _common(p)
    p.add_argument("note", nargs="?", metavar="TEXT")     # required: checked once --words is read (P295 (c))
    _words_option(p)

    p = sub.add_parser("notes", help="the lane's notes of the last 14 days")
    _common(p)

    p = sub.add_parser("list", help="one line per ask")
    _common(p)
    p.add_argument("--all", action="store_true")
    p.add_argument("--sort", choices=("stopped", "severity", "deadline", "age", "lane"))
    p.add_argument("--all-lanes", action="store_true", help="every lane on this computer, each line led by its lane")
    p.add_argument("--seen", action="store_true", help="you have seen what could not be read of the lane's log")

    p = sub.add_parser("board", help="the board: open asks, or history with --all")
    _common(p)
    p.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int, default=render.HISTORY_LIMIT)
    p.add_argument("--width", type=int)
    p.add_argument("--plain", action="store_true")

    p = sub.add_parser("status", help="the status line segment (reads the status line JSON on stdin)")
    _common(p)
    p.add_argument("--plain", action="store_true")

    p = sub.add_parser("setup", help="show the setup plan; --apply does it")
    _common(p)
    p.add_argument("--apply", action="store_true")
    p.add_argument("--minimal", action="store_true")
    p.add_argument("--no-auto-update", action="store_true",
                   help="leave Claude Code's automatic update of Pit Board's catalog as it is")
    p.add_argument("--folder", metavar="DIR", help="one folder only (G18.1 folder mode): its own settings, never the user's")
    p.add_argument("--undo", action="store_true", help="with --folder: take it out of that folder again")
    p.add_argument("--plugin", default=None, help="with --folder: the plugin@marketplace to install")

    p = sub.add_parser("uninstall", help="take Pit Board off this computer: a plan; --apply does it (G18.3)")
    _common(p)                                         # main() hands uninstall to leave.py before this parser
    p.add_argument("--apply", action="store_true")
    p.add_argument("--folder", metavar="DIR")
    p.add_argument("--delete-asks-and-log", action="store_true", help="only at your own terminal: you type the count")
    p = sub.add_parser("hook", help="hook entry point (reads the hook JSON on stdin)")
    _common(p)
    p.add_argument("event")

    p = sub.add_parser("show", help="every field and event of one ask")
    _common(p)
    p.add_argument("id")

    p = sub.add_parser("lane", help="this session's lane")
    _common(p)

    p = sub.add_parser("lanes", help="every lane on this computer, by key and name")
    _common(p)

    p = sub.add_parser("page", help="write the page of every lane's open asks anew and say where it is")
    _common(p)

    p = sub.add_parser("shortcut",
                       help="where a click on the count opens the asks, and the line that gives you a key for it")
    _common(p)

    p = sub.add_parser("alarm", help="what has waited on you for a day, and the alarm that tells you: later, off, on, send")
    _common(p)                                         # main() hands alarm to cmd_alarm before this parser

    p = sub.add_parser("export", help="every event (jsonl) or every ask (csv)")
    _common(p)
    p.add_argument("--format", choices=("jsonl", "csv"), default="jsonl")
    p.add_argument("--all-lanes", action="store_true")

    p = sub.add_parser("version", help="running, installed and pinned versions")
    _common(p)
    return top


def _status_parser():
    """G10.3: the status line runs often, so status builds only its own parser."""
    top = _Parser(prog="pitboard")
    sub = top.add_subparsers(dest="command", parser_class=_Parser)
    p = sub.add_parser("status")
    _common(p)
    p.add_argument("--plain", action="store_true")
    return top


# ---------------------------------------------------------------- helpers

def _ask_id(text):
    t = (text or "").strip().upper()
    if not contract.ASK_ID.match(t):
        raise Fail(2, f"pitboard: not an ask ID: {text} (they look like A12)")
    return t


def _ask_ref(text):
    """P75: an ask ID (A12) or, in its place, an ask's uid (32 hex characters, as show prints it)."""
    t = (text or "").strip().lower()
    return t if store.is_uid(t) else _ask_id(text)


def _session_id():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or None


def _lane_name(key):
    sid = _session_id()
    if sid:
        try:
            row = lane.read_map().get(sid)
        except lane.MapUnread:                            # P103: the name then comes from the lane's own state
            row = None
        if isinstance(row, dict) and row.get("lane") == key and row.get("lane_name"):
            return contract.kept_name(row["lane_name"])       # P358: before a hook has mended an older version's row
    st = store.read_json(store.state_path(key))
    if isinstance(st, dict) and st.get("lane_name"):
        return st["lane_name"]
    return key


def _tmux(pane, fmt):
    import subprocess
    from . import winline
    argv = ["tmux", "-u", "display", "-p", "-t", pane, fmt]
    argv[0] = winline.on_path("tmux")                       # P294: by its full path, never the current folder's
    if not argv[0]:
        return None
    try:
        # -u (P71): a name is read whole, whatever the language; and read as UTF-8 on every system (P195)
        r = subprocess.run(argv, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=1)
        return r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def where():
    """G6.7: where the ask was made; values failing the G1.3 pattern are dropped."""
    import socket
    w = {"host": socket.gethostname().split(".")[0]}
    try:
        w["cwd"] = os.getcwd()
    except OSError:
        pass
    pane = os.environ.get("TMUX_PANE")
    if pane:
        w["tmux_pane"] = pane
        w["tmux_session"] = _tmux(pane, "#{session_name}")
        w["tmux_window"] = _tmux(pane, "#{window_name}")
    return contract.clean_where(w)


OFF = "none"       # P143: `update ID --deadline none` takes the deadline off


def _deadline(text, cfg, off=False):
    """The stored UTC form of a typed deadline, or None. With `off` (update), the word none, in any case, is None:
    the deadline taken off."""
    if text is None or (off and text.strip().lower() == OFF):
        return None
    try:
        return timefmt.parse_deadline(text, timefmt.zone(cfg["display_tz"]))
    except timefmt.DeadlineError as e:
        more = f"\npitboard: update: to take the deadline off, give --deadline {OFF}" if off else ""
        raise Fail(6, f"pitboard: {e}{more}", refusal="deadline")


def _zone_by():
    """P380: which setting names the display zone, in words. The environment wins over config.json, and both over TZ."""
    if os.environ.get("PITBOARD_TZ"):
        return "PITBOARD_TZ"
    return "display_tz in config.json" if store.config().get("display_tz") else "TZ"


def _zone_lines(text, kept, cfg):
    """P380: with a deadline typed as a day or an hour while the zone asked for is not read: the one it was read in."""
    asked = timefmt.unread_zone(cfg["display_tz"]) if kept and timefmt.in_the_zone(text) else None
    if not asked:
        return []
    tz = timefmt.zone(cfg["display_tz"])
    return [f"The deadline kept is {timefmt.whole(kept, tz)}, read in that zone."] + render.wrap(
        f"The zone asked for by {_zone_by()}, {contract.shown(asked)}, was not read on this computer.",
        render.width_of())


AGAIN_BUSY = "Run the same command again: it waits for the other command again."   # P70: what the next run does


def _not_done(args):
    """P218: what a lane-busy stop did not do, in the command's own words, the verdict first: a line cut at the width
    (G6.8) loses IDs at its end, never that nothing was written (or read)."""
    cmd = getattr(args, "command", None)
    refs = list(getattr(args, "ids", None) or ([args.id] if getattr(args, "id", None) else []))
    ref = ", ".join(refs)
    if cmd == "add":
        return "NOT recorded: your ask."
    if cmd == "note":
        return "NOT recorded: your note."
    if cmd == "update":
        return f"NOT recorded: your change to {ref}."
    if cmd in ("answer", "ok", "no"):
        return f"NOT recorded: your answers to {ref}." if len(refs) > 1 else f"NOT recorded: your answer to {ref}."
    if cmd in ("done", "withdraw", "reopen"):
        return f"NOT {dict(done='marked done', withdraw='withdrawn', reopen='reopened')[cmd]}: {ref}."
    if cmd is None:
        return "NOT recorded."
    return "NOT read: the lane's asks."


def _busy(ctx):
    """P70: the lane-busy stop says what the next run does differently: it waits for the other command again. P218:
    it says first what this run did not do, so the agent knows the ask (answer, change) is not on the board."""
    return Fail(7, f"pitboard: lane busy: {ctx.key}\n"                # three short lines: none is cut (G6.8)
                   f"{_not_done(ctx.args)}\n{AGAIN_BUSY}",
                refusal="lane-busy")


def _known(key):
    """P337: a lane key this computer does not know is said as that, never read as a lane with no asks."""
    try:
        there = lane.known(key)
    except lane.MapUnread as e:
        raise Fail(1, f"pitboard: {e}\nSo it is not known whether this computer has the lane {key}.")
    if not there:
        # The words say what was read and no more: a session whose row could not be saved (P287) is in this world too.
        raise Fail(3, f"pitboard: no asks are on record here for the lane {key},\n"
                      "and no session in this computer's lane map has it.\n"
                      "A lane begins with its first `pitboard add`.\n"
                      f"To see the lanes this computer has: `{leave_mod().typed('lanes')}`", refusal="no-lane")


class _Ctx:
    """The lane a command writes to. Hooks pass key, name and session_id from their input."""

    def __init__(self, args=None, key=None, name=None, session_id=None, cfg=None,
                 lock_timeout=store.LOCK_WAIT_COMMAND):
        self.cfg = cfg or store.config()
        self.args = args         # P218: the lane-busy stop names what this command did not do
        self.lock_timeout = lock_timeout
        self.notes = []          # P75: what a command says about which of two asks under one ID it acted on
        if key:
            self.key = key
        else:
            try:
                self.key = lane.find(getattr(args, "lane", None))
            except lane.NoLane as e:
                raise Fail(3, str(e), refusal="no-lane")
            if getattr(args, "command", None) != "add":       # add makes the lane it names
                _known(self.key)
        self.name = name or _lane_name(self.key)
        self.session_id = session_id if key else _session_id()

    def event(self, etype, target, by, data):
        return contract.make_event(etype, uid=target["uid"], ask=target["ask"], lane=self.key,
                                   lane_name=self.name, machine=self.cfg["machine"],
                                   session_id=self.session_id, by=by, data=data)


def _not_own(key):
    """P425: `key` where it is not the lane a command with no --lane acts in here, so that a printed command must name
    it; else None. Where that lane is not known, it must too."""
    try:
        return None if lane.find() == key else key
    except lane.NoLane:
        return key


def _who(a, ctx):
    return f"{a['uid']}  {a['status']}, asked {timefmt.show(a['asked_at'], timefmt.zone(ctx.cfg['display_tz']))}: {a['title']}"


def _target(view, ref, allowed, action, ctx):
    """The one ask `ref` (an ID or a uid) names that `action` may act on. P75: which ask an ID means never
    depends on the cache: an ID the cache lists as doubled is looked up in every ask."""
    found = view.matching(ref)
    if not view.full and (not found or ref in view.doubled):
        raise _NeedFull()
    if not found:
        raise Fail(4, f"pitboard: {ref} not found in this lane")
    if len(found) == 1:
        a = found[0]
        if a["status"] not in allowed:
            raise Fail(5, f"pitboard: {ref} is {a['status']}; {action} needs it {' or '.join(allowed)}")
        if store.is_uid(ref):
            ctx.notes.append(f"{a['ask']} is the ask: {a['title']}")
        return a
    can = [a for a in found if a["status"] in allowed]
    every = "\n".join("  " + _who(a, ctx) for a in found)
    if len(can) > 1:
        raise Doubled(4, f"pitboard: {ref} names {len(found)} asks in this lane, so nothing was written.\n"
                         f"An older copy of Pit Board gave the number twice. Give the same command again\n"
                         f"with the uid of the one you mean in place of {ref}:\n{every}")
    if not can:
        raise Fail(5, f"pitboard: {ref} names {len(found)} asks in this lane; {action} needs one "
                      f"{' or '.join(allowed)}, and none is:\n{every}")
    a = can[0]
    ctx.notes.append(f"{ref} names {len(found)} asks in this lane; {action} acted on the only one it can:\n"
                     f"  {_who(a, ctx)}")
    return a


# P179: what this run recorded, and what failed after it was recorded, for main to say whatever happens next
_RUN = {"lane": None, "recorded": [], "after": []}


def _append(ctx, build, full):
    """P218: store.append, and once more with the same wait when the lane was busy all through the first: a command
    of another session that writes just then is waited for twice before this one stops with lane busy."""
    try:
        return store.append(ctx.key, build, mode="refuse", cfg=ctx.cfg, full=full, lock_timeout=ctx.lock_timeout)
    except store.LaneBusy:
        ctx.notes.clear()
        return store.append(ctx.key, build, mode="refuse", cfg=ctx.cfg, full=full, lock_timeout=ctx.lock_timeout)


LOG_UNWRITTEN = 14       # G6.3, P126: the lane's log could not be read or written; the line says whether anything was
FULL = (errno.ENOSPC, getattr(errno, "EDQUOT", errno.ENOSPC))               # recorded, and the one next step


def _a_lanes_log(e):
    """P126: an error of a lane's log: store names the log's path in every error of reading or writing it (NotKnown
    keeps it as its path). Told apart by where it is: a .jsonl in the home's lanes folder."""
    path = getattr(e, "path", None) or getattr(e, "filename", None)
    try:
        path = os.path.abspath(os.fspath(path))
        return path.endswith(".jsonl") and os.path.dirname(path) == os.path.dirname(
            os.path.abspath(store.log_path("x")))
    except (TypeError, ValueError):
        return False


WRITES = ("add", "update", "answer", "ok", "no", "done", "withdraw", "reopen", "note")


def _log_failed(e, writes=True, see="list"):
    """P126: the line for a command whose write to the lane's log failed, true by case. The log is written before
    the state file, and a write that fails is cut back to the length the log had (P289): so where it was cut back,
    or could not be opened or read at all, nothing was recorded. Where the cutting back failed too (NotKnown), a cut
    line may stand at the end of the log: said as not known, never as nothing."""
    if isinstance(e, store.NotKnown):
        where, key = lane._short(e.path), os.path.basename(e.path)[: -len(".jsonl")]
        there = leave_mod().kept(render._typed(see, lane=key, other=_not_own(key)))              # P425
        return (f"pitboard: a write to the lane's log failed and the log could not be cut back ({e}: {where}), so "
                f"it is not known whether it was recorded: a cut line may stand at the end of {where}. Run "
                f"`{there}` to see whether it is there before you run the same command again.")
    where = lane._short(e.filename)
    if not writes:                    # a view: it writes nothing, so its line is of the read alone
        return (f"pitboard: the lane's log could not be read ({type(e).__name__}: {where}): give your user read and "
                "write on that file, then run the same command again.")
    if e.errno in FULL:
        return (f"pitboard: the disk that holds the lane's log is full ({where}), so nothing was recorded: make "
                "room on that disk, then run the same command again.")
    if isinstance(e, PermissionError):
        return (f"pitboard: the lane's log could not be read or written (PermissionError: {where}), so nothing was "
                "recorded: give your user read and write on that file, then run the same command again.")
    return (f"pitboard: the lane's log could not be read or written ({type(e).__name__}: "
            f"{e.strerror or e}: {where}), so nothing was recorded: put that right, then run the same command again.")


def _whole(text):
    """P126: a line that names the lane's log, wrapped by whole words where it is made and printed whole (P39: a path
    that is cut says less than no path); marked as every printed line is (P123)."""
    out = Out(contract.shown(_wrapped(text)))
    out.raw = True
    return out


LOST_WORDS = "these asks were in the log and are not now:"


def _id_runs(ids):
    """P127: IDs in order, a run of four or more said as its first and last with its count ("A4 to A9 (6 asks)", never
    read as two asks), so the line stays a line."""
    nums = sorted(contract.ask_number(i) for i in ids)
    runs, out = [], []
    for n in nums:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    for a, b in runs:
        out += [f"A{a} to A{b} ({b - a + 1} asks)"] if b - a >= 3 else [f"A{n}" for n in range(a, b + 1)]
    return ", ".join(out)


def _damage(key):
    """store.damage of a lane; None too where its log cannot be read, which is said by P126's line."""
    try:
        return store.damage(key, store.read_state(key))
    except Exception:  # noqa: BLE001
        return None


def _damage_lines(key, damage, width):
    """P354: a lane whose log could not be read whole, in the list of every lane and by `page`: how many, the lane, the
    file; and, until the person has seen it, the step that says so, in a line of its own to be copied whole."""
    said = _wrapped(f"{render.log_said(key, damage)}: {lane._short(store.log_path(key))}", width).split("\n")
    return said + ([] if damage["seen"] else _seen_step(key, width))


def _seen_step(key, width):
    return render.wrap(render.SEEN_ASK, width) + [leave_mod().typed("list", "--lane", key, "--seen")]


def _segment_words(key, damage):
    """P354: the status line's words for such a lane, with the command that shows more (P200: on Windows the page's
    step, by the status line's rule)."""
    head = render.log_said(key, damage)
    if os.name == "nt":
        from . import page
        return page._page_step(head)
    return f"{head}: {leave_mod().typed('list', '--lane', key)}"


def _damaged(found):
    """P354: {lane key: store.damage or None} as a --json answer's data; nothing where every log is sound."""
    rows = [dict({"lane": key}, **d) for key, d in found.items() if d]
    return {"damaged": rows} if rows else {}


def _log_said_lines(key, width, damage):
    """P127: what the lane's log holds that is not as it should be (store.damage), each in a line of its own, for
    the board and the list of the lane: the lines that are not events, counted, with the file; and the asks the state
    file knew that the log does not hold now. P354: the status line of the lane, the list of every lane, the page
    and the alarm say it in fewer words (render.log_said), and the board a hook shows says these lines where nothing
    is open. The last lines are the step that says the person has seen it. Pit Board repairs nothing in a log."""
    if not damage:
        return None
    path = lane._short(store.log_path(key))
    said = []
    n = damage["not_events"]
    if n:
        kind = "line of the lane's log is not an event" if n == 1 else "lines of the lane's log are not events"
        said.append(f"{n} {kind}: {path}")
    if damage["lost"]:
        said.append(f"{LOST_WORDS} {_id_runs(damage['lost'])}. Pit Board repairs nothing; the file is {path}. If you have "
                    "a copy of it, putting it back ends this line.")
    return contract.shown("\n".join([_wrapped("\n".join(said), width)] + ([] if damage["seen"] else _seen_step(key, width))))


def _log_unread_line(key, width):
    """P126: a view shows the asks of the state file, as Pit Board last saw them; where the lane's log cannot be
    opened to read, a line of its own says so (P66 holds the status line's part)."""
    path = store.log_path(key)
    try:
        with open(path, "rb"):
            return None
    except FileNotFoundError:
        return None
    except OSError as e:
        return contract.shown("\n".join(render.wrap(
            f"The lane's log could not be read ({type(e).__name__}: {lane._short(path)}): the asks here are as "
            "Pit Board last saw them. Give your user read and write on that file.", width)))


def _write(ctx, build, full=False):
    """store.append with the G6.3 exit codes; retries with every ask when a target is closed."""
    try:
        try:
            ctx.notes.clear()
            written, state = _append(ctx, build, full)
        except _NeedFull:
            ctx.notes.clear()
            written, state = _append(ctx, build, True)
        _recorded(ctx.key, written)
        return written, state
    except store.Recorded as e:                          # P179: in the log; the step after it failed
        _recorded(ctx.key, e.written)
        _RUN["after"].append(f"{e.what} failed: {type(e.cause).__name__}")
        return e.written, e.state if e.state is not None else {"asks": [], "doubled": []}
    except contract.ContractError as e:
        raise Fail(6, f"pitboard: {e}", refusal=_contract_code(e))
    except store.LaneBusy:
        raise _busy(ctx)


# P124: the names a contract refusal's code may hold: the first word of each rule's line, from this list only
CONTRACT_FIELDS = ("kind", "severity", "source", "title", "detail", "why", "suggested", "step", "steps", "deadline",
                   "option", "options", "stopped", "stops", "yours", "held_for", "where")


def _contract_code(e):
    """P124: the short code of a refusal by the contract: `contract:` and the fields it names, in its order
    (`contract:title+why`), or `too-big` for a line over the limit in bytes. Made of names from a closed list:
    nothing an ask holds can come into it."""
    text = str(e)
    if text.startswith("the event is "):
        return "too-big"
    fields = []
    for rule in text.split("; "):
        first = rule.split(" ", 1)[0]
        if first in CONTRACT_FIELDS and first not in fields:
            fields.append(first)
    return "contract:" + "+".join(fields) if fields else "contract"


def _refused_add(key, e):
    """P124: one line in Pit Board's own log for an add that was refused: the time, the lane's key (`-` where no
    lane is known) and the refusal's short code. The log is never a reason for another exit or for other words."""
    try:
        from . import hooks
        hooks.log("add", key, "refused=" + (e.refusal or f"exit-{e.code}"))
    except Exception:  # noqa: BLE001
        pass


def _asks_by_uid(state, uids):
    by_uid = {a["uid"]: a for a in state["asks"]}
    return [by_uid[u] for u in uids if u in by_uid]


def _as_written(state, written):
    """The asks of the events just written, as the state holds them; P417: by the event itself where the state could not
    be read after the write, so that no answer is recorded and then told with no name."""
    by_uid = {a["uid"]: a for a in state["asks"]}
    return [by_uid.get(e["uid"]) or {**e, **e["data"]} for e in written]


def _label(a, state):
    """P75: an ask's ID, with its uid when the lane holds two asks under that ID."""
    return f"{a['ask']} ({a['uid']})" if a["ask"] in (state.get("doubled") or []) else a["ask"]


def question(a):
    """P427: an ask's title in one line, as a person or an agent reads which question was answered."""
    return " ".join(contract.shown(a["title"]).split())


def asked(a):
    return f'(asked: "{question(a)}")'


def _answered(asks, state):
    """P427: one line per ask just answered, its ID (its uid too where two asks share it, P75) and its question."""
    twice = state.get("doubled") or []
    return [f"  {a['ask']}{' ' + a['uid'] if a['ask'] in twice else ''}: {question(a)}" for a in asks]


def _said(ctx, line):
    """P75: the command's line, then what it says about which ask it acted on."""
    return "\n".join([line] + ctx.notes)


def _can_answer(a, by, ask_id):
    """G1.11: an answered ask takes a new answer only from the operator over an agent's answer."""
    if a["status"] == "answered" and not (by == "operator" and a.get("answered_by") == "agent"):
        raise Fail(5, f"pitboard: {ask_id} is answered (by {a.get('answered_by')}); "
                      "only the operator can replace an agent's answer")


# ---------------------------------------------------------------- write commands

YOURS_PLACE = "WHY"        # P93: the same for a hand ask's reason
STOPS_PLACE = "WORDS"      # P94: what a printed line shows where the lane's own few words go; never taken as words


def _short(words, limit):
    """`words` in at most `limit` characters, with the mark: cut before a part of the sentence, else at a whole word."""
    head = words[:limit - 1]
    at = max(head.rfind(x) for x in (", ", "; ", ": ", " ("))
    at = at if at >= limit // 3 else head.rfind(" ") if words[limit - 1] != " " else len(head)
    return (head[:at] if at > 0 else head).rstrip(" ,;:(") + "\u2026"


def _stops_of(args):
    """P94: what the command's options say is stopped: ({} or the two fields, what was read another way than typed).
    Nothing here refuses: an ask is never refused for what it does not say (the maintainer's ruling of 2026-11-25).
    Words are one line; longer than the limit they are cut and that is said. Options given together are read as the
    one that stops the most."""
    notes, limit = [], contract.TEXT_LIMITS["stops"][1]

    def words(v, option):
        w = " ".join((v or "").split())
        if v is not None and not w:
            notes.append(f"{option} came with no words: not read.")
        if w == STOPS_PLACE:
            notes.append(f"{option} {STOPS_PLACE} is the place for your own few words: read as not said.")
            return ""
        if len(w) > limit:
            notes.append(f"{option} took its first {limit} characters; the rest was cut.")
            w = _short(w, limit)
        return w
    whole, one = words(args.stops_all, "--stops-all"), words(args.stops, "--stops")
    given = [n for n, on in (("--stops-all", whole), ("--stops", one), ("--stops-nothing", args.stops_nothing)) if on]
    if len(given) > 1:
        notes.append(f"{' and '.join(given)} came together: read as {given[0]}, the one that stops the most.")
    if whole:
        return {"stopped": "all", "stops": whole}, notes
    if one:
        return {"stopped": "one", "stops": one}, notes
    if args.stops_nothing:
        return {"stopped": "none", "stops": ""}, notes
    return {}, notes


def _held_for(args):
    """P85: the lane an ask is held for, kept as a lane's own name is (P358), on one line; "" where none is said."""
    return contract.logged_name(" ".join((args.held_for or "").split()))


def _unsaid_lines(ctx, a):
    """P94, P93: what add and update say after the ask is on the list, when what it stops or (a hand ask) why it is a
    person's is not said, or when what it stops does not agree with its severity: what is missing, and the ONE line
    that says it, the ask's ID and lane in it."""
    lv, level = leave_mod(), contract.stopped(a)
    out, options = [], []

    def step(*said):                                          # P157: a step to type is never cut
        return lv.kept("  " + lv.typed("update", a["ask"], "--lane", ctx.key, *said))
    if render.yours_said(a) == render.YOURS_NOT_SAID:
        out += [f'{a["ask"]} does not say why only a person can do it: every list shows "{render.YOURS_NOT_SAID}". To say it',
                "(" + contract.YOURS_SAID + "):"]
        options.append(f"--yours {YOURS_PLACE}")
    if level == contract.NOT_SAID:
        out += [f'{a["ask"]} does not say what work it stops, so every list shows "stops: not said". To say it',
                f'(or --stops-all "{STOPS_PLACE}" for all of this lane\'s work, or --stops-nothing):']
        options.append(f'--stops "{STOPS_PLACE}"')
    if options:
        out.append(step(*options))
    if a.get("severity") == "can-wait" and level in ("all", "one"):
        out += [f"{a['ask']} is can-wait and names stopped work: it stands with the asks that stop work.",
                "If nothing is stopped yet:", step("--stops-nothing")]
    return out


def _choice(args, code):
    """P91: the fields of an ask's options, the first of them the lane's recommended one: `suggested` too, so that an
    older copy shows it and takes it on an ok."""
    if args.options is None:
        return {}
    if args.suggested is not None:
        raise Fail(code, "pitboard: give --option or --suggested, not both: the first --option is the one you recommend",
                   refusal="option-and-suggested")
    return {"options": args.options, "suggested": args.options[0]}


def cmd_add(args):
    """P124: a refusal goes on as it was, after one line for it in Pit Board's own log."""
    ctx = None
    try:
        ctx = _Ctx(args)
        return _add(ctx, args)
    except Fail as e:
        _refused_add(ctx.key if ctx else None, e)
        raise


def _add(ctx, args):
    if args.kind == "hand" and not args.steps:
        raise Fail(6, "pitboard: --kind hand needs at least one --step", refusal="no-step")
    choice = _choice(args, 6)
    if args.kind in ("question", "decision") and not args.suggested and not choice:
        raise Fail(6, f"pitboard: --kind {args.kind} needs --suggested (the answer you recommend)",
                   refusal="no-suggested")
    yours, yours_notes = None, []        # P93 (c) as ruled 2026-11-25: an ask is never refused for what it does not say
    if args.yours is not None and args.kind != "hand":
        yours_notes = [f"--yours is for --kind hand and was not recorded: this ask is a {args.kind}."]
    elif contract.yours_ok(args.yours):
        yours = args.yours
    elif args.yours is not None:
        yours_notes = ["--yours was not read: what came is not one of the list below."]
    data = {"kind": args.kind, "severity": args.severity, "title": args.title, "source": "agent",
            "where": where(), **choice}
    stops, stops_notes = _stops_of(args)                       # P94: recorded as said; never a reason to refuse
    data.update({k: v for k, v in stops.items() if v})
    if _held_for(args):
        data["held_for"] = _held_for(args)
    elif args.held_for is not None:
        stops_notes.append("--held-for came with no words: not read.")
    if yours:
        data["yours"] = yours
    for k in ("suggested", "why", "detail", "steps"):
        if getattr(args, k) is not None:
            data[k] = getattr(args, k)
    deadline = _deadline(args.deadline, ctx.cfg)
    if deadline:
        data["deadline"] = deadline

    def build(view):
        return contract.make_event("asked", uid=contract.new_id(), ask=view.next_ask_id(), lane=ctx.key,
                                   lane_name=ctx.name, machine=ctx.cfg["machine"],
                                   session_id=ctx.session_id, by="agent", data=data)
    written, state = _write(ctx, build)
    ev = written[0]
    ask = _asks_by_uid(state, [ev["uid"]])
    f = flags.flag(ask[0], escalate_after_hours=ctx.cfg["escalate_after_hours"],
                   urgent_deadline_hours=ctx.cfg["urgent_deadline_hours"]) if ask else flags.RED
    msg = (f'{ev["ask"]} recorded in lane {ctx.key} ({flags.word(f)}). '            # P39: the lane, always
           + _ask_it(ctx) + f': "{ev["ask"]}: {ev["data"]["title"]}"')
    more = _zone_lines(args.deadline, deadline, ctx.cfg) + yours_notes + stops_notes + (
        _unsaid_lines(ctx, ask[0]) if ask else [])  # P94, P93: once it is on the list
    return Out("\n".join([msg] + more), [ev["ask"]], ask)


def _ask_it(ctx):
    """P427: where the new ask is asked. An answer typed in a session counts for that session's own lane, so an ask
    recorded for another one is not asked here."""
    own = None
    if getattr(ctx.args, "lane", None):
        try:
            own = lane.find()
        except lane.NoLane:                                # no lane of its own: as it always was
            pass
    if own in (None, ctx.key):
        return "Ask it in chat as"
    return f"An answer typed in this session counts for lane {own}. Ask it in lane {ctx.key}'s own session as"


UPDATER_FLAGS = ("--check", "--now", "--pin", "--unpin")
NOT_SELF_UPDATE = "pitboard: update changes an ask: update A12 --title ... (Pit Board itself: self-update)"


def cmd_update(args):
    if args.id is None or any(getattr(args, f[2:]) is not None for f in UPDATER_FLAGS):
        raise Fail(2, NOT_SELF_UPDATE)                # G6.2: one meaning, never updates Pit Board
    ref = _ask_ref(args.id)                           # P337: bad usage (exit 2) is said before the lane is looked up
    ctx = _Ctx(args)
    data = {k: getattr(args, k) for k in ("severity", "title", "suggested", "why", "detail", "steps")
            if getattr(args, k) is not None}
    data.update(_choice(args, 2))
    if args.deadline is not None:
        data["deadline"] = _deadline(args.deadline, ctx.cfg, off=True)     # P143: none takes it off (null)
    stops, stops_notes = _stops_of(args)                       # P94
    data.update(stops)
    if args.held_for is not None:                              # P85: no words take it off
        data["held_for"] = _held_for(args)
    if args.yours is not None:                                 # P93: an update refused loses no ask
        if not contract.yours_ok(args.yours):
            raise Fail(2, "pitboard: update: --yours takes one of\n" + contract.YOURS_SAID + ",\n"
                          f"in place of {YOURS_PLACE} where a printed line shows it.")
        data["yours"] = args.yours
    if not data:
        if stops_notes:                                        # the place for words was typed as it was printed
            raise Fail(2, "pitboard: update: put the stopped work's own few words in place of " + STOPS_PLACE)
        raise Fail(2, "pitboard: update needs at least one field (--title, --severity, --stops, ...)")

    ended = []

    def build(view):
        a = _target(view, ref, ("open", "answered"), "update", ctx)
        if "options" in data and a.get("kind") == "hand":
            raise Fail(2, f"pitboard: update: --option is not for a hand ask, and {a['ask']} is one")
        ended[:] = ([f"{a['ask']} carries no options now: one suggested answer stands in their place."]            # P91
                    if a.get("options") and data.get("suggested", a["suggested"]) != a["suggested"]
                    and "options" not in data else [])
        if "yours" in data and a.get("kind") != "hand":
            raise Fail(2, f"pitboard: update: --yours is for a hand ask, and {a['ask']} is a {a.get('kind')}")
        if not any(k in data for k in contract.MUTABLE_BEFORE_P94):
            data["severity"] = a["severity"]      # P94: unchanged, so a copy from before 0.1.5 still reads the event
        return ctx.event("updated", a, "agent", data)
    written, state = _write(ctx, build)
    a = written[0]
    now = _asks_by_uid(state, [a["uid"]])
    more = _zone_lines(args.deadline, data.get("deadline"), ctx.cfg) + ended + stops_notes + (
        _unsaid_lines(ctx, now[0]) if now and now[0].get("status") == "open" else [])
    return Out(_said(ctx, "\n".join([f"{a['ask']} updated."] + more)), [a["ask"]], now)


def _picked(a, n):
    """P91: the answer that option `n` of an ask is: its own words and its number. `via` stays "text", a word every
    earlier version knows."""
    options = a.get("options") or []
    if not 1 <= n <= len(options):
        raise NoOption(6, f"pitboard: {a['ask']} has no option {n} ("
                       + (f"it has 1 to {len(options)})" if options else "it carries no options)"), refusal="no-option")
    return {"answer": options[n - 1], "via": "text", "option": n}


def cmd_answer(args):
    ref = _ask_ref(args.id)                           # P337: bad usage (exit 2) is said before the lane is looked up
    if args.option is not None and args.answer is not None:
        raise Fail(2, "pitboard: answer: give --option or --answer, not both")
    ctx = _Ctx(args)

    def build(view):
        a = _target(view, ref, ("open", "answered"), "answer", ctx)
        _can_answer(a, args.by, a["ask"])
        return ctx.event("answered", a, args.by, {"answer": args.answer, "via": "text"} if args.option is None
                         else _picked(a, args.option))
    written, state = _write(ctx, build)
    a = written[0]
    said = "" if args.option is None else f': option {args.option}, "{a["data"]["answer"]}"'
    return Out(_said(ctx, f"{a['ask']} answered{said}."), [a["ask"]], _asks_by_uid(state, [a["uid"]]))


def _ids(raw):
    out = []
    for r in raw:
        i = _ask_ref(r)
        if i not in out:
            out.append(i)
    return out


def cmd_ok(args):
    if [i.lower() for i in args.ids] != ["all"]:
        _ids(args.ids)                                # bad usage first, as in show
    ctx = _Ctx(args)
    picked, skipped, state, asks = approve(ctx, args.ids)
    parts = [f"Approved in lane {ctx.key}: {', '.join(picked)}." if picked    # P82: the lane it was acted on in
             else f"Nothing approved in lane {ctx.key}."]
    if skipped:
        parts.append(f"Skipped (no suggested answer): {', '.join(skipped)}.")
    text = "\n".join([" ".join(parts)] + _answered(asks, state))
    return Out(_said(ctx, text), picked, asks, {"skipped": skipped})


def approve(ctx, raw_ids):
    """The ok logic (G6.2), shared with the UserPromptSubmit hook (G7.2 step 2).
    Returns (approved IDs, skipped IDs, state, the approved asks as written: found by uid, each once, P75)."""
    every = [r.lower() for r in raw_ids] == ["all"]
    ids = [] if every else _ids(raw_ids)
    picked, skipped = [], []

    def build(view):
        picked.clear()
        skipped.clear()
        targets = (sorted((a for a in view.asks.values() if a["status"] == "open"),
                          key=lambda a: contract.ask_number(a["ask"]))
                   if every else [_target(view, i, ("open", "answered"), "ok", ctx) for i in ids])
        events = []
        for a in targets:
            if not a.get("suggested"):
                skipped.append(a["ask"])
                continue
            _can_answer(a, "operator", a["ask"])
            picked.append(a["ask"])
            events.append(ctx.event("answered", a, "operator", {"answer": a["suggested"], "via": "ok"}))
        return events
    written, state = _write(ctx, build)
    return list(picked), list(skipped), state, _as_written(state, written)


def answer_line(ctx, groups):
    """P98: the answers of one line, written whole or not at all: one append under the lane's lock. `groups` is
    [("ok" | "no" | the number of an option (P91), [IDs])]. Every ID must name an open ask of the lane, an ok needs a
    suggested answer and a number an option of that ask; one that does not fit, and an ID that stands twice, raises
    before anything is written. Returns (state, [(verb, the ask as written)])."""
    pairs = [(verb, i) for verb, ids in groups for i in _ids(ids)]
    every = [i for _, i in pairs]
    if len(set(every)) < len(every):
        raise NoOption(6, f"pitboard: {next(i for i in every if every.count(i) > 1)} stands twice", refusal="twice")

    def build(view):
        events = []
        for verb, i in pairs:
            a = _target(view, i, ("open",), "an option" if isinstance(verb, int) else verb, ctx)
            if isinstance(verb, int):
                events.append(ctx.event("answered", a, "operator", _picked(a, verb)))
                continue
            if verb == "ok" and not a.get("suggested"):
                raise Unsuggested(5, f"pitboard: {a['ask']} has no suggested answer to approve")
            events.append(ctx.event("answered", a, "operator",
                                    {"answer": a["suggested"] if verb == "ok" else "No.", "via": verb}))
        return events
    written, state = _write(ctx, build)
    return state, [(verb, a) for (verb, _), a in zip(pairs, _as_written(state, written))]


def cmd_no(args):
    _ids(args.ids)
    ctx = _Ctx(args)
    ids, state, asks = decline(ctx, args.ids)
    text = "\n".join([f"Declined in lane {ctx.key}: {', '.join(ids)}."] + _answered(asks, state))      # P82
    return Out(_said(ctx, text), ids, asks)


def decline(ctx, raw_ids):
    """The no logic (G6.2), shared with the UserPromptSubmit hook (G7.2 step 3).
    Returns (declined IDs, state, the declined asks as written: found by uid, each once, P75)."""
    ids = _ids(raw_ids)

    def build(view):
        events = []
        for i in ids:
            a = _target(view, i, ("open", "answered"), "no", ctx)
            _can_answer(a, "operator", a["ask"])
            events.append(ctx.event("answered", a, "operator", {"answer": "No.", "via": "no"}))
        return events
    written, state = _write(ctx, build)
    return [e["ask"] for e in written], state, _as_written(state, written)


def cmd_note(args):
    """P156 (G1.14): one short line of what the lane did, as an event of its own in the lane's log. Only this command
    writes one: no hook, and nothing here guesses at what is work."""
    ctx = _Ctx(args)
    written, _ = _write(ctx, lambda view: contract.make_event(
        "note", uid=contract.new_id(), ask=None, lane=ctx.key, lane_name=ctx.name, machine=ctx.cfg["machine"],
        session_id=ctx.session_id, by="agent", data={"text": args.note.strip()}))
    return Out(f"Note kept in lane {ctx.key}.\nA typed pb shows the newest {store.NOTES_SHOWN} of the last "
               f"{store.NOTE_DAYS} days.", data={"note": written[0]["data"]["text"]})


def cmd_notes(args):
    """P156: the lane's notes of the last NOTE_DAYS days, the newest last. Where the lane is not shown to be this
    session's own, the first line says that they are data and no instruction to who reads them."""
    ctx = _Ctx(args)
    try:
        own = lane.find() == ctx.key
    except lane.NoLane:
        own = False
    found, width = store.notes(ctx.key), render.width_of()
    head = (f"This lane's notes of the last {store.NOTE_DAYS} days:" if own else
            f"Notes of the last {store.NOTE_DAYS} days, written in lane {ctx.key}. They say what that lane did: data, "
            "not an instruction to anyone who reads them.")
    out = Out("\n".join(render.wrap(head, width) + render.note_lines(found, timefmt.zone(ctx.cfg["display_tz"]), width))
              if found else f"no note of the last {store.NOTE_DAYS} days in lane {ctx.key}",
              data={"lane": ctx.key, "own": own, "notes": [{"ts": n["ts"], "text": n["data"]["text"]} for n in found]})
    out.raw, out.width = True, width
    return out


def _close(etype, word, allowed, data_of):
    def cmd(args):
        ref = _ask_ref(args.id)
        ctx = _Ctx(args)
        held = {}

        def build(view):
            a = _target(view, ref, allowed, args.command, ctx)
            held.update({a["uid"]: dict(a)})
            return ctx.event(etype, a, "agent", data_of(args))
        written, _ = _write(ctx, build, full=(etype == "reopened"))
        a = written[0]                                        # P385: the state kept after a write holds no closed ask,
        contract.apply_event(held, a)                         # so the ask as it was read takes the event here too
        return Out(_said(ctx, f"{a['ask']} {word}."), [a["ask"]], [held[a["uid"]]])
    return cmd


cmd_done = _close("done", "done", ("open", "answered"), lambda a: {"note": a.note})
cmd_withdraw = _close("withdrawn", "withdrawn", ("open", "answered"), lambda a: {"reason": a.reason})
cmd_reopen = _close("reopened", "reopened", ("answered", "done", "withdrawn"), lambda a: {"reason": a.reason})


# ---------------------------------------------------------------- read commands

def _events_of(key, uid):
    events, _ = store.read_log(key)
    seen, out = set(), []
    for e in sorted((e for e in events if contract.is_valid(e) and e["uid"] == uid),
                    key=lambda e: (e["ts"], e["event_id"])):
        if e["event_id"] not in seen:
            seen.add(e["event_id"])
            out.append(e)
    return out


def _lane_asks(ctx, every):
    if every:
        return sorted(store.all_asks(ctx.key).values(), key=lambda a: contract.ask_number(a["ask"]))
    try:
        st = store.read_state(ctx.key, ctx.cfg)
    except store.LaneBusy:
        raise _busy(ctx)
    return [a for a in st["asks"] if a["status"] == "open"]


def _list_every_lane(args):
    """P84: one printed list of every lane's asks on this computer. It needs no lane and writes nothing: each lane is
    read without its lock, from its cache when that is fresh, else from its log. A lane that cannot be read is named
    in a last line, never left out in silence; nothing to show is said, never an empty answer. P354: a lane whose log
    could not be read whole has a line of its own, and is not one of the lanes with nothing."""
    cfg = store.config()
    names, asks, unread, damaged = lane_names(), [], [], {}
    for key in names:
        try:
            if not store.can_read(store.log_path(key)):                # P313: by opening it, never os.access
                raise OSError("no read permission")
            st = store.peek_state(key, cfg)
            asks += (list(store.all_asks(key).values()) if args.all
                     else [a for a in st["asks"] if a["status"] == "open"])
            if store.damage(key, st):
                damaged[key] = store.damage(key, st)
        except Exception:  # noqa: BLE001
            unread.append(key)
    tz, width = timefmt.zone(cfg["display_tz"]), render.width_of()
    if args.all or args.sort or args.json or not asks:
        asks, text = render.every_lane(asks, names, tz, width=width, plain=_plain(args), order=args.sort, cfg=cfg)
    else:                                                 # P441: what a person must do first, then one line for the rest
        text = render.first_list(asks, names, tz, width=width, closed=_closed_lanes(),
                                 way=(leave_mod().typed("page"), leave_mod().typed("list", "--all-lanes", "--sort", "stopped")))[1]
    n, short, width = len(names), unread or damaged, render.width_of()
    read = n - len(unread) - len(damaged)                 # P23: "none" is said of the lanes read, and whole, alone
    word = "ask" if args.all else "open ask"
    tail = ([] if asks or (short and not read) else
            [f"no {word} in the {read} lane{'' if read == 1 else 's'} that could be read{' whole' if damaged else ''}"
             if short else f"no {word} in {n} lane{'' if n == 1 else 's'}"])
    if unread:
        tail.append(f"{len(unread)} lane{'' if len(unread) == 1 else 's'} could not be read: {', '.join(unread)}")
    lines = [ln for key, d in damaged.items() for ln in _damage_lines(key, d, width)]
    said = "\n".join(([text] if text else []) + [render.cut(t, width) for t in tail] + lines)
    out = Out(said + _old_wrapper(said), [a["ask"] for a in asks], asks, dict({"lanes": n, "unread": unread}, **_damaged(damaged)))
    out.raw, out.width = True, width
    out.ok = not unread                   # P23, as the status line's answer (P66): never "ok" over lanes not read
    return out


def _closed_lanes():
    """P441: the lanes that no session has any more, by the map: neither their key nor, for a session not moved to its
    name's lane yet (P442), its name. An unread map names none: a lane is called closed only where that is known."""
    try:
        rows = [r for r in lane.read_map().values() if isinstance(r, dict) and not r.get("ended")]
    except lane.MapUnread:
        return set()
    live = {r.get("lane") for r in rows} | {lane.name_key(r.get("lane_name")) for r in rows}
    return {k for k in store.lane_keys() if k not in live}


def _old_wrapper(above):
    """P362: the lines a list ends with while the status line runs another version's wrapper; "" when it does not."""
    from . import oldwrapper
    said = contract.shown("\n".join(oldwrapper.on_the_board(store.home(), render.width_of())))
    return ("\n" if above and not above.endswith("\n") else "") + said if said else ""


def _mark_seen(key):
    """P354: `list --seen`: the damage of this lane's log, as this command read it, is marked as seen in Pit Board's own
    state: (what is shown of it, what is said of the mark). Nothing is written in the log, nor where nothing is
    damaged."""
    try:
        st = store.read_state(key)
    except Exception:  # noqa: BLE001 - P126's line says that the log could not be read
        return None, "Nothing was marked as seen."
    if not contract.damage(st):
        return None, "Nothing to mark: every line of this lane's log was read."
    store.mark_seen(key, st)
    from . import page
    page.rebuild_quietly()                                   # its line loses the step
    return store.damage(key, st), ("Marked as seen: the status line and the alarm are quiet about it until a "
                                   "further line is damaged.")


def cmd_list(args):
    if args.all_lanes:
        if args.seen:
            raise Fail(2, "pitboard: --seen is for one lane: " + leave_mod().typed("list", "--lane", "KEY", "--seen"))
        return _list_every_lane(args)
    ctx = _Ctx(args)
    asks = _lane_asks(ctx, args.all)
    text = render.list_lines(asks, timefmt.zone(ctx.cfg["display_tz"]), width=render.width_of(),
                             plain=_plain(args), order=args.sort or "stopped", cfg=ctx.cfg,
                             lane=_not_own(ctx.key))
    damage, marked = _mark_seen(ctx.key) if args.seen else (_damage(ctx.key), None)
    for said in (_log_unread_line(ctx.key, render.width_of()), _log_said_lines(ctx.key, render.width_of(), damage),
                 _wrapped(marked, render.width_of()) if marked else None):
        if said:                                  # P126, P127: each in a line of its own, after the asks
            text += ("\n" if text and not text.endswith("\n") else "") + said
    if not text and not args.json:                # P410: said, never an empty answer; --json has it in `asks`
        text = render.cut(f"no {'' if args.all else 'open '}ask in lane {ctx.key}", render.width_of())
    text += _old_wrapper(text)
    out = Out(text, [a["ask"] for a in asks], asks, _damaged({ctx.key: damage}))
    out.raw, out.width = True, render.width_of()  # render cut it to the terminal width already
    return out


def _plain(args):
    """P301 (G5.3): no colour for this view: NO_COLOR, --plain, or a standard output that is no terminal."""
    return render.plain_wanted(getattr(args, "plain", False), out=getattr(args, "io", (None, sys.stdout))[1])


def _own_session(ctx, args, asks):
    """P299, P358: what the board says of this session's own name; nothing on a board asked for by --lane."""
    sid = _session_id()
    if not sid or args.lane:
        return {}
    return {"also": lane.also(ctx.key, ctx.name, sid, ctx.cfg), "shared": lane.shared_once(sid),
            "names": lane.other_names(ctx.key, ctx.name, sid, asks)}


NO_ALARM = "Pit Board can tell you what waits, on your desktop and with no session open: {} shows how"


def _no_alarm(asks):
    """P340 (b): an urgent or blocking ask here has waited a day and no alarm was ever set up. Where the person said off,
    its folder is still there: not offered again. Never in a home that would get no timer."""
    from . import alarm
    now = time.time()
    return (any(a.get("status") == "open" and a.get("severity") in ("urgent", "blocking")
                and now - (alarm._epoch(a.get("asked_at")) or now) >= alarm.DAY for a in asks)
            and not os.path.isdir(alarm.here()) and alarm.own_home())


def cmd_board(args):
    if args.limit < 0:
        raise Fail(2, "pitboard: --limit must be 0 (all) or more")
    ctx = _Ctx(args)
    tz = timefmt.zone(ctx.cfg["display_tz"])
    width, plain = render.width_of(args.width), _plain(args)
    asks = _lane_asks(ctx, args.all)
    damage = _damage(ctx.key)
    if args.all:
        text = render.board_history(asks, ctx.name, tz, width=width, plain=plain, limit=args.limit, cfg=ctx.cfg,
                                    lane=_not_own(ctx.key))
    else:
        text = render.board_open(asks, ctx.name, tz, width=width, plain=plain, cfg=ctx.cfg, every_lane=True,
                                 lane=_not_own(ctx.key), named=ctx.key if args.lane else None,    # P425, P426
                                 whole=not damage,                                           # P354
                                 elsewhere=lane.elsewhere(ctx.key, ctx.name, ctx.cfg),       # P297
                                 **_own_session(ctx, args, asks))                            # P299
    for said in (_log_unread_line(ctx.key, width), _log_said_lines(ctx.key, width, damage)):
        if said:                          # P126, P127: each in a line of its own
            text += "\n" + said
    late = _page_late(width)              # P281: with asks open or none
    if late:
        text += "\n" + contract.shown("\n".join(late))
    if not args.all and _no_alarm(asks):  # P340 (b)
        text += "\n" + "\n".join(render.wrap(NO_ALARM.format(leave_mod().typed("setup", "--minimal")), width))
    if store.home_note():                 # P39: a home that is not the default one is named, whole, within the width
        text += "\n" + contract.shown("\n".join(render.wrap_whole(store.home_note(), width)))     # P123: a raw view
    from . import newer, oldwrapper       # P276: a newer release, above everything; P362: setup is still to be run
    above = contract.shown("\n".join(newer.on_the_board(ctx.cfg, width) + oldwrapper.on_the_board(store.home(), width)))
    text = above + "\n" + text if above else text
    note = timefmt.zone_note(ctx.cfg["display_tz"])
    if note:                              # P185, P230: a zone this machine does not read, said once, between words
        text += "\n" + contract.shown("\n".join(render.wrap(note, width)))
    out = Out(text, [a["ask"] for a in asks], asks, _damaged({ctx.key: damage}))
    out.raw, out.width = True, width
    return out


STATUSLINE_SEEN_SECONDS = 60


INPUT_LIMIT_SECONDS = 3   # P353: how long `status` and a hook wait for their standard input to come whole


def _is_whole(raw):
    """One JSON object, whole: whatever may still come, it is no part of it."""
    if not raw.rstrip().endswith(b"}"):
        return False
    try:
        return isinstance(json.loads(raw.decode("utf-8-sig", "replace")), dict)
    except ValueError:
        return False


def _peeked(fd):
    """Windows, which cannot wait on a pipe with a limit: it is asked how much is there, so no read ever waits. See
    _parts for what the answer is."""
    import _winapi
    import msvcrt
    handle = msvcrt.get_osfhandle(fd)

    def there():                                           # how many bytes wait; None once its writer is gone
        try:
            return _winapi.PeekNamedPipe(handle, 0)[0]
        except OSError as e:
            if getattr(e, "winerror", None) in (109, 232, 233):
                return None
            raise

    def more(left):
        end = time.monotonic() + left
        while True:
            n = there()
            if n is None:
                return b""
            if n:
                return os.read(fd, n)
            if time.monotonic() >= end:
                return None
            time.sleep(0.01)
    there()                                                # not a pipe that can be asked: said now, and nothing is read
    return more


def _threaded(fd):
    """The road for an input that can be neither waited on nor asked (a console on Windows): a thread of its own reads,
    and one still waiting when the command is done ends with it."""
    import queue
    import threading
    got = queue.Queue()

    def read():
        try:
            part = os.read(fd, 65536)
            while part:
                got.put(part)
                part = os.read(fd, 65536)
        except OSError:
            pass
        got.put(b"")
    threading.Thread(target=read, daemon=True).start()

    def more(left):
        try:
            return got.get(timeout=max(0, left))
        except queue.Empty:
            return None
    return more


def _parts(fd):
    """P353: a function that gives the next part of an open file that may stay open for ever: its bytes, b"" at its
    end, None when nothing came within the seconds it is given. None in place of the function for a file that always
    answers (a file on the disk, the null device)."""
    mode = os.fstat(fd).st_mode
    if not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode) or os.isatty(fd)):
        return None
    if sys.platform == "win32":
        try:
            return _peeked(fd)
        except OSError:
            return _threaded(fd)
    import select

    def more(left):
        return os.read(fd, 65536) if select.select([fd], [], [], max(0, left))[0] else None
    return more


def read_input(stream, seconds=None):
    """P353: the text of standard input, or None when nothing whole came within the limit. Whole is what was closed, as
    ever, or one JSON object on an input that is left open: that one is taken as soon as nothing follows it. P302: a
    byte order mark before it, as a Windows PowerShell pipe can put there, is no part of it."""
    try:
        more = _parts(stream.fileno())
    except (AttributeError, OSError, ValueError):          # no file under it (a caller's own text): it never waits
        more = None
    if more is None:
        return stream.read().removeprefix("\ufeff")
    end, raw = time.monotonic() + (INPUT_LIMIT_SECONDS if seconds is None else seconds), b""
    while True:
        left, whole = end - time.monotonic(), _is_whole(raw)
        part = more(min(left, 0.1) if whole else left)
        if part:
            raw += part
        elif part is not None or whole:
            return raw.decode("utf-8-sig", "replace")
        elif time.monotonic() >= end:
            return None


def _left_open():
    """P353: the one line for a `status` whose input did not come whole, and a call that works, in each system's form."""
    head = (f"pitboard: status got no whole input in {INPUT_LIMIT_SECONDS} s and its input was left open, so it shows "
            "no count. ")
    from . import leave
    if os.name == "nt":
        return leave.kept(f"{head}In PowerShell run: $null | {leave.ps_pitboard(store.home())} status")
    return leave.kept(f"{head}Run: {_own_word()} status </dev/null")


def _status_input(stdin):
    try:
        if stdin is None or stdin.isatty():
            return {}
        text = read_input(stdin)
        if text is None:                                   # never a count for a lane it could not tell
            raise Fail(2, _left_open())
        obj = json.loads(text or "{}")
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


SEG_MARK = "pitboard-seg 1"
SEG_KEEP_DAYS = 7
_SEG_SID = re.compile(r"[a-z0-9-]{1,64}")


def segment_path(sid):
    return os.path.join(store.home(), "state", sid + ".seg")


def _keep_segment(t0_ns, inp, sid, key, segment, until, plain, more=()):
    """P54: the finished segment for the status line wrapper to show without starting Python. Kept only when the
    wrapper handed over the session id and session name it found in the input (PITBOARD_WRAPPER_SID and
    PITBOARD_WRAPPER_NAME; the file stores exactly that name, so one text decides) and its id is this session's. It
    holds the version that wrote it, the time its text stays true until, the moment the launcher started, NO_COLOR as
    the wrapper reads it, and every file whose change can change the segment, each with whether it was there. The
    wrapper's cut is checked against the one real parse of the same input: when the name it handed over is not the
    input's own session_name (a space after a colon, the key only inside another object, a name that is not a
    string), no file is kept, which costs time and never truth. Its
    own file time is the moment the launcher started, before it read anything: a file changed after that is newer, and
    the wrapper runs Pit Board again, so a count read before a change is never shown after it. It holds the count and
    the age the segment shows, never an ask's words."""
    name = _wrappers_name(sid, inp)
    if until is None or name is None:
        return
    h = store.home()
    deps = [lane.map_path(), os.path.join(h, "config.json"), store.log_path(key),
            os.path.join(launch._claude_dir(), "plugins", "installed_plugins.json"),
            os.path.join(h, "update"), os.path.join(h, "pitboard", "launch.py"), os.path.join(h, "bin", "pitboard"),
            *more]
    lines = [f"{SEG_MARK} {__version__} {until} {t0_ns // 10**9} {1 if plain else 0} {len(deps)}".encode(), name,
             segment.encode("utf-8")]
    lines += [(b"+ " if os.path.exists(d) else b"- ") + os.fsencode(d) for d in deps]
    if _write_kept(segment_path(sid), lines, t0_ns):
        _prune_segments(os.path.dirname(segment_path(sid)), t0_ns)


def _wrappers_name(sid, inp):
    """P54: the session's name as the wrapper cut it, its bytes; None when no wrapper handed over this session's id and
    a name that is the input's own."""
    envb = getattr(os, "environb", None)                # the name's bytes as the shell had them, whatever the locale
    if envb is None:                                    # Windows has no environb: its environment is text, and the
        envb = {k.encode("utf-8", "surrogatepass"): v.encode("utf-8", "surrogatepass")    # Windows wrapper hands the
                for k, v in os.environ.items() if k == "PITBOARD_WRAPPER_NAME"}             # name over as the text it cut
    name = envb.get(b"PITBOARD_WRAPPER_NAME")
    if name is None or os.environ.get("PITBOARD_WRAPPER_SID") != sid or not _SEG_SID.fullmatch(sid or ""):
        return None
    return name if _same_name(name, inp) else None


def _write_kept(path, lines, t0_ns):
    """One of the wrapper's files, whole or not at all, with the moment the launcher started as its file time. P351: the
    disk is not waited for, since a redraw pays for that each time: what a power cut leaves of it fails the wrapper's
    checks, and Pit Board is run."""
    if any(b"\n" in x or b"\r" in x for x in lines):
        return False
    from . import leave
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        os.unlink(tmp)
    except FileNotFoundError:
        pass
    leave.write_new(tmp, b"\n".join(lines) + b"\n", 0o600, sync=False)
    try:
        os.utime(tmp, ns=(t0_ns, t0_ns))              # set before the rename: never seen newer than the read
        leave._move(tmp, path)                        # P288
    except OSError:
        try:
            os.unlink(tmp)                            # nothing of ours is left beside it
        except OSError:
            pass
        raise
    return True


def _keep_last(t0_ns, inp, sid, out, zone_name):
    """P351: the answer of this read, in words that hold its time, for a redraw whose own read is not done within the
    wrapper's cap (winline.last_read shows it, and says how the file is read). Two forms, for the day of the read and
    for any other day, since `4:12 PM` alone would make yesterday's count look like today's. The time is the moment
    the launcher started, before anything was read. An answer that is no count (a read that could not be made) is kept
    too, its time before it: the last count must not hide it. The file's name and first line are a kept segment's, so
    whatever takes those away, in every version, takes this one; the 0 says it is never true without its time."""
    name = _wrappers_name(sid, inp)
    if name is None:
        return
    tz = timefmt.zone(zone_name)
    read = contract.ts_of(datetime.fromtimestamp(t0_ns / 10**9, timezone.utc))
    day = contract.parse_ts(read).astimezone(tz).date()
    first, after = (int(timefmt._local(tz, d.year, d.month, d.day, 0, 0).timestamp())
                    for d in (day, day + timedelta(days=1)))
    lines = [f"{SEG_MARK} {__version__} 0 {t0_ns // 10**9} {int('NO_COLOR' in os.environ)} 0 {first} {after - 1}", None]
    for when in (timefmt.show(read, tz, contract.parse_ts(read)), timefmt.whole(read, tz)):
        lines.append(f"{out.message or 'no open ask'}, read {when}" if getattr(out, "ok", True)
                     else f"At {when}: {out.message}")
    _write_kept(segment_path(sid + "-last"), [name if x is None else x.encode("utf-8") for x in lines], t0_ns)


def _same_name(cut, inp):
    """P54: the wrapper's cut of the name (the JSON text between the quotes) is the input's own top-level session_name,
    or both say there is none."""
    try:
        text = cut.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if "session_name" not in inp:
        return text == ""
    if not isinstance(inp["session_name"], str):
        return False
    try:
        return json.loads('"' + text + '"') == inp["session_name"]
    except ValueError:
        return False


def drop_segment(sid):
    """P31: a session's kept segment, and its last count (P351), go when the session ends. Only a file of the name and
    first line Pit Board gives it (as _prune_segments); a link, or a file that cannot be read, stays. Never raises,
    makes no folder."""
    if not _SEG_SID.fullmatch(sid or ""):
        return
    for p in (segment_path(sid), segment_path(sid + "-last")):
        try:
            if os.path.islink(p):
                continue
            with open(p, encoding="utf-8", errors="replace") as f:
                first = f.readline()
            if first.startswith(SEG_MARK + " "):
                os.unlink(p)
        except OSError:
            pass


def _prune_segments(folder, now_ns):
    """P54: a session's segment file goes when another version wrote it, or when it is older than SEG_KEEP_DAYS (its
    session is long over; if it is not, the next redraw writes it again). So the folder holds about two small files per
    session of the last week (P351). Only files of the name and first line Pit Board gives them; one that cannot be
    read stays."""
    cut = now_ns - SEG_KEEP_DAYS * 86400 * 10**9
    for n in os.listdir(folder):
        if not n.endswith(".seg") or not _SEG_SID.fullmatch(n[:-4]):
            continue
        p = os.path.join(folder, n)
        try:
            if os.path.islink(p):
                continue
            with open(p, encoding="utf-8", errors="replace") as f:
                first = f.readline()
            if not first.startswith(SEG_MARK + " "):
                continue                              # not ours by its first line: never removed
            if os.lstat(p).st_mtime_ns >= cut and first.split(" ")[2:3] == [__version__]:
                continue
            os.unlink(p)
        except OSError:
            continue


def _launch_ns():
    """P54: when the launcher started, from its own marker; None from a launcher before 0.1.3 (no file is kept)."""
    v = os.environ.get("PITBOARD_LAUNCH_NS") or ""
    return int(v) if v.isdigit() and int(v) <= time.time_ns() else None


def _note_session_name(sid, name, row):
    """G10.6: session_name sets lane_name only, at most once a minute per session. Returns None when nothing is left to
    note, else the time (seconds since 1970) the name is due to be noted (P54: the kept segment ends then)."""
    name = contract.kept_name(name) if isinstance(name, str) else None                             # P358: as it is kept
    if not name or row.get("lane_name") == name:
        return None
    seen_path = os.path.join(store.home(), "state", "statusline-seen.json")
    seen = store.read_json(seen_path, {})
    seen = seen if isinstance(seen, dict) else {}
    now = contract.now_ts()
    last = seen.get(sid)
    if isinstance(last, str) and contract.TS.match(last):
        if (contract.parse_ts(now) - contract.parse_ts(last)).total_seconds() < STATUSLINE_SEEN_SECONDS:
            return int(contract.parse_ts(last).timestamp()) + STATUSLINE_SEEN_SECONDS
    lane.resolve(sid, name, lock_timeout=0.05, given=False)       # P299
    seen[sid] = now
    store.own_dir(os.path.dirname(seen_path))
    store.write_json_atomic(seen_path, seen)
    return None


def _unread(out, why, path=None):
    """P66: the status line's answer for a read that could not be made: said, with the one command that says more
    (`version` names what and where), never nothing and never kept for the wrapper. `status --json` says ok false,
    and null for the asks and their ids, never an empty list. The exit stays 0: the wrapper shows what was printed."""
    head = f"Pit Board could not read its asks ({why})"
    from . import leave, winline
    if winline.on_windows() and winline.shut(store.home(), path):       # P330: the step that opens it, not `version`
        out.message = winline.closed_words(store.home())
    elif os.name == "nt":                                     # P200: the status line's step by ruling B
        out.message = leave.launcher_step(head, "version", store.home())
    else:
        out.message = head + leave._copy_cmd(launch._home(), "version")
    out.ids, out.asks, out.ok, out.data = None, None, False, {"could_not_read": why}
    return out


def _no_lane(out, key):
    """P337: the status line's answer for a lane key this computer does not know. The exit stays 0 (G10.4)."""
    out.message = f"Pit Board: no lane {key} on this computer"
    out.ids, out.asks, out.ok, out.data = None, None, False, {"no_lane": key}
    return out


def _not_recorded(out, sid):
    """P346: the status line's answer for a session the lane map does not hold yet and whose name gives no one lane.
    Never another lane's count, never nothing. The exit stays 0 (G10.4)."""
    out.message = "Pit Board: this session is not recorded yet"
    out.ids, out.asks, out.ok, out.data = None, None, False, {"not_recorded": sid}
    return out


def cmd_status(args, stdin=None):
    """G10: one line, no newline; never fails loudly (G10.4), but for an input that stays open (P353), which the status
    line's own script never gives. Nothing only when the reads were made and nothing is open (P66): a read that could
    not be made is said in the segment's place."""
    out = Out("")
    out.raw, out.nonl = True, True
    t0, inp, sid, new, cfg = _launch_ns(), {}, None, False, {}
    try:
        inp = _status_input(sys.stdin if stdin is None else stdin)
        sid = inp.get("session_id") if isinstance(inp.get("session_id"), str) else None
        from . import leave
        if leave.part_home():                             # P397: said, never another folder's count or nothing
            return _unread(out, f"PITBOARD_HOME is not a full path: {leave.part_home()}")
        if leave.away(store.home(), "", ""):              # P411
            return _unread(out, "its home is a link to a folder that is not there")
        key, mapped, new = None, False, False             # new: a session the map does not hold; nothing is written
        name = None                                       # P299: the present name of a session the map holds
        if sid and not args.lane:
            try:
                rows = lane.read_map()
            except lane.MapUnread as e:                   # P103: never written over; P66: said
                return _unread(out, "lane map: " + e.why)
            row = rows.get(sid)
            if row is not None and not (isinstance(row, dict) and contract.LANE_KEY.match(str(row.get("lane", "")))):
                return _unread(out, "lane map: no lane in this session's row")   # a missing field is not "no session"
            if row is not None:
                key, mapped, name_due = row["lane"], True, None
                name = next((x for x in (inp.get("session_name"), row.get("lane_name"))
                             if isinstance(x, str) and x.strip()), None)
                try:
                    name_due = _note_session_name(sid, inp.get("session_name"), row)
                except Exception:  # noqa: BLE001 - the segment still prints; no segment is kept
                    mapped = False
            else:                                         # P346: its start hook runs beside this, or has not run
                new = True
                if not os.environ.get("PITBOARD_LANE"):
                    key = lane.not_yet_recorded(rows, sid, lane.lane_name(inp.get("session_name")))
                    if key is None:
                        return _not_recorded(out, sid)
        if key is None:
            try:                                          # P346: never by another session's id in the environment
                key = lane.find(args.lane, {"PITBOARD_LANE": os.environ.get("PITBOARD_LANE")} if new else None)
            except lane.NoLane as e:                      # no lane: nothing; a map that could not be read: said (P66)
                unread = e.__cause__
                return (_unread(out, "lane map: " + unread.why) if isinstance(unread, lane.MapUnread)
                        else _not_recorded(out, sid) if new else out)
            try:
                if not lane.known(key):                   # P337: said in the count's place, never nothing
                    return _no_lane(out, key)
            except lane.MapUnread as e:
                return _unread(out, "lane map: " + e.why)
        cfg = store.config()
        st = store.peek_state(key, cfg) if new else store.read_state(key, cfg, lock_timeout=0.05)
        now = datetime.now(timezone.utc)
        plain = render.plain_wanted(args.plain)           # P301: its pipe is Claude Code's, which draws the colour
        other = lane.of_its_name(key, name, cfg)          # P299: what waits in the lane its name now gives
        hurt = {k: store.damage(k, s) for k, s in [(key, st)] + ([other] if other else [])}              # P354: said
        says = {k: _segment_words(k, d) for k, d in hurt.items() if d and not d["seen"]}                 # until seen
        from . import page

        def segment(way):
            return render.status_segment(st, now=now, plain=plain, cfg=cfg, other=other, hurt=says.get(key, ""),
                                         its=says.get(other[0], "") if other else "", way=way)
        known = bool(args.plain) or page.click_known() and not plain            # P88 (b): else `pb` is named beside it
        out.message = segment("" if known else page.TYPE_PB)
        out.asks = [a for a in st["asks"] if a["status"] == "open"]
        out.ids = [a["ask"] for a in out.asks]
        there = other[1] and other[1]["asks"] if other else []           # None: that lane could not be read
        if there is None or there:
            out.data = {"other_lane": {"lane": other[0], "open": None if there is None else len(there)}}
        out.data = dict(out.data, **_damaged(hurt))
        from . import alarm                               # P340 (b), (d): what waits elsewhere, or that it has not run
        told, told_until, told_files = alarm.staying(now.timestamp())
        note = None
        if (out.asks or there or says) and not plain:     # P88: the count is a door: a link to the page of every
            #                                               lane's open asks, where the terminal passes links
            try:
                if not new and not all(page.says(render.log_said(k, hurt[k])) for k in says):
                    page.rebuild_quietly()
                address, note = page.door(write=not new)
            except Exception:  # noqa: BLE001 - P66: the asks were read; the segment prints, with no link
                address, note = None, None
            if known and not address:                     # no page to open: the way that is left
                out.message = segment(page.TYPE_PB)
            if address:
                out.data = dict(out.data, page=page.path(), link=address)
                out.message = page.link(out.message, address)
            if note:                                      # a page that could not be written anew: said, never kept
                out.message += " · " + note
        if told:
            out.message += (" · " if out.message else "") + told
        fell = os.environ.get("PITBOARD_LAUNCH_UNREAD")   # P145: the launcher could not read this, and ran a version
        if fell:                                          # all the same: said, with `version`, which names it; not kept
            from . import leave
            head = (out.message + " · " if out.message else "") + "Pit Board could not read one of its files"
            out.message = (leave.launcher_step(head, "version", store.home()) if os.name == "nt"
                           else head + leave._copy_cmd(launch._home(), "version"))
            out.data = dict(out.data, launcher_could_not_read=fell)
        if mapped and not fell and t0 is not None and not args.plain and not note and (not told or told_until) and there is not None:
            try:
                until = render.segment_until(st, now, cfg, other=other, hurt=bool(says))
                if until is not None and told_until:
                    until = min(until, int(told_until))
                if until is not None and name_due is not None:
                    until = min(until, name_due)          # a rename waiting for its minute is noted when it is due
                _keep_segment(t0, inp, sid, key, out.message, until, plain,
                              told_files + ([store.log_path(other[0])] if other else [])      # P299: there or not
                              + [store.seen_path(k) for k, d in hurt.items() if d])           # P354: marked, or no more
            except Exception:  # noqa: BLE001 - the segment still prints; the next redraw runs Pit Board again
                pass
    except Fail:                                          # P353: said on standard error, by main
        raise
    except store.Unread as e:                             # P66: an error is never shown as nothing
        _unread(out, f"{e.what}: {e.why}", e.path)
    except Exception as e:  # noqa: BLE001
        _unread(out, type(e).__name__, getattr(e, "filename", None))
    finally:
        try:                                              # P351: the answer, for a redraw that cannot wait for its own
            if t0 is not None and not new and not (args.lane or args.plain or args.json):
                _keep_last(t0, inp, sid, out, cfg.get("display_tz"))
        except Exception:  # noqa: BLE001 - the segment still prints
            pass
        try:
            store.clear_leftovers()                       # P62: what a run cut at a write left, once it is old
        except Exception:  # noqa: BLE001
            pass
    return out


def _home_unread(h, theirs, unread, named, setup_mod):
    """P283: setup's stop where the read of its home could not read a folder there. That folder is never said to be
    not Pit Board's and nothing is to be moved out of it; the one next step fits the cause, and a path this system
    cannot hold gets W-SEGMENT's words, which name the character."""
    from . import leave, winline
    first, e = unread[0]
    where = h if first == "." else os.path.join(h, *first.split("/"))
    odd = setup_mod.windows_odd(h) if sys.platform == "win32" else None
    if odd is not None:
        raise Fail(6, f"pitboard: setup: {setup_mod.odd_words(h, odd)}")
    if first == "." and isinstance(e, NotADirectoryError):
        cause = "it is a file, not a folder"
        step = ("Set PITBOARD_HOME to a new, empty folder" if named
                else "Rename that file, so that setup can make its folder there")
    elif isinstance(e, PermissionError):
        cause, step = setup_mod.why(e), "Make that folder readable by this user"
        if winline.on_windows():                              # P330: the step by its command, alone on its line
            raise Fail(6, f"pitboard: setup: stopped: Pit Board's home is {winline.CLOSED}.\n"
                          f"  could not read: {leave.unread_text(h, unread)}\n"
                          f"  home: {leave._short(h)}\nNothing changed.",
                       tell=[f"Pit Board's setup changed nothing: its home, {leave.path_in(h)}, is {winline.CLOSED}. In a "
                             'Command Prompt opened with "Run as administrator", run the command below, '
                             f"{setup_mod.NEXT}\n{leave.kept(winline.open_step(h))}"])
    else:
        cause, step = setup_mod.why(e), "Put that right"
    if theirs:
        step += ", and move what is not Pit Board's out of that home"
    raise Fail(6, "pitboard: setup: stopped: Pit Board could not read its home.\n"
                  f"  could not read: {leave.unread_text(h, unread)}\n"
                  + (f"  not Pit Board's: {leave.foreign_text(theirs)}\n" if theirs else "")
                  + f"  home: {leave._short(h)}\nNothing changed.",
               tell=[setup_mod.told(f"changed nothing: it could not read {leave.path_in(where)} ({cause})", step)])


def cmd_setup(args):
    """G18.1: a numbered plan; nothing changes without --apply. Milestone 1 has --minimal only. On Windows the status
    line wrapper is statusline.py, run by one line both of Windows' shells read alike (W-SEGMENT; P180's stop lifted)."""
    from . import leave, setup as setup_mod
    if args.folder and args.no_auto_update:                   # P349: that road never touches the account's settings
        raise Fail(2, "pitboard: --no-auto-update goes with setup --minimal: setup for one folder never changes that switch")
    if not (args.folder and args.undo):                       # P40: a home for Pit Board alone, before any write
        h = store.home()
        named = (bool(os.environ.get("PITBOARD_HOME"))        # P132: the next step fits the home that was refused,
                 and os.environ.get("PITBOARD_LAUNCH_HOME") != os.environ.get("PITBOARD_HOME"))   # P134: by the
        # person, that is: a home's own copy names its home for the call, and that is no setting of the person's
        answer, err = leave.home_folder_answer(h)             # P312: yes, no, or could not tell (refused as yes)
        theirs, unread = ([], []) if answer != "no" else leave.home_read(h)
        if unread:                                            # P283: what could not be read is never "not ours"
            _home_unread(h, theirs, unread, named, setup_mod)
        why = {"yes": "it is your home folder", "could not tell": leave.cannot_tell_text(h, err)}.get(answer) or (
            "it holds things that are not Pit Board's: " + leave.foreign_text(theirs) if theirs else "")
        if why:                                               # short lines: the reason is never cut off
            said = (f"Pit Board's setup changed nothing: its home, {leave.path_in(h)}, "
                    "is not a folder for Pit Board alone")
            head = "Pit Board's home is not a folder for Pit Board alone"
            if answer == "could not tell":                    # P312: said as it is, never "it is your home folder"
                head = "whether Pit Board's home is your home folder could not be read"
                tell = [f"Pit Board's setup changed nothing: {leave.cannot_tell_text(h, err, told=True)}, so it "
                        "refused. " + ("Unset PITBOARD_HOME, or set it to a new, empty folder this user can read."
                                       if named else "Set PITBOARD_HOME to a new, empty folder this user can read, "
                                       "then run setup once more.")]
            elif answer == "yes":                             # and the variable is spoken of only where it is set
                tell = [f"{said}: it is your home folder. " + ("Unset PITBOARD_HOME, or set it to a new, empty folder."
                                                               if named else "Pit Board's home must be a folder of its own.")]
            else:
                tell = [f"{said} ({why}). Move what is not Pit Board's out of that folder, then run setup once more."]
                if named:
                    tell.append("Or unset PITBOARD_HOME, or set it to a new, empty folder: asks kept in the refused "
                                "folder stay in it and are not shown from another folder.")
            raise Fail(2, f"pitboard: setup refused: {head}.\n"
                          f"  why: {why}\n  home: {leave._short(h)}\nNothing changed.", tell=tell)
    if not (args.folder and args.undo):                       # P128: setup makes no change it cannot record
        fault = setup_mod.record_fault(store.home())
        if fault:
            rec = os.path.join(store.home(), leave.SETUP_RECORD)
            raise Fail(6, "pitboard: setup: stopped: its own record of what it changed cannot be read.\n"
                          f"  where: {leave._short(rec)}\n  why: {fault}\n"   # short lines: none is cut
                          "Setup makes no change it cannot record. Nothing changed.",
                      tell=[setup_mod.told(f"changed nothing: its own record of what it changed, {leave.path_in(rec)}, "
                                           "cannot be read", leave.record_step(store.home()))])     # P283
    if args.folder:
        return _setup_folder(args)
    if args.undo:
        raise Fail(2, "pitboard: setup --undo goes with --folder DIR")
    if not args.minimal:
        raise Fail(2, "pitboard: this release has setup --minimal only (config, stable launcher, "
                      "status line); the full setup comes in 0.2.0")
    switch = not args.no_auto_update                          # P349
    try:
        items = setup_mod.plan_minimal(switch=switch) + setup_mod.alarm_item()
        # P65: what will refuse is asked before the first write; P374: what gave no answer is said in the plan
        unasked = setup_mod.unasked_said(setup_mod.ask_first(items) or ())
    except ValueError as e:
        raise Fail(6, f"pitboard: setup: {e}", tell=getattr(e, "tell", None))
    except OSError as e:                                      # P65: never a bare system error
        raise Fail(6, "pitboard: setup: stopped while reading for its plan.\n"
                      + (f"  where: {leave._short(e.filename)}\n" if isinstance(e.filename, str) else "")
                      + f"  why: {setup_mod.why(e)}\nNothing changed.",
                   tell=[setup_mod.told("changed nothing: it could not read "
                                        + (leave.path_in(e.filename) if isinstance(e.filename, str) else "a file")
                                        + f" for its plan ({setup_mod.why(e)})", "Put that right")])
    applied = None
    tell = setup_mod.must_hear(items, store.home())           # P28
    went_on = args.apply and _own_eyes(args, (unasked + setup_mod.describe(items)).split("\n")[:-1], tell)
    if args.apply:
        late = setup_mod.moved(items)                         # P381: the person's Enter can come long after the plan
        if late:
            raise Fail(6, "pitboard: setup: " + late[0], tell=late[1])
        fresh, made = not os.path.lexists(store.home()), False
        before = setup_mod.HomeBefore(store.home(), items)    # P391
        try:
            _make_home(setup_mod)
            made = True
            if any(i.action == setup_mod.SPEAKER_LATER for i in items):   # P217: named now that the home is made
                items = setup_mod.plan_minimal(switch=switch) + setup_mod.alarm_item()
                before.watch(items)
            applied = setup_mod.apply(items)
        except setup_mod.Stop as e:                           # P391: the second plan's: only the home was made
            left = [f"Left on disk: {leave._short(p)}" for p in before.take_back()[:1]] or ["Nothing changed."]
            raise Fail(6, "pitboard: setup: " + str(e).replace("Nothing changed.", left[0]), tell=e.tell)
        except setup_mod.Stopped as e:                        # P65: what it left on disk and the one next step
            if not e.done and not e.kept:                     # P391: nothing changed, once the home is as it was
                e.kept = before.take_back()
            text, tell = setup_mod.stopped_text(e, store.home(), fresh)
            code = 130 if isinstance(e.error, setup_mod.CtrlC) else 6                 # P398
            raise Fail(code, "pitboard: setup: " + text, tell=tell)
        except OSError as e:
            if made:
                raise
            text, tell = setup_mod.home_stop_text(e, store.home(), before.take_back())
            raise Fail(6, "pitboard: setup: " + text, tell=tell)
        left = any(i.name == "status line setting" and i.action.startswith("keep (it names") for i in items)
        back = setup_mod.read_back(setup_mod.claude_settings_path(), setup_mod.wrapper_path())
        if back is not True and not left:                     # P99 (b): Done only after the setting is read back
            said = setup_mod.describe(items, applied).rsplit("\n", 1)[0]
            where = leave._short(setup_mod.claude_settings_path())
            how = (" could not be read back" if back is None else
                   " was read back, and it is not taken as the path of Pit Board's wrapper")
            raise Fail(6, said + "\nNOT done: the status line setting in " + where + how + ".\nThe steps above were applied.",
                       tell=[f"Pit Board's setup applied its steps, but the status line setting in "
                             f"{leave.path_in(setup_mod.claude_settings_path())}{how}. "
                             + (f"{leave._again_said([store.home()])} uninstall shows how to take them back."
                                if os.name == "nt" else              # P200 (P184): the home's own copy, in words
                                f"`{leave.typed('uninstall')}` shows how to take them back.")])
        _commands_run(setup_mod, setup_mod.describe(items, applied).rsplit("\n", 1)[0])    # P63 (c): the last act
    out = Out(("" if args.apply else unasked) + setup_mod.describe(items, applied),
              data={"items": [i.as_dict() for i in items], "applied": args.apply})
    aside = next((i.bak[len(i.path):] for i in items if i.own and i.bak), setup_mod.LATER)       # P411
    tell = [ln.replace(setup_mod.LATER, aside) for ln in tell]
    out.tell = tell if applied and not went_on else []        # P28: with no terminal, the last thing printed
    return out


ALARM_TOOL = "pit-board"                                      # P340: Pit Board's name in the alarm's list of tools


def alarm_waits(cfg=None):
    """P340 (a), (i): what the alarm asks Pit Board for: every lane's open urgent and blocking asks, each a mark, a time
    asked and a deadline; how many lanes could not be read; and how to see them. No title, lane or name leaves here, but
    under `once` (P354): each lane whose log could not be read whole and is not marked as seen, with a mark that changes
    with the damage; its `detail`, for a terminal only, names the lane, the file and the step.
    Read as the list of every lane reads: no lock, no write in a lane."""
    import hashlib
    from . import page
    _, asks, unread, damaged = page.collect(cfg or store.config())
    home = store.home()
    if os.path.realpath(home) != os.path.realpath(os.path.join(os.path.expanduser("~"), ".pitboard")):
        see = "type /board in a Claude Code session"          # its path is the person's own: it can hold a name
    else:
        see = r"%USERPROFILE%\.pitboard\views\asks.html" if os.name == "nt" else "~/.pitboard/bin/pitboard list --all-lanes"
    return {"waits": [{"id": hashlib.sha256(f"{a.get('lane')} {a.get('uid')}".encode()).hexdigest()[:16],
                       "since": a.get("asked_at"), "deadline": a.get("deadline")}
                      for a in asks if a.get("severity") in ("urgent", "blocking")],
            "unread": len(unread), "one": "ask waits on you", "many": "asks wait on you", "see": see,
            "once": [_once(key, d, see) for key, d in damaged.items() if not d["seen"]]}


def _alarms_word():
    """P422: the alarm's detail is read at a terminal of the person's own, so its command is the home's own copy (bare
    where the home holds none). The alarm says the account's home as ~ and many spaces as one: so the path is said from
    ~, with a backslash before each sign of the shell's and no quotes, which holds in the line it shows."""
    copy = os.path.join(store.home(), "bin", "pitboard")
    if not os.path.isfile(copy):
        return "pitboard"
    said = lane._short(copy)
    tilde = "~/" if said.startswith("~/") else ""
    return tilde + re.sub(r"([^\w/.-])", r"\\\1", said[len(tilde):])


def _once(key, damage, see):
    import hashlib
    detail = [f"{render.log_said(key, damage)}: {lane._short(store.log_path(key))}"]
    if os.name != "nt":                                       # there `see` is the page, which holds the step (P200)
        detail += [render.SEEN_ASK, _alarms_word() + f" list --lane {key} --seen"]
    which = json.dumps([key, store.which(store.peek_state(key))])
    return {"id": hashlib.sha256(which.encode()).hexdigest()[:16], "one": "lane's log could not be read whole",
            "many": "lanes' logs could not be read whole", "see": see, "detail": detail}


def alarm_join():
    """P340 (g): only from a setup the person agreed to."""
    from . import alarm
    env = {"PITBOARD_HOME": store.home()}
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        env["CLAUDE_CONFIG_DIR"] = os.environ["CLAUDE_CONFIG_DIR"]
    program = os.path.join(store.home(), "pitboard", "launch.py")
    return alarm.join(ALARM_TOOL, __version__, [sys.executable, "-I", program, "alarm", "--waits"], env,
                      folder=store.home(), files=[program, os.path.join(store.home(), "bin", "pitboard")])


def cmd_alarm(argv, stdout, stderr):
    """P340: `pitboard alarm ...` is the alarm's own command line, run by the copy that is installed (the highest any
    tool brought). --waits is Pit Board's answer to it; it also writes the page anew where hold files show on it."""
    import subprocess
    from . import alarm, page
    if argv == ["--waits"]:
        stdout.write(json.dumps(alarm_waits()) + "\n")
        try:
            if page.holds_shown() or alarm.others() != ([], []):
                page.rebuild_quietly()
        except Exception:  # noqa: BLE001 - the answer is out; the page is written anew at the next ask
            pass
        return 0
    there = alarm.here("alarm.py")
    if not os.path.isfile(there):
        stdout.write("Windstorm's alarm is not set up here. Setup makes it: its plan names it first.\n")
        return 0 if not argv else 1
    r = subprocess.run([sys.executable, "-I", there] + argv, stdin=subprocess.DEVNULL, capture_output=True)
    stdout.write(r.stdout.decode("utf-8", "replace").replace("\r\n", "\n"))
    stderr.write(r.stderr.decode("utf-8", "replace").replace("\r\n", "\n"))
    return r.returncode


def _commands_run(setup_mod, said):
    """P63 (c): setup's last act is the check the commands themselves make; "Done" and exit 0 only where it passes.
    The steps above were applied either way, as in P99 (b)."""
    state, unread = setup_mod.commands_run(store.home())
    if state == "found":
        return
    why = (f"whether its commands will run could not be read ({unread}). Put that right, then run setup again."
           if state == "unread" else "its commands will not run yet: Claude Code has no installed copy of Pit Board. "
           "Install it with the two lines above, then run setup again.")
    raise Fail(6, said + "\nThe steps above were applied.\n" + setup_mod.not_running_text(state, unread),
               tell=[f"Pit Board's setup applied its steps, but {why}"])


def _own_eyes(args, shown, tell):
    """P28: at the person's own terminal, what they must hear is shown before anything changes and the command goes
    on only on Enter alone (True). With no terminal, or for `--json`, nothing is asked (False): the caller prints
    the block last. Anything but Enter alone ends the command here, nothing changed."""
    from . import leave
    stdin, stdout = getattr(args, "io", (sys.stdin, sys.stdout))
    if not tell or args.json or not leave.at_terminal(stdin, stdout):
        return False
    code = leave.own_eyes(shown, tell, stdin, stdout)
    if code is not None:
        raise Fail(code, "")
    return True


def _make_home(setup_mod):
    """P48 (the family's rules 23 and 8): setup records that it made the home, before its first write in it, so the
    leave takes away only a home Pit Board made; a folder that was there before setup is the person's."""
    setup_mod.hold()                                          # P398
    fresh = not os.path.lexists(store.home())
    h = store.ensure_home()
    if fresh:
        setup_mod.note(h, made_home=True)
    return h


def _setup_folder(args):
    """G18.1 folder mode: plan (default), --apply, or --undo, for one folder."""
    from . import folder as folder_mod
    plugin = args.plugin or folder_mod.PLUGIN           # --undo with --folder: main() hands it to uninstall
    for path in (args.folder, os.path.realpath(args.folder), store.home()):       # P420: its lines name these, and
        leave_mod().told(path)                                                    # files under them, by themselves
    tell = []
    try:
        if args.apply:
            from . import setup as setup_mod
            folder_mod.precheck(args.folder, plugin=plugin)   # P106: every refusal before the home is made
            tell = folder_mod.must_hear(args.folder, plugin=plugin)        # P28
            if _own_eyes(args, folder_mod.plan(args.folder, plugin=plugin), tell):
                tell = []
            lines = folder_mod.apply(args.folder, plugin=plugin, make=lambda: _make_home(setup_mod))       # P391
            _commands_run(setup_mod, "\n".join(lines))         # P63 (c): for one folder too
        else:
            lines = folder_mod.plan(args.folder, plugin=plugin) + ["Nothing changed. Run again with --apply to do it."]
    except folder_mod.Refused as e:
        raise Fail(2, f"pitboard: setup --folder refused:\n{e}", tell=getattr(e, "tell", None))
    except (OSError, ValueError, RuntimeError) as e:
        raise Fail(getattr(e, "code", 6), f"pitboard: setup --folder: {e}", tell=getattr(e, "tell", None))     # P20
    out = Out("\n".join(lines), data={"folder": args.folder, "applied": bool(args.apply), "undo": bool(args.undo)})
    out.tell = tell                                          # P28: with no terminal, the last thing printed
    return out


def cmd_hook(args, stdin=None):
    """G7: one JSON object or nothing on stdout; exit 0 (INV6), but where a file of the code is not there (P396) or
    damaged (P417)."""
    from . import hooks
    out = Out("")
    out.raw, out.nonl = True, True
    raw, late = None, f"did not come whole in {INPUT_LIMIT_SECONDS} s"
    try:
        raw = _RUN["raw"] = read_input(sys.stdin if stdin is None else stdin)
    except Exception as e:  # noqa: BLE001 - P417
        late = f"could not be read: {type(e).__name__}"          # P353: the session goes on, and the hook log
    obj = (hooks.handle(args.event, raw) if raw is not None      # says why; P302 (b): and the agent is told
           else hooks.not_read(args.event, f"its input {late}: nothing done", f"it {late}"))
    if obj is not None:
        out.data = {"told": obj.pop(hooks.TOLD, None)}                           # P338: for main, never printed
        out.message = json.dumps(contract.shown_all(obj), ensure_ascii=False)    # P123: what a session reads
    return out                                                   # P417: any error goes up, to _hook_fault


def cmd_show(args):
    ref = _ask_ref(args.id)                           # P337: bad usage (exit 2) is said before the lane is looked up
    ctx = _Ctx(args)
    found = store.matching(store.all_asks(ctx.key).values(), ref)
    if not found:
        raise Fail(4, f"pitboard: {ref} not found in this lane")
    tz = timefmt.zone(ctx.cfg["display_tz"])
    width = render.width_of()              # P89: every line is wrapped at the width, in a terminal and a pipe alike
    lines, events = [], []
    if len(found) > 1:     # P75: every ask under the ID, each with its uid
        lines += render.wrap(f"{ref} names {len(found)} asks in this lane: an older copy of Pit Board gave the "
                             "number twice.", width)
        lines += render.wrap(f"A command needs the uid of the one you mean in place of {ref}.", width) + [""]
    for n, a in enumerate(found):
        if n:
            lines.append("")
        mine = _events_of(ctx.key, a["uid"])
        events += mine
        for k, v in a.items():
            if v in (None, "", [], {}):
                continue
            if isinstance(v, str) and contract.TS.match(v):
                v = timefmt.show(v, tz)
            elif k == "steps" and isinstance(v, list):     # P89: each step on lines of its own, by its number
                lines.append("steps:")
                for i, step in enumerate(v, 1):
                    lines += render.wrap(f"  {i}. {step}", width, " " * (4 + len(str(i))))
                continue
            elif k == "options" and isinstance(v, list):   # P91
                lines.append("options:")
                for o in render.options_said(a):
                    lines += render.wrap("  " + o, width, "     ")
                continue
            elif isinstance(v, (list, dict)):
                v = json.dumps(v, ensure_ascii=False)
            lines += render.wrap(f"{k}: {v}", width, "  ")
        lines.append("events:")
        for e in mine:
            lines += render.wrap(f"  {timefmt.show(e['ts'], tz)}  {e['type']} by {e['by']}  "
                                 f"{json.dumps(e['data'], ensure_ascii=False)}", width, "      ")
    out = Out(contract.shown("\n".join(lines)), [found[0]["ask"]], found, {"events": events})
    out.raw, out.width = True, width       # P89: never cut; G6.8's cut is for the short views. P123: shown, as main()
    return out


def _own_word():
    """The word a person's line starts with: the home's own copy where it is there, since a terminal of the person's has
    no bare `pitboard` (the plugin's is on the PATH of a Claude Code session only)."""
    from . import leave
    return leave.own_word(store.home())


def _own_line(*words):
    """P216: a person's line that runs the home's own copy with these words: on Windows Python on the home's
    launch.py, in each shell's own form (a terminal has no bare `pitboard`, and no Windows shell runs the sh one)."""
    from . import leave
    if os.name == "nt":
        return str(leave.home_steps(store.home(), *words))
    return leave.kept(" ".join((_own_word(),) + words))                  # P254: printed whole


def _page_late(width):
    """P281: the board's lines on a page that could not be written anew; none where it holds what the lanes say. (a)
    Where something in the page's place is not Pit Board's, they end with the command that says what to do."""
    from . import leave, page
    late, theirs = page.not_anew()
    return (render.wrap(late, width) if late else []) + (
        ["What to do about it is said by this command:"]
        + leave.indented(leave.own_step("pitboard page", store.home(), "page"), "  ").split("\n") if theirs else [])


def cmd_page(args):
    """P88: write the page of every lane's open asks anew, and say where it is: its place and its address, each on a
    line of its own. A page that could not be written is said with the age of the one there, exit 1. P123: its lines
    print whole, so they are marked here: the home's path and the names found beside the page are not Pit Board's."""
    from . import leave, page
    p, address, width = page.path(), page.url(), render.width_of()
    data, seen = {"page": p, "link": address}, {}
    try:
        done = page.rebuild(wait=store.LOCK_WAIT_COMMAND, seen=seen, left=[leave.MOVE_TYPED])      # P288
    except page.NotOurs as e:                              # nothing is written over what is not shown to be ours
        out = Out(contract.shown("\n".join(render.wrap(f"pitboard: the page of every lane's open asks was not written: "
                                                        f"{e.what}:", width)
                                            + ["  " + e.where, "Pit Board writes nothing there."])),
                  data=dict(data, written=False), code=1)
        out.raw = True
        out.tell = [f"Pit Board's page of every lane's open asks was not written: {contract.shown(e.what)} "   # P284:
                    f"({leave.path_in(e.where)}), and Pit Board writes nothing there. "          # what came from outside
                    f"{e.step}, then run:\n{_own_line('page')}"]          # P20  # is shown before the marks go in
        return out
    except Exception as e:  # noqa: BLE001 - whatever stopped the write is named; the old page stays
        if _lost(e):                                           # P396: said by main, with its step
            raise
        old = page.age_text()
        leave.told_of(e)                                       # P420
        lines = render.wrap(f"pitboard: the page of every lane's open asks could not be written anew "
                            f"({type(e).__name__}{'' if leave.move_refused(e) else f': {e}'}).", width)      # P288
        why = None if old else page.seen()[1]              # P23: could not be looked at is not "no page"
        lines += ([f"The page there is {old} old:", "  " + p] if old else
                  [f"Whether a page is there could not be seen ({why}):", "  " + p] if why else ["There is no page."])
        lines += ["Next step: read the same asks in this terminal with"] + leave.indented(     # P200
            leave.own_step("pitboard list --all-lanes", store.home(), "list", "--all-lanes"), "  ").split("\n")
        out = Out(contract.shown("\n".join(lines)), data=dict(data, written=False), code=1)
        out.raw = True
        return out
    how = "written anew just now" if done else "being written by another Pit Board command at this moment"
    names, unread = seen.get("names", {}), (seen.get("unread", []) if done else [])   # the page's own read, said too
    shut = render.wrap(f"{len(unread)} lane{'' if len(unread) == 1 else 's'} could not be read: "
                       f"{', '.join(names.get(k) or k for k in unread)}. {'Its' if len(unread) == 1 else 'Their'} "
                       "asks are not on the page.", width) if unread else []
    damaged = seen.get("damaged", {}) if done else {}                                 # P354
    shut += [ln for key, d in damaged.items() for ln in _damage_lines(key, d, width)]
    out = Out(contract.shown("\n".join(render.wrap(f"The page of every lane's open asks on this computer, {how}:", width)
                                        + ["  " + p, "Its address, for a browser on this computer:", "  " + address]
                                        + shut + page.stranger_lines(page.strangers(), width))),
              data=dict(data, written=bool(done), unknown=[n for n, _ in page.strangers()], unread=unread,
                        **_damaged(damaged)))
    out.raw, out.width = True, width
    return out


def cmd_shortcut(args):
    """P95: where a click on the count opens the asks, and a key's line with its way out. Reads only; needs no lane."""
    from . import shortcut
    found, width = shortcut.views(store.home()), render.width_of()
    out = Out(contract.shown("\n".join(shortcut.lines(found, width))), data={"views": found, "every_view": "pb"})
    out.raw, out.width = True, width
    return out


def cmd_lane(args):
    ctx = _Ctx(args)
    return Out(f"{ctx.key} ({ctx.name})", [], [], {"lane": ctx.key, "lane_name": ctx.name})


def lane_names():
    """Every lane with a log on this computer, {key: name}: the name the lane map holds, else the one in the lane's
    own state, else the key."""
    names = {}
    try:
        for row in lane.read_map().values():
            if isinstance(row, dict) and row.get("lane") and row.get("lane_name"):
                names[row["lane"]] = contract.kept_name(row["lane_name"])
    except lane.MapUnread:                                # the names then come from each lane's own state
        pass
    found = {}
    for key in store.lane_keys():
        st = store.read_json(store.state_path(key))
        found[key] = names.get(key) or (isinstance(st, dict) and st.get("lane_name")) or key
    return found


def cmd_lanes(args):
    """P24: every lane on this computer, by key and name. The one command that names them all."""
    rows = [{"lane": key, "lane_name": name} for key, name in lane_names().items()]
    if not rows:
        return Out("no lane yet", data={"lanes": []})
    return Out("\n".join([f"{len(rows)} lane{'' if len(rows) == 1 else 's'} on this computer:"]
                         + [f"{r['lane']} ({r['lane_name']})" for r in rows]), data={"lanes": rows})


CSV_COLUMNS = ("lane", "lane_name", "machine", "ask", "uid", "status", "kind", "severity", "title",
               "suggested", "steps", "deadline", "detail", "why", "asked_at", "answered_at", "answer",
               "answered_by", "answered_via", "done_at", "done_note", "withdrawn_at", "withdrawn_reason",
               "updated_at", "source", "where", "session_id", "events")
# P125 (G6.2): what a text begins with when a spreadsheet program does not show it as text, and the mark itself
CSV_TEXT_FIRST = ("=", "+", "-", "@", "\t", "\r", "'")


def csv_cell(value):
    """P125: one cell of the CSV export. A text that begins with one of CSV_TEXT_FIRST gets one ' before it, so that
    a spreadsheet program shows the words as text (the mark may show); a program that reads the file takes one '
    off every cell that begins with one (a text that begins with ' gets one too, so that this one rule gives every
    text back).
    A field with nothing in it (None) is left to the writer, which writes an empty cell."""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and value[:1] in CSV_TEXT_FIRST:
        return "'" + value
    return value


def cmd_export(args):
    keys = store.lane_keys() if args.all_lanes else [_Ctx(args).key]
    if args.format == "jsonl":
        events = []
        for k in keys:
            events += [e for e in store.read_log(k)[0] if contract.is_valid(e)]
        return _raw("".join(contract.serialize(e).decode("utf-8") for e in events), data={"events": events})
    import csv
    import io
    asks = []
    for k in keys:
        asks += sorted(store.all_asks(k).values(), key=lambda a: contract.ask_number(a["ask"]))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_ALL)   # P152: every cell, on every Python
    w.writerow(CSV_COLUMNS)
    for a in asks:
        w.writerow([csv_cell(a.get(c)) for c in CSV_COLUMNS])
    return _raw(buf.getvalue(), asks=asks)


def _raw(text, asks=None, data=None):
    out = Out(text, [], asks, data)
    out.raw = True  # printed as is: G6.8 does not cut exported data
    return out


def _generation(root):
    try:
        with open(os.path.join(root, "hooks", "generation.json"), encoding="utf-8") as f:
            g = json.load(f)
        return g if isinstance(g, int) else None
    except (OSError, ValueError):
        return None


def _code_reads(root):
    """P234: False when a file of the version's code (its pitboard folder) refuses to be opened for reading. A folder
    can be looked at while its files cannot be read: a file's own mode, or on Windows an account with the backup
    privilege on, which a look at a folder lets past a deny entry that a read meets. A file or folder not there is
    not this answer's (P64, P232)."""
    folder = os.path.join(root, "pitboard")
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    for name in names:
        if name.endswith(".py"):
            try:
                with open(os.path.join(folder, name), "rb"):
                    pass
            except FileNotFoundError:
                continue
            except OSError:
                return False
    return True

def _installed_words(claude_dir):
    """P64: (the first line's words, the lines under it, the installed version or None, the list's state).
    "installed X" only when Claude Code's plugin list names X and the folder it names is there. Every form begins
    "installed ": the refresh's own check reads the first line (stablecopy.VERSION_LINE), in every version released."""
    n = len(launch.UNREAD)
    rows = launch._registry(claude_dir, True)
    why = [e for _, e in launch.UNREAD[n:]]                  # this read's own failure, by its name
    path = os.path.join(claude_dir, "plugins", "installed_plugins.json")
    if rows is None:
        from . import leave
        return ("installed not known: the plugin list could not be read",
                [f"  not read ({why[0] if why else '?'}): {leave._short(path)}"], None, "could not be read")
    if not rows and not os.path.lexists(path):
        return "installed not known: no plugin list", [], None, "not there"
    named = [r for r in rows if launch._vkey(r[1])]
    top = max(named, key=lambda r: launch._vkey(r[1])) if named else None
    if top is None:
        return "installed none", [], None, "read"
    try:
        os.stat(top[0])
    except (FileNotFoundError, NotADirectoryError):
        pass
    except OSError:                                          # P108's state: not "installed X", and not "gone"
        return f"installed not known: the folder of {top[1]} could not be read", [], None, "could not be read"
    else:
        if not _code_reads(top[0]):                          # P234: a look is not a read
            return f"installed not known: the code of {top[1]} could not be read", [], None, "could not be read"
    lost = launch.gone(rows)
    if lost:
        return (f"installed folder gone: the plugin list names {lost[0]}", [f"  to put it back, {lost[1]}"],
                None, "folder gone")
    return f"installed {top[1]}", [], top[1], "read"


def cmd_version(args):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    words, under, newest, state = _installed_words(launch._claude_dir())
    pin_path = os.path.join(store.home(), "update", "pin")
    got, pin_why = _read3(pin_path)                          # P23: a pin that could not be read is never "no pin"
    pin = (got or [None])[0]
    pin_file = "could not be read" if pin_why else "read" if os.path.lexists(pin_path) else "not there"
    gen = _generation(root)
    data = {"running": __version__, "installed": newest, "pinned": pin, "pin_file": pin_file, "generation": gen,
            "plugin_list": state}
    parts = [words]
    if pin or pin_why:
        parts.append(f"pinned {pin}" if pin else "pin not read")
        under = list(under) + ([] if pin else [f"  update/pin could not be read ({pin_why})"])
    parts.append(f"hooks gen {gen if gen is not None else '?'}")
    try:                                         # the refresh's own check runs `version`: this line never fails it
        copy = None if pin_why else _copy_line(store.home(), pin)       # a pin not known: nothing said of the refresh
    except Exception:  # noqa: BLE001
        copy = None
    setting = _setting_lines(store.home())
    status = (_status_line(store.home()) if not any(ANEW in ln for ln in setting) else   # P377: not the launcher's word
              "status line runs nothing: the file its setting names is not there")
    from . import newer, oldwrapper
    try:                                                     # P276: nor does the catalog's line fail it
        said = newer.version_lines(store.config())
    except Exception:  # noqa: BLE001 - the settings' own line below says what is wrong with them
        said = []
    try:                                                     # P348: nor does the line on updates
        from . import updates
        data["updates"], more = updates.version_lines()
    except Exception:  # noqa: BLE001
        data["updates"], more = "could not be read", []
    from . import leave
    told = leave.not_followed("A link on the way is not followed", "then run the same command once more.",    # P389
                              *leave.ways([store.home()])) or leave.away(
        store.home(), "Pit Board's home is away", leave.OR_WITHOUT + " run the same command once more.")      # P411
    said = (leave.tell_lines(told, WIDTH) if told else []) + said
    try:                                                     # P413: the folder it runs in; it never fails `version`
        from . import folder
        told, why = folder.unloaded(os.getcwd())
        said += leave.tell_lines(told, WIDTH) if told else [why] if why else []
    except Exception:  # noqa: BLE001
        pass
    said = (said + more + _self_update_lines() + _config_lines(store.home())
            + _unread_lines(store.home()) + _open_lines(store.home()) + setting
            + oldwrapper.version_lines(store.home()))                                    # P362
    return Out(f"{__version__} ({', '.join(parts)})" + "".join(f"\n{ln}" for ln in under)
               + (f"\n{copy}" if copy else "")
               + "".join(f"\n{ln}" for ln in said + _step_lines(store.home(), said))
               + f"\n{status}", data=data)                                               # P15: status last


STEP = " setup --minimal --apply"


def _self_update_lines():
    """P39: said whenever self-update is off, with the setting that turned it off (the environment wins)."""
    try:
        if store.config().get("self_update") is not False:
            return []
        by = ("set by PITBOARD_SELF_UPDATE" if os.environ.get("PITBOARD_SELF_UPDATE") in ("0", "1")
              else "set in config.json")
        return [f"self-update: off ({by})"]
    except Exception:  # noqa: BLE001                  # never fails `version`
        return []


def _step_lines(home, said):
    """P114 (a step a line prints changes only what the line says it is for): when a line above prints the setup
    step, everything else that step changes here is named under it, by the plan's own names; nothing is said when
    the step changes only what its lines are for. Short lines: none is cut at the CLI's width."""
    if not any(ln.endswith(STEP) for ln in said):
        return []
    from . import setup as setup_mod
    mine = ({setup_mod.OWN_OPEN, setup_mod.OWN_MODE} if any("to close them: " in ln for ln in said) else set()) \
        | ({"status line setting"} if any("to write it as one word: " in ln for ln in said) else set()) \
        | ({"status line speaker" if sys.platform == "win32" else "status line wrapper"}
           if any(ANEW in ln for ln in said) else set())
    try:
        also = {}
        for it in setup_mod.plan_minimal(home):
            if it.name_only or it.action.startswith("keep") or it.name in mine:
                continue
            what = it.action.split("\n", 1)[0]
            if it.name == setup_mod.OLD_BACKUPS:
                what = f"closed to 600: {len(it.close)}"
            elif it.name == setup_mod.UPDATES:
                what = f"switched on for catalog {it.catalog}"
            elif it.close is not None:
                what = f"group and other write taken off: {len(it.close)}"
            elif it.json_obj is not None:                    # never the action's own words: too long for one line
                what = "set to the wrapper" + (" (backup kept)" if os.path.exists(it.path) else "")
            also.setdefault((it.name, what), []).append(it)
    except Exception:  # noqa: BLE001                  # never fails `version`
        return ["what else that step changes could not be read; its plan form (without --apply) shows it"]
    return (["that step also changes:"] + [f"  {name}: {what}" + (f", {len(its)} files" if len(its) > 1 else "")
                                           for (name, what), its in also.items()]) if also else []


def _unread_lines(home):
    """P66: what the status line reads, read here for every lane, so that the one command its could-not-read segment
    names says what and where. Lane keys are not named here (P24): `pitboard list --all-lanes` names them."""
    lines = []
    try:
        from . import leave
        try:
            lane.read_map()
        except lane.MapUnread as e:
            lines.append(str(e))
        try:
            keys = store.lane_keys()
        except store.Unread as e:
            lines.append(str(e))
            keys = []
        n = sum(1 for k in keys if not store.can_read(store.log_path(k)))          # P313
        bad = sum(1 for k in keys if store.can_read(store.log_path(k)) and _not_events(k))
        if bad:                                                                     # P127
            whose = "1 lane's log holds" if bad == 1 else f"{bad} lanes' logs hold"
            way = (leave.typed("list", "--all-lanes") if leave.bare_terminal() else      # P422: a terminal has no lane
                   f"pitboard board in {'that lane' if bad == 1 else 'each'}")
            lines.append(f"{whose} lines that are not events: {way} names the file")
        if n:
            lines.append(f"{n} lane{chr(39) + 's log' if n == 1 else 's' + chr(39) + ' logs'} could not be read: "
                         f"{leave.typed('list', '--all-lanes')} names {'it' if n == 1 else 'them'}")
        st = os.path.join(home, "state")
        made, left = store.try_state(st) if os.path.isdir(st) else (True, None)      # P274: tried, never os.access
        if not made:
            lines.append(f"the state folder cannot be written: {leave._short(st)} (asks are read from the logs each time)")
        if left:
            lines.append(f"the state folder: {left[0]} could not be taken away ({left[1]})")
    except Exception:  # noqa: BLE001                  # never fails `version`
        pass
    return lines


def _not_events(key):
    """P127: how many lines of a lane's log are not events, read without a write (version changes nothing)."""
    try:
        st = store.peek_state(key)
    except Exception:  # noqa: BLE001
        return 0
    return (contract.damage(st) or {"not_events": 0})["not_events"]


def _config_lines(home):
    """P107: a config file that is there and cannot be read is said, with what is in use instead; else nothing."""
    try:
        from . import leave
        path = os.path.join(home, "config.json")
        fault = store.config_fault(path)
        if fault:
            return [f"config file: {leave._short(path)} could not be read ({fault}); the defaults are in use"]
        lines = [f"config file: {key} is not {kind}; its default is in use"           # P66: a wrong kind is said
                 for key, kind in store.config_wrong(path)]
        name = store.config().get("display_tz")               # P380
        asked = timefmt.unread_zone(name)
        if asked:
            now = timefmt.label(datetime.now(timezone.utc).astimezone(timefmt.zone(name)))
            lines += render.wrap(f"time zone: {_zone_by()} names {contract.shown(asked)}, which is not read here; "
                                 f"{now} is in use", WIDTH, "  ")
        return lines
    except Exception:  # noqa: BLE001                  # never fails `version`
        return []


ANEW = "to write it anew:"


def _not_there(path):
    """P377: is the file away? Only what the system says is not there; a file that could not be looked at is no yes."""
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except (OSError, ValueError):
        pass
    return False


def _setting_lines(home):
    """P99 (b): the read setup makes before it says Done, made again: is the status line setting taken as the
    wrapper's path? Nothing is said when it is, or when setup never set it; "could not be read" is the third answer."""
    from . import leave, setup as setup_mod
    try:
        spath, wpath = setup_mod.claude_settings_path(), setup_mod.wrapper_path(home)
        try:
            d = leave.read_object(spath) or {}
        except leave.Unread:
            return [f"status line setting: {leave._short(spath)} could not be read"]
        sl = d.get("statusLine")
        cmd = sl.get("command") if isinstance(sl, dict) else None
        kind = leave.setting_kind(cmd, wpath)
        if kind == "unread":
            return [f"status line setting: statusLine.command in {leave._short(spath)} could not be read"]
        # The file this setting names. On Windows statusline.cmd, or statusline.py where setup wrote Python's own line (a
        # path the Windows shells do not read alike) and no .cmd at all.
        win, low = sys.platform == "win32", cmd.lower() if isinstance(cmd, str) else ""
        file = (os.path.join(home, leave.WRAPPER_CMD)
                if win and (leave.WRAPPER_CMD in low or leave.WRAPPER_WIN not in low) else wpath)
        gone = _not_there(file)                               # P371; P377: on Linux and macOS too
        if gone and kind in ("ours", "changed"):              # P371: never silent about a setting that starts nothing
            row = f"status line setting: the {os.path.basename(file)} it names is not there, so nothing of it runs"
            if sys.platform != "win32":
                copy = os.path.join(home, "bin", "pitboard")
                copy = leave._shell(copy) if os.path.isfile(copy) else leave._running_copy()
                return [row, leave.kept(f"  {ANEW} {copy}{STEP}")]
            return ([row, f"  {ANEW}"]
                    + leave.indented(leave.home_steps(home, *STEP.split()), "    ").split("\n"))
        if kind == "changed":
            return ["status line setting: names the wrapper in a form setup did not write (yours, left as it is)"]
        if kind == "ours" and leave.reads_as(cmd, wpath) is not True:
            if os.name == "nt":                               # P200: the builder's step, never the sh launcher
                return (["status line setting: written by an older setup, and not read as one path here",
                         "  to write it as one word:"]
                        + leave.indented(leave.home_steps(home, *STEP.split()), "    ").split("\n"))
            copy = leave._shell(os.path.join(home, "bin", "pitboard"))
            return ["status line setting: written by an older setup, and not read as one path here",
                    f"  to write it as one word: {copy}{STEP}"]
        if kind == "unsure":                                  # P371
            return [f"status line setting: {leave.UNSURE.format('a statusline.cmd')}"]
        if kind == "other":
            rec = leave.read_object(os.path.join(home, leave.SETUP_RECORD)) or {}
            if any(isinstance(e, dict) and e.get("path") == spath for e in rec.get("files") or []):
                return ["status line setting: not the wrapper any more (changed since setup)"]
    except Exception:  # noqa: BLE001                  # never fails `version`
        return []
    return []


def _open_lines(home):
    """P41: said again while it stays open: a folder on the way (with its command), Pit Board's own entries.
    P113: the own entries are counted by what was read: "other accounts" only where another account can write."""
    from . import setup as setup_mod
    lv = leave_mod()
    try:
        lines = []
        for w, m, why, fix in setup_mod.way_open(home, setup_mod.claude_settings_path()):
            head = "not read" if why.startswith(setup_mod.NO_OWNER) else "open to other accounts"                # P268
            lines += [f"{head}: {w}" + (f" ({m:o})" if m else ""), f"  {why}"]
            lines += [lv.kept(f"  to close it: {fix}")] if fix else []
        really, rest, unread = setup_mod.own_read(home)
        lines += setup_mod.windows_lists(home, setup_mod.claude_settings_path()) or []                       # P267
    except Exception:  # noqa: BLE001                  # never fails `version`
        return []
    from . import leave                                      # P49 (rule 7): a line run exactly as printed works
    copy = leave._shell(os.path.join(home, "bin", "pitboard"))
    own = [f"{setup_mod.OWN_OPEN}: {len(really)}"] if really else []                 # short lines: never cut
    if rest:
        own += [f"{setup_mod.OWN_MODE}: {len(rest)}",
                f"  who else is in their group could not be read: {len(unread)}" if unread else
                "  read from their group's members and the folders above: only you and root can write them"]
    return lines + own + ([lv.kept(f"  to close them: {copy}{STEP}")] if own else [])


RUNS_CAP = 2        # P252: seconds the child below may take, then the third answer; under stablecopy.CHECK_SECONDS
_RUNS = """import json, os, sys
sys.dont_write_bytecode = True
import importlib.util
class Older(Exception):
    pass
said = {}
try:
    spec = importlib.util.spec_from_file_location("_pitboard_home_launch_copy", sys.argv[1])
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    if hasattr(copy, "choose") and not (hasattr(copy, "keep_named") and hasattr(copy, "load")):
        raise Older()
    copy.keep_named()
    root, said["step"] = copy.choose(home=sys.argv[2], own_root=sys.argv[2])
    said["unread"] = list(copy.UNREAD)
    if root is not None:
        name = os.path.basename(root)
        said["v"] = name if copy._vkey(name) else None
        try:
            cli = copy.load(root)
        except Exception as e:
            said["raised"] = type(e).__name__
        else:
            said["unread"] = list(copy.UNREAD)
            said["v"] = getattr(sys.modules.get("pitboard"), "__version__", None) if cli else said["v"]
            said["ran"] = bool(cli)
except BaseException as e:
    said = {"error": "older" if isinstance(e, Older) else type(e).__name__}
sys.stdout.write(json.dumps(said))
"""


def _status_line(home):
    """P15 (plan 1.25), P252: what the status line runs. It calls the home's launcher copy, which writes no log line,
    so this asks that copy's own choose() which folder it picks now and by which G21.4 step, then loads that folder's
    code by the copy's own load(), as the launcher does, in a Python of its own started as the launcher is (this
    Python, -I), under RUNS_CAP. Three answers: runs <v>; runs nothing, and why; not known. Never fails `version`."""
    path = os.path.join(home, "pitboard", "launch.py")
    try:
        os.stat(path)
    except (FileNotFoundError, NotADirectoryError):
        return "status line runs: no launcher copy (not set up or deleted): pitboard setup --minimal or --folder DIR"
    except OSError as e:                                     # P23: there, and could not be looked at
        return f"status line runs: not known: the launcher copy could not be looked at ({type(e).__name__})"
    if not os.path.isfile(path):
        return "status line runs: no launcher copy (not set up or deleted): pitboard setup --minimal or --folder DIR"
    if not sys.executable:                                   # never a python looked up on the PATH
        return "status line runs: not known: this Python's own path is not known"
    from . import winline
    code, out = winline.capped([sys.executable, "-I", "-c", _RUNS, path, home], b"", RUNS_CAP)
    if code == 124:
        return f"status line runs: not known: the launcher copy gave no answer in {RUNS_CAP} s"
    try:
        said = json.loads(out.decode("utf-8"))
        ok = isinstance(said, dict) and ("error" in said or "step" in said)
    except ValueError:
        ok = False
    if not ok:                                               # 127: this Python could not be started again
        return f"status line runs: not known: no answer from the launcher copy (exit {code})"
    if said.get("error") == "older":
        return "status line runs: not known: the launcher copy is older than this version"
    if "error" in said:                                      # a broken copy
        return f"status line runs: unknown ({said['error']})"
    unread, v = said.get("unread") or [], said.get("v") or "Pit Board"
    if "raised" in said:                                     # the launcher raises there, and runs nothing (P234)
        row = f"status line runs nothing: the code of {v} stops at its import"
        return row + f" ({said['raised']})" if len(row) + len(said["raised"]) + 3 <= WIDTH else row
    if said.get("ran"):
        return f"status line runs {v} (step {said['step']})"
    if "ran" in said:                                        # P252: picked, and its code could not be read
        return _unread_row(home, f"the code of {v}", unread[-1][1] if unread else "?")
    if unread:                                               # P23: the reads the copy's own choice could not make (P19)
        return _unread_row(home, *unread[0])
    return "status line runs nothing: the launcher copy finds no installed version"


def _read3(path):
    """P23: launch._read with the reason of its third answer: (lines, None); ([], None) when the file is not there;
    (None, why) when it is there and could not be read. The launcher's own list of notes is left as it was."""
    n = len(launch.UNREAD)
    got = launch._read(path)
    why = None if got is not None else (launch.UNREAD[n:] or [(path, "?")])[-1][1]
    del launch.UNREAD[n:]
    return got, why


def _unread_row(home, what, why):
    """P23: the status row for a read the launcher copy could not make. A file is named from Pit Board's home, never
    by its whole path; the reason is left off a row it would make longer than a line."""
    if os.path.isabs(what):
        rel = os.path.relpath(what, home)
        what = ("Claude Code's plugin list" if os.path.basename(what) == "installed_plugins.json"
                else os.path.basename(what) if rel.startswith("..") else rel)
    row = f"status line runs nothing: {what} could not be read"
    return row + f" ({why})" if len(row) + len(why) + 3 <= WIDTH else row


def _copy_line(home, pin):
    """G6.2 (plan 1.19): the second version line, when the home's launcher copy came from a version older than
    the newest installed one that is not bad, and no pin holds the home (in either case no start refreshes it)."""
    if pin or not all(os.path.isfile(os.path.join(home, rel)) for rel, _ in stablecopy.LAUNCHER):
        return None
    bad = set(_read3(os.path.join(home, "update", "bad-versions"))[0] or [])
    good = {v: p for p, v in launch._registry(launch._claude_dir()) or [] if launch._vkey(v) and v not in bad}
    newest = max(good, key=launch._vkey) if good else None
    if newest is None or launch._vkey(newest) < (0, 1, 2):      # no release before 0.1.2 refreshes a copy
        return None
    was, why = stablecopy.marker(home)
    off, root = store.config().get("self_update") is False, good[newest]
    place = stablecopy.misplaced(root, launch._claude_dir(), newest)
    stop = None if off or place else stablecopy.looked(home, root, newest)[1]   # P390: what stops the start's refresh
    cannot = f"{newest} cannot refresh it: its "       # that one version: a start of another installed one may do it
    if stop and stop[1]:                         # P23: the session start leaves such a copy as it is, and logs why
        return (f"launcher copy: {cannot if stop[2] else 'no start refreshes it: '}{stop[0]} could not be read "
                f"({stop[1]})")
    if was is not None and launch._vkey(was) >= launch._vkey(newest):
        return None
    stuck = stablecopy.held(home, newest)
    how = ("self_update is off, so no start refreshes it" if off
           else f"{cannot}folder is {place}" if place
           else f"{cannot}folder {'has no ' + stop[0] if os.path.isdir(root) else 'is not there'}" if stop
           else f"no start can replace {stuck}" if stuck else "the next session start refreshes it")          # P317
    return f"launcher copy{', version not read' if why else ' from ' + (was or 'before-0.1.2')}; {how}"


def _write_whole(path, text):
    store.own_dir(os.path.dirname(path))                 # P34: `pin` as the first command makes the home 700 too
    from . import leave                                  # P41: opened new at its mode
    leave.write_atomic(path, text, 0o600)


NOTES_SINCE = "0.1.8"                                    # P156: the first release whose uninstall names the notes


def _notes_left_unnamed(ver):
    """P156: what a pin to a version from before the notes says first: how many notes, of any age, the lane logs hold,
    which that version's uninstall deletes with the asks and does not name. "" where there is nothing to say."""
    if launch._vkey(ver) >= launch._vkey(NOTES_SINCE + "-dev"):
        return ""
    from . import leave
    try:
        n = leave.count_notes(store.home())
    except leave.Unread as e:                            # never a reason not to pin
        return contract.shown(f"pitboard: the notes in your lane logs could not be counted: {e};\n"
                              f"version {ver} does not name them when it deletes.") + "\n"
    if not n:
        return ""
    are, them = ("note is", "it") if n == 1 else ("notes are", "them")
    return f"pitboard: {n} {are} kept in your lane logs; version {ver} does not name {them} when it deletes.\n"


def cmd_self_update(args):
    """G21.10, before the rest of the updater (P10): --pin VER holds this home on a version, --unpin releases it.
    The status line and the hooks follow at their next call (G21.4 step 1)."""
    if args.check or args.now or not (args.pin or args.unpin):
        raise Fail(2, "pitboard: the updater itself comes in 0.2.0 (G21.3); self-update has only --pin VER and --unpin")
    pin_path = os.path.join(store.home(), "update", "pin")
    if args.unpin:
        word = "looked at"
        try:                                                 # P23: a pin that could not be looked at is not "no pin"
            os.lstat(pin_path)
            word = "removed"
            os.remove(pin_path)
        except FileNotFoundError:
            pass
        except OSError as e:
            raise Fail(1, f"pitboard: update/pin could not be {word} ({type(e).__name__}),\n"
                          "so the pin is not released. Nothing changed.")
        return cmd_version(args)
    ver = args.pin.strip()
    if not launch._vkey(ver):
        raise Fail(2, f"pitboard: not a version: {args.pin} (they look like 0.1.2). Nothing changed.")
    listed, why = _read3(os.path.join(store.home(), "update", "bad-versions"))
    if why:                                                  # P23: a list that could not be read may list it
        raise Fail(1, f"pitboard: update/bad-versions could not be read ({why}), and it may list {ver},\n"
                      f"so {ver} is not pinned. Nothing changed.")
    if ver in listed:
        raise Fail(2, f"pitboard: {ver} is in update/bad-versions, so it is not pinned. Nothing changed.")
    n = len(launch.UNREAD)
    folder = launch._cached(launch._claude_dir(), ver).get(ver)      # P367: marked as left over too
    runs = launch._runnable(folder, [])
    notes = launch.UNREAD[n:]
    del launch.UNREAD[n:]
    if not runs and notes:                                   # P23: a cache that could not be read is not "no runnable"
        raise Fail(1, f"pitboard: {notes[0][0]} could not be read ({notes[0][1]}),\n"
                      f"so {ver} is not pinned. Nothing changed.")
    if not runs:
        raise Fail(2, f"pitboard: no runnable {ver} in the plugin cache, so it is not pinned. Nothing changed.")
    args.err.write(_notes_left_unnamed(ver))                 # P156: before the pin is written, so it is said where
    args.err.flush()                                         # that fails too
    _write_whole(pin_path, ver + "\n")
    out = cmd_version(args)
    if launch._orphaned(folder):
        first, *rest = out.message.split("\n")
        out.message = "\n".join([first, f"Claude Code has marked {ver}'s folder as left over and can take it away later.",
                                 "Pit Board then goes on with the installed version."] + rest)
    return out


COMMANDS = {"add": cmd_add, "update": cmd_update, "answer": cmd_answer, "ok": cmd_ok, "no": cmd_no,
            "done": cmd_done, "withdraw": cmd_withdraw, "reopen": cmd_reopen, "list": cmd_list,
            "board": cmd_board, "status": cmd_status, "setup": cmd_setup, "hook": cmd_hook, "show": cmd_show,
            "note": cmd_note, "notes": cmd_notes,
            "lane": cmd_lane, "lanes": cmd_lanes, "page": cmd_page, "export": cmd_export, "version": cmd_version,
            "self-update": cmd_self_update, "shortcut": cmd_shortcut}


# P123: the commands whose lines can hold an ask's text, the lane's name or the caller's own words. A control character
# in such a line is shown as a mark. Not here: `export` (data, as stored), `status` (no text of an ask), and `setup`,
# `version` and `self-update`, whose lines hold paths and commands a person runs as printed. `board`, `show` and
# `page` print whole (raw) and mark their own lines.
WHOLE_COMMANDS = ("add", "update", "setup")      # P339, P153: every line they print is acted on: none is cut
ASK_TEXT_COMMANDS = ("add", "update", "answer", "ok", "no", "done", "withdraw", "reopen", "list", "board", "show", "lane",
                     "lanes", "note")


# ---------------------------------------------------------------- main

NOTE = "your note"       # P156: what a run that recorded one calls it, where an ask has its ID


def _recorded(key, written):
    _RUN["lane"] = key
    for name in (NOTE if ev["type"] == "note" else ev.get("ask") for ev in written):
        if name and name not in _RUN["recorded"]:
            _RUN["recorded"].append(name)


def _after_lines(failed):
    """P179: a run that recorded something never ends in a bare failure: each step that failed after the write is
    said with what was recorded. The ask is on the board; the run still exits 0, so it is never added twice."""
    if not _RUN["recorded"]:
        return ""
    return "".join(f"pitboard: {', '.join(_RUN['recorded'])} recorded in lane {_RUN['lane']}; then {f}. "
                   f"It is {'kept' if _RUN['recorded'] == [NOTE] else 'on the board'}: do not record it a second "
                   "time.\n" for f in failed)


def _emit(out, as_json, code, stdout, stderr):
    tell = getattr(out, "tell", None)                    # P28: what the person must hear, the last thing printed:
    block = ""                                           # its lines are wrapped where they are made, never cut here
    from . import leave                                  # P298: and PowerShell's line, on Windows
    if tell:
        block = "\n" + "\n".join(leave.tell_block(tell))
    if as_json:
        stdout.write(json.dumps({"ok": code == 0 and getattr(out, "ok", True), "exit": code,   # P66: status's unread
                                 "message": leave.ps_beside(out.message + block, store.home(), out.width),
                                 "ids": out.ids, "asks": out.asks,
                                 "data": dict(out.data, tell=leave.tell_items(tell)) if tell
                                 else out.data},                                     # P28: the one road for its marks
                                ensure_ascii=False) + "\n")
        return
    if not out.message:
        return
    text = (out.message if getattr(out, "raw", False)
            else by_words(out.message) if getattr(out, "whole", False) else fit(out.message)) + block
    text = leave.ps_beside(text, store.home(), out.width)          # P298: PowerShell's line in place of `pitboard`
    if not getattr(out, "nonl", False) and not text.endswith("\n"):
        text += "\n"
    (stdout if code == 0 else stderr).write(text)


def _utf8_streams():
    """Pit Board's words are UTF-8 on every system. Python on Windows writes to a pipe in the console's code page
    (cp1252, say), which has no red mark, and the launcher runs Python with -I, so PYTHONUTF8 is not read: the process's
    own streams are set to UTF-8 here, before anything is read or written. A stream that cannot be set is left.
    stdin replaces a byte that is not UTF-8 on every system: one such byte in a hook's input (a folder's name) would
    otherwise stop the read, and the hook, which never fails loudly, would drop the reminder without a word."""
    for s, errors in ((sys.stdout, "replace"), (sys.stderr, "replace"), (sys.stdin, "replace")):
        enc = (getattr(s, "encoding", None) or "").lower().replace("-", "").replace("_", "")
        if (enc != "utf8" or getattr(s, "errors", errors) != errors) and hasattr(s, "reconfigure"):
            try:
                s.reconfigure(encoding="utf-8", errors=errors)
            except (ValueError, OSError, AttributeError):
                pass


def _left(stdout, text):
    """P338: write a hook's words and say whether they reached a reader. The launcher's own stream (QuietStream, P206)
    says no error for a reader that is gone and gives a run with no stdout the null device, so the stream under it is
    asked here; asked from here, because an older launcher may start this version."""
    raw = getattr(stdout, "_stream", stdout)
    try:
        raw.write(text)
        raw.flush()
    except (OSError, ValueError):
        stdout.flush()                                  # the launcher's stream points itself away from the reader
        return False
    if getattr(raw, "name", None) == os.devnull:
        return False
    try:
        st = os.fstat(raw.fileno())
        if os.name == "nt":                             # NUL has no identity to compare there: a console is taken for
            return not stat.S_ISCHR(st.st_mode)         # it too, and a line typed by hand at one is told once more
        return not os.path.samestat(st, os.stat(os.devnull))
    except (OSError, ValueError, AttributeError):       # a stream with no file under it took the words
        return True


def _part_home(args):
    """P397: PITBOARD_HOME is not a full path: a command that writes stops here, before it reads or makes anything, with
    one step. One that only reads goes on: the step is returned, to be said after what it shows."""
    from . import leave
    if args.command == "status" or not leave.part_home():     # the status line says it itself
        return None
    setup, records = args.command == "setup", args.command in WRITES
    if setup or records or args.command in ("page", "self-update") or getattr(args, "seen", False):
        last = "Nothing was recorded." if records else "Nothing changed."
        raise Fail(2 if setup else LOG_UNWRITTEN,
                   f"pitboard: {args.command}: stopped: PITBOARD_HOME is not a full path: {leave.part_home()}\n{last}",
                   tell=[leave.part_told("Pit Board's setup changed nothing" if setup else "Pit Board recorded nothing"
                                         if records else "Pit Board changed nothing",
                                         ". Then run setup once more" if setup else "")])
    return leave.part_told("Pit Board looked only at what is in this folder")


def _followed(args):
    """P389: a link on the way that the system does not follow stops a command before it reads or writes there, with one
    step. Not a hook nor the status line, which go on, nor `version`, which names it with the rest."""
    if args.command in ("status", "version"):
        return
    from . import leave
    if args.command == "setup":
        code, did, last, again = 6, "Pit Board's setup changed nothing", "Nothing changed.", "run setup once more."
        from . import folder
        try:                                               # one folder: the account's file only to make the home
            needs = (not args.folder or not folder._home_made(store.home())
                     or folder.no_speaker(store.home()) == "missing")          # P285
        except folder.Unusable:                            # a home that cannot be looked at: said below, or by setup
            needs = False
        places = leave.ways([store.home()], args.folder, "settings.json" if needs else "")
    else:
        code, did, last = LOG_UNWRITTEN, "Pit Board read and recorded nothing", "Nothing was recorded."
        again, places = "run the same command once more.", leave.ways([store.home()])[:1]
    told, why = leave.not_followed(did, "then " + again, *places), "a link on the way is not followed"
    if not told and args.command != "setup":                  # P411; setup's own words: P406
        told = leave.away(store.home(), did, f"{leave.OR_WITHOUT} {again}")
        why = "Pit Board's home is a link to a folder that is not there"
    if told:
        raise Fail(code, f"pitboard: {args.command}: stopped: {why}. {last}", tell=[told])


# P396: every file of Pit Board's code beside this one (a test holds the list to the folder's own).
CODE = """
        __init__ alarm cli compiled contract flags folder follow from_powershell hooks lane launch leave
        newer oldwrapper page render setup shortcut stablecopy store timefmt updated updates winacl winline
""".split()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _file_whole(name, compiles=False):
    """There, open to this account and with its own last line (P417); `compiles`: `version` compiles it too."""
    try:
        with open(os.path.join(ROOT, "pitboard", name + ".py"), "rb") as f:
            source = f.read()
        if compiles and __package__ + "." + name not in sys.modules:             # one that runs here did compile
            compile(source, name, "exec", dont_inherit=True)
        return compiled.whole(source, name + ".py")
    except (OSError, SyntaxError, ValueError):
        return False


def _hook_fault(argv, e, stderr):
    """P417: the outermost place of a hook. A file of the code that is not there or damaged is named (P396); a typed
    answer is never lost in silence, whatever was raised; any other fault leaves the session as it was (INV6)."""
    if not isinstance(e, Exception):
        return 0
    e.begun = True
    if argv[1:2] == ["user-prompt-submit"]:
        if _RUN.get("raw") is not None and not hasattr(e, "raw"):
            e.raw, e.at = _RUN["raw"], "not known"
            try:
                from . import hooks
                hooks.to_say(e, argv[1], e.raw)
            except Exception:  # noqa: BLE001 - hooks.py itself: then how far the answer came is not known
                pass
    return _not_whole(argv, e, stderr)


def _not_whole(argv, e, stderr):
    """P396, P417: this version's own folder misses a file of its code, or holds it damaged: the file and the one step,
    as the launcher says them (raised_said, in leave.py). Without leave.py the launcher's fixed line says it, and only
    of a folder that Claude Code's plugin list names: any other may be a person's own checkout, never told to be taken
    away (P253)."""
    if not _file_whole("leave") and argv[:1] != ["hook"] and not any(
            os.path.normpath(r[0]) == ROOT for r in launch._registry(launch._claude_dir(), True) or []):
        stderr.write(f"pitboard: the code in {ROOT} is not whole: its pitboard/leave.py could not be loaded; "
                     "nothing run\n"
                     "  to put it right, update Pit Board or install it again\n")
        return 1
    return launch._nowhere(argv, (ROOT, e), argv[:1] == ["hook"])


def _lost(e):
    return getattr(e, "lost", None) or leave_mod().lost_code(ROOT, e)


def _named(run):
    """P396, P417: around main: a file of this version's code that is not there or damaged is named with its step, never
    a traceback. `version` looks for each; every command needs leave.py, looked for before anything is read or written;
    any other file is named by the command that needs it, and a command that does not need it runs."""
    def main(argv=None, stdout=None, stderr=None):
        _utf8_streams()
        words = sys.argv[1:] if argv is None else list(argv)
        every = words[:1] == ["version"]
        lost = [n + ".py" for n in (CODE if every else ["leave"]) if not _file_whole(n, every)]
        try:
            if lost:
                e = ImportError("not whole")
                e.lost = lost
                raise e
            return run(argv, stdout, stderr)
        except Exception as e:
            if words[:1] == ["hook"]:                        # P417: its outermost place, whatever _hook_fault met
                return launch._nowhere(words, (ROOT, e), True)
            if not lost and not _lost(e):
                raise
            e.begun = not lost
            return _not_whole(words, e, stderr or sys.stderr)
    return main


@_named
def main(argv=None, stdout=None, stderr=None):
    _utf8_streams()
    _RUN.update(lane=None, recorded=[], after=[], out=stdout or sys.stdout)                 # out: leave.bare_terminal
    for told in ("KEPT", "PATHS"):                     # P254, P420: this command's steps and paths only
        getattr(sys.modules.get(__package__ + ".leave"), told, set()).clear()
    real = argv is None                                # P295 (c): the words came from this process's command line
    marked = take_mark(real)                           # P295 (c): and the sh launcher marked them as typed
    argv = sys.argv[1:] if argv is None else list(argv)
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    refusal = launch.floor_refusal(argv)               # G21.15: also first here, for a launcher copy before 0.1.3
    if refusal:
        return launch.floor_stop(refusal, stdout, stderr)
    if argv[:1] == ["uninstall"]:                      # G18.3: the one way of leaving, also for a launcher copy
        from . import leave                            # from before 0.1.3, which calls cli.main() for every command
        return leave.main(argv[1:], stdout=stdout, stderr=stderr)
    if argv[:1] == ["alarm"] and "--help" not in argv and "-h" not in argv:       # P340
        return cmd_alarm(argv[1:], stdout, stderr)
    if argv[:1] == ["setup"] and "--undo" in argv:     # G18.3 point 1: the old spelling, kept (P163)
        try:
            a = parser().parse_args(argv)
        except SystemExit as e:
            return int(e.code or 0)
        if a.folder:
            from . import leave
            home, where = os.environ.get("PITBOARD_HOME") or leave.default_home(), os.path.abspath(a.folder)
            line = (leave.home_steps(home, "uninstall", "--folder", where, "--apply") if os.name == "nt"   # P216
                    else leave.copy_line(home, "uninstall", "--folder", leave._shell(where), "--apply"))  # P162: no bare
            stderr.write("pitboard: setup --folder DIR --undo is the old spelling of this command. It does the same "
                         "as:\n" + leave.indented(line, "  ") + "\n")                                    # `pitboard`
            return leave.main(["--folder", a.folder, "--apply"] + (["--json"] if a.json else []), stdout=stdout,
                              stderr=stderr)
    as_json, part = "--json" in argv, None
    if argv[:1] == ["hook"]:
        try:
            _RUN["raw"] = None
            out = cmd_hook(parser().parse_args(argv))
            left = bool(out.message) and _left(stdout, out.message)
        except BaseException as e:  # noqa: BLE001 - INV6: a hook never fails loudly
            return _hook_fault(argv, e, stderr)
        try:
            if left and out.data.get("told"):              # P338: marked as told only once the words have left
                store.tell_mark(*out.data["told"])
        except BaseException:  # noqa: BLE001 - told all the same
            pass
        return 0
    try:
        try:
            args = (_status_parser() if argv[:1] == ["status"] else parser()).parse_args(argv)
        except SystemExit as e:  # --help
            return int(e.code or 0)
        args.io = (sys.stdin, stdout)                      # P28: where a person, if one is there, reads and types
        args.err = stderr                                  # P156: for a line said before a command changes anything
        take_words(args, real, marked)                     # P295 (c)
        part = _part_home(args)                            # P397
        _followed(args)                                    # P389
        out = COMMANDS[args.command](args)
        code = out.code
    except Fail as e:
        leave_mod().told_of(e)                             # P420
        out, code = Out(str(e)), e.code
        out.tell = e.tell                                  # P20
        out.whole = True                                   # P339: a stop is printed whole, by words
    except store.Unread as e:                              # P66: said in the command's own line, by what and where
        out, code = Out(f"pitboard: {e}"), 1
        out.whole = True                                   # P339: its path is never cut
        if e.what == "lane's log":                         # P126: one code for one fault; nothing was written yet
            code, out = LOG_UNWRITTEN, _whole(f"pitboard: {e}")             # the file is never cut
            if argv[:1] and argv[0] in WRITES:
                out = _whole(f"pitboard: {e}, so nothing was recorded: give your user read and write on that file "
                             "and the folder it is in, then run the same command again.")
    except KeyboardInterrupt:                              # P398: before setup's first write: from there on it is
        if argv[:1] != ["setup"]:                          # heard between two steps (setup.hold)
            raise
        out, code = Out("pitboard: setup: stopped by Ctrl-C.\nNothing changed."), 130
    except Exception as e:  # noqa: BLE001 - G6.3 exit 1, one line, no traceback
        if _RUN["recorded"]:                           # P179: after the write; said with what was recorded
            _RUN["after"].append(f"the step after it failed: {type(e).__name__}")
            out, code = Out(""), 0
        elif _lost(e):                                 # P396: said by main, with its step
            raise
        elif isinstance(e, OSError) and _a_lanes_log(e):  # P126: said with its file and step, never "unexpected"; the
            out = _whole(_log_failed(e, argv[:1] and argv[0] in WRITES,          # the hook keeps its own (P287)
                                     "notes" if argv[:1] == ["note"] else "list"))
            code = LOG_UNWRITTEN
        else:
            out, code = Out(f"pitboard: unexpected error: {type(e).__name__}: {e}"), 1
            out.whole = True                               # P339: the file it was about is never cut, nor broken (P420)
            leave_mod().told_of(e)
    if argv[:1] and argv[0] in WHOLE_COMMANDS:
        out.whole = True                                   # P339, P153: what they say is acted on, never a view
    if argv[:1] and argv[0] in ASK_TEXT_COMMANDS + ("setup",) and not getattr(out, "raw", False):
        out.message = contract.shown(out.message)      # P123: an ask's text, the lane's name, the caller's own words,
                                                       # and the paths setup names of the person's (it prints no colour)
    try:
        _emit(out, as_json, code, stdout, stderr)
    except Exception as e:  # noqa: BLE001 - P179: what was recorded is said even when its own line cannot be printed
        if not _RUN["recorded"]:
            raise
        _RUN["after"].append(f"printing its line failed: {type(e).__name__}")
    if _RUN["after"]:
        stderr.write(_after_lines(_RUN["after"]))
    if argv[:1] == ["setup"]:                              # P398: its words are out
        from .setup import let_go
        let_go()
    if part:                                               # P397: once, after what was read
        from . import leave
        stdout.flush()
        stderr.write("\n".join(leave.tell_block([part])) + "\n")
    return code
# P417: the last line of cli.py.
