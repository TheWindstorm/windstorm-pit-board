"""P376 (G18.1): on Windows a settings file that is read-only and hidden. Its step clears both marks, and the last step
puts the hidden mark back. (c) A write in place of a hidden file keeps its marks. (d) The line for Pit Board's own copy.

Seen 2026-12-23 on a Windows 10 laptop: `attrib -r` and the path, the line P370 prints, said "Not resetting hidden
file", ended 0 and changed nothing. `attrib -r -h` cleared both marks.

On Windows the marks are the real ones, and each printed line is typed in PowerShell and in Git Bash. Elsewhere P370's
world stands in for Windows, and attrib is stood in with what was seen of it: a hidden file keeps every mark unless
its hidden mark is named too. A move into place gives the file the marks of the new one: none."""
import os
import shlex
import stat
import subprocess
import sys

import pytest

from pitboard import leave as L
from test_g18_1_p370_a_read_only_settings_file_says_so_on_every_road import (  # noqa: F401
    _block, _flat, _marked, run, world)

ROOT = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows"
ATTRIB = os.path.join(ROOT, "System32", "attrib.exe")
ROADS = {"setup": ["setup", "--minimal", "--apply"], "setup's plan": ["setup", "--minimal"],
         "uninstall --apply": ["uninstall", "--apply"], "uninstall's plan": ["uninstall"]}


def _walk(st, road, hidden, typed):
    """The road with both marks set, each printed step done in its order, the marks read before and after each."""
    own = st.read_bytes()
    if road.startswith("uninstall"):
        assert run("setup", "--minimal", "--apply")[0] == 0
    before = st.read_bytes()
    hidden(st, True)
    os.chmod(st, 0o444) if os.name != "nt" else subprocess.run([ATTRIB, "+r", "+h", str(st)], check=True)
    assert _marked(st) and hidden(st), "the world was not made"
    code, said = run(*ROADS[road])
    assert code != 0 and st.read_bytes() == before and _marked(st) and hidden(st), said
    block = _block(said)
    typed(block[0][1])
    assert not _marked(st) and not hidden(st), f"the printed line did not clear the marks\n{said}"
    assert "is read-only and hidden." in block[0][0] and "lear both marks" in block[0][0], said
    code, after = run(*ROADS[road.split("'")[0] + (" --apply" if "uninstall's" in road else "")])
    assert code == 0, after
    assert "put its hidden mark back" in block[-1][0] and len(block) == (3 if "uninstall" in road else 2), said
    kept = st.read_bytes()
    typed(block[-1][1])
    assert hidden(st) and not _marked(st) and st.read_bytes() == kept, said
    if road.startswith("uninstall"):
        assert kept == own


@pytest.mark.skipif(os.name == "nt", reason="attrib is stood in here; Windows' own is in the test below")
@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("link", [False, True], ids=["the file", "a link to it"])
def test_G18_1_P376_the_step_clears_both_marks_and_the_last_line_puts_the_hidden_one_back(
        world, monkeypatch, tmp_path, road, link):  # noqa: F811
    home, st = world
    if link:
        st.rename(tmp_path / "kept.json")
        st.symlink_to(tmp_path / "kept.json")
    hid, replace = set(), os.replace

    def moved(src, dst, *a, **k):
        replace(src, dst, *a, **k)
        hid.discard(os.path.realpath(dst))
    monkeypatch.setattr(os, "replace", moved)
    monkeypatch.setattr(L, "hidden_mark", lambda p: os.path.realpath(p) in hid, raising=False)

    def hidden(p, put=False):
        if put:
            hid.add(os.path.realpath(p))
        return os.path.realpath(p) in hid

    def typed(lines):
        words = shlex.split(lines[-1])
        assert words[0] == "attrib" and os.path.isfile(words[-1]), lines
        name, flags = os.path.realpath(words[-1]), words[1:-1]
        if name in hid and "-h" not in flags:
            return                                             # "Not resetting hidden file", and it ends 0
        for f in flags:
            {"-r": lambda: os.chmod(name, 0o600), "-h": lambda: hid.discard(name), "+h": lambda: hid.add(name)}[f]()
    _walk(st, road, hidden, typed)


def test_G18_1_P376_a_file_that_is_not_hidden_has_p370s_words_and_no_last_step(world):  # noqa: F811
    home, st = world
    os.chmod(st, 0o444)
    code, said = run("setup", "--minimal")
    assert code != 0 and len(_block(said)) == 1 and "hidden" not in said and "-h" not in _flat(said).split(), said


HIDDEN, SYSTEM = stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_SYSTEM


@pytest.fixture
def kept_marks(monkeypatch):
    """(set, read) of a file's hidden and system marks. On Windows by attrib and os.stat. Elsewhere stood in: a move
    into place gives the file the marks of the new one, as Windows does, and the two calls Pit Board makes are met."""
    if os.name == "nt":
        def put(path, marks):
            words = [w for w, m in (("+h", HIDDEN), ("+s", SYSTEM)) if marks & m] or ["-h", "-s"]
            subprocess.run([ATTRIB, *words, str(path)], check=True)
        return put, lambda path: os.stat(path).st_file_attributes & (HIDDEN | SYSTEM)
    has, replace = {}, os.replace

    def moved(src, dst, *a, **k):
        replace(src, dst, *a, **k)
        has[os.path.realpath(dst)] = has.pop(os.path.realpath(src), 0)
    monkeypatch.setattr(os, "replace", moved)
    monkeypatch.setattr(L, "file_marks", lambda p: has.get(os.path.realpath(p), 0), raising=False)
    monkeypatch.setattr(L, "_put_marks", lambda p, m: has.update({os.path.realpath(p): m}), raising=False)
    return (lambda path, marks: has.update({os.path.realpath(path): marks})), \
        lambda path: has.get(os.path.realpath(path), 0) & (HIDDEN | SYSTEM)


@pytest.mark.parametrize("marks", [HIDDEN, SYSTEM, HIDDEN | SYSTEM, 0], ids=["hidden", "system", "both", "none"])
def test_G18_1_P376_a_write_keeps_the_marks_of_a_hidden_settings_file(world, kept_marks, marks):  # noqa: F811
    """(c) Found in the code 2026-12-23: the new file took the old one's place with no mark, and nothing said so."""
    home, st = world
    put, read = kept_marks
    own = st.read_bytes()
    put(st, marks)
    try:
        assert read(st) == marks, "the world was not made"
        code, said = run("setup", "--minimal", "--apply")
        assert code == 0 and st.read_bytes() != own and read(st) == marks, (read(st), said)
        code, said = run("uninstall", "--apply")
        assert code == 0 and st.read_bytes() == own and read(st) == marks, (read(st), said)
        assert [n for n in os.listdir(st.parent) if n.endswith(".tmp")] == []
    finally:
        put(st, 0)


def test_G18_1_P376_a_mark_that_cannot_be_set_never_stops_the_write(tmp_path, monkeypatch):
    def no(*a):
        raise OSError(5, "Access is denied (planted)")
    p = tmp_path / "settings.json"
    p.write_text("before")
    monkeypatch.setattr(L, "file_marks", lambda path: HIDDEN, raising=False)
    monkeypatch.setattr(L, "_put_marks", no, raising=False)
    L.write_settings(str(p), "after")
    assert p.read_text() == "after" and os.listdir(tmp_path) == ["settings.json"]


@pytest.mark.parametrize("is_hidden", [True, False], ids=["hidden", "not hidden"])
def test_G18_1_P376_the_copys_own_line_clears_both_marks(tmp_path, monkeypatch, is_hidden):
    """(d) P317's line for a read-only file of Pit Board's own copy of its command."""
    from pitboard import stablecopy as SC
    p = tmp_path / "launch.py"
    p.write_text("x")
    monkeypatch.setattr(L, "hidden_mark", lambda path: is_hidden and path == str(p))
    said = SC._words(str(p), "0.1.8", "0.1.6", "mark", "PermissionError", True)
    line = said.split("\n")[-1]
    assert line.startswith("attrib -r -h " if is_hidden else "attrib -r ") and ("-h" in line.split()) is is_hidden, said
    assert f"as Windows marks it {'read-only and hidden' if is_hidden else 'read-only'}. " in said, said
    what = "both marks" if is_hidden else "its read-only mark"
    assert f"ends it: clear {what} with the line below, then" in said, said


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own attrib and its own marks")
@pytest.mark.parametrize("shell", ["powershell", "bash"])
@pytest.mark.parametrize("road", ROADS)
def test_G18_1_P376_on_windows_the_printed_lines_are_typed_and_the_marks_read(
        world, tmp_path, road, shell):  # noqa: F811
    from test_g18_3_p235_a_versions_entry_with_no_exe import _line_for, _shells, _typed
    exe = (os.path.join(ROOT, "System32", "WindowsPowerShell", "v1.0", "powershell.exe") if shell == "powershell"
           else _shells()[shell])
    assert exe, f"{shell} is not on this Windows"
    env = dict(os.environ, PATH=os.path.join(ROOT, "System32") + os.pathsep + os.environ["PATH"])
    cwd = tmp_path / "typed-here"
    cwd.mkdir()

    def hidden(p, put=False):                                  # attrib sets it, in _walk
        return bool(os.stat(p).st_file_attributes & stat.FILE_ATTRIBUTE_HIDDEN)
    try:
        _walk(world[1], road, hidden, lambda lines: _typed(shell, exe, [_line_for(lines, shell)], env, str(cwd)))
    finally:
        subprocess.run([ATTRIB, "-r", "-h", str(world[1])], check=False)
