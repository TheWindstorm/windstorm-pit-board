"""P144 (G18.1, G18.3): where the account's settings.json is a symbolic link, setup writes its change into the file
the link leads to and the link stays a link; uninstall puts the bytes back the same way (for a folder's
.claude/settings.local.json too, where the person made it a link since setup). The plan names that file before anything
is written. Where the file the link leads to is not there, is not a plain file, is not the person's own or cannot be
written, setup stops with nothing changed and names the link and the file. Where a folder's settings.local.json is a
link at setup, setup for that folder stops before any write: Claude Code's own install for one folder was seen to
refuse to write through a link.

Each test makes a home of its own; the settings are kept in a folder of the person's elsewhere, as a dotfiles folder
keeps them, and the link and both files are read after setup and after the way back. Paths are compared resolved: on
a Mac the temporary folder is itself a link. Another account's file cannot be made in a test: that stop is held by a
stand-in for the owner read (leave._owner).

On Windows every test reads what the product writes there, never the POSIX form: the status line is
`<python> -I "<home>/statusline.py"` (P191), the step handed whole is read as the shell it is written for reads it (as
P205 reads it) and taken in Git Bash found as Claude Code finds it, with the running Python's folder on its PATH (the
made world's PATH holds none there), and links are made as Windows makes them (a folder link said to be one before its
folder is there; a relative target in Windows' own separator). A stop Windows gives no way to make is skipped there by
name, never passed: a mode that keeps a file from being read or a folder from being written, and another account's
owner (P183 reads none on Windows). A home of half a letter is a legal name on Windows: there the record is read and
the folder taken as another home's, a stop as well."""
import io
import json
import os
import shlex
import subprocess
import sys

import pytest

from claude_list import LIST, listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, claude_code_shell, stand_in_claude, with_python, make_link
from pitboard import cli
from pitboard import folder as F
from pitboard import leave as L

MINE = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=4) + "\n"
LOCAL = json.dumps({"model": "y", "env": {"A": "1"}}, indent=4) + "\n"
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
as_claude_code_does()
'''


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "plugins").mkdir(parents=True)
    (home / "dots").mkdir()
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setenv("COLUMNS", "300")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(L, "_FOUND", {}).clear()
    return home


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def link(at, to, how):
    """`at` made a link that leads to the file `to`: absolute, relative, or by a chain of two links."""
    at.parent.mkdir(parents=True, exist_ok=True)
    if how == "absolute":
        make_link(str(to), str(at))
    elif how == "relative":                  # made from its own folder: the suite's guard reads the text from here
        was = os.getcwd()
        os.chdir(str(at.parent))
        try:
            make_link(os.path.relpath(str(to), str(at.parent)), at.name)
        finally:
            os.chdir(was)
    else:
        middle = to.parent / ("middle-" + to.name)
        make_link(str(to), str(middle))
        make_link(str(middle), str(at))
    return os.readlink(str(at))


def held(path, says):
    assert os.path.islink(str(path)) and os.readlink(str(path)) == says, (path, os.path.lexists(str(path)))


def dots(home):
    return sorted(p.name for p in (home / "dots").iterdir())


HOWS = ["absolute", "relative", "chain"]

# the file the status line setting runs: on Windows statusline.cmd, named by one bare path (P217; these homes' paths
# are bare), elsewhere the wrapper itself
WRAPPER = "statusline.cmd" if os.name == "nt" else "statusline.sh"


def same_path(a, b):
    return os.path.normcase(os.path.normpath(str(a))) == os.path.normcase(os.path.normpath(str(b)))


def wrapper_of(command):
    """The file a status line command runs: on Windows the .cmd it names, in its long form (P217); else read as the
    shell it is written for reads it: its last word."""
    if os.name == "nt" and L.win_cmd(command):
        return L.win_long(L.win_cmd(command))
    return shlex.split(command)[-1]


def the_step(said):
    """The step handed whole on its own line, read as the shell it is written for reads it (a POSIX shell's, the form
    it is printed in on every system, as P205 reads it): (the line, its words, the word after --folder's place)."""
    line = [ln.strip() for ln in said.splitlines() if " uninstall --folder " in ln][-1]
    words = shlex.split(line)
    at = words.index("--folder")
    assert words[at - 1] == "uninstall" and words[at + 2:] == ["--apply"], (words, said)
    return line, words, words[at + 1]


@pytest.mark.parametrize("how", HOWS)
def test_G18_1_P144_the_accounts_settings_file_as_a_link_stays_a_link_and_its_file_gets_the_change(world, how):
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    target.write_text(MINE)
    says = link(settings, target, how)
    was = dots(home)
    code, plan = run("setup", "--minimal")
    assert code == 0 and L._short(os.path.realpath(str(target))) in plan, plan     # the plan names that file
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0, said
    held(settings, says)
    now = json.loads(target.read_text())
    assert os.path.basename(wrapper_of(now["statusLine"]["command"])) == WRAPPER and now["model"] == "x", now
    assert dots(home) == was, "nothing of Pit Board's is left in the person's own folder"
    assert [p.name for p in settings.parent.iterdir() if p.name.startswith("settings.json.bak-")], \
        "setup's backup stays beside the link, in Claude Code's folder"
    code, said = run("uninstall", "--apply")
    assert code == 0, said
    held(settings, says)
    assert target.read_text() == MINE and dots(home) == was, target.read_text()


def _the_folders(lane, home):
    """What a stop at the folder's link must leave as it was: the folder's names, Pit Board's home, Claude Code's list."""
    lst = home / ".claude" / "plugins" / "installed_plugins.json"
    return (sorted(os.listdir(str(lane / ".claude"))), (home / ".pitboard").exists(),
            lst.read_bytes() if lst.exists() else None)


@pytest.mark.parametrize("how", HOWS)
def test_G18_1_P144_a_folders_settings_file_that_is_a_link_stops_setup_before_any_write_and_before_claude(
        world, how, monkeypatch):
    """Claude Code's own install for one folder was seen to refuse to write through a link (2.1.332), so setup for one
    folder never promises that write: plan and apply stop before the record, Pit Board's home or Claude Code's own
    install, name the link and the file it leads to, say what was seen as seen, and give one step, a move."""
    home = world
    lane = home / "work" / "lane"
    target, ls = home / "dots" / "lane-local.json", lane / ".claude" / "settings.local.json"
    target.write_text(LOCAL)
    os.chmod(str(target), 0o664)
    says = link(ls, target, how)
    was, there = dots(home), _the_folders(lane, home)
    started = []
    monkeypatch.setattr(F, "_claude", lambda *a, **k: started.append(a) or (False, "a stand-in: never to be started"))
    monkeypatch.setattr(L, "claude", lambda *a, **k: started.append(a) or (False, "never", False))
    faults = []
    for argv in (["setup", "--folder", str(lane)], ["setup", "--folder", str(lane), "--apply"]):
        code, said = run(*argv)
        one = " ".join(said.split())
        f = [] if code != 0 else [f"exit {code}"]
        if L._short(str(ls)) not in one:
            f.append("the link is not named")
        if L._short(os.path.realpath(str(target))) not in one:
            f.append("the file it leads to is not named")
        if "Nothing changed" not in one or "changed nothing" not in one:
            f.append("it does not say that nothing changed, in the error and in the person's line")
        if "refused to write through a link" not in one or "seen with Claude Code 2.1.332" not in one:
            f.append("what was seen is not said as seen")
        if "Claude Code refuses" in one:
            f.append("a refusal said as what the product does")
        if "move the file the link leads to into the link's place" not in one.lower():
            f.append("the one step is not the move")
        if any(w in one.lower() for w in ("remove", "delete", " rm ", "unlink")):
            f.append("a removal is named")
        if "Setup for your whole account goes through a link." not in one or "--minimal" in one:
            f.append("the account's road is not a sentence of fact, or it is a second command")
        if L.LINK_PLAN in one:
            f.append("the plan still promises the write through the link")
        faults += [f"{' '.join(argv[:2])}{' --apply' if '--apply' in argv else ''}: {x}" for x in f]
    held(ls, says)
    if target.read_text() != LOCAL:
        faults.append("the file the link leads to changed its bytes")
    mode = os.stat(str(target)).st_mode
    if (mode & 0o777 != 0o664) if os.name != "nt" else not mode & 0o200:     # Windows keeps only a read-only flag
        faults.append(f"the file the link leads to changed its mode ({oct(mode & 0o777)})")
    if dots(home) != was or _the_folders(lane, home) != there:
        faults.append(f"something changed: {_the_folders(lane, home)}")
    if started:
        faults.append(f"Claude Code was started: {started}")
    assert not faults, "\n".join(faults) + "\n" + said


def _absent(target):
    target.unlink()


def _a_folder(target):
    target.unlink()
    target.mkdir()


def _a_loop(target):
    target.unlink()
    make_link(str(target.parent / "loop-b"), str(target))
    make_link(str(target), str(target.parent / "loop-b"))


def _read_only(target):
    if IS_ROOT:
        pytest.skip("root writes whatever the mode")
    if os.name == "nt":
        pytest.skip("Windows' chmod cannot keep a folder from being written: this stop is held where it can be made")
    os.chmod(str(target.parent), 0o555)


def _read_only_file(target):
    if IS_ROOT:
        pytest.skip("root writes whatever the mode")
    os.chmod(str(target), 0o444)


STOPS = {"not there": _absent, "a folder": _a_folder, "links that loop": _a_loop, "a folder that cannot be written":
         _read_only, "a file that cannot be written": _read_only_file}


def stop_faults(code, said, settings, says, target, before):
    faults = [] if code != 0 else [f"exit {code}"]
    if os.readlink(str(settings)) != says:
        faults.append("the link was changed")
    if L._short(str(settings)) not in said:
        faults.append("the link is not named")
    if L._short(os.path.realpath(str(target))) not in said and L._short(str(target)) not in said:
        faults.append("the file it leads to is not named")
    if "Nothing changed" not in said and "changed nothing" not in said:
        faults.append("it does not say that nothing changed")
    now = {p.name: (p.is_dir(), p.read_bytes() if p.is_file() and not p.is_symlink() else None)
           for p in target.parent.iterdir()}
    if now != before:
        faults.append(f"the person's folder changed: {sorted(now)}")
    return faults


@pytest.mark.parametrize("which", sorted(STOPS))
def test_G18_1_P144_a_link_whose_file_setup_cannot_use_stops_setup_with_nothing_changed(world, which):
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    target.write_text(MINE)
    says = link(settings, target, "absolute")
    STOPS[which](target)
    before = {p.name: (p.is_dir(), p.read_bytes() if p.is_file() and not p.is_symlink() else None)
              for p in target.parent.iterdir()}
    faults = []
    try:
        for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
            code, said = run(*argv)
            faults += [f"{' '.join(argv)}: {f}" for f in stop_faults(code, said, settings, says, target, before)]
        assert not (home / ".pitboard").exists() or not (home / ".pitboard" / "statusline.sh").exists(), \
            "setup wrote its wrapper before it stopped"
    finally:
        os.chmod(str(target.parent), 0o755)
    assert not faults, "\n".join(faults) + "\n" + said


@pytest.mark.parametrize("which", sorted(STOPS))
def test_G18_1_P144_a_folders_link_whose_file_setup_cannot_use_stops_with_nothing_changed(world, which):
    home = world
    lane = home / "work" / "lane"
    target, ls = home / "dots" / "lane-local.json", lane / ".claude" / "settings.local.json"
    target.write_text(LOCAL)
    says = link(ls, target, "absolute")
    STOPS[which](target)
    before = {p.name: (p.is_dir(), p.read_bytes() if p.is_file() and not p.is_symlink() else None)
              for p in target.parent.iterdir()}
    faults = []
    try:
        code, said = run("setup", "--folder", str(lane), "--apply")
        faults += stop_faults(code, said, ls, says, target, before)
        if (lane / ".claude" / F.RECORD).exists():
            faults.append("a record was written")
    finally:
        os.chmod(str(target.parent), 0o755)
    assert not faults, "\n".join(faults) + "\n" + said
    if which == "not there":                                  # a link to nothing keeps its own stop
        assert F.NO_LINK in said and L.LINK_FOUND["absent"][0] not in said, said


@pytest.mark.parametrize("since", ["nothing else changed", "another key written since"])
def test_G18_1_P144_uninstall_for_a_folder_goes_through_a_link_made_since_setup(world, since):
    """The folder's settings file was a plain file at setup and the person moved it into their own folder since, with a
    link in its place: the bytes go back into the file the link leads to, and the link stays."""
    home = world
    lane = home / "work" / "lane"
    (lane / ".claude").mkdir(parents=True)
    ls, target = lane / ".claude" / "settings.local.json", home / "dots" / "lane-local.json"
    ls.write_text(LOCAL)
    code, said = run("setup", "--folder", str(lane), "--apply")
    assert code == 0 and ls.read_text() != LOCAL, said
    os.rename(str(ls), str(target))
    says = link(ls, target, "relative")
    if since == "another key written since":
        target.write_text(json.dumps(dict(json.loads(target.read_text()), later="z"), indent=2) + "\n")
    code, said = run("uninstall", "--folder", str(lane), "--apply")
    assert code == 0, said
    held(ls, says)
    if since == "nothing else changed":
        assert target.read_text() == LOCAL, target.read_text()
    else:
        assert json.loads(target.read_text()) == dict(json.loads(LOCAL), later="z"), target.read_text()
    assert dots(home) == ["lane-local.json"], dots(home)


def test_G18_1_P144_a_file_of_another_account_stops_setup_by_a_stand_in_for_the_owner_read(world, monkeypatch):
    """Stand-in: another account's file cannot be made in a test, so the owner read answers another account."""
    if os.name == "nt":
        pytest.skip("P183 reads no owner on Windows, so this stand-in cannot reach the code there")
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    target.write_text(MINE)
    says = link(settings, target, "absolute")
    real = os.path.realpath(str(target))
    monkeypatch.setattr(L, "_owner", lambda path: os.geteuid() + 1 if os.path.realpath(path) == real
                        else os.geteuid(), raising=False)
    before = {p.name: (p.is_dir(), p.read_bytes()) for p in target.parent.iterdir()}
    code, said = run("setup", "--minimal", "--apply")
    faults = stop_faults(code, said, settings, says, target, before)
    if "another account" not in said:
        faults.append("it does not say the file is another account's")
    assert not faults, "\n".join(faults) + "\n" + said


def test_G18_1_P144_a_link_at_setup_and_a_plain_file_at_uninstall(world):
    """Uninstall acts on what is there at its own run: the plain file the person made in place of the link gets the
    bytes back; the file the link led to is not touched by it."""
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    target.write_text(MINE)
    link(settings, target, "absolute")
    assert run("setup", "--minimal", "--apply")[0] == 0
    changed = target.read_bytes()
    settings.unlink()
    settings.write_bytes(changed)                             # the person unlinked it, keeping what it held, byte for byte
    code, said = run("uninstall", "--apply")
    assert code == 0, said
    assert not settings.is_symlink() and settings.read_text() == MINE, settings.read_text()
    assert target.read_bytes() == changed, "the file the link led to is not touched"


def test_G18_1_P144_a_plain_file_at_setup_and_a_link_at_uninstall(world):
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    settings.write_text(MINE)
    assert run("setup", "--minimal", "--apply")[0] == 0
    os.rename(str(settings), str(target))                     # the person moved it into their own folder
    says = link(settings, target, "relative")
    code, said = run("uninstall", "--apply")
    assert code == 0, said
    held(settings, says)
    assert target.read_text() == MINE, target.read_text()


def _made_by_setup(home, where):
    """Setup where there was no settings file; then the person moves the file it made into their own folder and links
    it back. Returns (the link, what it says, the file it leads to)."""
    if where == "account":
        settings, argv = home / ".claude" / "settings.json", ("setup", "--minimal", "--apply")
    else:
        lane = home / "work" / "lane"
        (lane / ".claude").mkdir(parents=True)
        settings, argv = lane / ".claude" / "settings.local.json", ("setup", "--folder", str(lane), "--apply")
    code, said = run(*argv)
    assert code == 0 and settings.is_file(), said
    target = home / "dots" / ("made-" + settings.name)
    os.rename(str(settings), str(target))
    return settings, link(settings, target, "relative"), target


def _uninstall(home, where):
    return run("uninstall", "--apply") if where == "account" else run("uninstall", "--folder",
                                                                       str(home / "work" / "lane"), "--apply")


@pytest.mark.parametrize("where", ["account", "folder"])
def test_G18_1_P144_a_link_made_since_setup_where_there_was_no_file_is_the_persons_and_stays(world, where):
    """No file was there before setup, so the way back would take the file away; the link the person made since is
    theirs: it stays, and Pit Board's entries are taken out of the file it leads to."""
    home = world
    settings, says, target = _made_by_setup(home, where)
    code, said = _uninstall(home, where)
    assert code == 0, said
    held(settings, says)
    now = json.loads(target.read_text())
    assert "statusLine" not in now and "PITBOARD_HOME" not in json.dumps(now), now


def _link_to_nothing(home, where):
    if where == "account":
        settings = home / ".claude" / "settings.json"
        settings.write_text(MINE)
        argv = ("setup", "--minimal", "--apply")
    else:
        lane = home / "work" / "lane"
        (lane / ".claude").mkdir(parents=True)
        settings = lane / ".claude" / "settings.local.json"
        settings.write_text(LOCAL)
        argv = ("setup", "--folder", str(lane), "--apply")
    code, said = run(*argv)
    assert code == 0, said
    os.rename(str(settings), str(home / "dots" / "kept-aside.json"))
    gone = home / "dots" / "not-fetched-yet.json"
    return settings, link(settings, gone, "absolute"), gone


@pytest.mark.parametrize("where", ["account", "folder"])
def test_G18_1_P144_a_link_whose_file_uninstall_cannot_use_is_named_and_nothing_is_written(world, where):
    """The person made the settings file a link to a file that is not there (a folder not yet fetched): uninstall
    writes no file there and leaves the link, names the file it leads to, and says the run did not finish."""
    home = world
    settings, says, gone = _link_to_nothing(home, where)
    was = dots(home)
    code, said = _uninstall(home, where)
    faults = [] if code != 0 else [f"exit {code}"]
    if not os.path.islink(str(settings)) or os.readlink(str(settings)) != says:
        faults.append("the link was changed")
    if dots(home) != was:
        faults.append(f"the person's folder changed: {dots(home)}")
    if f"the file it leads to, {L._short(str(gone))}, is not there" not in " ".join(said.split()):
        faults.append("the file it leads to is not named, with what was found there")
    assert not faults, "\n".join(faults) + "\n" + said


def test_G18_1_P144_a_refused_write_leaves_no_temporary_file_beside_the_file_the_link_leads_to(world, monkeypatch):
    """Stand-in: the rename onto the file the link leads to is refused. Setup's temporary file was made beside that
    file, and it is taken away there; the link and the file are as they were."""
    home = world
    target, settings = home / "dots" / "claude-settings.json", home / ".claude" / "settings.json"
    target.write_text(MINE)
    says = link(settings, target, "absolute")
    real, replace = os.path.realpath(str(target)), os.replace

    def refused(a, b):
        if os.path.realpath(str(b)) == real:
            raise PermissionError(13, "Permission denied (a stand-in)")
        return replace(a, b)
    monkeypatch.setattr(os, "replace", refused)
    code, said = run("setup", "--minimal", "--apply")
    assert code != 0, said
    held(settings, says)
    assert dots(home) == ["claude-settings.json"] and target.read_text() == MINE, (dots(home), said)


# ---- the account's settings file leads into a folder that another home is set up for

def everything(top):
    """Every file and link under the made home, with its bytes or where it points."""
    out = {}
    for d, dirs, files in os.walk(str(top)):
        for n in dirs + files:
            p = os.path.join(d, n)
            out[os.path.relpath(p, str(top))] = (os.readlink(p) if os.path.islink(p) else
                                                 open(p, "rb").read() if os.path.isfile(p) else None)
    return out


def a_folder_of(home, its_home, monkeypatch, at="work/lane"):
    """A folder of the person's, set up by Pit Board for `its_home` (None: the default one), and the account's
    settings file made ready to become a link to the folder's own."""
    lane = home / at
    (lane / ".claude").mkdir(parents=True)
    (lane / ".claude" / "settings.local.json").write_text(LOCAL)
    with monkeypatch.context() as m:
        m.chdir(str(home))
        if its_home is not None:
            m.setenv("PITBOARD_HOME", its_home)
            m.setattr(L, "part_home", lambda: None)           # P397: a home that is no full path: an older setup's
        code, said = run("setup", "--folder", str(lane), "--apply")
        assert code == 0, said
    return lane, lane / ".claude" / "settings.local.json"


SPELLED = {"the default home": None, "its full path": "{home}/y-pb", "relative": "y-pb", "with a tilde": "~/y-pb",
           "through a link": "{home}/a-link-to-y", "with a last slash": "{home}/y-pb/"}
# the form of setup, and the home it is run for (None: the variable is not set)
FORMS = {"plan": ["setup", "--minimal"], "apply": ["setup", "--minimal", "--apply"]}


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("how", HOWS)
@pytest.mark.parametrize("spelled", sorted(SPELLED))
def test_G18_1_P144_the_accounts_setup_stops_at_a_link_into_a_folder_that_another_home_is_set_up_for(
        world, spelled, how, form, monkeypatch):
    home = world
    (home / "y-real").mkdir(mode=0o700)
    make_link(str(home / "y-real"), str(home / "a-link-to-y"))
    its = SPELLED[spelled]
    lane, ls = a_folder_of(home, its and its.format(home=home), monkeypatch)
    its_home = json.loads((lane / ".claude" / F.RECORD).read_text())["home"]
    says = link(home / ".claude" / "settings.json", ls, how)
    monkeypatch.setenv("PITBOARD_HOME", str(home / "x-pb"))
    before = everything(home)
    code, said = run(*FORMS[form])
    assert code == 6 and "Nothing changed." in said and "Pit Board's setup changed nothing" in said, said
    assert " ".join(said.split()).count("tell the person 1 of 1: Pit Board's setup changed nothing: your settings file,") == 1, said
    held(home / ".claude" / "settings.json", says)
    assert everything(home) == before, "setup wrote before it stopped"
    for path in (home / ".claude" / "settings.json", os.path.realpath(str(ls)), os.path.realpath(str(lane))):
        assert f"{L._short(str(path))}\n" in said, (path, said)
    assert f"  that folder's Pit Board home: {L._short(its_home)}\n" in said, said
    line, words, folder = the_step(said)
    assert folder == os.path.realpath(str(lane)), (words, said)
    assert line in said[said.index("tell the person 1 of 1"):], said                # handed whole, inside the block
    block = " ".join(said[said.index("tell the person 1 of 1"):].split())           # what an agent passes on whole
    for word in (L._short(os.path.realpath(str(lane))) + ",", f"for another home, {L._short(its_home)}. Take Pit Board off"):
        assert word in block, (word, said)


@pytest.mark.parametrize("its", ["the default home", "its full path"])
def test_G18_1_P144_the_line_that_stop_prints_taken_as_printed_takes_the_folder_off_and_setup_then_goes_through(
        world, its, monkeypatch):
    home = world
    its = SPELLED[its]
    lane, ls = a_folder_of(home, its and its.format(home=home), monkeypatch)
    link(home / ".claude" / "settings.json", ls, "absolute")
    monkeypatch.setenv("PITBOARD_HOME", str(home / "x-pb"))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6, said
    line, words, folder = the_step(said)
    assert folder == os.path.realpath(str(lane)), (words, said)
    its_home = its.format(home=home) if its else str(home / ".pitboard")
    if os.name == "nt":                                       # P184, P216: Python by its full path on the home's own
        assert same_path(words[0], sys.executable) and words[1] == "-I", (words, said)     # launch.py (no Windows
        assert same_path(words[2], os.path.join(its_home, "pitboard", "launch.py")), (words, said)  # shell runs sh)
    else:
        prog = os.environ["HOME"] + words[0][1:] if words[0].startswith("~/") else words[0]   # a bare ~/ as the shell
        assert same_path(prog, os.path.join(its_home, "bin", "pitboard")), (words, said)       # reads it
    # in the shell it is written for, as Claude Code runs it (on Windows Git Bash), a Python on its PATH as a person's
    r = subprocess.run([claude_code_shell("bash"), "-c", line], env=with_python(dict(os.environ)),
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, cwd=str(home))
    assert r.returncode == 0 and not (lane / ".claude" / F.RECORD).exists() and ls.read_text() == LOCAL, r.stdout + r.stderr
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0 and same_path(wrapper_of(json.loads(ls.read_text())["statusLine"]["command"]),
                                   home / "x-pb" / WRAPPER), said


NO_READ = {"not JSON": lambda r: r.write_text("{"), "a list": lambda r: r.write_text("[]"),
           "no bytes": lambda r: r.write_bytes(b""), "no home in it": lambda r: r.write_text("{}"),
           "a home that is no text": lambda r: r.write_text('{"home": 7}'),
           "a home of no letters": lambda r: r.write_text('{"home": ""}'),
           "a home of blanks": lambda r: r.write_text('{"home": "  "}'),
           "a home no path can be": lambda r: r.write_text('{"home": "/a\\u0000b"}'),
           "a home of half a letter": lambda r: r.write_text('{"home": "/a\\ud800b"}'),
           "a folder": lambda r: (r.unlink(), r.mkdir()),
           "a link that leads nowhere": lambda r: (r.unlink(), make_link(str(r.parent / "gone"), str(r))),
           "links that loop": lambda r: (r.unlink(), make_link(str(r), str(r))),
           "no read permission": lambda r: os.chmod(str(r), 0)}
HALF = "a home of half a letter"   # a lone surrogate: no name on Linux or a Mac; a legal one on Windows (UTF-16)


@pytest.mark.parametrize("form", sorted(FORMS))
@pytest.mark.parametrize("which", sorted(NO_READ))
def test_G18_1_P144_a_folders_record_that_cannot_be_read_stops_the_accounts_setup_and_is_never_no_record(
        world, which, form, monkeypatch):
    if which == "no read permission" and IS_ROOT:
        pytest.skip("root reads whatever the mode")
    if which == "no read permission" and os.name == "nt":
        pytest.skip("Windows' chmod cannot keep a file from being read: this stop is held where it can be made")
    home = world
    lane, ls = a_folder_of(home, None, monkeypatch)
    rec = lane / ".claude" / F.RECORD
    link(home / ".claude" / "settings.json", ls, "absolute")
    NO_READ[which](rec)
    was = {k: v for k, v in everything(home).items()} if which != "no read permission" else None
    code, said = run(*FORMS[form])
    assert code == 6 and "Nothing changed." in said and "Pit Board's setup changed nothing" in said, said
    assert " ".join(said.split()).count("tell the person 1 of 1: Pit Board's setup changed nothing: your settings file,") == 1, said
    if which == HALF and os.name == "nt":
        # Windows reads the record and its home is a name there: the folder is taken as set up for another home, and
        # setup stops at that (the stop above); never "not set up there", which is the promise
        assert "set up in for another home" in said and the_step(said)[2] == os.path.realpath(str(lane)), said
    else:
        assert f"  the record: {L._short(os.path.realpath(str(rec.parent)) + os.sep + F.RECORD)}\n" in said, said
        assert 'never taken for "not set up there"' in said and "uninstall" not in said, said
    assert was is None or everything(home) == was, "setup wrote before it stopped"
    assert same_path(wrapper_of(json.loads(ls.read_text())["statusLine"]["command"]), home / ".pitboard" / WRAPPER), \
        ls.read_text()


@pytest.mark.parametrize("its,mine", [("the default home", None), ("its full path", "{home}/y-pb"),
                                      ("with a last slash", "{home}/y-pb"), ("its full path", "{home}/a-link-to-y2"),
                                      ("through a link", "{home}/y-real")])
def test_G18_1_P144_the_same_home_by_another_spelling_is_not_stopped(world, its, mine, monkeypatch):
    home = world
    (home / "y-real").mkdir(mode=0o700)
    make_link(str(home / "y-real"), str(home / "a-link-to-y"))
    make_link(str(home / "y-pb"), str(home / "a-link-to-y2"), target_is_directory=True)   # made before y-pb is:
    its = SPELLED[its]                                                  # Windows fixes a link's kind when it is made
    lane, ls = a_folder_of(home, its and its.format(home=home), monkeypatch)
    link(home / ".claude" / "settings.json", ls, "absolute")
    if mine:
        monkeypatch.setenv("PITBOARD_HOME", mine.format(home=home))
    for argv in FORMS.values():
        code, said = run(*argv)
        assert code == 0 and "changed nothing" not in said, said


def test_G18_1_P144_every_link_on_the_way_is_looked_at_the_folder_of_claude_code_too(world, monkeypatch):
    """The folder's own file, made a link by the person since setup, stands in the middle of the way; and Claude
    Code's own folder can itself be the link."""
    home = world
    lane, ls = a_folder_of(home, str(home / "y-pb"), monkeypatch)
    elsewhere = home / "dots" / "lane-local.json"
    os.rename(str(ls), str(elsewhere))
    make_link(str(elsewhere), str(ls))
    make_link(str(ls), str(home / ".claude" / "settings.json"))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and f"{L._short(str(home / 'y-pb'))}\n" in said and not (home / ".pitboard").exists(), said
    (home / ".claude" / "settings.json").unlink()
    os.rename(str(home / ".claude"), str(home / "dots" / "dot-claude"))
    make_link(str(home / "dots" / "dot-claude"), str(home / ".claude"))
    with monkeypatch.context() as m:
        m.chdir(home / "dots" / "dot-claude")     # the suite's watch reads a relative target from the current folder
        make_link(os.path.join("..", "..", "work", "lane", ".claude", "settings.local.json"), "settings.json")
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and f"{L._short(str(home / 'y-pb'))}\n" in said and not (home / ".pitboard").exists(), said


def test_G18_1_P144_a_folder_whose_claude_folder_is_itself_a_link_is_named_as_the_person_set_it_up(world, monkeypatch):
    home = world
    lane, real = home / "work" / "lane", home / "dots" / "lane-claude"
    lane.mkdir(parents=True)
    real.mkdir()
    (real / "settings.local.json").write_text(LOCAL)
    make_link(str(real), str(lane / ".claude"))
    with monkeypatch.context() as m:
        m.setenv("PITBOARD_HOME", str(home / "y-pb"))
        code, said = run("setup", "--folder", str(lane), "--apply")
        assert code == 0 and (real / F.RECORD).is_file(), said
    make_link(str(lane / ".claude" / "settings.local.json"), str(home / ".claude" / "settings.json"))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and f"  the folder: {L._short(os.path.realpath(str(lane)))}\n" in said, said
    assert the_step(said)[2] == os.path.realpath(str(lane)) and not (home / ".pitboard").exists(), said


def test_G18_1_P144_a_link_into_a_folder_with_no_record_or_to_another_file_of_the_folder_is_not_stopped(world, monkeypatch):
    home = world
    lane, ls = a_folder_of(home, str(home / "y-pb"), monkeypatch)
    other = lane / ".claude" / "settings.json"
    other.write_text(MINE)
    make_link(str(other), str(home / ".claude" / "settings.json"))
    code, said = run("setup", "--minimal")
    assert code == 0, said
    (home / ".claude" / "settings.json").unlink()
    free = home / "free" / ".claude" / "settings.local.json"
    free.parent.mkdir(parents=True)
    free.write_text(LOCAL)
    make_link(str(free), str(home / ".claude" / "settings.json"))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0 and os.path.basename(wrapper_of(json.loads(free.read_text())["statusLine"]["command"])) == WRAPPER, said


def test_G18_1_P144_no_settings_file_yet_and_other_files_of_claude_codes_beside_it_is_not_stopped(world):
    home = world
    (home / ".claude" / "settings.local.json").write_text(LOCAL)
    (home / ".claude" / F.RECORD).write_text("{")
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0 and (home / ".claude" / "settings.json").is_file(), said


@pytest.mark.parametrize("folders", ["[7, null]", '["/a\\u0000b"]', "7", "{}", None])
def test_G18_1_P144_that_homes_own_record_unread_still_names_the_folder(world, folders, monkeypatch):
    home = world
    lane, ls = a_folder_of(home, str(home / "y-pb"), monkeypatch)
    link(home / ".claude" / "settings.json", ls, "absolute")
    (home / "y-pb" / L.SETUP_RECORD).write_text("{" if folders is None else '{"folders": %s}' % folders)
    code, said = run("setup", "--minimal", "--apply")
    assert code == 6 and f"  the folder: {L._short(os.path.realpath(str(lane)))}\n" in said, said


def test_G18_1_P144_setup_with_no_form_named_still_changes_nothing_at_such_a_link(world, monkeypatch):
    """This release has setup --minimal only: setup by itself, with --apply and without, writes nothing anywhere."""
    home = world
    lane, ls = a_folder_of(home, str(home / "y-pb"), monkeypatch)
    link(home / ".claude" / "settings.json", ls, "absolute")
    before = everything(home)
    for argv in (["setup"], ["setup", "--apply"]):
        code, said = run(*argv)
        assert code != 0 and everything(home) == before, said
