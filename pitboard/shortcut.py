"""P95 (G12.4): `pitboard shortcut`: for each way a person looks at their sessions, whether a click on the count opens
the asks there, and the one line that gives a key for it, with the line that takes it out.

Read only: it writes no file and changes no setting. The person puts a line in. tmux is asked for its version and the
keys of its prefix table; the tab app's own file is read for its keys where it is there. A read that could not be made
is said, never "free". Asked only here: never by the status line, a hook or setup. Standard library only.
"""
import json
import os
import re
import shlex
import sys

from . import contract, leave, render, store, winline

OPENS, NOT_TRIED = "opens there", "not tried"
# The one table of what was seen: view, does a key open Pit Board's own list there, seen how. "opens there" only where
# that list was seen, by a real run; a view's word changes here and nowhere else.
SEEN = {
    "tmux on Linux": (OPENS, "seen with tmux 3.2a, 3.3a and 3.4"),
    "tmux on Linux, before 3.2": (OPENS, "seen with tmux 3.0a and 3.1c"),
    "tmux on a Mac": (NOT_TRIED, ""),
    "tmux over ssh": (NOT_TRIED, ""),
    "Herdr on Linux": (OPENS, "seen with Herdr 0.9.5"),
    "Herdr on a Mac": (NOT_TRIED, ""),
    "Herdr on Windows": (NOT_TRIED, ""),
    "Herdr showing another machine": (NOT_TRIED, ""),
    "a phone": (NOT_TRIED, ""),
    "another computer": (NOT_TRIED, ""),
}
POPUP_FROM = (3, 2)                    # the first tmux with display-popup, by its own list of changes
TMUX_LIMIT_SECONDS = 3
KEYS = ("B", "A", "O", "Y", "G")       # none is in tmux's own prefix table; the first one free is given
HERDR_KEYS = ("prefix+shift+b", "prefix+shift+a", "prefix+shift+o", "prefix+shift+y")    # nor these in Herdr 0.9.5's
CHOOSE = "KEY"
LIST = ("list", "--all-lanes")
FREE, TAKEN, OURS, UNREAD = "free", "taken", "in place", "could not be read"


def opened_by(own, pager=True, term=""):
    """What the key runs, for sh. LESS is emptied, since a person's own -F would close a short list at once. No -R: the
    list has no colour in a pipe, and without it less shows an escape byte as text. TERM in tmux is `screen`: tmux's own
    default, tmux-256color, is a name macOS 13 does not hold, and there less stops at a warning until RETURN. LESSCHARSET,
    since less in a session with no language set shows each letter past ASCII as its bytes: <C3><A9>."""
    run = " ".join((shlex.quote(own),) + LIST) + " 2>&1"
    if not pager:
        return run + "; echo; echo Enter closes this.; read -r _"
    return run + " | env LESS= LESSCHARSET=utf-8 " + (f"TERM={term} " if term else "") + "less"


def tmux_line(key, run, popup=True):
    """The line for tmux's settings file. `sh -c` and its one word: whatever shell the person's tmux starts, sh reads
    it. In tmux's double quotes a backslash, a quote and a $ take a backslash; nothing else is read there."""
    word = '"' + re.sub(r'([\\"$])', r"\\\1", run) + '"'
    return f"bind-key {key} {'display-popup -E -w 90% -h 90%' if popup else 'new-window'} sh -c {word}"


def herdr_block(key, run):
    """Herdr's own form (herdr --default-config, 0.9.5). A JSON text is a TOML one, for a text with no control
    character in it."""
    rows = (("key", key), ("type", "popup"), ("command", run), ("width", "90%"), ("height", "90%"),
            ("description", "Pit Board: the asks of every lane"))
    return ["[[keys.command]]"] + [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in rows]


def _tmux(*words):
    """One question to tmux, by its full path (P294), with a time limit: its answer, or None."""
    import subprocess
    exe = winline.on_path("tmux")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "-u", *words], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=TMUX_LIMIT_SECONDS)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def tmux_read(ask=None):
    """(version text, {key: its command} or None). The running tmux is asked first, by a question that starts none:
    `list-keys` alone would start a server, and a program updated since its server started has another version."""
    ask = ask or _tmux
    running = ask("display-message", "-p", "#{version}")
    if running is None or not running.strip():
        return (ask("-V") or "").strip(), None
    bound = {}
    for ln in (ask("list-keys", "-T", "prefix") or "").splitlines():
        m = re.match(r"bind-key\s+(?:-r\s+)?-T\s+prefix\s+(\S+)\s+(.*)", ln)
        if m:
            bound[m.group(1)] = m.group(2)
    return running.strip(), bound or None


def _bare(text):
    """A text without the signs tmux may quote it by in its own answer."""
    return re.sub(r"[\s\"'\\]", "", text)


def tmux_key(bound, own):
    """(key, FREE, TAKEN, OURS or UNREAD, the keys found taken)."""
    if bound is None:
        return KEYS[0], UNREAD, []
    mine = _bare(shlex.quote(own) + " ".join(LIST))
    for key, does in bound.items():
        if mine in _bare(does):
            return key, OURS, []
    free = [k for k in KEYS if k not in bound]
    return (free[0], FREE, [k for k in KEYS[:KEYS.index(free[0])]]) if free else (CHOOSE, TAKEN, list(KEYS))


def _herdr_form(key):
    """A key as Herdr's file may write it, in one form: small letters, a capital said as shift."""
    parts = key.strip().split("+")
    last = parts[-1]
    mods = {p.strip().lower() for p in parts[:-1]}
    if len(last) == 1 and last.isalpha() and last.isupper():
        mods.add("shift")
    return "+".join(sorted(mods - {"prefix"}) + [last.lower()]) if "prefix" in mods else None


def herdr_key(text, own):
    """The same four for Herdr's file. No TOML reader is in Python before 3.11, and none is needed: every quoted text
    of a line that is no comment is looked at, so a key named there in any place counts as taken."""
    if text is None:
        return HERDR_KEYS[0], UNREAD, []
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    mine, key = _bare(shlex.quote(own) + " ".join(LIST)), None
    for block in re.split(r"(?m)^(?=\s*\[)", "\n".join(lines)):
        if mine in _bare(block):
            m = re.search(r"(?m)^\s*key\s*=\s*[\"']([^\"']*)", block)
            return m.group(1) if m else CHOOSE, OURS, []
    named = {_herdr_form(a or b) for ln in lines for a, b in re.findall(r'"([^"]*)"|' + r"'([^']*)'", ln)}
    taken = []
    for key in HERDR_KEYS:
        if _herdr_form(key) not in named:
            return key, FREE, taken
        taken.append(key)
    return CHOOSE, TAKEN, taken


def _key_words(key, state, taken, where):
    """What was read of the key, before its line."""
    if state == UNREAD:
        return f"Whether {key} is taken could not be read in {where}: look there before you put the line in."
    if state == TAKEN:
        return f"{', '.join(taken)} are all taken in {where}. Choose a free key and write it in place of {CHOOSE}."
    return (f"{', '.join(taken)} {'is' if len(taken) == 1 else 'are'} taken in {where}; {key} is free." if taken
            else f"{key} is free in {where}.")


def _seen(view):
    state, how = SEEN[view]
    return state + (f" ({how})" if how else "")


def _here(own, home):
    """Why there is no line for this home yet, and the step, or (None, [])."""
    if re.search("[\x00-\x1f\x7f-\x9f]", own):
        return "There is no line for it: the path of Pit Board's home holds a control character.", []
    if not os.path.isfile(own):
        return ("There is no line for it yet: Pit Board's own copy is not in its home. Setup puts it there, and this "
                "shows its plan:"), [leave.copy_line(home, "setup", "--minimal")]
    return None, []


def tmux_view(own, home, ask=None):
    view = {"view": "tmux", "click": "opens the page of the asks only where tmux passes links on to the terminal; "
                                     f"the plan of `{leave.typed('setup', '--minimal')}`, run inside tmux, says whether it does"}
    if not (ask or winline.on_path("tmux")):
        return dict(view, key="tmux was not found on the PATH here, so there is no line for it")
    version, bound = tmux_read(ask)
    m = re.search(r"(\d+)\.(\d+)", version)
    popup = not m or (int(m.group(1)), int(m.group(2))) >= POPUP_FROM
    seen = "tmux on a Mac" if sys.platform == "darwin" else (
        "tmux on Linux" if popup else "tmux on Linux, before 3.2")
    view["key"] = _seen(seen) + f"; tmux over ssh: {_seen('tmux over ssh')}"
    why, step = _here(own, home)
    if why:
        return dict(view, said=why, step=step)
    key, state, taken = tmux_key(bound, own)
    at = "~/.tmux.conf"
    view.update(name=key, state=state, taken=taken, file=at,
                line=[tmux_line(key, opened_by(own, bool(winline.on_path("less")), "screen"), popup)],
                now=f"tmux source-file {at}", out_now=f"tmux unbind-key {key}",
                press=f"press tmux's prefix (Ctrl-b, unless you changed it), then {key}",
                said=(f"It is in place: {key} opens the asks." if state == OURS else
                      _key_words(key, state, taken, "tmux's prefix keys")))
    if state == UNREAD:
        view["said"] += " Run inside tmux, this command reads it."
    if not m:
        view["said"] += " tmux's version could not be read; the line needs 3.2 or newer."
    elif not popup:
        view["said"] += f" tmux {contract.shown(version)[:20]} has no popup, so the list opens in a window of its own."
    return view


def herdr_view(own, home):
    name = "Herdr on " + ("Windows" if os.name == "nt" else "a Mac" if sys.platform == "darwin" else "Linux")
    view = {"view": "Herdr, the tab app", "click": NOT_TRIED,
            "key": _seen(name) + f"; showing another machine: {_seen('Herdr showing another machine')}"}
    if os.name == "nt":
        return dict(view, said="Pit Board has no line for it on Windows.")
    at = os.path.join(os.path.expanduser("~"), ".config", "herdr", "config.toml")
    try:
        with open(at, encoding="utf-8-sig") as f:
            text = f.read()
    except (FileNotFoundError, NotADirectoryError):
        if not winline.on_path("herdr"):
            return dict(view, said="It was not found here, so there is no line for it.")
        text = ""                                             # no file of the person's: Herdr's own keys alone
    except (OSError, UnicodeDecodeError):
        text = None
    why, step = _here(own, home)
    if why:
        return dict(view, said=why, step=step)
    key, state, taken = herdr_key(text, own)
    short = leave._short(at)
    block = herdr_block(key, opened_by(own, bool(winline.on_path("less"))))
    view.update(name=key, state=state, taken=taken, file=short, line=block, now="herdr server reload-config",
                out_now="herdr server reload-config", press=f"press {key}",
                said=f"It is in {short}: {key} is its key." if state == OURS else _key_words(key, state, taken, short))
    return view


def views(home, ask=None):
    own = os.path.join(os.path.abspath(home), "bin", "pitboard")
    away = "opens nothing there: the page is a file on the computer where the session runs"
    out = [{"view": "A terminal on this computer",
            "click": "opens the page of the asks where the terminal passes links on; Pit Board cannot see from here "
                     "whether yours does",
            "said": "This shows the same asks in the terminal:",
            "step": leave.own_step(leave.copy_line(home, *LIST), home, *LIST).split("\n")}]
    if os.name != "nt":
        out.append(tmux_view(own, home, ask))
    out.append(herdr_view(own, home))
    return out + [{"view": "Another computer", "click": away, "key": _seen("another computer")},
                  {"view": "A phone", "click": away, "key": _seen("a phone")}]


def lines(found, width):
    """The views as a person reads them. A line to put in stands with the way to take it out."""
    def said(text, pad="   "):
        return render.wrap(pad + text, width, pad)

    def typed(rows):
        return [f"     {leave.kept(ln)}" for ln in rows]
    out = render.wrap("Where a click on the count opens the asks of every lane, and the line that gives you a key for "
                      "it. You put a line in yourself: Pit Board changes no setting of your terminal, tmux or the tab "
                      "app. `pb`, typed in a Claude Code session, works in every one.", width)
    for n, v in enumerate(found, 1):
        out += ["", f"{n}. {v['view']}"] + said(f"Click: {v['click']}.")
        if v.get("key"):
            out += said(f"Key: {v['key']}.")
        if v.get("said"):
            out += said(v["said"])
        out += typed(v.get("step", []))
        if not v.get("line"):
            continue
        many = len(v["line"]) > 1
        if v["state"] != OURS:
            out += said(f"Put {'these lines' if many else 'this line'} at the end of {v['file']}:") + typed(v["line"])
            out += said("This makes it count now:") + typed([v["now"]])
            out += said(f"Then {v['press']}. q closes the list." if "less" in "".join(v["line"])
                        else f"Then {v['press']}. Enter closes the list.")
        out += said(f"To take it out: delete {'those lines' if many else 'that line'} from {v['file']}"
                    + (f" (the {len(v['line'])} from {v['line'][0]} on)" if many else "") + ", then run:")
        out += typed([v["out_now"]])
    return out
# P417: the last line of shortcut.py.
