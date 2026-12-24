"""P276 (G21.9): is a newer release of Pit Board out? Read from what is on this computer: the copy of the plugin catalog
that Claude Code keeps, of the catalog this install came from. No network call, and nothing of Claude Code's is changed.
A read that could not be made is never "no newer release": `pitboard version` says it (lines). Standard library only.
"""
import json
import os
import re
from datetime import datetime, timedelta, timezone

from . import __version__, contract, launch, store, timefmt

TOLD = "newer-release.reminded"      # in state/: the machine-day, and what was told in it (a name every uninstall knows)
OLD_DAYS = 7


def catalog_of(folder):
    """The catalog a folder of Claude Code's plugin cache came from (cache/CATALOG/PLUGIN/VERSION), as either system
    writes a path; None for any other folder."""
    p = [x for x in re.split(r"[\\/]+", str(folder)) if x]
    return p[-3] if len(p) > 4 and p[-2] == launch.PLUGIN and p[-4] == "cache" else None


def _json(path):
    with open(path, encoding="utf-8-sig") as f:                       # P302: a byte order mark is no part of the JSON
        d = json.load(f)
    if not isinstance(d, dict):
        raise ValueError("not a JSON object")
    return d


def look():
    """None where this Pit Board is installed from no catalog, or Claude Code's plugin list could not be read (`version`
    says that by itself). Else {cat, rows, why, names, at, copy}: why the catalog could not be read, or None; the
    release its entry names (its version tag; None for a branch or a -dev version); when Claude Code last refreshed it
    (None: not known); whether it is a copy at all (a catalog added as a folder is read where it stands)."""
    n = len(launch.UNREAD)
    rows = launch._registry(launch._claude_dir(), True)
    del launch.UNREAD[n:]
    if not rows:
        return None
    cat = catalog_of(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) or catalog_of(rows[0][0])
    if cat is None:
        return None
    got = {"cat": cat, "rows": [r for r in rows if catalog_of(r[0]) == cat], "why": None, "names": None, "at": None,
           "copy": True}
    try:
        known = _json(os.path.join(launch._claude_dir(), "plugins", "known_marketplaces.json"))[cat]
        place, source = known["installLocation"], known.get("source")
        got["copy"] = not (isinstance(source, dict) and source.get("source") in ("directory", "file"))
        try:
            at = datetime.fromisoformat(known["lastUpdated"].replace("Z", "+00:00"))
            got["at"] = at if at.tzinfo else None
        except (KeyError, AttributeError, ValueError):
            pass
        listed = _json(place if os.path.isfile(place) else os.path.join(place, ".claude-plugin", "marketplace.json"))
        entry = next(e for e in listed["plugins"] if e["name"] == launch.PLUGIN)
        ref = entry["source"].get("ref") if isinstance(entry["source"], dict) else None
        ref = ref[1:] if isinstance(ref, str) and ref.startswith("v") else ref
        got["names"] = ref if isinstance(ref, str) and launch._vkey(ref) and not ref.endswith("-dev") else None
    except StopIteration:
        got["why"] = "no entry for Pit Board"
    except Exception as e:  # noqa: BLE001 - every shape of a file that is not Pit Board's is the third answer
        got["why"] = type(e).__name__
    return got


def _line(got):
    """(the line's words, its command) while the catalog names a release newer than the one running; else None."""
    new = got["names"]
    if new is None or launch._vkey(new) <= launch._vkey(__version__):
        return None
    n = len(launch.UNREAD)
    pin, bad = (launch._read(os.path.join(store.home(), "update", f)) for f in ("pin", "bad-versions"))
    del launch.UNREAD[n:]
    if new in (bad or []):                                   # never run in this home: no step moves to it
        return None
    from . import leave
    if pin:
        return f"Pit Board {new} is out, {__version__} is pinned here:", leave.typed("self-update", "--unpin")
    if any((launch._vkey(r[1]) or (-1,)) >= launch._vkey(new) for r in got["rows"]):
        return (f"Pit Board {new} is installed, {__version__} runs here:",
                leave.typed("version") + " shows what is picked")
    move = f"claude plugin update {launch.PLUGIN}@{got['cat']}"
    row = got["rows"][0] if got["rows"] else (None, None, "user", None)
    if row[2] in ("local", "project") and isinstance(row[3], str):
        return f"Pit Board {new} is out, {__version__} runs here: in {row[3]}, run:", f"{move} --scope {row[2]}"
    return f"Pit Board {new} is out, {__version__} runs here:", move


def _first_today(what, cfg):
    """Whether `what` was not told yet in this machine-day, and it is told now. A mark that cannot be read or kept:
    told again (twice may happen, never may not)."""
    path, day = os.path.join(store.home(), "state", TOLD), datetime.now(timefmt.zone(cfg["display_tz"])).date().isoformat()
    d = store.read_json(path)
    told = d["told"] if isinstance(d, dict) and d.get("day") == day and isinstance(d.get("told"), list) else []
    if what in told:
        return False
    try:
        from . import leave
        store.own_dir(os.path.dirname(path))
        leave.write_atomic(path, json.dumps({"day": day, "told": told + [what]}).encode("utf-8"))
    except OSError:
        pass
    return True


def on_the_board(cfg, width):
    """The lines above the board's own first line: [] when there is nothing to say. Never raises."""
    from . import render
    try:
        got = look()
        if got is None or got["why"]:
            return []
        said = [_line(got)]
        old = datetime.now(timezone.utc) - got["at"] if got["at"] and got["copy"] else timedelta(0)
        if old > timedelta(days=OLD_DAYS) and _first_today("board", cfg):
            said.append((f"The plugin catalog here is {old.days} days old, so a newer Pit Board would not be seen. To refresh "
                         "it:", f"claude plugin marketplace update {got['cat']}"))
        out = []
        for words, step in filter(None, said):               # the step whole: beside its words, or on its own line
            whole = f"{words} {step}"
            out += [whole] if render.cols(whole) <= width else render.wrap(words, width) + render.wrap("  " + step, width)
        return out
    except Exception:  # noqa: BLE001 - a board is never stopped by it
        return []


def at_start(sid, cfg):
    """The operator's line at a session's start, once per session per machine-day; else None."""
    got = look()
    line = None if got is None or got["why"] else _line(got)
    return " ".join(line) if line and _first_today(str(sid), cfg) else None


def version_lines(cfg):
    """`pitboard version`: the release the catalog names and when Claude Code last refreshed its copy of it."""
    try:
        got = look()
        if got is None:
            return []
        lead = f"catalog {got['cat']}"
        if got["why"]:
            return [f"{lead}: could not be read ({got['why']}), so a newer release would not be seen"]
        when = ("when it was refreshed is not known" if got["at"] is None else
                f"refreshed {timefmt.show(contract.ts_of(got['at']), timefmt.zone(cfg['display_tz']))}")
        return [f"{lead} names {got['names'] or 'no release of Pit Board'}; " + (when if got["copy"] else "a folder, read as it is")]
    except Exception:  # noqa: BLE001                  # never fails `version`
        return []
# P417: the last line of newer.py.
