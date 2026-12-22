"""Not a test file. P56: what Claude Code's own `claude plugin install|uninstall` does to its plugin list (C13), for
the stand-ins of `claude` that tests write: setup for one folder reads the list after the install and goes on only
when it names the install.

LIST is Python source a stand-in script carries; it calls as_claude_code_does() where the real command would have
done its work. The row of that scope (for a folder: of that folder) is put in by an install and taken out by an
uninstall; an uninstall of a row the list does not hold is refused with exit 1, as Claude Code's own (P160). A list that cannot be read is left as it is, as a test that made it so wants.
"""
import os

LIST = r'''
def as_claude_code_does():
    import json, os, sys
    a = sys.argv[1:]
    if a[:1] != ["plugin"] or a[1:2] not in (["install"], ["uninstall"]) or len(a) < 3:
        return
    p = os.path.join(os.path.expanduser("~"), ".claude", "plugins", "installed_plugins.json")
    scope = a[a.index("--scope") + 1] if "--scope" in a else "user"
    try:
        with open(p) as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {"version": 2, "plugins": {}}
    except (OSError, ValueError):
        return
    if not isinstance(d, dict) or not isinstance(d.get("plugins"), dict):
        return
    rows = d["plugins"].get(a[2], [])
    if not isinstance(rows, list):
        return
    here = os.path.realpath(os.getcwd())
    held = len(rows)
    rows = [e for e in rows if not (isinstance(e, dict) and (e.get("scope") or "user") == scope and (
        scope == "user" or os.path.realpath(str(e.get("projectPath", ""))) == here))]
    if a[1] == "uninstall" and len(rows) == held:     # P160: an install the list does not hold is refused, exit 1
        sys.stderr.write("stand-in: that plugin is not in the list for this scope here\n")
        sys.exit(1)
    if a[1] == "install":
        rows.append(dict({"scope": scope, "version": "0.1.5", "installPath": "/x"},
                         **({} if scope == "user" else {"projectPath": here})))
    if rows:
        d["plugins"][a[2]] = rows
    else:
        d["plugins"].pop(a[2], None)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(d, f)

'''


# P197: the name Claude Code's program has on this system: claude.exe on Windows (a file named claude with no extension
# is not taken there, and the PATH does not find it), claude elsewhere.
CLAUDE = "claude.exe" if os.name == "nt" else "claude"


def found_only(tmp_path):
    """A folder that holds a `claude` to be found by its full path and never started: the test's own stand-in for
    subprocess.run answers in its place. P56: Pit Board runs only a claude it found on the PATH."""
    d = tmp_path / "claude-found-only"
    d.mkdir(exist_ok=True)
    p = d / CLAUDE
    p.write_text("#!/bin/sh\necho 'a claude that is only to be found: the test runs its own stand-in' >&2\nexit 97\n")
    p.chmod(0o755)
    return str(d)
