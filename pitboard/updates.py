"""P348 (G21.9): does Claude Code update Pit Board by itself? `pitboard version` says on, off, or could not be read,
about the catalog this install came from. Claude Code leaves updates off for a catalog a person adds. Reads only; a
read that could not be made is the third answer, never "off". Of a settings file only the names below are looked at,
and nothing of what stands in it is printed. Setup's own line for that switch (P349) reads by this file too, and writes
in setup.py. Standard library only.
"""
import json
import os
import sys

from . import launch, newer

ON, OFF, UNREAD = "on", "off", "could not be read"
TRAFFIC = "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"         # on with any value but an empty one, "0" too
OFF_BY = ("DISABLE_AUTOUPDATER", "DISABLE_UPDATES", TRAFFIC)
FORCE = "FORCE_AUTOUPDATE_PLUGINS"                           # plugins are updated beside any of the three
KNOWN = "extraKnownMarketplaces"
FROM_CLAUDE_AI = "claudeai-"                                 # how Claude Code names a catalog of claude.ai
STARTS_OFF = ("github", "git", "url", "directory", "file")   # the kinds of catalog a person adds
WIDTH = 100


class Unread(Exception):
    """A read that could not be made: its words are the reason, with nothing of a file's text."""


def company_folder():
    """Where Claude Code reads the settings a company puts on a computer."""
    if os.name == "nt":
        return r"C:\Program Files\ClaudeCode"
    return "/Library/Application Support/ClaudeCode" if sys.platform == "darwin" else "/etc/claude-code"


def _short(path):
    from . import leave
    return leave._short(path)


def _object(path):
    """The JSON object in a file, {} when the file is not there (a link to nothing is there)."""
    try:
        return newer._json(path)
    except Exception as e:  # noqa: BLE001 - every shape of a file that is not Pit Board's is the third answer
        if isinstance(e, FileNotFoundError) and not os.path.lexists(path):
            return {}
        raise Unread(f"{_short(path)} ({type(e).__name__})") from None


def _part(d, key, path):
    v = d.get(key, {})
    if not isinstance(v, dict):
        raise Unread(f"{_short(path)} (its {key if key in (KNOWN, 'env') else 'entry for this catalog'} is no object)")
    return v


def _company(cat):
    """Stops where a company's settings have a say in it, or could not be read: they stand above the person's own, and
    what they say is not worked out here."""
    top = company_folder()
    more, sent = os.path.join(top, "managed-settings.d"), os.path.join(launch._claude_dir(), "remote-settings.json")
    try:
        names = sorted(n for n in os.listdir(more) if n.endswith(".json"))
    except FileNotFoundError:
        names = []
    except OSError as e:
        raise Unread(f"your organization's settings here could not be read ({_short(more)}, {type(e).__name__})") from None
    # what is shown for a file of the folder is the folder: a name in it is the company's own word
    for path, shown in ([(os.path.join(top, "managed-settings.json"),) * 2] + [(os.path.join(more, n), more) for n in names]
                        + [(sent, sent)]):
        try:
            text = json.dumps(newer._json(path), ensure_ascii=False)
        except Exception as e:  # noqa: BLE001 - as _object
            if isinstance(e, FileNotFoundError) and not os.path.lexists(path):
                continue
            raise Unread(f"your organization's settings here could not be read ({_short(shown)}, "
                         f"{type(e).__name__})") from None
        if any(word in text for word in (cat, KNOWN, FORCE, *OFF_BY)):
            raise Unread(f"your organization's settings here ({_short(shown)}) can decide it, and Pit Board does not work out "
                         "what they say")


def _set(name, given):
    """Where Claude Code's own name is set to yes, or None. The settings' env part stands before the environment."""
    for where, values in given:
        if name in values:
            word = str(values[name]).strip().lower()
            if name == TRAFFIC:
                return where if str(values[name]) else None
            if word in ("1", "true", "yes", "on"):
                return where
            if word not in ("", "0", "false", "no", "off"):
                raise Unread(f"{where} ({name} is set to neither yes nor no)")
            return None
    return None


def _listed(cat):
    """Claude Code's own list of catalogs that names this one."""
    return os.path.join(launch._claude_dir(), "plugins",
                        f"known_marketplaces{'_claudeai' if cat.startswith(FROM_CLAUDE_AI) else ''}.json")


def source_of(cat):
    """P349: where a catalog comes from, as Claude Code wrote it in its own list; Unread where it is not one of the
    kinds a person adds."""
    path = _listed(cat)
    source = _part(_object(path), cat, path).get("source")
    if not isinstance(source, dict) or source.get("source") not in STARTS_OFF:
        raise Unread(f"{_short(path)} (a kind of source not known here)")
    return source


def _answer(cat):
    """(ON or OFF, the names that switched every catalog off as (name, where)), in Claude Code's own order; raises
    Unread for the third answer."""
    from . import leave
    if leave.other_config():
        raise Unread("Claude Code uses another config folder here (CLAUDE_CONFIG_DIR)")
    _company(cat)
    path = os.path.join(launch._claude_dir(), "settings.json")
    mine = _object(path)
    handed = leave.person_env()                              # P56: the launcher drops these names from its own
    given = [(f"the env part of {_short(path)}", _part(mine, "env", path)),
             ("the environment", os.environ if handed is None else handed)]
    by = [(n, where) for n in OFF_BY for where in [_set(n, given)] if where]
    if by and not _set(FORCE, given):
        return OFF, by
    entry = _part(_part(mine, KNOWN, path), cat, path)
    if entry.get("autoUpdate") is None:
        path = _listed(cat)
        known = _object(path)
        if cat not in known:
            raise Unread(f"{_short(path)} (does not name it)")
        entry = _part(known, cat, path)
    switch = entry.get("autoUpdate")
    if isinstance(switch, bool):
        return (ON if switch else OFF), []
    if switch is not None:
        raise Unread(f"{_short(path)} (autoUpdate is neither true nor false)")
    if cat.startswith(FROM_CLAUDE_AI):
        return ON, []
    source_of(cat)
    return OFF, []


def state():
    """(the answer, or None where Pit Board came from no catalog; the catalog, None where it is not known; the names
    that switched every catalog off; why it could not be read). Never raises."""
    n = len(launch.UNREAD)
    rows = launch._registry(launch._claude_dir())
    del launch.UNREAD[n:]
    if rows == []:
        return None, None, [], ""
    cat = None
    try:
        got = newer.look()
        if got is None:
            raise Unread("Claude Code's plugin list" if rows is None else "the catalog it came from")
        cat = got["cat"]
        answer, by = _answer(cat)
        return answer, cat, by, ""
    except Unread as e:
        return UNREAD, cat, [], str(e)
    except Exception as e:  # noqa: BLE001 - never fails `version`, and never "off"
        return UNREAD, cat, [], f"Pit Board's own read ({type(e).__name__})"


def place(cat):
    """Where Claude Code shows the switch."""
    return f"type /plugin, open the Marketplaces tab, choose {cat or 'the catalog Pit Board came from'}"


def off_by(by):
    """The names that switch every catalog off, as a sentence's end: "NAME is set in the environment"."""
    at = list(dict.fromkeys(where for _, where in by))
    names = " and ".join(name for name, _ in by) if len(at) == 1 else \
        " and ".join(f"{name} (in {where})" for name, where in by)
    return f"{names} {'is' if len(by) == 1 else 'are'} set" + (f" in {at[0]}" if len(at) == 1 else "")


def version_lines():
    """`pitboard version`: (the answer, or None where Pit Board came from no catalog; its lines)."""
    from . import leave
    from .render import wrap
    answer, cat, by, why = state()
    if answer is None:
        return None, []
    if answer == ON:
        said = [f"updates on for catalog {cat}: Claude Code brings a newer Pit Board by itself"]
    elif by:                                                 # the menu does not show the switch then: never its step
        said = [f"updates off for every plugin: {off_by(by)}",
                "  to have updates, take {} out, then run {} again".format("it" if len(by) == 1 else "them",
                                                                           leave.typed("version"))]
    elif answer == OFF:
        said = [f"updates off for catalog {cat}: no newer Pit Board comes by itself. To switch them on:",
                f'  {place(cat)}, choose "Turn on auto-update"']
    else:
        said = [f"updates could not be read{f' for catalog {cat}' if cat else ''}: {why}. To see the switch:",
                "  " + place(cat)]
    return answer, [ln for part in said for ln in wrap(part, WIDTH, "  ")]
# P417: the last line of updates.py.
