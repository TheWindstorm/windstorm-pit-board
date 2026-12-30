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

from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import NO_CLAUDE_PATH, SH_WRAPPER_ONLY, claude_code_shell, with_python
from pitboard import cli, leave as L

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RELEASES = os.path.join(HERE, "fixtures", "releases")
FIRST = (0, 1, 3)                                     # the first release with an uninstall of its own
SUMS = {                                              # a release's kept copy never changes: its sum, the day it is saved
    "0.1.3": "5234d5264d2f552e20c745a00ba3aba13bfce2b73ce11cce6827dd371d689083",
    "0.1.4": "a936969baa13b2ff5daf3c2393092a9eee041c570b83fde8451cfd0431a6c7c6",
    "0.1.5": "f7caa37a64e9b49b27eaa90197c79a7060efc88a328213e9fd0886e5c005b6cd",
    "0.1.6": "2bb9bd58524dd57c504394418c82561b7dbc56ce5bb4395726d89f9015c8aa45",   # saved again from the final head
    "0.1.7": "1a190e8cbd1fef0d4cb9a91462f41ba23963f8463c64411d423032476bea17ce",
    "0.1.8": "4064f6ad642d450c556c8bf393e3f38db53b21a83ae75c1fa08b5d48cfacb593",
}
# The current table of Pit Board's own names, by its sum. A change to the table is a new name in a home: the test
# below fails until EVERY holds an example of it, and then every kept copy is asked about that example.
TABLE = "4a6536032b4feea131158c2140fd29dfdf41015720c90baa089edf7cac92354b"
# Ruled by the maintainer, name by name: the copies before this version take the name for the person's, and the
# README paragraph that begins with these words says what they do with it and the one step that clears it.
# Each ruling is its own: its paragraph's words, and what its one step moves (a folder or a file).
RULED = {
    "views": {"before": (0, 1, 5), "readme": "**Back to 0.1.4 or 0.1.3 from 0.1.5 or newer.**", "kind": "folder",
              "words": ("Its setup refuses the home", "not a folder for Pit Board alone", "leaves `views` behind",
                        "setup's record", "any lock or spare copy of Pit Board's own", "One step clears it",
                        "take it first", "Nothing is deleted by that",
                        "move the folder out of Pit Board's home to a place of your own", "newer makes a new one")},
    # Ruled by the maintainer 2026-12-05: from 0.1.6 on, by the same form as views. Seen in made homes, 2026-12-05:
    # with no step, each kept copy's uninstall (0.1.3, 0.1.4, 0.1.5; on Linux and with Windows stood in) put a status
    # line setting that 0.1.6 wrote on Windows back to the person's own byte for byte, and kept only statusline.py and
    # setup-record.json, as the person's. No older version writes a status line on Windows (a read, not a sighting):
    # 0.1.5 stops in its own words (P180), and 0.1.3's and 0.1.4's setup call os.getuid, which Windows' Python has not;
    # P180's seen is that call ending setup with an unexpected error on a real Windows machine before any change. So
    # no old setup can wrap a moved wrapper there. Nothing is lost on either road below.
    "statusline.py": {"before": (0, 1, 6), "readme": "**Going back from 0.1.6 or newer, on Windows.**", "kind": "file",
                      "alone": True,
                      "words": ("on Windows", "first run 0.1.6's own `pitboard uninstall --apply`",
                                "puts your status line setting back", "Then install the older version",
                                "If you already went back", "then at once the older version's `pitboard uninstall --apply`",
                                "Between the two your status line shows nothing", "puts your own setting back",
                                "Nothing is deleted by the move")},
    # P217 (the maintainer's ruling of 2026-12-06 for the speaker; its way back is statusline.py's, by the same form):
    # 0.1.6 on Windows also writes statusline.cmd beside the wrapper, and the setting names it. One paragraph says
    # both files, each with its own move line.
    "statusline.cmd": {"before": (0, 1, 6), "readme": "**Going back from 0.1.6 or newer, on Windows.**", "kind": "file",
                       "alone": True,
                       "words": ("on Windows", "first run 0.1.6's own `pitboard uninstall --apply`",
                                 "puts your status line setting back", "Then install the older version",
                                 "If you already went back", "then at once the older version's `pitboard uninstall --apply`",
                                 "Between the two your status line shows nothing", "puts your own setting back",
                                 "Nothing is deleted by the move")},
}
WINDOWS_FILES = ("statusline.py", "statusline.cmd")      # the Windows paragraph's two files, moved by its two lines
MINE_TEXT = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}, indent=4) + "\n"
# Every name the table knows, by folder: (name, what it is). "copy of X" is X's own bytes under a name with one of the
# endings Pit Board gives its copies; "folder" is a folder; anything else is the file's text.
EVERY = {
    "": [("config.json.prev", "copy of config.json"), ("statusline.sh.bak-20261125-101500", "copy of statusline.sh"),
         ("statusline.py", "# the status line wrapper on Windows (W-SEGMENT)\n"),
         ("statusline.cmd", "@echo off\r\nrem Written by pitboard setup (plan G10.5, P217).\r\n"),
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
    one example of every other name the current table knows. On Windows its on_windows tests hold this row."""
    if sys.platform == "win32":
        pytest.skip(SH_WRAPPER_ONLY)
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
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
    taken_off_by_claude_code(home / ".claude")        # P63 (c): then Claude Code's own uninstall took the plugin off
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
    m = re.search(re.escape(start) + r"((?:[^\n]|\n(?!\n))*)\n(\n```)?", readme())     # to the blank line
    assert m, f"the README has no paragraph that begins {start!r}"
    para = start + m.group(1)
    every = re.findall(r"`(mv [^`]+)`", para)
    lines = [ln for ln in every if shlex.split(ln)[1:2] == [f"~/.pitboard/{name}"]]      # this name's own line
    assert len(every) == len({shlex.split(ln)[1] for ln in every}), f"two lines move one file: {para}"
    if RULED[name].get("alone"):                                           # the line stands alone on its own line
        assert lines and re.search(r"\n`" + re.escape(lines[0]) + r"`\\?\n", para), f"the mv line is not alone: {para}"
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
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python({"HOME": str(home), "PATH": NO_CLAUDE_PATH, "LANG": "C.UTF-8"}),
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
    beside = set(os.listdir(os.path.join(RELEASES, KEPT[-1]))) - {"code.zip"}       # that one from the tag on (P363)
    assert sorted(beside) == ["expected.json", "home", "launch.py", "leave.py"]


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


# P170: a copy that nothing is ruled for has no way back to try, so no case is made for it: the test above holds what
# is so there, that it takes no name of the later home for the person's.
WITH_RULED = [v for v in KEPT if any(ruled(n, v) for n in RULED)]


@pytest.mark.parametrize("version", WITH_RULED)
def test_G18_3_P120_the_readmes_way_back_lines_say_what_the_earlier_copy_does_and_the_one_step_clears_it(
        tmp_path, monkeypatch, version):
    names = [n for n in RULED if ruled(n, version)]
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
        for word in (f"`{name}`",) + ((version,) if RULED[name]["kind"] == "folder" else ()) + RULED[name]["words"]:
            if word not in para:
                faults.append(f"the README's paragraph for {name} does not say {word!r}: {para}")
        if "Nothing changed." not in plan or f"~/.pitboard/{name}" not in done or "yours" not in done:
            faults.append(f"the {version} copy's last lines do not name {name} as kept: {done}")
        rc, said = take(line, home)
        moved = moved_to(line, home)
        if rc != 0 or (pb / name).exists() or not ((moved / "asks.html").is_file() if RULED[name]["kind"] == "folder"
                                                   else moved.is_file()):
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


@pytest.mark.parametrize("version", WITH_RULED)
def test_G18_3_P120_the_step_first_and_the_earlier_copy_then_knows_the_whole_home(tmp_path, monkeypatch, version):
    names = [n for n in RULED if ruled(n, version)]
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
        if RULED[name]["kind"] == "file":
            before, beside = (pb / name).read_bytes(), sorted(n for n in os.listdir(pb) if n != name)
            rc, said = take(line, home)
            dest = moved_to(line, home)
            assert rc == 0 and not (pb / name).exists() and dest.read_bytes() == before, said
            assert sorted(os.listdir(pb)) == beside                    # nothing else in the home was touched
            rc, said = take(line, home)                                # typed once more: nothing there, nothing harmed
            assert rc != 0 and sorted(os.listdir(pb)) == beside and dest.read_bytes() == before, said
            continue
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



def as_windows(m):
    """Windows stood in for, around setup and uninstall only (as in the P191 tests)."""
    m.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        m.delattr(os, name, raising=False)
    m.setitem(sys.modules, "pwd", None)
    m.setitem(sys.modules, "grp", None)


def windows_home(root, monkeypatch):
    """A made HOME that the current code's setup wrote on Windows (stood in): its statusline.py and the one-line
    setting, one ask, the page, and a lock and a spare copy of Pit Board's own beside them."""
    from pitboard import setup as S
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    for k, v in (("HOME", str(home)), ("USERPROFILE", str(home)), ("PITBOARD_MACHINE", "studio-1"),
                 ("PATH", NO_CLAUDE_PATH)):
        monkeypatch.setenv(k, v)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "TMUX_PANE", "TMUX", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)

    def pitboard(*argv):
        out, err = io.StringIO(), io.StringIO()
        monkeypatch.setattr(sys, "stdin", io.StringIO(""))
        code = cli.main(list(argv), stdout=out, stderr=err)
        assert code == 0, (argv, out.getvalue(), err.getvalue())
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "CMD_RUNS", True)                      # P217: as on Windows itself, the .cmd beside the wrapper
        pitboard("setup", "--minimal", "--apply")
        taken_off_by_claude_code(home / ".claude")    # P63 (c): then Claude Code's own uninstall took the plugin off
        pitboard("add", "--lane", "api", "--title", "A made ask?", "--suggested", "yes")
        pitboard("page")
    pb = home / ".pitboard"
    (pb / "lanes.json.lock").write_text("")
    shutil.copyfile(pb / "config.json", pb / "config.json.prev")
    command = json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]["command"]
    assert (pb / "statusline.py").is_file() and (pb / "statusline.cmd").is_file(), command
    assert command.endswith("/statusline.cmd"), command
    return home, pb


def own_setting_back(home):
    return json.loads((home / ".claude" / "settings.json").read_text()) == json.loads(MINE_TEXT)


def test_G18_3_P120_on_windows_going_back_from_0_1_6_its_own_uninstall_first_leaves_only_the_persons(
        tmp_path, monkeypatch):
    """The first road of the README's Windows paragraph: 0.1.6's own uninstall, then the older version."""
    home, pb = windows_home(tmp_path, monkeypatch)
    log = (pb / "lanes" / "api.jsonl").read_bytes()
    out, err = io.StringIO(), io.StringIO()
    with monkeypatch.context() as m:
        as_windows(m)
        code = cli.main(["uninstall", "--apply"], stdout=out, stderr=err)
    left = sorted(os.listdir(pb))
    assert code == 0 and own_setting_back(home) and left == ["lanes"], (left, out.getvalue() + err.getvalue())
    assert (pb / "lanes" / "api.jsonl").read_bytes() == log
    for version in KEPT:                                   # then the older version takes nothing there for the person's
        assert kept_copy(version).foreign(str(pb)) == [], version


@pytest.mark.parametrize("version", [v for v in KEPT if all(ruled(n, v) for n in WINDOWS_FILES)])
def test_G18_3_P120_on_windows_already_gone_back_the_move_then_the_older_uninstall_puts_the_setting_back(
        tmp_path, monkeypatch, version):
    """The second road: the README's mv line as printed, then at once the older version's uninstall. views is its own
    ruling (0.1.4 and 0.1.3): what that copy leaves for it is named here, not cleared."""
    home, pb = windows_home(tmp_path, monkeypatch)
    log = (pb / "lanes" / "api.jsonl").read_bytes()
    kept = {}
    for name in WINDOWS_FILES:                                 # the paragraph's two lines, as printed, in its order
        before = (pb / name).read_bytes()
        para, line = way_back(name)
        rc, said = take(line, home)
        assert rc == 0 and not (pb / name).exists() and moved_to(line, home).read_bytes() == before, said
        kept[line] = before
    copy = kept_copy(version)
    views = [n for n in RULED if n not in WINDOWS_FILES and ruled(n, version)]
    assert copy.foreign(str(pb)) == views
    with monkeypatch.context() as m:
        as_windows(m)
        code, done = uninstall(copy, "--apply")
    left = sorted(os.listdir(pb))
    person = sorted(n for n in copy.PERSON if n != copy.SETUP_RECORD and (pb / n).exists())
    assert code == 0 and own_setting_back(home), done
    assert "gone: status line setting" in done and not any(n in done for n in WINDOWS_FILES), done
    if views:                    # views' own ruling: it, setup's record and Pit Board's lock and spare copy beside it
        assert left == sorted(person + views + [copy.SETUP_RECORD, "config.json.prev", "lanes.json.lock"]), (left, done)
    else:
        assert left == person == ["lanes"], (left, done)
    assert (pb / "lanes" / "api.jsonl").read_bytes() == log
    assert all(moved_to(line, home).read_bytes() == before for line, before in kept.items())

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
