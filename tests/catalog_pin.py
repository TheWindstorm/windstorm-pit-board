"""P341 (plan G21.1): is Pit Board's entry in a catalog file pinned to a release?

    python3 -I tests/catalog_pin.py <a catalog's marketplace.json> [--origin URL]

Run on the changed file, before the change that moves the pin is pushed, and on the public file after it. The entry's
ref must be a release tag, vX.Y.Z (a build that is not the release, X.Y.Z-dev, never stands in a public catalog), the
origin must hold that tag, and the entry's sha must be that tag's own commit. It writes nothing, and says each fault by
name. Exit 0: pinned to a release; 1: not, or something could not be read; 2: a wrong call.
"""
import json
import re
import subprocess
import sys

NAME = "windstorm-pit-board"
ORIGIN = "https://github.com/TheWindstorm/windstorm-pit-board.git"


def tag_commit(origin, tag):
    """(the commit the origin's tag stands on, or None where there is no such tag; why it could not be read, or None)"""
    try:
        p = subprocess.run(["git", "ls-remote", origin, f"refs/tags/{tag}", f"refs/tags/{tag}^{{}}"], timeout=60,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, type(e).__name__
    if p.returncode != 0:
        return None, f"git ended exit {p.returncode}"
    at = dict(reversed(ln.split("\t")) for ln in p.stdout.splitlines() if "\t" in ln)
    return at.get(f"refs/tags/{tag}^{{}}") or at.get(f"refs/tags/{tag}"), None


def entry_problems(catalog, origin=ORIGIN, commit_of=tag_commit):
    """Every way Pit Board's entry in a catalog (its JSON, read) is not pinned to a release of the origin's."""
    rows = catalog.get("plugins") if isinstance(catalog, dict) else None
    mine = [r for r in rows if isinstance(r, dict) and r.get("name") == NAME] if isinstance(rows, list) else []
    if len(mine) != 1:
        return [f"the catalog holds {len(mine)} entries named {NAME}, not one"]
    source = mine[0].get("source")
    ref, sha = (source.get("ref"), source.get("sha")) if isinstance(source, dict) else (None, None)
    if not isinstance(ref, str) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", ref):
        return [f"the entry's ref is {ref!r}, not a release tag vX.Y.Z"]
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40}", sha):
        return [f"the entry's sha is {sha!r}, not a commit's 40 characters"]
    at, why = commit_of(origin, ref)
    if why:
        return [f"the origin's tag {ref} could not be read ({why})"]
    if at is None:
        return [f"the origin has no tag {ref}"]
    return [] if at == sha else [f"the entry's sha is {sha}; the origin's tag {ref} stands on {at}"]


def main(argv):
    args, origin = list(argv), ORIGIN
    if "--origin" in args[:-1]:
        i = args.index("--origin")
        origin = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1 or args[0].startswith("-"):
        print(__doc__.strip())
        return 2
    try:
        with open(args[0], encoding="utf-8") as f:
            catalog = json.load(f)
    except (OSError, ValueError) as e:
        print(f"catalog pin: REFUSED. {args[0]} could not be read ({type(e).__name__}).")
        return 1
    faults = entry_problems(catalog, origin)
    print("\n".join(f"catalog pin: REFUSED. {x}." for x in faults) or "catalog pin: the entry is pinned to a release.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
