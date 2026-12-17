"""P23 (G21.4), first layer: the reads `setup --folder` hangs a decision on have three answers.

Each read below was seen with two answers in a made home (2026-11-26), "there" and "anything else", and the second
was taken for "not there":
  - the folder's settings file that could not be opened was "no settings file": setup wrote its own file over it,
    and the person's settings were gone, with no copy;
  - the folder's record under a .claude that could not be looked into was "not set up here": the plan of a fresh
    folder was printed, and --apply made Pit Board's home before it stopped with a bare system error;
  - a folder under a folder that could not be searched was "no such folder";
  - Pit Board's home with a bin that could not be searched was "no home yet": the plan said "create";
  - the git ignore file in a folder that could not be searched was "was not there before", and uninstall said so.
Each test fails one read and asks: nothing written, nothing made, and the third answer said as that, with the file.
Windows gives a file no POSIX mode: there a read is failed by Windows' own failure (conftest WinWorld), chosen by the
call the product makes, and taken back where the stand-in would open it again (when its install returns).

`claude` is a stand-in: it sets and removes the plugin's key in the folder's settings file, as Claude Code does.
What Claude Code's own install does with a settings file it cannot open is not seen; the stand-in is told what to do.
"""
import io
import json
import os
import sys

import pytest

from conftest import IS_ROOT, NO_CLAUDE_PATH, after_install, stand_in_claude, native, make_link
from claude_list import LIST          # P56: the stand-in's plugin list, as Claude Code's
from pitboard import cli, folder as F, leave as L
from told import step_line

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and searches any folder")
# A record looked at by name in a folder that cannot be listed: on Windows the look is still made, and a name that is
# not there is found not there; a name that is there is refused only when the file itself denies it (WinWorld.hide_file)
NOT_THERE_UNDER_A_SHUT_FOLDER = ("on Windows a name that is not there is found not there even under a folder that "
                                 "cannot be listed")
LOOK_DENIED = "Access is denied" if sys.platform == "win32" else "Permission denied"   # the system's words for a look
MINE = '{\n  "permissions": {"allow": ["Bash(ls:*)"]},\n  "mine": "kept for years"\n}\n'
# The person's file is written and read as bytes: text mode on Windows writes \r\n and reads it back as \n, so a
# check by text could never see a line ending that changed.
MINE_BYTES = MINE.encode("utf-8")
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''home = os.path.expanduser("~")
open(os.path.join(home, "claude-calls.log"), "a").write(" ".join(sys.argv[1:]) + "\n")
how = os.environ.get("P23_STAND_IN", "")
if sys.argv[2] == "install" and how in ("idle", "fail"):     # it touches nothing: ends 0, or ends 1
    sys.exit(how == "fail")
if sys.argv[2] == "install" and how == "opens" and os.name != "nt":     # the git folder can be searched once the
    os.chmod(os.path.join(home, ".config", "git"), 0o700)                # install is done (Windows: the test opens it)
ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
d = json.load(open(ls)) if os.path.exists(ls) and open(ls).read().strip() else {}
ep = d.setdefault("enabledPlugins", {})
if sys.argv[2] == "install":
    ep[sys.argv[3]] = True
else:
    ep.pop(sys.argv[3], None)
    if not ep: d.pop("enabledPlugins")
os.makedirs(os.path.dirname(ls), exist_ok=True)
json.dump(d, open(ls, "w"))
as_claude_code_does()                     # P56: and its plugin list, as Claude Code does
if sys.argv[2] == "install" and how.startswith("shut"):      # the file cannot be opened once the install is done
    if os.name != "nt":                                      # (Windows: the test shuts it when the install returns)
        os.chmod(ls, 0)
    sys.exit(int(how[4:]))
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
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "P23_STAND_IN"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    shut = []

    def close(path, mode=0):
        """One path, by name: its mode now, to be put back when the test ends (the last closed first)."""
        shut.append((str(path), os.stat(path).st_mode & 0o7777))
        os.chmod(path, mode)

    def lane(name, settings=None):
        d = home / "work" / name                 # under the home: the printed paths are short, and no line is cut
        d.mkdir(parents=True)
        if settings is not None:
            (d / ".claude").mkdir()
            (d / ".claude" / "settings.local.json").write_bytes(settings.encode("utf-8"))
        return d
    yield home, lane, close
    for path, mode in reversed(shut):
        try:
            os.chmod(path, mode)
        except OSError:
            pass


def shut(faults, label, path, win):
    """The file is still the one shut: mode 000 on Linux and macOS; on Windows still refused to open (not replaced)."""
    if win is None:
        if os.stat(path).st_mode & 0o777 != 0:
            faults.append(f"{label}: the file's mode was changed, or the file was replaced")
    else:
        try:
            open(path, "rb").close()
            faults.append(f"{label}: the file opens: its deny was taken off, or the file was replaced")
        except PermissionError:
            pass


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def calls(home):
    p = home / "claude-calls.log"
    return p.read_text().splitlines() if p.exists() else []


def ls_of(lane):
    return lane / ".claude" / "settings.local.json"


def rec_of(lane):
    return lane / ".claude" / L.FOLDER_RECORD


def refused(faults, label, got, where, never, why=None, code=2):
    """The third answer, said as that: a refusal that names where, says what it is never taken for, and that nothing
    changed; no line is cut; no plan is printed; no bare system error."""
    c, text = got
    lines = text.splitlines()
    if c != code:
        faults.append(f"{label}: exit {c}, wanted {code}: {text!r}")
    if not text.startswith("pitboard: setup --folder refused:\n"):
        faults.append(f"{label}: not a refusal: {text!r}")
    if native(f"  where: {where}") not in lines:
        faults.append(f"{label}: the file is not named in a line of its own ({where}): {text!r}")
    if never not in text:
        faults.append(f"{label}: does not say {never!r}: {text!r}")
    if why is not None and f"  why: {why}" not in lines:
        faults.append(f"{label}: the reason is not said in a line of its own ({why}): {text!r}")
    if not lines or lines[-1] != "Nothing changed.":
        faults.append(f"{label}: the last line is not 'Nothing changed.': {text!r}")
    if any(ln.endswith("…") for ln in lines):
        faults.append(f"{label}: a line is cut: {text!r}")
    if "1. record:" in text or "[Errno" in text or "Traceback" in text:
        faults.append(f"{label}: a plan or a bare system error is printed: {text!r}")


# ---------------------------------------------------------------- the folder's settings file

@NOT_ROOT
def test_G21_4_P23_a_settings_file_that_cannot_be_opened_is_never_no_settings_file(world, monkeypatch, win):
    """The file at mode 000; on Windows a deny of reading its data (WinWorld.shut_file: the product opens it)."""
    home, lane, close = world
    faults = []
    monkeypatch.setenv("P23_STAND_IN", "idle")       # an install that ends 0 and leaves the file as it is
    a = lane("a", MINE)
    close(ls_of(a)) if win is None else win.shut_file(ls_of(a))
    where = "~/work/a/.claude/settings.local.json"
    for more in ((), ("--apply",)):
        label = f"setup --folder {' '.join(more)}".strip()
        refused(faults, label, run("setup", "--folder", str(a), *more), where,
                'that is never taken for "no settings file"', "Permission denied")
        if rec_of(a).exists():
            faults.append(f"{label}: a record was written")
        if os.path.lexists(home / ".pitboard"):
            faults.append(f"{label}: Pit Board's home was made")
        if calls(home):
            faults.append(f"{label}: claude was started: {calls(home)!r}")
        shut(faults, label, ls_of(a), win)
    os.chmod(ls_of(a), 0o600) if win is None else win.reopen()
    if ls_of(a).read_bytes() != MINE_BYTES:
        faults.append(f"the person's settings are not what they were: {ls_of(a).read_bytes()!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G21_4_P23_a_settings_file_that_is_a_link_to_nothing_or_a_folder_is_never_no_settings_file(world):
    home, lane, close = world
    faults = []
    a = lane("a")
    (a / ".claude").mkdir()
    make_link(str(home / "elsewhere" / "settings.json"), ls_of(a))
    for more in ((), ("--apply",)):
        label = f"setup --folder {' '.join(more)}".strip()
        refused(faults, label, run("setup", "--folder", str(a), *more), "~/work/a/.claude/settings.local.json",
                'is a link to nothing; that is never taken for "no settings file"')
        if not os.path.islink(ls_of(a)) or os.readlink(ls_of(a)) != str(home / "elsewhere" / "settings.json"):
            faults.append(f"{label}: the link is not what it was")
        if rec_of(a).exists() or os.path.lexists(home / ".pitboard") or calls(home):
            faults.append(f"{label}: a record or Pit Board's home was made, or claude was started")
    b = lane("b")                                # a folder where the file should be: there, and not to be read
    ls_of(b).mkdir(parents=True)
    for more in ((), ("--apply",)):
        label = f"a folder at its path, setup --folder {' '.join(more)}".strip()
        refused(faults, label, run("setup", "--folder", str(b), *more), "~/work/b/.claude/settings.local.json",
                'could not be read; that is never taken for "no settings file"', "Is a directory")
        if not ls_of(b).is_dir() or rec_of(b).exists() or os.path.lexists(home / ".pitboard") or calls(home):
            faults.append(f"{label}: something was written, made or started")
    c = lane("c")                                # a file where the folder's .claude should be
    (c / ".claude").write_text("mine\n")
    for more in ((), ("--apply",)):
        label = f"a file at .claude, setup --folder {' '.join(more)}".strip()
        refused(faults, label, run("setup", "--folder", str(c), *more), "~/work/c/.claude/settings.local.json",
                'could not be read; that is never taken for "no settings file"', "Not a directory")
        if (c / ".claude").read_text() != "mine\n" or os.path.lexists(home / ".pitboard") or calls(home):
            faults.append(f"{label}: something was written, made or started")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


@pytest.mark.parametrize("raw, why", [(b"\xff\xfe{}\n", "UnicodeDecodeError"), (b'{"model": \n', "JSONDecodeError")])
def test_G21_4_P23_a_settings_file_that_is_not_json_text_is_refused_by_its_name(world, raw, why):
    home, lane, close = world
    faults = []
    a = lane("a", "")
    ls_of(a).write_bytes(raw)
    for more in ((), ("--apply",)):
        label = f"setup --folder {' '.join(more)}".strip()
        refused(faults, label, run("setup", "--folder", str(a), *more), "~/work/a/.claude/settings.local.json",
                "is not JSON text; Pit Board changes no file it cannot read", why)
        if ls_of(a).read_bytes() != raw or rec_of(a).exists() or os.path.lexists(home / ".pitboard") or calls(home):
            faults.append(f"{label}: something was written, made or started")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G21_4_P23_control_no_settings_file_and_an_empty_one_are_set_up_and_put_back_as_they_were(world):
    """The first two answers stay what they were: "not there" is set up and removed again, "there" comes back whole."""
    home, lane, close = world
    a, b, c = lane("a"), lane("b", ""), lane("c", MINE)
    for d, before, kept, how in ((a, None, False, "removed (there was none before)"), (b, "", True, "put back byte for byte"),
                                 (c, MINE, True, "put back byte for byte")):
        code, plan = run("setup", "--folder", str(d))
        assert code == 0 and ("(the rest of the file is kept)" in plan) is kept, plan
        code, said = run("setup", "--folder", str(d), "--apply")
        assert code == 0 and "Pit Board is on in " in said, said
        assert json.loads(rec_of(d).read_text())["settings_local_before"] == before
        assert json.loads(ls_of(d).read_text())["statusLine"]["command"]
        code, said = run("uninstall", "--folder", str(d), "--apply")
        assert code == 0 and how in said, said
        assert (ls_of(d).read_bytes() if ls_of(d).exists() else None) == (before if before is None else before.encode("utf-8"))
        assert not rec_of(d).exists()


# P275: on Windows a standard account with Developer Mode on can make this link, and Windows will not follow it
# ("untrusted mount point"); setup --folder then stops where it should go on. Until P275 is built, skipped on Windows.
RECORD_LINK_NOT_FOLLOWED = ("on Windows a folder's record that is a link to nothing may be a link Windows will not "
                            "follow, and setup --folder stops there: P275, not built yet")


@pytest.mark.skipif(sys.platform == "win32", reason=RECORD_LINK_NOT_FOLLOWED)
def test_G21_4_P23_a_record_that_is_a_link_to_nothing_is_no_record_as_before(world):
    """A folder's record that is a symbolic link to a file that is not there is no record, as it was before."""
    home, lane, close = world
    e = lane("e", MINE)
    make_link(str(home / "elsewhere" / "record.json"), rec_of(e))
    code, plan = run("setup", "--folder", str(e))
    assert code == 0 and plan.startswith("1. record: "), plan


# ---------------------------------------------------------------- the same file, read again after Claude Code's install

@NOT_ROOT
@pytest.mark.parametrize("ends", [0, 1])
def test_G21_4_P23_undone_is_said_only_when_the_folder_was_put_back(world, monkeypatch, win, ends):
    """The settings file cannot be opened once Claude Code's install has run (the stand-in shuts it; on Windows the
    test, by WinWorld.shut_file, when the install returns). Setup writes nothing over it; its undo stops at the same
    file, the record stays, and the line never says "undone" for that."""
    home, lane, close = world
    faults = []
    a = lane("a", MINE)
    monkeypatch.setenv("P23_STAND_IN", f"shut{ends}")
    if win is not None:
        after_install(monkeypatch, lambda: win.shut_file(ls_of(a)))
    code, text = run("setup", "--folder", str(a), "--apply")
    lines = text.splitlines()
    first = "the folder's settings could not be read after the install" if ends == 0 else "claude plugin install failed"
    if code != 6 or not lines or lines[0] != f"pitboard: setup --folder: {first}; NOT undone":
        faults.append(f"the first line does not say what stopped it and that it is NOT undone: exit {code}: {text!r}")
    if any(ln.endswith("…") for ln in lines if "Traceback" not in ln and "File " not in ln and "uninstall said" not in ln
           and "nothing in it was changed" not in ln):
        faults.append(f"a line of Pit Board's own is cut: {text!r}")
    if "; undone" in text or "undone" in text.replace("NOT undone", ""):
        faults.append(f"'undone' is said though the folder's record stays: {text!r}")
    if native("~/work/a/.claude/settings.local.json") not in text:
        faults.append(f"the file is not named: {text!r}")
    if native("  the record: ~/work/a/.claude/pitboard-folder.json") not in lines:
        faults.append(f"the record that stays is not named in a line of its own: {text!r}")
    if ends == 0 and lines[1:3] != [native("  where: ~/work/a/.claude/settings.local.json"), "  why: Permission denied"]:
        faults.append(f"what stopped it is not followed by its file and its reason, each on a line: {text!r}")
    want = ("  ~/.pitboard/bin/pitboard" if ends == 0 else "  pitboard") + " uninstall --folder ~/work/a --apply"
    if step_line(text) != want.strip():                     # the home's own copy when setup got as far as making it
        # (P20: the step, in the numbered block printed last)
        faults.append(f"the one next step, with its command on a line of its own, is not given: {text!r}")
    if "Traceback" in text or "Pit Board is on" in text:
        faults.append(f"a traceback, or 'Pit Board is on': {text!r}")
    try:
        rec = json.loads(rec_of(a).read_text())
    except OSError:
        rec = None
    if rec is None or rec.get("settings_local_before") != MINE:
        faults.append(f"the record does not stay with the person's settings in it: {rec!r}")
    shut(faults, "after setup", ls_of(a), win)
    os.chmod(ls_of(a), 0o600) if win is None else win.reopen()
    held = json.loads(ls_of(a).read_text())
    if "statusLine" in held or held.get("mine") != "kept for years":
        faults.append(f"the settings file is not what Claude Code's install left: {held!r}")
    monkeypatch.delenv("P23_STAND_IN")
    code, said = run("uninstall", "--folder", str(a), "--apply")       # the next step, once the file can be read
    if code != 0 or ls_of(a).read_bytes() != MINE_BYTES or rec_of(a).exists():
        faults.append(f"the next step does not put the folder back byte for byte: exit {code}: {said[-400:]!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G21_4_P23_control_an_install_that_fails_is_undone_and_said_so(world, monkeypatch):
    home, lane, close = world
    a = lane("a", MINE)
    monkeypatch.setenv("P23_STAND_IN", "fail")
    code, text = run("setup", "--folder", str(a), "--apply")
    assert code == 6 and text.splitlines()[0] == "pitboard: setup --folder: claude plugin install failed; undone", text
    assert ls_of(a).read_bytes() == MINE_BYTES and not rec_of(a).exists()


def test_G21_4_P23_a_look_after_the_undo_that_fails_is_never_undone(world, monkeypatch):
    """Made by hand: the install fails, the undo runs whole, and the look at the record after it cannot be made."""
    home, lane, close = world
    a = lane("a", MINE)
    monkeypatch.setenv("P23_STAND_IN", "fail")
    real = getattr(F, "_there", None)           # the code before has no such look: its line says "undone" unasked

    def there(path, link=True):
        if link and path == str(rec_of(a)):
            raise PermissionError(13, "Permission denied", path)
        return real(path, link)
    monkeypatch.setattr(F, "_there", there, raising=False)
    code, text = run("setup", "--folder", str(a), "--apply")
    lines = text.splitlines()
    assert code == 6 and lines[0] == "pitboard: setup --folder: claude plugin install failed; NOT undone", text
    assert native("  the record: ~/work/a/.claude/pitboard-folder.json") in lines, text


# ---------------------------------------------------------------- the folder's record, and the folder

@NOT_ROOT
def test_G21_4_P23_a_record_that_cannot_be_looked_at_is_never_not_set_up_here(world, monkeypatch, win):
    """A folder set up, its .claude at mode 000; on Windows its record hidden (WinWorld.hide_file: the product looks
    at the record by name). A record not there under a .claude or a folder that cannot be searched: the test below."""
    home, lane, close = world
    faults = []
    a = lane("a", MINE)
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    rec, after_setup, n = rec_of(a).read_text(), ls_of(a).read_text(), len(calls(home))
    code, text = run("setup", "--folder", str(a))
    assert code == 2 and "already set up here" in text, text            # the control: looked at, and there
    close(a / ".claude") if win is None else win.hide_file(rec_of(a))
    for more in ((), ("--apply",)):
        refused(faults, f"set up, the record hidden, {' '.join(more)}", run("setup", "--folder", str(a), *more),
                "~/work/a/.claude/pitboard-folder.json", 'that is never taken for "not set up here"', LOOK_DENIED)
    os.chmod(a / ".claude", 0o700) if win is None else win.reopen()
    if rec_of(a).read_text() != rec or ls_of(a).read_text() != after_setup or len(calls(home)) != n:
        faults.append("the record or the settings changed, or claude was started")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


@NOT_ROOT
@pytest.mark.skipif(sys.platform == "win32", reason=NOT_THERE_UNDER_A_SHUT_FOLDER)
def test_G21_4_P23_a_record_under_a_folder_that_cannot_be_searched_is_never_not_set_up_here(world, monkeypatch):
    home, lane, close = world
    faults = []
    b = lane("b")                                # a folder not set up, and no home of Pit Board's for it yet
    (b / ".claude").mkdir()
    close(b / ".claude")
    other = home / "elsewhere-pb"
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    refused(faults, "fresh, .claude shut, --apply", run("setup", "--folder", str(b), "--apply"),
            "~/work/b/.claude/pitboard-folder.json", 'that is never taken for "not set up here"', "Permission denied")
    monkeypatch.delenv("PITBOARD_HOME")
    if os.path.lexists(other):
        faults.append("Pit Board's home was made before the refusal")

    c = lane("c", MINE)                          # the folder itself: there, and it cannot be searched
    close(c)
    refused(faults, "the folder shut, --apply", run("setup", "--folder", str(c), "--apply"),
            "~/work/c/.claude/pitboard-folder.json", 'that is never taken for "not set up here"', "Permission denied")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


@NOT_ROOT
def test_G21_4_P23_a_folder_that_cannot_be_reached_is_never_no_such_folder(world):
    home, lane, close = world
    faults = []
    a = lane("closed/a", None)
    close(home / "work" / "closed")
    for more in ((), ("--apply",)):
        got = run("setup", "--folder", str(a), *more)
        refused(faults, f"setup --folder {' '.join(more)}".strip(), got, "~/work/closed/a",
                'that is never taken for "no such folder"', "Permission denied")
        if "no such folder:" in got[1]:
            faults.append(f"said as no such folder: {got[1]!r}")
    if os.path.lexists(home / ".pitboard") or calls(home):
        faults.append("Pit Board's home was made, or claude was started")
    # the second answer keeps its words: a folder that is not there, and a file where a folder is asked for
    (home / "work" / "file").write_text("x")
    for path in (home / "work" / "nowhere", home / "work" / "file", home / "work" / "file" / "under"):
        code, text = run("setup", "--folder", str(path))
        if code != 2 or "\nno such folder: " not in text:
            faults.append(f"{path.name}: not said as no such folder: exit {code}: {text!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


# ---------------------------------------------------------------- Pit Board's own home

@NOT_ROOT
def test_G21_4_P23_a_home_that_cannot_be_looked_into_is_never_no_home_yet(world):
    home, lane, close = world
    faults = []
    a, b = lane("a"), lane("b", MINE)
    code, plan = run("setup", "--folder", str(a))
    assert code == 0 and "Pit Board home: " in plan, plan               # the control: no home yet, said as that
    assert run("setup", "--folder", str(a), "--apply")[0] == 0
    code, plan = run("setup", "--folder", str(b))
    assert code == 0 and "Pit Board home: " not in plan, plan           # the control: the home is whole
    held = (home / ".pitboard" / "bin" / "pitboard").read_bytes()
    n = len(calls(home))
    close(home / ".pitboard" / "bin", 0o600)
    for more in ((), ("--apply",)):
        got = run("setup", "--folder", str(b), *more)
        refused(faults, f"setup --folder {' '.join(more)}".strip(), got, "~/.pitboard/bin/pitboard",
                'that is never taken for "no home yet"', "Permission denied")
        if "Pit Board home:" in got[1] or "create" in got[1]:
            faults.append(f"the home's files are planned as to create: {got[1]!r}")
    os.chmod(home / ".pitboard" / "bin", 0o700)
    if (home / ".pitboard" / "bin" / "pitboard").read_bytes() != held or rec_of(b).exists() \
            or ls_of(b).read_bytes() != MINE_BYTES or len(calls(home)) != n:
        faults.append("something was written or started")
    wrapper = home / ".pitboard" / "statusline.sh"   # the second of the two: a link into a folder that is shut
    (home / "shut").mkdir()
    (home / "shut" / "statusline.sh").write_bytes(wrapper.read_bytes())
    wrapper.unlink()
    make_link(str(home / "shut" / "statusline.sh"), wrapper)
    close(home / "shut")
    # the command itself stops earlier at such a link (a home that is not Pit Board's alone, nothing changed), so
    # the look is asked of the folder road's own steps: the plan, and the apply
    for label, step in (("plan", lambda: F.plan(str(b))), ("apply", lambda: F.apply(str(b)))):
        try:
            got = (0, "\n".join(step()))
        except F.Refused as e:
            got = (2, f"pitboard: setup --folder refused:\n{e}")
        refused(faults, f"the wrapper out of reach, {label}", got, "~/.pitboard/statusline.sh",
                'that is never taken for "no home yet"', "Permission denied")
    if rec_of(b).exists() or ls_of(b).read_bytes() != MINE_BYTES or len(calls(home)) != n or not os.path.islink(wrapper):
        faults.append("the wrapper out of reach: something was written or started")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


# ---------------------------------------------------------------- the git ignore file in the person's home

@NOT_ROOT
def test_G21_4_P23_a_git_ignore_file_that_could_not_be_seen_is_never_was_not_there(world, monkeypatch, win):
    """Its folder at mode 000; on Windows the file hidden (WinWorld.hide_file: the product looks at it by lstat),
    taken back when the install returns, where the stand-in opens the folder."""
    home, lane, close = world
    faults = []
    git = home / ".config" / "git"
    git.mkdir(parents=True)
    (git / "ignore").write_text("*.swp\n")
    a = lane("a", MINE)
    if win is None:
        close(git)
    else:
        win.hide_file(git / "ignore")
        after_install(monkeypatch, win.reopen)
    monkeypatch.setenv("P23_STAND_IN", "opens")  # the file can be seen again once Claude Code's install has run
    code, said = run("setup", "--folder", str(a), "--apply")
    monkeypatch.delenv("P23_STAND_IN")
    opened = os.stat(git).st_mode & 0o777 == 0o700 if win is None else os.path.lexists(git / "ignore")
    if code != 0 or not opened:
        faults.append(f"setup --folder --apply: exit {code}, or the stand-in did not open the folder: {said!r}")
    note = json.loads(rec_of(a).read_text()).get("git_ignore") if rec_of(a).exists() else "no record"
    if note != {"path": str(git / "ignore"), "was_there": None}:
        faults.append(f"the record does not keep that the file could not be seen (was_there null): {note!r}")
    if "is new since this setup began" in said:
        faults.append(f"setup says the file is new, of a file it could not see: {said!r}")
    for more in ((), ("--apply",)):
        code, text = run("uninstall", "--folder", str(a), *more)
        rows = [ln for ln in text.split("census:\n", 1)[-1].splitlines() if "~/.config/git/ignore" in ln]
        if code != 0 or len(rows) != 1 or "was not there before" in text or "was already there" in text \
                or "whether it was there before setup ran for this folder could not be seen then" not in rows[0] \
                or "never edits or removes it" not in rows[0]:
            faults.append(f"uninstall --folder {' '.join(more)}: the census does not say the third answer: "
                          f"exit {code}: {rows or text[-400:]!r}")
    if (git / "ignore").read_text() != "*.swp\n":
        faults.append("the git ignore file was changed")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)
