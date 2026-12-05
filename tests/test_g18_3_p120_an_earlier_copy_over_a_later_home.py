"""P120 (G18.3): what an earlier release's copy does with a home that a later version wrote is known before that
version ships. Each release keeps its own `leave.py` beside its fixture home, and this test fills a home with every
name the current code knows as Pit Board's own and runs every kept copy over it. A name a kept copy takes for the
person's fails the test until that release is taught the name, or, by the maintainer's ruling for that name, the
README's way-back lines say what an earlier copy does with it and the one step that clears it.

Seen 2026-11-25 in made homes, with the code of the 0.1.3 release head: a home that holds `views/asks.html`, the page
of P88, is refused by that copy's `setup --minimal` (exit 2, "not a folder for Pit Board alone ... views"), and its
`uninstall --apply` ends 0 and leaves `views`, setup's record and any lock or spare copy of Pit Board's own that
stands beside them; with the folder moved out of the home by the README's one line, the same copy's setup goes through and its
uninstall leaves the person's lane logs, lane map and log, and nothing else.
"""
import hashlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import cli, leave as L

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RELEASES = os.path.join(HERE, "fixtures", "releases")
FIRST = (0, 1, 3)                                     # the first release with an uninstall of its own
SUMS = {                                              # a release's kept copy never changes: its sum, the day it is saved
    "0.1.3": "5234d5264d2f552e20c745a00ba3aba13bfce2b73ce11cce6827dd371d689083",
    "0.1.4": "a936969baa13b2ff5daf3c2393092a9eee041c570b83fde8451cfd0431a6c7c6",
    "0.1.5": "2e19ca25ed26890f519588f72e2a4394e3f60025bda74e8d6380e49e595deebf",
    "0.1.6": "2e19ca25ed26890f519588f72e2a4394e3f60025bda74e8d6380e49e595deebf",   # saved again from the final head
}
# The current table of Pit Board's own names, by its sum. A change to the table is a new name in a home: the test
# below fails until EVERY holds an example of it, and then every kept copy is asked about that example.
TABLE = "4895834e954cbc1573f0df445daef71408e8463c93697b2c35c99c1da4fe1d34"
# Ruled by the maintainer, name by name: the copies before this version take the name for the person's, and the
# README paragraph that begins with these words says what they do with it and the one step that clears it.
RULED = {
    "views": {"before": (0, 1, 5), "readme": "**Back to 0.1.4 or 0.1.3 from 0.1.5 or newer.**"},
}
MINE_TEXT = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}, indent=4) + "\n"
# Every name the table knows, by folder: (name, what it is). "copy of X" is X's own bytes under a name with one of the
# endings Pit Board gives its copies; "folder" is a folder; anything else is the file's text.
EVERY = {
    "": [("config.json.prev", "copy of config.json"), ("statusline.sh.bak-20261125-101500", "copy of statusline.sh"),
         ("lanes.json", "{}\n"), ("lanes.json.lock", ""), ("lanes.json.tmp", "{}\n"),
         ("setup-record.json.4242.tmp", "copy of setup-record.json"), (".refresh-k3j2h1", "folder")],
    "bin": [("pitboard.prev", "copy of bin/pitboard")],
    "pitboard": [("launch.py.bak-2026-11-25", "copy of pitboard/launch.py"), ("leave.py.prev", "copy of pitboard/leave.py"),
                 ("copied-from", "/a/version/folder\n"), ("__pycache__", "folder")],
    "pitboard/__pycache__": [("launch.cpython-312.pyc", "\x00")],
    "state": [("api.json", "{}\n"), ("api.activity", "1\n"), ("api.wake", "1\n"), ("api.page-told", "1\n"),
              ("api.reminded", "1\n"), ("api.seg", "1\n"), ("api.json.77.tmp", "{}\n"), ("permission-open", "1\n")],
    "update": [("last-check.json", "{}\n"), ("good-versions", "0.1.3\n"), ("bad-versions", ""), ("pin", "0.1.3\n"),
               ("minute", "1\n"), ("last-seen-version", "0.1.3\n"), ("generation-shown", "folder")],
    "update/generation-shown": [("0.1.3", "1\n")],
    "lanes": [("api.lock", ""), ("api.jsonl.prev", "{}\n")],
    "logs": [("pitboard.log", "a line\n"), ("pitboard.log.1", "a line\n")],
}


def number(version):
    return tuple(int(p) for p in version.split("."))


def saved():
    return sorted((v for v in os.listdir(RELEASES) if os.path.isfile(os.path.join(RELEASES, v, "expected.json"))),
                  key=number)


KEPT = [v for v in saved() if os.path.isfile(os.path.join(RELEASES, v, "leave.py"))]


def kept_copy(version):
    """That release's own leave.py, loaded from its file beside the fixture home; nothing is written beside it."""
    path = os.path.join(RELEASES, version, "leave.py")
    spec = importlib.util.spec_from_file_location("leave_kept_" + version.replace(".", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    was = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = was
    return mod


def later_home(root, monkeypatch):
    """A made HOME that the current code set up and wrote into (setup, one ask, the status line, the page), and then
    one example of every other name the current table knows."""
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "TMUX_PANE", "TMUX"):
        monkeypatch.delenv(k, raising=False)

    def pitboard(*argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        code = cli.main(list(argv), stdout=out, stderr=err)
        assert code == 0, (argv, out.getvalue(), err.getvalue())
    pitboard("setup", "--minimal", "--apply")
    pitboard("add", "--lane", "api", "--title", "A made ask?", "--suggested", "yes")
    pitboard("status", "--lane", "api", stdin="{}")
    pitboard("page")
    pb = home / ".pitboard"
    for rel, names in EVERY.items():
        folder = pb / rel if rel else pb
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name, what in names:
            p = folder / name
            if what == "folder":
                p.mkdir(mode=0o700, exist_ok=True)
            elif what.startswith("copy of "):
                shutil.copyfile(pb / what[len("copy of "):], p)
            elif not p.exists():
                p.write_text(what)
    return home, pb


def no_claude(args, **kw):
    return subprocess.CompletedProcess(args, 0, "", "")


def uninstall(copy, *argv):
    out, err = io.StringIO(), io.StringIO()
    code = copy.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err, run=no_claude)
    return code, out.getvalue() + err.getvalue()


def ruled(name, version):
    return name in RULED and number(version) < RULED[name]["before"]


def taken_for_the_persons(copy, pb, version):
    """What that copy takes for the person's in this home: (the names no ruling covers, the ruled ones)."""
    found = [f.rstrip("/") for f in copy.foreign(str(pb))]
    return [f for f in found if not ruled(f, version)], [f for f in found if ruled(f, version)]


def readme():
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
        return f.read()


def way_back(name):
    """The README's paragraph for a ruled name and the one line to type it gives: (paragraph, line). The line is a
    move, given inside the sentence: never a removal, and never a block of commands on a page an agent lands on (the
    maintainer's ruling of 2026-11-25)."""
    start = RULED[name]["readme"]
    m = re.search(re.escape(start) + r"([^\n]*)\n(\n```)?", readme())
    assert m, f"the README has no paragraph that begins {start!r}"
    para = start + m.group(1)
    lines = re.findall(r"`(mv [^`]+)`", para)
    assert len(lines) == 1 and not m.group(2) and not re.search(r"`(rm|rmdir|sudo|find) ", para), (
        f"the README's paragraph for {name} does not give exactly one line that moves, inside its sentence, with no "
        f"removal and no block of commands after it: {para}")
    argv = shlex.split(lines[0])
    assert len(argv) == 3 and argv[1] == f"~/.pitboard/{name}" and argv[2].startswith("~/") \
        and not argv[2].startswith("~/.pitboard"), f"the line does not move {name} out of Pit Board's home: {lines[0]}"
    return para, lines[0]


def moved_to(line, home):
    return home / shlex.split(line)[2][2:]


def take(line, home):
    """The README's line, as printed, by a shell whose HOME is the made home."""
    r = subprocess.run(["bash", "-c", line], env={"HOME": str(home), "PATH": NO_CLAUDE_PATH, "LANG": "C.UTF-8"},
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, cwd=str(home))
    return r.returncode, r.stdout + r.stderr


def test_G18_3_P120_every_release_since_the_first_uninstall_keeps_its_own_leave_py_and_it_never_changes():
    faults = []
    for v in saved():
        path = os.path.join(RELEASES, v, "leave.py")
        if number(v) < FIRST:
            continue                                                   # no uninstall of its own to keep
        if not os.path.isfile(path):
            faults.append(f"{v}: no leave.py is kept beside its fixture home")
            continue
        with open(path, "rb") as f:
            got = hashlib.sha256(f.read()).hexdigest()
        if SUMS.get(v) != got:
            faults.append(f"{v}: the kept leave.py has the sum {got}, and this test holds {SUMS.get(v)}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)
    assert KEPT, "no release's leave.py is kept: nothing reads a later home with an earlier copy"
    # each release that keeps a copy keeps it beside its fixture home, and none drops out of what is run here
    assert KEPT == sorted(SUMS, key=number), f"the releases that keep a copy beside a fixture home: {KEPT}, not {list(SUMS)}"
    assert sorted(os.listdir(os.path.join(RELEASES, KEPT[-1]))) == ["expected.json", "home", "leave.py"]


def test_G18_3_P120_the_home_this_test_fills_holds_every_name_the_current_table_knows(tmp_path, monkeypatch):
    table = json.dumps(sorted((k, v.pattern) for k, v in L.OWN_NAMES.items()))
    assert hashlib.sha256(table.encode()).hexdigest() == TABLE, (
        "the table of Pit Board's own names changed. Put an example of the new name into EVERY in this file (or have "
        "later_home() write it), read what every kept copy does with it in the test below, and then set TABLE to the "
        "new sum. The table now:\n" + "\n".join(f"  {k!r}: {v.pattern}" for k, v in sorted(L.OWN_NAMES.items())))
    home, pb = later_home(tmp_path, monkeypatch)
    assert L.foreign(str(pb)) == []                                    # the current code knows each of them
    for rel in L.OWN_NAMES:                                            # and every folder of the table is filled
        assert os.listdir(pb / rel if rel else pb), rel
    assert (pb / L.VIEWS / "asks.html").is_file() and (pb / "state").is_dir() and (pb / "lanes" / "api.jsonl").is_file()


@pytest.mark.parametrize("version", KEPT)
def test_G18_3_P120_an_earlier_copy_takes_no_name_of_a_later_home_for_the_persons_unless_ruled(tmp_path, monkeypatch, version):
    home, pb = later_home(tmp_path, monkeypatch)
    copy = kept_copy(version)
    unruled, by_ruling = taken_for_the_persons(copy, pb, version)
    assert not unruled, (
        f"the {version} copy takes these names of a home the current code wrote for the person's: {unruled}. Its "
        f"setup refuses such a home and its uninstall leaves them behind. Teach that release the name before this "
        f"one ships, or bring the maintainer's ruling for the name into RULED with the README's way-back lines.")
    stale = [n for n in RULED if ruled(n, version) and n not in by_ruling]
    assert not stale, f"ruled for the {version} copy, and that copy does not take it for the person's: {stale}"


@pytest.mark.parametrize("version", KEPT)
def test_G18_3_P120_the_readmes_way_back_lines_say_what_the_earlier_copy_does_and_the_one_step_clears_it(
        tmp_path, monkeypatch, version):
    names = [n for n in RULED if ruled(n, version)]
    if not names:
        pytest.skip(f"nothing is ruled for the {version} copy: it knows every name")
    home, pb = later_home(tmp_path, monkeypatch)
    log = (pb / "lanes" / "api.jsonl").read_bytes()
    copy = kept_copy(version)
    faults = []
    plan_code, plan = uninstall(copy)
    code, done = uninstall(copy, "--apply")
    left = sorted(os.listdir(pb))
    person = sorted(n for n in copy.PERSON if n != copy.SETUP_RECORD and (pb / n).exists())
    beside = [n for n in left if n not in person + names + [copy.SETUP_RECORD]]      # a lock, a spare copy: named, kept
    if (plan_code, code) != (0, 0) or not set(names + [copy.SETUP_RECORD]) <= set(left) \
            or any(f"kept: ~/.pitboard/{n} (Pit Board's, left because" not in done for n in beside) \
            or any((pb / n).exists() for n in ("bin", "pitboard", "state", "update", "statusline.sh", "config.json")):
        faults.append(f"the {version} copy's uninstall over the later home: exits {plan_code}, {code}; left {left}: {done}")
    if not beside:
        faults.append("this home held no lock and no spare copy beside the ruled name: the README's words on them are not tried")
    for name in names:
        para, line = way_back(name)
        for word in (f"`{name}`", version, "Its setup refuses the home", "not a folder for Pit Board alone",
                     f"leaves `{name}` behind", "setup's record", "any lock or spare copy of Pit Board's own",
                     "One step clears it", "take it first", "Nothing is deleted by that",
                     "move the folder out of Pit Board's home to a place of your own", "newer makes a new one"):
            if word not in para:
                faults.append(f"the README's paragraph for {name} does not say {word!r}: {para}")
        if "Nothing changed." not in plan or f"~/.pitboard/{name}" not in done or "yours" not in done:
            faults.append(f"the {version} copy's last lines do not name {name} as kept: {done}")
        rc, said = take(line, home)
        if rc != 0 or (pb / name).exists() or not (moved_to(line, home) / "asks.html").is_file():
            faults.append(f"the README's line for {name}, taken as printed ({line}), ended {rc}: {said}")
    if copy.foreign(str(pb)):
        faults.append(f"after the step the {version} copy still takes for the person's: {copy.foreign(str(pb))}")
    code, done = uninstall(copy, "--apply")
    if code != 0 or sorted(os.listdir(pb)) != person or (pb / "lanes" / "api.jsonl").read_bytes() != log:
        faults.append(f"after the step the {version} copy's uninstall ended {code} and the home holds "
                      f"{sorted(os.listdir(pb))}, not {person} with the lane log as it was: {done}")
    if json.loads((home / ".claude" / "settings.json").read_text()) != json.loads(MINE_TEXT):
        faults.append("the person's own status line setting is not back")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


@pytest.mark.parametrize("version", KEPT)
def test_G18_3_P120_the_step_first_and_the_earlier_copy_then_knows_the_whole_home(tmp_path, monkeypatch, version):
    names = [n for n in RULED if ruled(n, version)]
    if not names:
        pytest.skip(f"nothing is ruled for the {version} copy")
    home, pb = later_home(tmp_path, monkeypatch)
    copy = kept_copy(version)
    for name in names:
        rc, said = take(way_back(name)[1], home)
        assert rc == 0 and not (pb / name).exists(), said
    assert copy.foreign(str(pb)) == []                 # what that copy's setup asks before it writes: nothing refused
    code, done = uninstall(copy, "--apply")
    assert code == 0 and sorted(os.listdir(pb)) == sorted(n for n in copy.PERSON if (pb / n).exists()), done
    assert copy.SETUP_RECORD not in os.listdir(pb) and "lanes" in os.listdir(pb), done


def test_G18_3_P120_the_one_step_moves_everything_in_the_folder_and_deletes_nothing(tmp_path, monkeypatch):
    home, pb = later_home(tmp_path, monkeypatch)
    for name in RULED:
        para, line = way_back(name)
        (pb / name / "mine.txt").write_text("a note of the person's\n")
        (pb / name / "a folder of mine").mkdir()
        (pb / name / "a folder of mine" / "inside.txt").write_text("kept\n")
        before = {os.path.relpath(os.path.join(d, n), pb / name): open(os.path.join(d, n), "rb").read()
                  for d, _, files in os.walk(pb / name) for n in files}
        beside = sorted(n for n in os.listdir(pb) if n != name)
        rc, said = take(line, home)
        dest = moved_to(line, home)
        after = {os.path.relpath(os.path.join(d, n), dest): open(os.path.join(d, n), "rb").read()
                 for d, _, files in os.walk(dest) for n in files}
        assert rc == 0 and not (pb / name).exists() and after == before and len(after) == 3, (said, sorted(after))
        assert sorted(os.listdir(pb)) == beside                        # nothing else in the home was touched
        rc, said = take(line, home)                                    # typed once more: nothing there, nothing harmed
        assert rc != 0 and sorted(os.listdir(pb)) == beside and len(list(os.walk(dest))) == 2, said


@pytest.mark.parametrize("version", KEPT)
def test_G18_3_P120_a_name_no_copy_was_taught_and_nobody_ruled_is_caught(tmp_path, monkeypatch, version):
    """The check itself: a file under a name of a later version's, in one of Pit Board's folders and in the home
    itself, is named for every kept copy, each by its path."""
    home, pb = later_home(tmp_path, monkeypatch)
    copy = kept_copy(version)
    (pb / "state" / "api.a-later-kind").write_text("1\n")
    (pb / "a-later-folder").mkdir()
    (pb / "views-of-mine").write_text("1\n")
    unruled, by_ruling = taken_for_the_persons(copy, pb, version)
    assert unruled == ["a-later-folder", "state/api.a-later-kind", "views-of-mine"], unruled
    assert by_ruling == [n for n in sorted(RULED) if ruled(n, version)]
