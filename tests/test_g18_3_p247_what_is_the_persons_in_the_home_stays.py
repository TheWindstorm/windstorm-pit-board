"""P247 and P40 (G18.3): a home that holds more than Pit Board's own files, on every system. Where no copy of Pit Board
is left to run, the launcher names what is the person's and hands no line that deletes the folder; an uninstall, with
--delete-asks-and-log or without it, leaves the person's own files as they are.

P247's own test of this types its line in bash, so on Windows only the test laptop had seen it, and never with a note of
the person's, the lane map or the log in the home. Here Python runs the launcher, so the Windows legs hold it too."""
import json
import os
import subprocess
import sys

import pytest

from pitboard import leave as L
from test_g18_3_p247_one_line_finishes_where_claude_code_orphans_its_folder import REMOVED, _orphaned_world
from test_g18_3_p293_the_asks_delete_says_gone_only_when_read_back_as_gone import home_with, run_delete
from test_g18_3_uninstall import MINE_TEXT, Tty, run, world  # noqa: F401 - the fixture

NOTE = b"a note of the person's own\r\n"
PLANTS = ["lanes/l1-lane.jsonl", "lanes.json", "logs/pitboard.log", "notes.txt", "state/notes.txt"]
DELETES = ("rm -r", "rmdir", "rd /s", "remove-item", "you can delete the folder")          # each window's form


def files(folder):
    return {os.path.relpath(os.path.join(d, n), folder): open(os.path.join(d, n), "rb").read()
            for d, _, names in os.walk(folder) for n in names}


def launcher(home, v, *argv):
    env = {k: x for k, x in os.environ.items()
           if k not in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID")}
    env.update(HOME=str(home), USERPROFILE=str(home))
    r = subprocess.run([sys.executable, "-I", str(v / "pitboard" / "launch.py"), *argv], env=env, cwd=str(home),
                       capture_output=True, timeout=120)
    return r.returncode, " ".join((r.stdout + r.stderr).decode("utf-8", "replace").split())


@pytest.mark.parametrize("theirs", [[p] for p in PLANTS] + [PLANTS], ids=[*PLANTS, "all of them"])
def test_G18_3_P247_with_the_persons_own_in_the_home_it_is_named_and_no_delete_line_is_handed(tmp_path, theirs):
    home, v, pb, _ = _orphaned_world(tmp_path)
    code, said = launcher(home, v, "uninstall", "--apply")                 # the control: Pit Board's alone, a line
    assert code == 1 and any(d in said.lower() for d in DELETES), said
    for p in theirs:
        (pb / p).parent.mkdir(exist_ok=True)
        (pb / p).write_bytes(NOTE)
    before = files(home)
    for argv in (("uninstall",), ("uninstall", "--apply")):
        code, said = launcher(home, v, *argv)
        assert code == 1 and REMOVED not in said and "Pit Board is already off" not in said, said
        named = ", ".join(sorted({p.split("/")[0] for p in theirs}))
        assert f"with what is not Pit Board's own: {named}." in said, said
        assert not [d for d in DELETES if d in said.lower()], said
        assert files(home) == before


@pytest.mark.parametrize("flag", [[], [L.DELETE_FLAG]], ids=["--apply", "with the asks' delete"])
@pytest.mark.parametrize("theirs", ["notes.txt", "state/notes.txt"])
def test_G18_3_P40_an_uninstall_leaves_the_persons_note_and_names_it(world, theirs, flag):  # noqa: F811
    """With the note there the asks' delete deletes nothing (P40): the asks, their log and the lane map stay as well.
    An Enter and the count are given, as a person who goes on gives them."""
    home, pb, st = world
    (pb / "lanes.json").write_bytes(b"{}\n")
    (pb / theirs).parent.mkdir(exist_ok=True)
    (pb / theirs).write_bytes(NOTE)
    kept = {p: (pb / p).read_bytes() for p in (theirs, "lanes/api.jsonl", "lanes.json", "logs/pitboard.log")}
    code, out, err = run("--apply", *flag, stdin=Tty("\n2\n"), stdout=Tty())
    said = " ".join((out + err).split())
    assert code == 0 and st.read_text() == MINE_TEXT and not (pb / "bin").exists(), said      # it did run
    assert {p: (pb / p).read_bytes() if (pb / p).exists() else None for p in kept} == kept, said
    top = theirs.split("/")[0]
    rows = [ln for ln in out.splitlines() if ln.startswith("  kept: ") and theirs in ln.replace("\\", "/")]
    assert [r for r in rows if r.startswith("  kept: " + L._short(str(pb / top)) + " (")], said
    assert "gone: your asks" not in said, said


@pytest.mark.parametrize("theirs", ["notes.txt", "state/notes.txt"])
def test_G18_3_P40_a_note_made_after_the_count_was_typed_stops_the_delete_of_the_asks(tmp_path, theirs):
    home, _ = home_with(tmp_path)
    (home / theirs).parent.mkdir(exist_ok=True)
    (home / theirs).write_bytes(NOTE)
    before = files(home)
    _, rows = run_delete(home)
    assert files(home) == before, rows
    assert any("nothing deleted" in r and theirs in r.replace("\\", "/") for r in rows), rows
    assert not [r for r in rows if r.startswith("gone: ")], rows
    os.remove(home / theirs)                                            # the control: without the note they go
    if theirs != "notes.txt":
        os.rmdir((home / theirs).parent)
    _, rows = run_delete(home)
    assert not home.exists() and json.dumps(rows).count("gone: ") == 1, rows
