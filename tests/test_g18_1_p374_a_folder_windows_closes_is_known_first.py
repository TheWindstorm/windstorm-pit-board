"""P374 (G18.1): on Windows, setup asks before its first write whether an access list closes a folder it will write in.

Seen 2026-12-23 on a Windows 11 laptop: with the .claude folder closed to new files by an access list, the plan said
nothing of it, and `setup --minimal --apply` wrote seven steps, then stopped at the settings file. os.access reads no
access list on Windows. Linux and macOS: P87's test.
"""
import io
import json
import os
import subprocess

import pytest

from claude_list import listed_for_the_account
from conftest import given_back
from pitboard import cli, setup

EVERYONE = "*S-1-1-0"


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(home / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    listed_for_the_account(home / ".claude")
    (home / ".claude" / "settings.json").write_text(json.dumps({"model": "x"}))
    return home


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def files(top):
    """Every name under the home, with a file's bytes and a folder's date: asking must leave no trace."""
    found = {}
    for d, dirs, names in os.walk(top):
        found[d] = os.stat(d).st_mtime_ns
        for n in names:
            with open(os.path.join(d, n), "rb") as f:
                found[os.path.join(d, n)] = f.read()
    return found


def deny(path, entry):
    given_back(str(path))                                      # opened again at the test's end, failed or not
    subprocess.run(["icacls", str(path), "/deny", f"{EVERYONE}:{entry}"], check=True, stdout=subprocess.DEVNULL)


def can_make(folder):
    p = os.path.join(folder, "made.tmp")
    try:
        open(p, "x").close()
    except PermissionError:
        return False
    os.remove(p)
    return True


@pytest.mark.skipif(os.name != "nt", reason="Windows' access lists; P87's test reads Linux and macOS")
@pytest.mark.parametrize("shut", ["denied there", "denied from above", "allowed"])
@pytest.mark.parametrize("which", ["settings", "home"])
def test_G18_1_P374_a_folder_closed_by_an_access_list_stops_setup_before_its_first_write(
        world, monkeypatch, which, shut):
    folder = world / ".claude"
    if which == "home":
        above = world / "above"
        folder = above / "pb"
        folder.mkdir(parents=True)
        monkeypatch.setenv("PITBOARD_HOME", str(folder))
    if shut == "denied there":
        deny(folder, "(WD,AD)")
    elif shut == "denied from above":
        deny(folder.parent, "(OI)(CI)(IO)(WD,AD)")
    before = files(world)
    assert can_make(folder) is (shut == "allowed"), "the world was not made"
    for d, was in list(before.items()):                        # the look above moved one folder's date
        if isinstance(was, int):
            before[d] = os.stat(d).st_mtime_ns
    faults = []
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
        code, out, err = run(*argv)
        if shut == "allowed":
            if code != 0 or "Not known" in out:
                faults.append(f"{argv}: exit {code}\n{out}\n{err}")
            continue
        short, err = "~" + str(folder)[len(str(world)):], " ".join(err.split())             # a line may be wrapped
        if code != 6 or out or "stopped before any write" not in err or "Nothing changed." not in err \
                or f"no write permission in {'its folder: ' if which == 'settings' else ''}{short}" not in err \
                or "Give yourself write permission there" not in err or "(mode" in err:
            faults.append(f"{argv}: exit {code}\n{out}\n{err}")
        if files(world) != before:
            faults.append(f"{argv}: the home changed: {sorted(set(files(world)) ^ set(before))}")
    assert not faults, "\n".join(faults)


def test_G18_1_P374_a_folder_the_system_gives_no_answer_about_is_said_and_is_no_yes(world, monkeypatch):
    real, folder = setup._can_write, str(world / ".claude")
    monkeypatch.setattr(setup, "_can_write", lambda p: None if p == folder else real(p))
    before = files(world)
    code, out, err = run("setup", "--minimal")
    said = f"Not known: whether setup can write in ~{os.sep}.claude; the system gave no answer."
    assert code == 0 and out.startswith(said) and out.count("Not known") == 1, (code, out, err)
    assert out.rstrip().endswith("Nothing changed. Run again with --apply to do it.") and files(world) == before
    code, out, err = run("setup", "--minimal", "--apply")      # it can be written, so nothing is left to say
    assert code == 0 and "Not known" not in out, (code, out, err)


@pytest.mark.skipif(os.name != "nt", reason="asks Windows itself")
def test_G18_1_P374_asking_windows_makes_nothing_and_a_missing_path_is_no_answer(tmp_path):
    from pitboard import winacl
    before = files(tmp_path)
    assert winacl.may_write(str(tmp_path)) is True and files(tmp_path) == before
    assert winacl.may_write(str(tmp_path / "not-there")) is None
