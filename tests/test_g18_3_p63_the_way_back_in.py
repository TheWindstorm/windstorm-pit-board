"""P63 (G18.3), first layer: the way back in is said.

Seen 2026-11-24 walking the circle (setup, leave, setup again) with a real Claude Code, and again 2026-11-26 in made
homes:
  - the census of a leave that keeps the asks said whose they are and how to delete them, and not what a setup after
    it does with them (it takes them up again: the same lanes, the same open asks);
  - `pitboard setup` run where Claude Code has no installed version of Pit Board (from the version folder Claude Code
    keeps after an uninstall, or by the launcher copy in Pit Board's home) ended exit 1 with "pitboard: no installed
    version found" and, where the plugin list was there, "Pit Board was removed by Claude Code": not what happened
    when Pit Board's own leave ran that uninstall, and no word of the one step that works, the install.
The first test walks the circle and holds the census's sentence to what setup then does. The second runs setup by a
launcher that finds nothing to run, in three worlds, and asks for what was found and the README's own install lines.

Not held here (the row's third part, a ruling asked 2026-11-26): setup's last act as the check the commands make.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import NO_CLAUDE_PATH, native
from pitboard import cli, leave as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACK = "A setup after this leave takes up what is kept here as it is"
WITH_ASKS = BACK + ": the same lanes, the same open asks."
YOURS = "They are yours"


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("PITBOARD_LANE", "alpha")
    for k in ("CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TMUX", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    return h


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    except BaseException as e:  # noqa: BLE001 - a fault of its own, not the test's end
        code = f"RAISED {type(e).__name__}: {e}"
    return code, out.getvalue(), err.getvalue()


def leave(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = L.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def tree(top):
    """Every entry under a folder: its kind, its mode and, for a file, the sum of its bytes."""
    seen = {}
    for d, dirs, files in os.walk(top):
        for n in dirs + files:
            p = os.path.join(d, n)
            what = hashlib.sha256(open(p, "rb").read()).hexdigest()[:12] if os.path.isfile(p) else "folder"
            seen[os.path.relpath(p, top)] = (oct(os.lstat(p).st_mode & 0o7777), what)
    return seen


def logs(pb):
    """The lane logs alone (a lane's lock file is Pit Board's own, and goes with the leave)."""
    return {k: v for k, v in tree(pb / "lanes").items() if k.endswith(".jsonl")}


def census_faults(label, out, want):
    """The sentence is a line of its own, once, right above the line that says whose the kept things are."""
    rows = out.split("\n")
    if rows.count(want) != 1:
        return [f"{label}: the census does not say, once and on a line of its own, {want!r}: "
                f"{[r for r in rows if r.startswith((BACK[:20], YOURS))]!r}"]
    below = rows[rows.index(want) + 1]
    return [] if below.startswith(YOURS) else [f"{label}: the line under the sentence is not whose they are: {below!r}"]


def test_G18_3_P63_the_census_of_a_leave_that_keeps_asks_says_what_a_setup_after_it_does_and_setup_then_does_it(home):
    faults = []
    pb = home / ".pitboard"
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    code, out, err = run("add", "--title", "may I go on", "--suggested", "yes", "--stops-nothing", "--why", "a trial")
    assert code == 0 and out.startswith("A1 recorded in lane alpha"), (code, out, err)
    before = logs(pb)
    assert list(before) == ["alpha.jsonl"]

    code, plan = leave()                                          # the plan says it, and changes nothing
    assert code == 0 and "kept: 1 ask (1 open) in 1 lane log" in plan, plan
    faults += census_faults("the plan", plan, WITH_ASKS)
    code, out = leave("--apply")
    assert code == 0 and "kept: 1 ask (1 open) in 1 lane log" in out, out
    faults += census_faults("the leave", out, WITH_ASKS)
    assert logs(pb) == before and sorted(os.listdir(pb)) == ["lanes"]

    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    code, out, err = run("setup", "--minimal", "--apply")         # and it is true: setup again, the same ask, open
    assert code == 0, (code, out, err)
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    assert logs(pb) == before, "setup after the leave changed a lane log"
    code, out, err = run("list")
    assert code == 0 and out.count("\n") == 1 and out.startswith("A1 ") and "may I go on" in out, (code, out, err)
    code, out, err = run("add", "--title", "and once more", "--suggested", "yes", "--stops-nothing", "--why", "a trial")
    assert code == 0 and out.startswith("A2 recorded in lane alpha"), (code, out, err)   # the same lane goes on

    # controls: a leave that keeps the log and no ask says it without "the same open asks"; a leave that keeps
    # nothing says no such sentence
    code, _ = leave("--apply")
    assert code == 0
    shutil.rmtree(pb)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    with open(pb / "logs" / "pitboard.log", "a", encoding="utf-8") as f:
        f.write("2026-11-26T12:00:00.000Z stop - a line of the log\n")
    code, out = leave("--apply")
    assert code == 0 and native("kept: the log of what Pit Board did (logs/) in ~/.pitboard (yours)") in out, out
    faults += census_faults("a leave that keeps the log and no ask", out, BACK + ".")
    if "the same open asks" in out:
        faults.append(f"a leave that keeps no ask says 'the same open asks':\n{out[-500:]}")
    shutil.rmtree(pb)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
    code, out = leave("--apply")
    assert code == 0 and "kept: " not in out and not os.path.lexists(pb), out
    if BACK in out:
        faults.append(f"a leave that keeps nothing says what a setup does with what is kept:\n{out[-500:]}")
    assert not faults, "\n".join(faults)


def install_lines():
    """The two lines the README gives for every project, as printed there."""
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        block = re.search(r"\*\*For every project\*\*[^\n]*\n\n```\n(.*?)```", f.read(), re.S)
    lines = block.group(1).strip().split("\n")
    assert len(lines) == 2 and lines[0].startswith("claude plugin marketplace add ") \
        and lines[1].startswith("claude plugin install "), lines
    return lines


def child(home, launcher, *argv):
    env = {k: v for k, v in os.environ.items() if not k.startswith("PITBOARD_")}
    env.update(HOME=str(home), PATH=NO_CLAUDE_PATH, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-I", str(launcher), *argv], capture_output=True, text=True, env=env,
                          stdin=subprocess.DEVNULL, timeout=60)


def plugin_list(home, plugins):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 2, "plugins": plugins}))


def home_copy(home):
    """Pit Board's home as a cut leave or a clone's setup leaves it: the launcher copy and the leave.py beside it (the
    files a later run needs go last, P122; leave.py holds the launcher's words when no version runs, P232)."""
    pb = home / ".pitboard"
    (pb / "pitboard").mkdir(parents=True)
    for name in ("launch.py", "leave.py"):
        shutil.copy(os.path.join(ROOT, "pitboard", name), pb / "pitboard" / name)
    return pb / "pitboard" / "launch.py"


def kept_folder(home):
    """The version folder Claude Code keeps after its uninstall: the whole plugin, marked as no longer installed."""
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.3"
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    (v / ".orphaned_at").write_text("1764000000000")
    return v / "pitboard" / "launch.py"


def said_by_setup(home, label, launcher, found, first, second):
    """Setup, each way, by a launcher that finds nothing to run: what is wrong in its words, [] for none."""
    faults, before = [], tree(home)
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply"), ("setup",)):
        r, said = child(home, launcher, *argv), f"{label}: `pitboard {' '.join(argv)}`"
        rows = r.stderr.split("\n")
        if r.returncode != 1 or r.stdout:
            faults.append(f"{said}: exit {r.returncode}, output {r.stdout[:80]!r}; wanted 1 and none")
        if "removed by Claude Code" in r.stderr:
            faults.append(f"{said}: says 'removed by Claude Code', which it did not see: {r.stderr!r}")
        if not rows[0].startswith("pitboard: setup: ") or found not in rows[0] or "Nothing changed." not in rows[0]:
            faults.append(f"{said}: its first line does not say, as setup, what it found ({found!r}) and "
                          f"'Nothing changed.': {rows[0]!r}")
        got = [w.strip() for w in rows]
        if first not in got or second not in got or not got.index(first) < got.index(second):
            faults.append(f"{said}: the README's two install lines are not there, whole and in order: {r.stderr!r}")
        elif not any("pitboard setup --minimal" in w for w in got[got.index(second) + 1:]):
            faults.append(f"{said}: no word of setup after the install lines: {r.stderr!r}")
    if tree(home) != before:
        faults.append(f"{label}: something in the home changed")
    return faults


def test_G18_3_P63_setup_where_nothing_is_installed_says_what_it_found_and_gives_the_install_lines(home):
    faults = []
    first, second = install_lines()
    no_row, no_list = "its plugin list has no Pit Board in it", "it has no plugin list"
    worlds = []                                                   # (label, launcher, what it found)
    plugin_list(home, {"other-plugin@thewindstorm": [{"scope": "user", "installPath": "/nowhere", "version": "1"}]})
    worlds.append(("the folder Claude Code keeps after an uninstall", kept_folder(home), no_row))
    # after a leave that kept the asks: the home holds the lanes and no copy of the launcher (seen 2026-12-22)
    (home / ".pitboard" / "lanes").mkdir(parents=True)
    (home / ".pitboard" / "lanes" / "alpha.jsonl").write_text("")
    alone = said_by_setup(home, *worlds[0], first, second)
    worlds.append(("the home's launcher copy, a plugin list with no Pit Board", home_copy(home), no_row))
    worlds.append(("the home's launcher copy, no plugin list", worlds[1][1], no_list))
    faults += alone
    for label, launcher, found in worlds:
        if found == no_list:
            os.remove(home / ".claude" / "plugins" / "installed_plugins.json")
        faults += said_by_setup(home, label, launcher, found, first, second)

    # controls: another command keeps the words it had; a version that is installed and can run is run
    r = child(home, worlds[1][1], "list")
    assert (r.returncode, r.stdout, r.stderr) == (1, "", "pitboard: no installed version found\n"), r
    plugin_list(home, {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "installPath": ROOT, "version": cli.__version__}]})
    r = child(home, worlds[1][1], "setup", "--minimal")
    assert r.returncode == 0 and "Nothing changed. Run again with --apply to do it." in r.stdout, (r.stdout, r.stderr)
    assert not faults, "\n".join(faults)
