"""P109 (G18.1): the one-folder road says what it leaves outside the folder.

Seen 2026-11-25 on a Mac and on Linux (Claude Code 2.1.332): after `pitboard setup --folder DIR --apply` the
person's home held a new file, `~/.config/git/ignore`, with one line, `**/.claude/settings.local.json`. Pit Board's
code names no such file: it came with Claude Code's own install for one folder, which setup runs. Neither uninstall
named it, and the README said of this road: that folder's own settings, never yours.

The stand-in `claude` here makes the file as Claude Code was seen to: on an install with local scope it adds that
line to `~/.config/git/ignore`, making the file and its folder when they are not there.
"""
import io
import json
import os

import pytest

from conftest import NO_CLAUDE_PATH, native, stand_in_claude
from claude_list import LIST          # P56: the stand-in's plugin list, as Claude Code's
from pitboard import cli, folder as F, leave as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAMED = native("~/.config/git/ignore")                # as Pit Board shows its path on this system
LINE = "**/.claude/settings.local.json\n"
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
ep = d.setdefault("enabledPlugins", {})
if sys.argv[2] == "install":
    ep[sys.argv[3]] = True
    gi = os.path.join(os.path.expanduser("~"), ".config", "git", "ignore")
    os.makedirs(os.path.dirname(gi), exist_ok=True)
    if "**/.claude/settings.local.json\n" not in (open(gi).read() if os.path.exists(gi) else ""):
        open(gi, "a").write("**/.claude/settings.local.json\n")
else:
    ep.pop(sys.argv[3], None)
    if not ep: d.pop("enabledPlugins")
os.makedirs(os.path.dirname(ls), exist_ok=True)
json.dump(d, open(ls, "w"))
as_claude_code_does()                     # P56: and its plugin list, as Claude Code does
'''


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])

    def lane(name):
        d = tmp_path / "work" / name
        (d / ".claude").mkdir(parents=True)
        (d / ".claude" / "settings.local.json").write_text('{"model": "y"}\n')
        return d
    return home, home / ".config" / "git" / "ignore", lane


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def census_row(text):
    rows = [ln for ln in text.split("census:\n", 1)[-1].splitlines() if NAMED in ln]
    return rows


def test_G18_1_P109_the_one_folder_road_names_the_git_ignore_file_claude_codes_install_leaves_and_never_edits_it(world):
    home, ignore, lane = world
    faults = []
    a = lane("a")

    # the plan names it, as Claude Code's doing, and makes nothing
    code, plan = run("setup", "--folder", str(a))
    if code != 0 or NAMED not in plan or "Claude Code's" not in plan or ignore.exists():
        faults.append(f"the plan of setup --folder does not name the file as Claude Code's doing: {plan!r}")
    if any(len(ln) > 100 or ln.endswith("…") for ln in plan.splitlines()       # its own lines: since P153 a
           if "git" in ln or "Claude Code's" in ln):                            # path line is whole, past 100 too
        faults.append(f"the plan's lines on it are cut: {plan!r}")

    # the apply: the stand-in makes the file as Claude Code was seen to; the record keeps that it was not there
    code, said = run("setup", "--folder", str(a), "--apply")
    rec = json.loads((a / ".claude" / L.FOLDER_RECORD).read_text())
    if code != 0 or ignore.read_text() != LINE:
        faults.append(f"the stand-in did not make the file: exit {code}: {said!r}")
    if rec.get("git_ignore") != {"path": str(ignore), "was_there": False}:
        faults.append(f"the record does not keep that the file was not there before: {rec.get('git_ignore')!r}")
    if NAMED not in said or "new" not in said:
        faults.append(f"setup does not say that the file is new since it began: {said!r}")

    # a second folder: the file is there by now, and the person has added a line of their own
    ignore.write_text(LINE + "*.swp\n")
    b = lane("b")
    run("setup", "--folder", str(b), "--apply")
    rec_b = json.loads((b / ".claude" / L.FOLDER_RECORD).read_text())
    if rec_b.get("git_ignore") != {"path": str(ignore), "was_there": True}:
        faults.append(f"the second record does not keep that the file was there: {rec_b.get('git_ignore')!r}")
    c = lane("c")                                             # a third, with a record as 0.1.3 wrote it: no such note
    run("setup", "--folder", str(c), "--apply")
    old = json.loads((c / ".claude" / L.FOLDER_RECORD).read_text())
    old.pop("git_ignore", None)
    (c / ".claude" / L.FOLDER_RECORD).write_text(json.dumps(old, indent=1) + "\n")
    held = ignore.read_bytes()

    # uninstall names it as kept and Claude Code's, with whether it was there before; plan and apply; never edits it
    for folder, words in ((a, "was not there before"), (b, "was already there"), (c, "did not note")):
        for more in ((), ("--apply",)):
            code, text = run("uninstall", "--folder", str(folder), *more)
            rows = census_row(text)
            if code != 0 or len(rows) != 1 or not rows[0].startswith(f"  kept: {NAMED} (") \
                    or "Claude Code's" not in rows[0] or words not in rows[0] or "never edits or removes it" not in rows[0]:
                faults.append(f"uninstall --folder {folder.name} {' '.join(more)}: the census does not name the file "
                              f"as kept and Claude Code's, with \"{words}\": exit {code}: {rows or text[-500:]!r}")
            if ignore.read_bytes() != held:
                faults.append(f"uninstall --folder {folder.name} {' '.join(more)}: the file was changed")
        if (folder / ".claude" / L.FOLDER_RECORD).exists():
            faults.append(f"uninstall --folder {folder.name} --apply left its record")

    # the leave of the whole computer finds the folders and names the file once; with the file gone, no row
    d, e = lane("d"), lane("e")
    for x in (d, e):
        run("setup", "--folder", str(x), "--apply")
    held = ignore.read_bytes()
    for more in ((), ("--apply",)):
        code, text = run("uninstall", *more)
        if len(census_row(text)) != 1 or ignore.read_bytes() != held:
            faults.append(f"uninstall {' '.join(more)}: the file is not named once, or was changed: "
                          f"{census_row(text) or text[-600:]!r}")
    f = lane("f")
    run("setup", "--folder", str(f), "--apply")
    ignore.unlink()                                           # the person took it away themselves
    code, text = run("uninstall", "--folder", str(f), "--apply")
    if code != 0 or census_row(text) or ignore.exists():
        faults.append(f"a file that is not there is named, or was made: {census_row(text)!r}")
    # the README's part on the one-folder road says the same, where a person reads it before they type the line
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    part = readme[readme.index("**For one project folder only**"):]
    said = " ".join(part[:part.index("\n**To update:**")].split())
    for words in ("Claude Code's own install for one folder", "may also make `~/.config/git/ignore` in your home, or add a line to it",
                  "that is Claude Code's doing", "never edits or removes that file", "names it as kept"):
        if words not in said:
            faults.append(f"the README's part on the one-folder road does not say: {words}")
    assert not faults, "\n".join(faults)
