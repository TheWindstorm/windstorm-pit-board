"""P379 (G18.1): where `setup --folder` fails and its undo fails too, both are said, with what is left and the step.

Seen 2026-12-23 on Linux: an install that failed and had closed the folder's .claude to writing: `setup --folder .
--apply` ended 6 with "[Errno 13] Permission denied" and a path, nothing else. Linux and macOS: on Windows setup for
one folder is refused by design.
"""
import io
import json
import os

import pytest

from claude_list import LIST, listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, given_back, stand_in_claude
from pitboard import cli, folder as F, leave as L
from told import step_line

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MINE = '{\n  "mine": "kept for years"\n}\n'
# The install fails and shuts .claude on its way: "early" before it wrote anything, "late" after its own key went in.
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''if sys.argv[2] == "install":
    d = os.path.join(os.getcwd(), ".claude")
    ls = os.path.join(d, "settings.local.json")
    if os.environ["P379"] == "late":
        now = json.load(open(ls)); now["enabledPlugins"] = {sys.argv[3]: True}; json.dump(now, open(ls, "w"))
    os.chmod(d, 0o500)
    print("the catalog could not be reached")
sys.exit(1)
'''


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue() + err.getvalue()


@pytest.mark.skipif(IS_ROOT or os.name == "nt", reason="modes; setup --folder is refused on Windows")
@pytest.mark.parametrize("when", ["early", "late"])
def test_G18_1_P379_a_failed_folder_setup_whose_undo_fails_too_says_both_and_what_is_left(tmp_path, monkeypatch, when):
    home, bindir = tmp_path / "home", tmp_path / "bin"
    for d in (home / ".claude", bindir):
        d.mkdir(parents=True)
    listed_for_the_account(home / ".claude")
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("P379", when)
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    a = home / "work" / "a"
    (a / ".claude").mkdir(parents=True)
    ls, rec = a / ".claude" / "settings.local.json", a / ".claude" / L.FOLDER_RECORD
    ls.write_text(MINE)
    opened = given_back(str(a / ".claude"))
    code, text = run("setup", "--folder", str(a), "--apply")
    lines = text.splitlines()
    assert code == 6 and lines[0] == "pitboard: setup --folder: claude plugin install failed; NOT undone", text
    assert "the catalog could not be reached" in text, text                     # what failed first, with its error
    assert "The undo stopped too. This folder's record stays for the next run." in lines, text
    assert "  why: Permission denied" in lines and "[Errno" not in text, text
    state = "as they were before" if when == "early" else "not put back"
    assert f"  the settings, {state}: ~/work/a/.claude/settings.local.json" in lines, text
    assert "  the record: ~/work/a/.claude/pitboard-folder.json" in lines and rec.exists(), text
    assert (json.loads(ls.read_text()) == json.loads(MINE)) is (when == "early")
    own = os.path.join(ROOT, "bin", "pitboard")         # P162: no copy in the home yet: the running one, no bare word
    assert step_line(text) == f"{own} uninstall --folder ~/work/a --apply", text
    # the line to type names this checkout, whose folder may be any length: measured as the home's own copy is named
    assert max(len(x.replace(own, "~/.pitboard/bin/pitboard")) for x in lines) <= 100, text
    opened()                                                                    # the person puts it right, and runs it
    code, text = run("uninstall", "--folder", str(a), "--apply")
    assert ls.read_text() == MINE and not rec.exists(), (code, text)
