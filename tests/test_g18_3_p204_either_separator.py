"""P204 (G18.3): what the home's own read names as not Pit Board's is known as such by the uninstall's walk whatever
separator the system spells paths with. P40 too: a file of Pit Board's that carries its mark is known by its mark
whatever the separator.

Seen 2026-12-05 on CI's Windows runner (P121's own tests): the home's read (foreign) names each entry with a forward
slash, and the walk compared those names with paths the system spells, which on Windows are joined with a backslash.
So on Windows no entry of the person's inside Pit Board's folders was known as theirs: uninstall --apply removed the
person's empty folders there and named them nowhere, and the plan said what --apply did not do. The same compare
looked up Pit Board's marks, so its own launcher there was never known as its own.

The home here is made as 0.1.5 makes one on Windows, where setup is not built yet: by the hooks (lanes/, state/,
logs/) and the update check (update/), with Pit Board's marked launcher files put in by hand for P40's case. Each case
runs twice: as this system spells paths, and with leave's `os` spelling them as Windows does (a backslash between
names, either slash taken by every file call). On Windows the two are the same.
"""
import builtins
import io
import json
import ntpath
import os
import posixpath
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH, make_link
from pitboard import leave as L, store

MINE_TEXT = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}, indent=4) + "\n"
FOLDERS = ("state", "update", "update/generation-shown", "bin", "pitboard")
OWN = {"state": ("api.json", "1\n"), "update": ("pin", "1\n"), "update/generation-shown": ("0.1.5", "1\n"),
       "bin": ("pitboard", "#!/bin/sh\n# Windstorm Pit Board launcher\n"),
       "pitboard": ("launch.py", '"""Pit Board launcher: a copy kept in the home."""\n')}
PLANTS = ("an empty folder", "a link to an empty folder", "a link to a file", "a link to a folder with a file in it",
          "a folder that cannot be listed", "a folder that is read-only", "a folder with an empty folder in it")
SPELLINGS = ("as this system spells", "with a backslash")
CLOSED = []                                   # folders made unlistable or read-only, opened again after each test


@pytest.fixture(autouse=True)
def reopen():
    yield
    while CLOSED:
        p = CLOSED.pop()
        if os.path.isdir(p) and not os.path.islink(p):
            os.chmod(p, 0o700)


# ------------------------------------------------------------------ leave's os, spelled as on Windows

def _fs(p):
    """A path as a file call takes it: Windows takes either slash, so the backslash is read as one."""
    if isinstance(p, str):
        return p.replace("\\", "/") if os.sep == "/" else p
    if isinstance(p, (list, tuple)):
        return type(p)(_fs(x) for x in p)
    return p


def _taking_either(f):
    def call(*a, **k):
        return f(*[_fs(x) for x in a], **{n: _fs(v) for n, v in k.items()})
    return call


class _WinPath:
    """os.path as Windows spells: join and relpath give backslashes; every other call takes either slash."""
    sep, altsep = "\\", "/"

    def __getattr__(self, name):
        f = getattr(os.path, name)
        return _taking_either(f) if callable(f) else f

    @staticmethod
    def join(a, *p):
        return ntpath.join(a, *p)

    @staticmethod
    def relpath(p, start=os.curdir):
        return posixpath.relpath(_fs(p), _fs(start)).replace("/", "\\")

    @staticmethod
    def dirname(p):
        return ntpath.dirname(p)

    @staticmethod
    def basename(p):
        return ntpath.basename(p)

    @staticmethod
    def split(p):
        return ntpath.split(p)


class _WinOs:
    sep, altsep = "\\", "/"
    path = _WinPath()

    def __getattr__(self, name):
        f = getattr(os, name)
        return _taking_either(f) if callable(f) and not isinstance(f, type) else f


def spell(monkeypatch, spelling):
    if spelling == SPELLINGS[1] and os.sep == "/":
        monkeypatch.setattr(L, "os", _WinOs())
        monkeypatch.setattr(L, "open", _taking_either(builtins.open), raising=False)


# ------------------------------------------------------------------ the home and the person's entries

def world(root, monkeypatch):
    """A made HOME with Pit Board's home as the hooks and the update check make it, one lane log, and every folder of
    FOLDERS there with a file of Pit Board's own in it (the launcher files carry Pit Board's marks)."""
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))              # Windows: os.path.expanduser reads this, never HOME
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    pb = store.ensure_home()
    assert os.path.realpath(pb) == os.path.realpath(home / ".pitboard"), pb
    pb = home / ".pitboard"
    (pb / "lanes" / "api.jsonl").write_text(json.dumps({"type": "asked", "uid": "u1"}) + "\n")
    for sub, (name, text) in OWN.items():
        store.own_dir(str(pb / sub))
        (pb / sub / name).write_text(text)
    outside = root / "outside"
    (outside / "empty").mkdir(parents=True)
    (outside / "full").mkdir()
    (outside / "full" / "kept.txt").write_text("the person's words\n")
    (outside / "file.txt").write_text("the person's words\n")
    (outside / "closed").mkdir()
    os.chmod(outside / "closed", 0)
    CLOSED.append(str(outside / "closed"))
    return home, pb, outside


def plant(pb, outside, folder, what):
    p = pb / folder / "persons-own"
    if what == "an empty folder":
        p.mkdir()
    elif what == "a folder with an empty folder in it":
        (p / "empty inside").mkdir(parents=True)
    elif what in ("a folder that cannot be listed", "a folder that is read-only"):
        p.mkdir()
        os.chmod(p, 0 if "listed" in what else 0o500)          # on Windows each is read-only and still listed
        CLOSED.append(str(p))
    else:
        make_link(str(outside / {"a link to an empty folder": "empty", "a link to a file": "file.txt",
                                  "a link to a folder with a file in it": "full",
                                  "a link to a folder that cannot be listed": "closed"}[what]), str(p))
    return p


def run(*argv):
    out, err = io.StringIO(), io.StringIO()

    def no_claude(args, **kw):
        return subprocess.CompletedProcess(args, 0, "", "")
    code = L.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err, run=no_claude)
    return code, (out.getvalue() + err.getvalue()).replace("\\", "/")      # either slash read as one


def entry(p):
    if os.path.islink(p):
        return "link to " + os.readlink(p)
    return "folder" if os.path.isdir(p) else "file" if os.path.exists(p) else "nothing"


def tree(root):
    return sorted((os.path.relpath(os.path.join(d, n), root), entry(os.path.join(d, n)))
                  for d, dirs, files in os.walk(root) for n in dirs + files)


def census_rows(out):
    """The census lines about Pit Board's home: {what: "goes" or "kept"}, the plan's words and the apply's alike."""
    rows = {}
    for ln in out.splitlines():
        for lead, state in (("  would go: ", "goes"), ("  gone: ", "goes"), ("  kept: ", "kept")):
            if ln.startswith(lead) and "~/.pitboard" in ln:
                rows[ln[len(lead):].split(" (")[0]] = state
    return rows


def one_case(tmp_path, monkeypatch, spelling, folder, what):
    """The faults of one plant in one folder: the person's entry stays as it was, nothing outside changes, the plan
    is what --apply does, both end 0, and a kept line names the entry as the reason its folder stayed."""
    where = f"{what} in {folder}/, {spelling}"
    home, pb, outside = world(tmp_path, monkeypatch)
    mine = plant(pb, outside, folder, what)
    was, out_was = entry(mine), tree(outside)
    listed = entry(mine) == "folder" and "cannot" not in what and os.access(mine, os.R_OK | os.X_OK)
    inside = sorted(os.listdir(mine)) if listed else []
    faults = []
    with monkeypatch.context() as m:
        spell(m, spelling)
        try:
            code_plan, plan = run()
            if entry(mine) != was:
                faults.append(f"{where}: the plan changed it")
            code, done = run("--apply")
        except Exception as e:  # noqa: BLE001 - a fault of this case
            return [f"{where}: uninstall ended in {type(e).__name__}: {e}"]
    if entry(mine) != was:
        faults.append(f"{where}: --apply left {entry(mine)} where the person's {was} was")
    elif inside and sorted(os.listdir(mine)) != inside:
        faults.append(f"{where}: --apply took {inside} out of the person's folder")
    if tree(outside) != out_was:
        faults.append(f"{where}: something outside the home changed")
    said_plan, said = census_rows(plan), census_rows(done)
    if said_plan != said:
        faults.append(f"{where}: the plan is not what --apply did: {sorted(set(said_plan.items()) ^ set(said.items()))}")
    top = "~/.pitboard/" + folder.split("/")[0]
    if not [ln for ln in done.splitlines() if ln.startswith(f"  kept: {top} ") and f"{folder}/persons-own" in ln]:
        faults.append(f"{where}: no kept line names it as the reason {top} stayed")
    if code != 0 or code_plan != 0:
        faults.append(f"{where}: exit {code_plan} for the plan, {code} for --apply")
    return faults


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_G18_3_P204_the_persons_entries_are_known_whatever_separator_the_system_spells(tmp_path, monkeypatch,
                                                                                         spelling):
    faults = []
    for i, (folder, what) in enumerate((f, w) for f in FOLDERS for w in PLANTS if "read-only" not in w
                                       and "cannot be listed" not in w):
        faults += one_case(tmp_path / f"w{i}", monkeypatch, spelling, folder, what)
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("what", ("a folder that cannot be listed", "a folder that is read-only",
                                  "a link to a folder that cannot be listed"))
def test_G18_3_P204_a_folder_of_the_persons_that_is_read_only_or_cannot_be_listed_is_kept_by_the_plan_and_by_apply_alike(
        tmp_path, monkeypatch, spelling, what):
    faults = []
    for i, folder in enumerate(FOLDERS):
        faults += one_case(tmp_path / f"w{i}", monkeypatch, spelling, folder, what)
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_G18_3_P40_pit_boards_own_marked_file_in_a_folder_it_shares_with_the_person_goes_whatever_separator(
        tmp_path, monkeypatch, spelling):
    """P40: a file goes when it carries Pit Board's mark. In bin/ and pitboard/, beside an entry of the person's, Pit
    Board's own marked launcher file goes, the folder stays and is named as kept for the person's entry, and the plan
    says what --apply does. (The census names the folder, not each file in it.)"""
    faults = []
    for i, folder in enumerate(("bin", "pitboard")):
        home, pb, outside = world(tmp_path / f"w{i}", monkeypatch)
        mine = plant(pb, outside, folder, "an empty folder")
        own = pb / folder / OWN[folder][0]
        with monkeypatch.context() as m:
            spell(m, spelling)
            _, plan = run()
            code, done = run("--apply")
        what = f"~/.pitboard/{folder}/{OWN[folder][0]}"
        if census_rows(plan) != census_rows(done):
            faults.append(f"{folder}/, {spelling}: the plan is not what --apply did: "
                          f"{census_rows(plan)} / {census_rows(done)}")
        if census_rows(done).get(f"~/.pitboard/{folder}") != "kept":                # kept for the person's entry
            faults.append(f"{folder}/, {spelling}: the folder is not named as kept: {census_rows(done)}")
        if os.path.lexists(own):
            faults.append(f"{folder}/, {spelling}: Pit Board's own {what} is still there after --apply")
        if entry(mine) != "folder":
            faults.append(f"{folder}/, {spelling}: the person's folder is {entry(mine)} after --apply")
        if code != 0:
            faults.append(f"{folder}/, {spelling}: exit {code}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)
