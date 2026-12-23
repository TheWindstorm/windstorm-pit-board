"""P362 (G10.4): is the status line wrapper in Pit Board's home the one this version's setup writes? An update brings
Pit Board's code, never that file: only setup writes it. So after an update the board, the list and `pitboard version`
say it, with the one command, until setup has been run. Standard library only; nothing here is written but one mark.
"""
import hashlib
import json
import os
import re
import shlex
import sys

from . import __version__, leave, store

SUM = "# pitboard setup wrote every line above, sha256 "       # the wrapper's last line, from 0.1.7 on
TOLD = "wrapper-by-hand.reminded"                              # in state/: which text of it was told on a board
# The wrappers of the releases before that line, each with the home and the person's own command taken out (_shape).
RELEASED = {
    "289311ad6713077d8881b89e4c4d2e90295b97339f4b5cdd8482f374b7e7b06f",   # 0.1.0 to 0.1.2
    "c25020c3f9b3ea1ec4fbf80d3f0d9eefb8af58b5a84ffb712b003ae77d416398",   # 0.1.3, 0.1.4
    "de97f589c27235c69f83181a40ab50d91954099e84064b24fb69c753e6f29d7e",   # 0.1.5
    "17caae9f65e987e6dac68abdf2865c7ae6fb5865c75c67b3c2d4af2479b40a37",   # 0.1.6, statusline.sh
    "00a982a60d85307a68ce5f84066d619d4758333567bc74a873d86862b8caca61"}   # 0.1.6, statusline.py
OWN = "own=$(printf '%s' \"$in\" | "


def signed(text):
    """The wrapper's text with its last line: the sum of the lines above it, so that a change by hand is told from a
    file another version's setup wrote."""
    return text + SUM + hashlib.sha256(text.encode("utf-8")).hexdigest() + "\n"


def _called(text):
    """(the home, the person's own command or None) as the wrapper's own lines name them; None for a part not found."""
    own, home = None, None
    for ln in text.split("\n"):
        if ln.startswith(leave.MARK):
            own = json.loads(ln[len(leave.MARK):]) or None
        elif ln.startswith("    sys.exit(main(") and ln.endswith("))"):
            home = json.loads("[" + ln[len("    sys.exit(main("):-2] + "]")[0]
        elif home is None and ln.startswith("H="):
            home = shlex.split(ln[2:])[0]
        elif home is None and "PITBOARD_HOME=" in ln:
            home = shlex.split(ln.split("PITBOARD_HOME=", 1)[1].split("; printf", 1)[0])[0]
    return home, own


def _shape(text, home, own):
    """The sum of the wrapper's text without what is this person's: the line for their command, the two that run it,
    and the home. A line that does not say what the line for the command says stays in, so the sum is no release's."""
    out = []
    for ln in text.split("\n"):
        if ln.startswith(leave.MARK):
            ln = "MARK"
        elif ln == ("own=" if not own else None) or own and ln.startswith(OWN) and ln.endswith(
                " -c " + shlex.quote(own) + " 2>/dev/null)"):
            ln = "own"
        elif ln == f"    sys.exit(main({json.dumps(home)}, {json.dumps(own or '')}))":
            ln = "main"
        out.append(ln)
    text = "\n".join(out)
    for real in (shlex.quote(os.path.join(home, "bin", "pitboard")), shlex.quote(home)):
        text = text.replace(real, "HOME")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read(home):
    """What the wrapper in this home is: "this" (as this version's setup writes it), "other" (as another version's
    setup wrote it), "hand" (changed since a setup wrote it), or None when there is none. Raises leave.Unread."""
    from . import setup
    path = setup.wrapper_path(home)
    raw = leave.read_bytes(path)
    if raw is None:
        return None
    try:
        text = raw.decode("utf-8")
        named, own = _called(text)
        named = named or home
        known = leave.wrapper_read(path)[0] in ("command", "none")
        if text == setup.wrapper_text(own, named, known):
            return "this"
        above, _, last = text[:-1].rpartition("\n")
        if last.startswith(SUM):
            return "other" if signed(above + "\n") == text else "hand"
        return "other" if _shape(text, named, own) in RELEASED else "hand"
    except (ValueError, IndexError, TypeError, AttributeError):   # not UTF-8, or a line of ours in no form of ours
        return "hand"


def runs(home):
    """Which of the person's settings run this wrapper: "account", "folder" (only folders set up with --folder), None."""
    from . import setup
    if leave.other_config():
        return None
    d = leave.read_object(setup.claude_settings_path()) or {}
    sl = d.get("statusLine")
    if leave.setting_kind(sl.get("command") if isinstance(sl, dict) else None, setup.wrapper_path(home)) in ("ours", "changed"):
        return "account"
    return "folder" if (leave.read_object(os.path.join(home, leave.SETUP_RECORD)) or {}).get("folders") else None


def step(home, folder=None):
    """The one command, by the home's own copy, its lines whole: on Windows as either shell runs it (P200). P394: with
    `folder`, setup for that folder."""
    from . import cli
    if os.name == "nt":
        return str(leave.home_steps(home, *(["setup", "--folder", folder, "--apply"] if folder else
                                            cli.STEP.split()))).split("\n")
    return [leave.kept(leave._shell(os.path.join(home, "bin", "pitboard")) + (
        f" setup --folder {leave._shell(folder)} --apply" if folder else cli.STEP))]


def on_the_board(home, width):
    """The lines for a board or a list: while another version's setup wrote the wrapper, each time; for a wrapper the
    person changed, once for each text of it. [] when there is nothing to say. Never raises."""
    from . import render
    try:
        what = read(home)
        if what not in ("other", "hand") or runs(home) != "account" or what == "hand" and not _first(home):
            return []
        words = (f"Your status line still runs the file another version's setup wrote; the update to {__version__} does "
                 "not change it. Until setup is run, it can stay silent where Pit Board could not read. Setup shows what "
                 "it changes, asks first at your own terminal, and keeps your own status line:" if what == "other" else
                 "The status line file in Pit Board's home was changed by hand, so it stays as it is and does not have "
                 f"what {__version__} brings. Setup writes this version's, and keeps yours beside it as a backup:")
        return render.wrap(words, width) + ["  " + ln for ln in step(home)]
    except Exception:  # noqa: BLE001 - a board is never stopped by it; `pitboard version` says what could not be read
        return []


def _first(home):
    """Whether this text of the wrapper was not told yet, and it is told now. A mark that cannot be kept: told again."""
    from . import setup
    path = os.path.join(home, "state", TOLD)
    now = hashlib.sha256(leave.read_bytes(setup.wrapper_path(home)) or b"").hexdigest()
    d = store.read_json(path)
    if isinstance(d, dict) and d.get("told") == now:
        return False
    try:
        store.own_dir(os.path.dirname(path))
        leave.write_atomic(path, json.dumps({"told": now}).encode("utf-8"))
    except OSError:
        pass
    return True


def version_lines(home):
    """`pitboard version`: nothing for this version's own wrapper; else what it is, and the step. Never raises."""
    try:
        what = read(home)
        if what not in ("other", "hand"):
            return []
        who = runs(home)
        if who is None:
            return []
        said = ("status line wrapper: written by another version's setup" if what == "other"
                else "status line wrapper: changed by hand (yours, left as it is)")
        at = None
        if who == "folder":                                   # P394: setup for a folder writes an older one anew
            from . import folder
            if not folder.older(home):
                return [said, "  setup for one folder does not write it anew"]
            all_ = (leave.read_object(os.path.join(home, leave.SETUP_RECORD)) or {}).get("folders") or []
            at = next((f for f in all_ if isinstance(f, str) and folder.again(f, home)), None)
            if at is None:
                return [said, "  the next setup for one folder writes this version's"]
        lines = step(home, at)
        head = "  to write this version's" + (", a copy of yours kept" if what == "hand" else "") + ":"
        if len(lines) == 1 and not at:                        # a folder's path can be long: on a line of its own (P254)
            return [said, f"{head} {lines[0]}"]
        return [said, head] + ["    " + ln for ln in lines]
    except leave.Unread:
        return ["status line wrapper: could not be read, so whether it is this version's is not known"]
    except Exception:  # noqa: BLE001
        return []
# P417: the last line of oldwrapper.py.
