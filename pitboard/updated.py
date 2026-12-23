"""P409 (G21.9): the version that runs here changed: the operator is told once per home, at the first session start with
a person in it. Read from Pit Board's own home: `update/last-seen-version`, or, where no start wrote it yet, the version
the launcher copy came from. No network call, and nothing of Claude Code's is changed. Standard library only.
"""
import os

from . import __version__, launch, stablecopy

SEEN = os.path.join("update", "last-seen-version")
NOTE = "version-"          # in update/generation-shown: version-WAS-NOW, made by the one start that tells it
WORDS = ("Pit Board {how} from {was} to {now}. What changed: https://github.com/TheWindstorm/windstorm-pit-board/blob/"
         "v{now}/CHANGELOG.md In each session that was open before, type /reload-plugins or start it again: until then "
         "it keeps the hooks it started with.")


def _keep(home, version):
    """The version file written; else the words for the log."""
    from . import store
    try:
        store.own_dir(os.path.join(home, "update"))
        stablecopy._write_whole(os.path.join(home, SEEN), f"{version}\n".encode("utf-8"), 0o600)
    except OSError as e:
        return f"update/last-seen-version could not be written ({type(e).__name__})"
    return None


def _installed(version):
    """Whether Claude Code still lists an install of `version`; True too where its list could not be read."""
    n = len(launch.UNREAD)
    rows = launch._registry(launch._claude_dir(), True)
    del launch.UNREAD[n:]
    return rows is None or any(r[1] == version for r in rows)


def at_start(home, person):
    """(the operator's line or None, the words for the log or None). Called before the launcher copy is refreshed, for
    the refresh writes the copy's version anew. With no person in the session nothing is said, and the version before is
    kept for the next one with a person."""
    now = __version__
    if now.endswith("-dev") or stablecopy.misplaced(stablecopy.ROOT, launch._claude_dir(), now):
        return None, None
    was, why = stablecopy.version_in(home, SEEN)
    kept = was is not None
    if not kept and why in (None, stablecopy.NO_VERSION):
        was, why = stablecopy.marker(home)
    if why:                                              # P23: never taken for a first install
        return None, f"the version that ran here before is not known ({why}): nothing said of a change"
    if was is None or was == now:                        # a first install, or no change
        return None, None if kept or not person else _keep(home, now)
    if not person:
        return None, None if kept else _keep(home, was)
    back = launch._vkey(now) < launch._vkey(was)
    if back and _installed(was):                         # an older install beside the newer one: no step back
        return None, None
    note = f"{NOTE}{was}-{now}"
    if not stablecopy._once(home, note, unkept=None):    # another start told it, or no start can note that it did
        return None, f"the change from {was} to {now} was not told by this start" + (
            "" if os.path.lexists(os.path.join(home, *stablecopy.NOTES, note)) else ": it could not be noted")
    late = _keep(home, now)
    stablecopy._forget(home, lambda n: n == note, NOTE)
    return (WORDS.format(how="went back" if back else "was updated", was=was, now=now),
            f"told the change from {was} to {now}" + (f"; {late}" if late else ""))
# P417: the last line of updated.py.
