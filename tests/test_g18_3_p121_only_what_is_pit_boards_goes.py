"""P121 (G18.3): in Pit Board's home, uninstall removes only what it can show to be Pit Board's. A folder or a link
that the home's own read names as not Pit Board's is never removed, empty or not: it is kept and named, and nothing
is asked of what a link points to. What the plan says stays is what `--apply` leaves, entry for entry.

Seen 2026-11-25 in made homes, with the code of the 0.1.3 release head: a person's empty folder, or a link to an
empty folder, inside one of Pit Board's folders was removed by `--apply` and named nowhere as gone; the kept line
said the folder around it was left because of exactly that entry; and in one folder the plan said "kept" where
`--apply` removed. Nothing behind a link was changed.
"""
import io
import json
import os
import subprocess

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, native, make_link
from pitboard import cli, leave as L

MINE_TEXT = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}, indent=4) + "\n"
FOLDERS = ("state", "update", "update/generation-shown", "bin", "pitboard")
CLOSED = []                                           # the folders made unlistable, opened again after each test


@pytest.fixture(autouse=True)
def reopen():
    yield
    while CLOSED:
        p = CLOSED.pop()
        if os.path.isdir(p) and not os.path.islink(p):
            os.chmod(p, 0o700)


PLANTS = ("an empty folder", "a link to an empty folder", "a link to a file", "a link to a folder with a file in it",
          "a link to a folder that cannot be listed", "a folder that cannot be listed", "a folder with an empty folder in it")


def world(root, monkeypatch):
    """A made HOME with Pit Board set up by `setup --minimal --apply`, one lane log, and every folder of FOLDERS
    there with something of Pit Board's own in it."""
    home = root / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(MINE_TEXT)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
    pb = home / ".pitboard"
    (pb / "lanes").mkdir(exist_ok=True)
    (pb / "lanes" / "api.jsonl").write_text(json.dumps({"type": "asked", "uid": "u1"}) + "\n")
    for sub, name in (("state", "api.json"), ("update", "pin"), ("update/generation-shown", "0.1.3")):
        (pb / sub).mkdir(mode=0o700, parents=True, exist_ok=True)
        (pb / sub / name).write_text("1\n")
    outside = root / "outside"
    (outside / "empty").mkdir(parents=True)
    (outside / "full").mkdir()
    (outside / "full" / "kept.txt").write_text("the person's words\n")
    (outside / "file.txt").write_text("the person's words\n")
    (outside / "closed").mkdir()                       # nothing is asked of what a link points to: this one cannot
    os.chmod(outside / "closed", 0)                    # be listed, and the outcome is the same
    CLOSED.append(str(outside / "closed"))
    return home, pb, outside


def plant(pb, outside, folder, what):
    p = pb / folder / "persons-own"
    if what == "an empty folder":
        p.mkdir()
    elif what == "a folder with an empty folder in it":
        (p / "empty inside").mkdir(parents=True)
    elif what == "a folder that cannot be listed":
        p.mkdir()
        os.chmod(p, 0)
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
    return code, out.getvalue() + err.getvalue()


def entry(p):
    """What is at `p` itself, never what a link points to."""
    if os.path.islink(p):
        return "link to " + os.readlink(p)
    return "folder" if os.path.isdir(p) else "file" if os.path.exists(p) else "nothing"


def tree(root):
    return sorted((os.path.relpath(os.path.join(d, n), root), entry(os.path.join(d, n)), os.lstat(os.path.join(d, n)).st_mode)
                  for d, dirs, files in os.walk(root) for n in dirs + files)


def census_rows(out):
    """The census lines about Pit Board's home: {what: "goes" or "kept"}, the plan's words and the apply's alike."""
    rows = {}
    for ln in out.splitlines():
        for lead, state in (("  would go: ", "goes"), ("  gone: ", "goes"), ("  kept: ", "kept")):
            if ln.startswith(lead) and native("~/.pitboard") in ln:
                rows[ln[len(lead):].split(" (")[0]] = state
    return rows


def test_G18_3_P121_a_folder_or_a_link_that_is_not_pit_boards_is_never_removed_and_the_plan_is_what_apply_does(
        tmp_path, monkeypatch):
    faults = []
    for i, (folder, what) in enumerate((f, w) for f in FOLDERS for w in PLANTS):
        where = f"{what} in {folder}/"
        home, pb, outside = world(tmp_path / f"w{i}", monkeypatch)
        mine = plant(pb, outside, folder, what)
        was, out_was = entry(mine), tree(outside)
        inside = [] if entry(mine) != "folder" or "cannot" in what else sorted(os.listdir(mine))
        if f"{folder}/persons-own" not in [f.rstrip("/") for f in L.foreign(str(pb))]:
            faults.append(f"{where}: the home's own read does not name it as not Pit Board's")
        try:
            code_plan, plan = run()
            if entry(mine) != was:
                faults.append(f"{where}: the plan changed it")
            code, done = run("--apply")
        except Exception as e:  # noqa: BLE001 - a fault of this plant; the others are still tried
            faults.append(f"{where}: uninstall ended in {type(e).__name__}: {e}")
            continue
        if entry(mine) != was:
            faults.append(f"{where}: --apply left {entry(mine)} where the person's {was} was")
        elif inside and sorted(os.listdir(mine)) != inside:
            faults.append(f"{where}: --apply took {inside} out of the person's folder")
        if tree(outside) != out_was:
            faults.append(f"{where}: something outside the home changed")
        said_plan, said = census_rows(plan), census_rows(done)
        if said_plan != said:
            faults.append(f"{where}: the plan is not what --apply did: "
                          f"{sorted(set(said_plan.items()) ^ set(said.items()))}")
        for what_said, state in said.items():
            p = os.path.expanduser(what_said) if what_said.startswith(native("~/")) else None
            if p and state == "goes" and os.path.lexists(p):
                faults.append(f"{where}: the census says {what_said} is gone, and it is there")
            if p and state == "kept" and not os.path.lexists(p):
                faults.append(f"{where}: the census says {what_said} was kept, and it is not there")
        top = native("~/.pitboard/" + folder.split("/")[0])
        named = [ln for ln in done.splitlines() if ln.startswith(f"  kept: {top} ") and f"{folder}/persons-own".replace("/", os.sep) in ln]
        if not named:
            faults.append(f"{where}: no kept line names it as the reason {top} stayed")
        if code != 0 or code_plan != 0:
            faults.append(f"{where}: exit {code_plan} for the plan, {code} for --apply")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G18_3_P121_a_folder_that_holds_only_the_persons_link_is_kept_by_the_plan_and_by_apply_alike(tmp_path, monkeypatch):
    """The case seen: the plan said the folder is kept, and `--apply` removed the link in it first and then the
    folder and the one around it."""
    home, pb, outside = world(tmp_path, monkeypatch)
    os.remove(pb / "update" / "generation-shown" / "0.1.3")
    mine = plant(pb, outside, "update/generation-shown", "a link to an empty folder")
    was = entry(mine)
    _, plan = run()
    _, done = run("--apply")
    assert census_rows(plan) == census_rows(done), (plan, done)
    assert census_rows(done).get(native("~/.pitboard/update")) == "kept" and entry(mine) == was, done
    assert os.path.isdir(outside / "empty")


def test_G18_3_P121_the_persons_entries_in_every_one_of_pit_boards_folders_at_once_all_stay(tmp_path, monkeypatch):
    """Seen 2026-11-25 on the first cure of this row: with the person's empty folder in two of Pit Board's folders
    at once, the one in the first folder stayed and the one in the second was removed, and its folder with it (the
    walk forgot the home's read after the first folder it kept)."""
    home, pb, outside = world(tmp_path, monkeypatch)
    mine = {(f, w): None for f in FOLDERS for w in ("an empty folder", "a link to an empty folder")}
    for folder, what in mine:
        p = pb / folder / ("persons-" + what.replace(" ", "-"))
        if what == "an empty folder":
            p.mkdir()
        else:
            make_link(str(outside / "empty"), str(p))
        mine[(folder, what)] = (p, entry(p))
    before_outside = tree(outside)
    _, plan = run()
    code, done = run("--apply")
    faults = [f"{what} of the person's in {folder}/ is {entry(p)} after --apply, not {was}"
              for (folder, what), (p, was) in mine.items() if entry(p) != was]
    if census_rows(plan) != census_rows(done):
        faults.append(f"the plan and --apply name different outcomes: {census_rows(plan)} / {census_rows(done)}")
    for top in ("state", "update", "bin", "pitboard"):
        if census_rows(done).get(native(f"~/.pitboard/{top}")) != "kept":
            faults.append(f"{top}/ holds the person's entries and is not named as kept: {census_rows(done)}")
    if tree(outside) != before_outside:
        faults.append("something behind a link was changed")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)
