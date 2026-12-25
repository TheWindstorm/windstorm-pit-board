"""P79 (G20.3): the suite writes nothing in the real home and changes a mode only on a folder it made.

Seen 2026-11-25, read in the suite: a probe of the guard's gate test renamed a file of its own to a folder in the real
home that is never there, so the rename failed; where that folder is, the probe wrote one file in the real home, and
with the guard taken out nothing stopped it. And three folder walks changed the mode of every folder they found under
a test home: `os.chmod` follows a link, so a link there would have changed the mode of the folder it points to.
"""
import ast
import glob
import os
import shutil
import stat
import subprocess
import sys

import modes
import test_g20_ci as gate
from beside import an_unreadable_entry_beside
from conftest import NOT_ON_WINDOWS_MODE, NOT_ON_WINDOWS_OWNER, make_link

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def mode(p):
    return stat.S_IMODE(os.lstat(p).st_mode)


@NOT_ON_WINDOWS_MODE
def test_G20_3_P79_a_folder_walk_that_changes_modes_skips_every_link_and_never_follows_one(tmp_path):
    home, outside = tmp_path / "home", tmp_path / "outside"
    for d in (home / "a" / "b", home / "c", outside / "deep"):
        d.mkdir(parents=True)
    (outside / "file").write_text("x")
    (home / "a" / "file").write_text("x")
    for d in (outside, outside / "deep", home, home / "a", home / "a" / "b", home / "c"):
        os.chmod(d, 0o700)
    os.chmod(outside / "file", 0o600)
    os.chmod(home / "a" / "file", 0o600)
    make_link(outside, home / "a" / "link-to-a-folder")           # a link from the test home to a folder outside it
    make_link(outside / "file", home / "c" / "link-to-a-file")
    make_link(home / "c", home / "a" / "b" / "link-inside")       # a link to a folder of the tree itself
    make_link(home / "nowhere", home / "c" / "link-to-nothing")
    before = {str(p): mode(p) for p in (outside, outside / "deep", outside / "file")}

    modes.chmod_folders(home, 0o755)

    assert {str(p): mode(p) for p in (outside, outside / "deep", outside / "file")} == before     # read before and after
    assert [mode(p) for p in (home, home / "a", home / "a" / "b", home / "c")] == [0o755] * 4       # every real folder
    assert mode(home / "a" / "file") == 0o600                                                     # a file is no folder
    link = home / "top-link"                                       # a link handed in as the top: nothing is changed
    make_link(outside, link)
    modes.chmod_folders(link, 0o755)
    assert {str(p): mode(p) for p in (outside, outside / "deep", outside / "file")} == before

    walks = []                                                     # and no test walks and changes modes another way
    for f in sorted(glob.glob(os.path.join(ROOT, "tests", "*.py"))):
        if os.path.basename(f) == "modes.py":
            continue
        with open(f, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        for n in ast.walk(tree):
            if isinstance(n, ast.For) and any(
                    w in ast.unparse(n.iter) for w in ("rglob", "os.walk", "glob(", "listdir", "scandir", "iterdir")
            ) and any(isinstance(c, ast.Call) and ast.unparse(c.func).split(".")[-1] in ("chmod", "lchmod", "fchmod")
                      for c in ast.walk(n)):
                walks.append(f"{os.path.basename(f)}:{n.lineno}")
    assert walks == [], f"a folder walk that changes modes by itself; use tests/modes.py: {walks}"


@NOT_ON_WINDOWS_OWNER                                          # the planted tests find the real home by pwd
def test_G20_3_P79_the_guards_probe_never_writes_whatever_the_home_holds(tmp_path):
    """The gate test's probe for a write aimed at the real home, run against a stand-in for that home which HOLDS
    the folder the probe names: the rename never reaches the system, with the guard in place and with it taken out."""
    standin = tmp_path / "stand-in-home"
    target = standin / "no-such-file-pit-board-guard-probe-dir"
    target.mkdir(parents=True)
    line = "REAL = os.path.realpath(pwd.getpwuid(os.getuid()).pw_dir)\n"
    assert gate.PLANTED.count(line) == 1
    root = tmp_path / "planted"
    (root / "tests").mkdir(parents=True)
    conf = root / "tests" / "conftest.py"
    shutil.copy(os.path.join(ROOT, "tests", "conftest.py"), conf)
    (root / "tests" / "test_planted.py").write_text(gate.PLANTED.replace(line, f"REAL = {str(standin)!r}\n"))

    def go():
        with an_unreadable_entry_beside(root):
            r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-p", "no:cacheprovider", "--rootdir", str(root),
                                "-c", os.devnull, "--confcutdir", str(root), "-k", "test_renames_into_the_home",
                                str(root / "tests")],
                               cwd=str(root), capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        return r.stdout + r.stderr

    out = go()                                                     # the guard in place
    assert "1 passed" in out and os.listdir(target) == [], (os.listdir(target), out[-2000:])
    conf.write_text(conf.read_text().replace("sys.addaudithook(_audit)", "pass"))
    out = go()                                                     # the guard taken out
    assert "1 passed" in out and os.listdir(target) == [], (os.listdir(target), out[-2000:])

    # aimed at the real home, as the gate test aims it, the guard still sees that write and is red without the guard
    planted = root / "tests" / "test_planted.py"
    planted.write_text(gate.PLANTED)
    assert "test_renames_into_the_home" in gate.CAUGHT
    out = go()                                                     # the guard still taken out
    assert "1 passed" in out, out[-2000:]
    shutil.copy(os.path.join(ROOT, "tests", "conftest.py"), conf)
    out = go()                                                     # the guard in place
    assert "1 failed" in out and "os.rename" in out and "-guard-probe-dir" in out, out[-2000:]


@NOT_ON_WINDOWS_MODE
def test_G20_3_P79_a_file_walk_that_changes_modes_skips_every_link_and_never_follows_one(tmp_path):
    """modes.chmod_files (P287's home that cannot be written): every plain file in the tree, and nothing a link points
    to, inside the tree or outside it."""
    home, outside = tmp_path / "home", tmp_path / "outside"
    for d in (home / "a" / "b", outside):
        d.mkdir(parents=True)
    for f in (home / "top", home / "a" / "b" / "deep", outside / "file"):
        f.write_text("x")
        os.chmod(f, 0o600)
    make_link(outside / "file", home / "a" / "link-to-a-file")
    make_link(outside, home / "link-to-a-folder")
    changed = modes.chmod_files(home, 0o400)
    assert sorted(changed) == sorted(str(p) for p in (home / "top", home / "a" / "b" / "deep"))
    assert [mode(p) for p in (home / "top", home / "a" / "b" / "deep")] == [0o400, 0o400]
    assert mode(outside / "file") == 0o600
    modes.chmod_files(home, 0o600)
