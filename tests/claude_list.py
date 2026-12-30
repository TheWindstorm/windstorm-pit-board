"""Not a test file. P56: what Claude Code's own `claude plugin install|uninstall` does to its plugin list (C13), for
the stand-ins of `claude` that tests write: setup for one folder reads the list after the install and goes on only
when it names the install.

It refuses as Claude Code's own does (2.1.356, seen 2026-12-23 on Linux, P401 and P403): an uninstall for a folder whose
.claude is a link to nothing, or a link it would have to write through; and one in a folder that the list names by a
path that is a link now, for it compares the list's path with the real path of the folder it runs in.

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

    def linked(at):                               # a link of this account's own, not the system's (macOS: /var, /tmp)
        while at != os.path.dirname(at):
            if os.path.islink(at) and (os.name == "nt" or os.lstat(at).st_uid == os.getuid()):
                return True
            at = os.path.dirname(at)
        return False

    def named(at):
        return at == here or os.path.realpath(at) == here and not linked(at)
    cd = os.path.join(here, ".claude")
    ls = os.path.join(cd, "settings.local.json")
    if a[1] == "uninstall" and scope == "local" and os.path.islink(cd):
        try:
            with open(ls) as f:
                on = (json.load(f).get("enabledPlugins") or {}).get(a[2])
        except (OSError, ValueError):
            on = None
        if on or not os.path.exists(cd):
            sys.stderr.write(ls + (" is still switched on, and the settings change failed (SymlinkWriteRefusedError: "
                             "Refusing to write into symlinked directory: " + cd + ")\n" if on else
                             " is there and could not be read, so it may still switch the plugin on\n"))
            sys.exit(1)
    rows = [e for e in rows if not (isinstance(e, dict) and (e.get("scope") or "user") == scope and (
        scope == "user" or named(str(e.get("projectPath", "")))))]
    if a[1] == "uninstall" and len(rows) == held:     # P160: an install the list does not hold is refused, exit 1
        sys.stderr.write("stand-in: that plugin is not in the list for this scope here\n")
        sys.exit(1)
    if a[1] == "install":
        rows.append(dict({"scope": scope, "version": "0.1.5", "installPath": INSTALL_PATH},
                         **({} if scope == "user" else {"projectPath": here})))
    if rows:
        d["plugins"][a[2]] = rows
    else:
        d["plugins"].pop(a[2], None)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        json.dump(d, f)

'''
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# P63 (c): an install Claude Code records names a copy of Pit Board that runs, this tree, as a real install's
# version folder does; setup's last act is the launcher's own check, and it finds that copy.
LIST = LIST.replace("INSTALL_PATH", repr(ROOT))


def _list_path(claude_dir):
    return os.path.join(os.fspath(claude_dir), "plugins", "installed_plugins.json")


_MADE = {}      # list path -> the folders listed_for_the_account made for it, deepest first (None: the list was there)


def listed_for_the_account(claude_dir, version=None):
    """P63 (c): the world of the README's road: Claude Code's plugin list names Pit Board for the account, at a copy
    that runs (this tree). Rows already in the list stay, before the new one; the list is made where there is none."""
    import json
    from pitboard import __version__
    p = _list_path(claude_dir)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        d = {"version": 2, "plugins": {}}
        made, up = [], os.path.dirname(p)
        while not os.path.isdir(up):
            made.append(up)
            up = os.path.dirname(up)
        _MADE.setdefault(p, made)
    rows = [e for e in d["plugins"].get(PLUGIN_KEY, []) if not (isinstance(e, dict) and e.get("scope") == "user")]
    d["plugins"][PLUGIN_KEY] = rows + [{"scope": "user", "version": version or __version__, "installPath": ROOT}]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


def taken_off_by_claude_code(claude_dir):
    """P63 (c): after setup, Claude Code's own `claude plugin uninstall` took the account's install off again, as it
    does: the user row goes and, with no other row, Pit Board's key; a list listed_for_the_account made, with
    nothing else in it, goes with the folders it made, so a home with no ~/.claude before is one again."""
    import json
    p = _list_path(claude_dir)
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    rows = [e for e in d["plugins"].get(PLUGIN_KEY, []) if not (isinstance(e, dict) and e.get("scope") == "user")]
    if rows:
        d["plugins"][PLUGIN_KEY] = rows
    else:
        d["plugins"].pop(PLUGIN_KEY, None)
    made = _MADE.pop(p, None)
    if made is not None and not d["plugins"]:
        os.remove(p)
        for folder in made:
            os.rmdir(folder)
        return
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


PLUGIN_KEY = "windstorm-pit-board@thewindstorm"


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
