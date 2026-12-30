"""P388 (G18.3): `pitboard uninstall --folder DIR --apply --delete-asks-and-log` changes nothing, says the true reason,
and its step takes Pit Board out of that folder alone.

Seen 2026-12-23 on Linux at a real terminal, at 0.1.6 and the code before this change: the line was refused with "runs
only at your own terminal, with --apply", and it was typed there with --apply; and the step it named, `pitboard
uninstall --apply`, takes the whole of Pit Board off. The refusal itself is right: the asks are not a folder's own."""
import io
import os
import subprocess
import sys

import pytest

import winform as W
from conftest import claude_code_shell, with_python
from pitboard import leave as L
from test_g18_1_p28_own_eyes import Tty, at_terminal, tree
from test_g21_4_p23_the_folder_installers_reads import run, world  # noqa: F401
from test_g21_p184_windows_lines_name_python import _nt
from test_g6_3_p20_one_block import block_faults
from told import told

DELETE = "--delete-asks-and-log"
LINES = {"--apply": ["--apply", DELETE], "a plan": [DELETE]}


def _faults(code, said, folder):
    items, line = told(said) or ([""], None)
    words = " ".join(items)
    long = max(map(len, (line or "").split("\n"))) > 90                  # a line to type stands whole, however long
    faults = ([] if code == L.USAGE else [f"exit {code}"]) + ([] if long else block_faults(said))
    if "at your own terminal" in said:
        faults.append("it says that the line runs at your own terminal, and it was typed there")
    if "for every folder" not in words or "changed nothing" not in words or "Nothing changed." not in said:
        faults.append(f"it does not say why the asks do not go with one folder: {items}")
    if not line or DELETE in line or not all(w in line for w in ("--folder", os.path.basename(folder), "--apply")):
        faults.append(f"the step is not that folder's own uninstall: {line!r}")
    return faults, line


@pytest.fixture(params=["my-lane", "my lane"])
def there(world, request):  # noqa: F811
    """A folder with Pit Board on in it, its name to be quoted or not, and an ask in the home."""
    home, lane, _ = world
    folder = lane(request.param)
    code, said = run("setup", "--folder", str(folder), "--apply")
    assert code == 0, said
    assert run("add", "--lane", "api", "--title", "Ship it?", "--suggested", "yes")[0] == 0
    return home, folder


def test_G18_3_P388_the_delete_flag_with_one_folder_says_why_not_and_names_that_folders_own_step(there):
    home, folder = there
    before, faults = tree(home), []                              # nothing of the home or the folder may change
    for name, more in LINES.items():
        for where, make in (("at a terminal", Tty), ("with no terminal", io.StringIO)):
            out, err = make(), make()
            code = L.main(["--folder", str(folder), *more], stdin=make("1\n"), stdout=out, stderr=err)
            said = out.getvalue() + err.getvalue()
            faults += [f"{name}, {where}: {f}" for f in _faults(code, said, str(folder))[0]]
    assert not faults, "\n".join(faults)
    assert tree(home) == before


@pytest.mark.skipif(os.name == "nt", reason="a pty is Unix only; the lines Windows reads are in the test below")
def test_G18_3_P388_at_a_real_terminal_the_step_run_as_printed_takes_out_that_folder_alone(there):
    home, folder = there
    before = tree(home)
    _, shown, code, asked = at_terminal(["uninstall", "--folder", str(folder), "--apply", DELETE], b"\n")
    said = "\n".join(shown)
    faults, line = _faults(code, said, str(folder))
    assert not faults and not asked and tree(home) == before, "\n".join(faults + [said])
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", line], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60, env=with_python(None))
    assert r.returncode == 0, (line, r.stdout, r.stderr)
    assert not (folder / ".claude" / "pitboard-folder.json").exists(), r.stdout               # that folder is done
    assert (home / ".pitboard" / "bin" / "pitboard").exists(), "the step took the whole of Pit Board off"
    assert "Ship it?" in run("list", "--lane", "api")[1]


def test_G18_3_P388_on_windows_the_step_is_each_shells_own_form(tmp_path, monkeypatch):
    """Windows stood in around the call only, as P171's own test does: Python by its full path, the folder whole."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    launch = tmp_path / ".pitboard" / "pitboard" / "launch.py"
    launch.parent.mkdir(parents=True)
    launch.write_text("# launch\n")
    folder, err = str(tmp_path / "work"), io.StringIO()
    with _nt(monkeypatch):
        assert L.main(["--folder", folder, "--apply", DELETE], stdin=Tty(""), stdout=Tty(), stderr=err) == L.USAGE
    line = (told(err.getvalue()) or ([""], None))[1]
    cmd = [sys.executable, "-I", str(launch), "uninstall", "--folder", folder, "--apply"]
    assert line == W.said([cmd]), err.getvalue()
