"""P131 (G18.3): uninstall goes through every folder in the record of a home it found through a folder.

Seen 2026-11-26 in made homes, with a stand-in for Claude Code's own command: two folders were set up with
`pitboard setup --folder`, each with PITBOARD_HOME naming a second Pit Board home. Claude Code's own uninstall of the
plugin was then run in the second folder (or its row was taken out of Claude Code's plugin list by hand); that leaves
Pit Board's status line setting and Pit Board's record in the folder. `pitboard uninstall --apply`, run without the
variable, found the second home through the first folder, undid the first folder, removed the home whole, named the
second folder in no line and ended exit 0; a second run said "nothing of Pit Board is here". The second folder's
settings still named the wrapper of the home that was gone. With the variable set as at setup, both folders were undone.

The cause: uninstall went through the folders in Claude Code's plugin list and in the records of the default home and
of the home the variable names; the record of a home it met on the way was read, and the folders in it were not.
"""
import json
import os
import re
import shutil
import subprocess

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, claude_code_shell, shut, stand_in_claude, typed_in_the_shell
from pitboard import folder as F, leave as L
from test_g21_4_p23_the_uninstalls_reads import KEY, STAND_IN, calls, ls_of, rec_of, run
from told import step_line

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and searches any folder")
OWN, HAND = "Claude Code's own uninstall in the second folder", "the second folder's row taken out by hand"
NOTHING = re.compile(r"nothing of Pit Board is here in [^\n;]+; a home PITBOARD_HOME named is found only with that "
                     r"variable set\n")                               # P133: which home it looked at


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)


def made(tmp_path, monkeypatch, name, how=OWN, default_too=False, third=False):
    """A made home of its own, the stand-in for `claude` first on its PATH: two folders set up for a second Pit Board
    home, then the second folder taken off Claude Code's plugin list (third: a third folder, set up and taken off the
    same way). Left with the variable NOT set."""
    top = tmp_path / name
    home = top / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    (top / "bin").mkdir()
    claude = stand_in_claude(top / "bin", STAND_IN)        # claude.cmd on Windows
    monkeypatch.setenv("HOME", str(home))
    path = f"{top / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}"
    monkeypatch.setenv("PATH", path)
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "P23_STAND_IN"):
        monkeypatch.delenv(k, raising=False)
    a, b, other = home / "work" / "a", home / "work" / "b", home / "other-pb"
    a.mkdir(parents=True)
    b.mkdir()
    off = [b, home / "work" / "c"] if third else [b]
    if third:
        off[1].mkdir()
    if default_too:
        assert run("setup", "--minimal", "--apply")[0] == 0
    monkeypatch.setenv("PITBOARD_HOME", str(other))
    for d in [a] + off:
        assert run("setup", "--folder", str(d), "--apply")[0] == 0
    monkeypatch.delenv("PITBOARD_HOME")
    lp = home / ".claude" / "plugins" / "installed_plugins.json"
    for f in off:
        if how == OWN:
            r = subprocess.run([claude, "plugin", "uninstall", KEY, "--scope", "local"], cwd=f,
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
            assert r.returncode == 0, (r.returncode, r.stderr[-300:])
        else:
            d = json.loads(lp.read_text())
            d["plugins"][KEY] = [r for r in d["plugins"][KEY] if r.get("projectPath") != str(f)]
            lp.write_text(json.dumps(d))
    assert [r.get("projectPath") for r in json.loads(lp.read_text())["plugins"][KEY] if r["scope"] == "local"] == [str(a)]
    assert json.loads((other / L.SETUP_RECORD).read_text())["folders"] == [str(a)] + [str(f) for f in off]
    for f in off:
        assert left(f, other) == ["Pit Board's record", "a status line setting that names the home",
                                  "a PITBOARD_HOME entry that names the home"]
    return home, a, b, other, path


def names(text, other):
    """Whether a text names that home: Windows takes "/" and "\\" alike, and setup writes a setting with "/" (P217)."""
    return str(other) in str(text).replace("/", os.sep)


def left(folder, other):
    """What a folder still holds of its setup for that home."""
    out = ["Pit Board's record"] if rec_of(folder).exists() else []
    if ls_of(folder).exists():
        s = json.loads(ls_of(folder).read_text())
        if names((s.get("statusLine") or {}).get("command"), other):
            out.append("a status line setting that names the home")
        if (s.get("env") or {}).get("PITBOARD_HOME") == str(other):
            out.append("a PITBOARD_HOME entry that names the home")
    return out


def walk(label, home, folders, other):
    """The plan, the uninstall and a second run in one made home; the faults seen, each in a sentence."""
    faults = []
    before, n = {d: ls_of(d).read_bytes() for d in folders}, len(calls(home))
    code, text = run("uninstall")
    for d in folders:
        if not any(ln.startswith(f"  would go: Pit Board in {d} (") for ln in text.splitlines()):
            faults.append(f"{label}: the plan does not name {d.name}: {text!r}")
    assert code == 0 and "Nothing changed. Run again with --apply to do it." in text.splitlines(), (label, code, text)
    assert {d: ls_of(d).read_bytes() for d in folders} == before and all(rec_of(d).exists() for d in folders) \
        and other.exists() and len(calls(home)) == n, f"{label}: the plan changed something"

    code, text = run("uninstall", "--apply")
    lines = text.splitlines()
    if code != 0:
        faults.append(f"{label}: uninstall --apply ended exit {code}: {text!r}")
    for d in folders:
        if f"Pit Board is off in {d}." not in lines:
            faults.append(f"{label}: uninstall --apply does not say Pit Board is off in {d.name}")
        if not any(ln.startswith(f"  gone: {ls_of(d)}: Pit Board's settings (") for ln in lines):
            faults.append(f"{label}: the census does not say {d.name}'s settings went back")
        for what in left(d, other):
            faults.append(f"{label}: after uninstall --apply, folder {d.name} still holds {what}")
    if other.exists():
        faults.append(f"{label}: the second home is still there: {text!r}")
    elif any(names(ls_of(d).read_text().replace("\\\\", "\\"), other) for d in folders if ls_of(d).exists()):  # as JSON
        faults.append(f"{label}: the home is gone and a folder's settings still name it")

    code, text = run("uninstall", "--apply")
    if code != 0 or not NOTHING.fullmatch(text):
        faults.append(f"{label}: a second run: exit {code}, {text!r}")
    elif any(left(d, other) for d in folders):
        faults.append(f"{label}: a second run says 'nothing of Pit Board is here' while a folder is still set up")
    return faults


def test_G18_3_P131_the_folders_in_the_record_of_a_home_found_through_a_folder_are_gone_through(tmp_path, monkeypatch):
    faults = []
    for i, (how, default_too, third) in enumerate(((OWN, False, False), (HAND, False, False), (OWN, True, False),
                                                   (HAND, False, True))):
        label = how + (", the default home set up too" if default_too else "") + (", and a third folder's" if third else "")
        home, a, b, other, _ = made(tmp_path, monkeypatch, f"w{i}", how, default_too, third)
        folders = [a, b] + ([home / "work" / "c"] if third else [])
        faults += walk(label + ", uninstall without the variable", home, folders, other)
        if default_too and (home / ".pitboard").exists():
            faults.append(f"{label}: the default home is still there")

        # the control: the same world, the variable set at uninstall as it was at setup
        home, a, b, other, _ = made(tmp_path, monkeypatch, f"c{i}", how, default_too, third)
        folders = [a, b] + ([home / "work" / "c"] if third else [])
        monkeypatch.setenv("PITBOARD_HOME", str(other))
        got = walk(label + ", uninstall with the variable", home, folders, other)
        assert not got, "\n".join(got)

    # controls: a second folder that is no longer there is named, and the home stays for it (P403) until an empty one is
    # in its place; and one that was never in the record stays
    home, a, b, other, _ = made(tmp_path, monkeypatch, "gone")
    stranger = home / "work" / "c"
    (stranger / ".claude").mkdir(parents=True)
    ls_of(stranger).write_text('{"statusLine": {"type": "command", "command": "their-own"}}\n')
    shutil.rmtree(b)
    code, text = run("uninstall", "--apply")
    assert code == L.INCOMPLETE and f"Pit Board is off in {a}." in text.splitlines() and other.exists(), (code, text)
    assert "is not there" in text and str(stranger) not in text, text
    assert other.name in text.split("tell the person 2 of 2: ")[1], text     # the line to type names that home
    b.mkdir()
    with monkeypatch.context() as m:
        m.setenv("PITBOARD_HOME", str(other))
        code, text = run("uninstall", "--apply")
    assert code == 0, (code, text)
    assert not other.exists() and not left(a, other) and str(stranger) not in text
    assert ls_of(stranger).read_text() == '{"statusLine": {"type": "command", "command": "their-own"}}\n'
    code, text = run("uninstall", "--apply")
    assert code == 0 and NOTHING.fullmatch(text), text
    assert not faults, "\n".join(faults)


@NOT_ROOT
def test_G18_3_P131_a_folder_in_such_a_record_that_cannot_be_looked_at_keeps_the_home(tmp_path, monkeypatch):
    """The same world, the second folder's .claude closed (mode 000): whether it is set up there cannot be seen, so it
    is named, nothing in it is changed and the home stays, without the variable as with it. Opened, the printed step
    taken as printed, by a shell that has no PITBOARD_HOME, finishes."""
    faults = []
    whole = ["Pit Board's record", "a status line setting that names the home", "a PITBOARD_HOME entry that names the home"]
    for with_var in (False, True):
        label = "uninstall " + ("with" if with_var else "without") + " the variable"
        home, a, b, other, path = made(tmp_path, monkeypatch, f"closed{int(with_var)}")
        if with_var:
            monkeypatch.setenv("PITBOARD_HOME", str(other))
        opened = shut(b / ".claude")
        try:
            got = []
            for more in ((), ("--apply",)):
                code, text = run("uninstall", *more)
                said = f"{label}, {' '.join(more) or 'the plan'}"
                if code != L.INCOMPLETE:
                    got.append(f"{said}: exit {code}, wanted {L.INCOMPLETE}")
                if not any(ln.startswith(f"  kept: Pit Board in {b} (whether setup --folder set it up could not be "
                                         "seen: ") for ln in text.splitlines()):
                    got.append(f"{said}: the second folder is not named as not seen: {text!r}")
                if not other.exists() or not (other / L.SETUP_RECORD).exists():
                    got.append(f"{said}: the home, or its record, is gone")
        finally:
            opened()
        if left(b, other) != whole:
            got.append(f"{label}: something in the closed folder was changed: {left(b, other)}")
        line = step_line(text)                                  # the folder is open now: the step, as printed (P20:
        if line is None:                                        # in the numbered block printed last)
            got.append(f"{label}: the block printed last is not the one next step: {text[-400:]!r}")
        else:
            r = subprocess.run([claude_code_shell("sh"), "-c", typed_in_the_shell(line)],
                               env={"HOME": str(home), "PATH": path, "LANG": "C.UTF-8"},
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, cwd=str(home))
            if r.returncode != 0 or other.exists() or left(a, other) or left(b, other):
                got.append(f"{label}: the step, taken as printed ({line!r}), ended exit {r.returncode}; the "
                           f"home is there: {other.exists()}; the second folder holds {left(b, other)}: "
                           f"{(r.stdout + r.stderr)[-300:]!r}")
        if with_var:
            assert not got, "\n".join(got)                       # the control
        faults += got
    assert not faults, "\n".join(faults)
