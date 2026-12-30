"""P376 (G18.1): on Windows a settings file that is read-only and hidden. Its step clears both marks, and the last step
puts the hidden mark back; the system mark likewise. (c) A write in place of a hidden file keeps its marks. (d) The line
for Pit Board's own copy.

Seen 2026-12-23 on a Windows 10 laptop: `attrib -r` and the path, the line P370 prints, said "Not resetting hidden
file", ended 0 and changed nothing. `attrib -r -h` cleared both marks. A system file is refused in the same way unless
its system mark is named too.

On Windows the marks are the real ones, and each printed line is typed in PowerShell and in Git Bash. Elsewhere P370's
world stands in for Windows, and attrib is stood in with that: a hidden or a system file keeps every mark unless each
of these it has is named too. A move into place gives the file the marks of the new one: none."""
import os
import shlex
import stat
import subprocess
import sys

import pytest

from told import WITH_THE_LINE
from pitboard import leave as L
from test_g18_1_p370_a_read_only_settings_file_says_so_on_every_road import (  # noqa: F401
    _block, _flat, _marked, run, world)

ROOT = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows"
ATTRIB = os.path.join(ROOT, "System32", "attrib.exe")
ROADS = {"setup": ["setup", "--minimal", "--apply"], "setup's plan": ["setup", "--minimal"],
         "uninstall --apply": ["uninstall", "--apply"], "uninstall's plan": ["uninstall"]}


HIDDEN, SYSTEM, READ_ONLY = stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_SYSTEM, stat.FILE_ATTRIBUTE_READONLY
SAID = {HIDDEN: ("read-only and hidden", "both marks", "its hidden mark"),
        SYSTEM: ("read-only and a system file", "both marks", "its system mark"),
        HIDDEN | SYSTEM: ("read-only, hidden and a system file", "all three marks", "its hidden and system marks")}
NAMES = {HIDDEN: "hidden", SYSTEM: "system", HIDDEN | SYSTEM: "hidden and system"}


def _walk(st, road, marks, put, read, typed):
    """The road with the read-only mark and `marks` set, each printed step done in its order, the marks read before and
    after each."""
    own = st.read_bytes()
    if road.startswith("uninstall"):
        assert run("setup", "--minimal", "--apply")[0] == 0
    before = st.read_bytes()
    put(st, marks | READ_ONLY)
    assert _marked(st) and read(st) == marks, "the world was not made"
    code, said = run(*ROADS[road])
    assert code != 0 and st.read_bytes() == before and _marked(st) and read(st) == marks, said
    block = _block(said)
    typed(block[0][1])
    assert not _marked(st) and read(st) == 0, f"the printed line did not clear the marks\n{said}"
    are, clear, back = SAID[marks]
    assert f"is {are}." in block[0][0] and f"lear {clear}" in block[0][0], said
    code, after = run(*ROADS[road.split("'")[0] + (" --apply" if "uninstall's" in road else "")])
    assert code == 0, after
    assert f"put {back} back" in block[-1][0] and len(block) == (3 if "uninstall" in road else 2), said
    kept = st.read_bytes()
    typed(block[-1][1])
    assert read(st) == marks and not _marked(st) and st.read_bytes() == kept, said
    if road.startswith("uninstall"):
        assert kept == own


@pytest.mark.skipif(os.name == "nt", reason="attrib is stood in here; Windows' own is in the test below")
@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("link", [False, True], ids=["the file", "a link to it"])
@pytest.mark.parametrize("marks", NAMES, ids=NAMES.get)
def test_G18_1_P376_the_step_clears_both_marks_and_the_last_line_puts_the_hidden_one_back(
        world, monkeypatch, tmp_path, road, link, marks):  # noqa: F811
    home, st = world
    if link:
        st.rename(tmp_path / "kept.json")
        st.symlink_to(tmp_path / "kept.json")
    has, replace = {}, os.replace

    def moved(src, dst, *a, **k):
        replace(src, dst, *a, **k)
        has.pop(os.path.realpath(dst), None)
    monkeypatch.setattr(os, "replace", moved)

    def read(p):
        return has.get(os.path.realpath(p), 0)

    def put(p, to):
        has[os.path.realpath(p)] = to & ~READ_ONLY
        os.chmod(p, 0o444 if to & READ_ONLY else 0o600)
    monkeypatch.setattr(L, "file_marks", lambda p: read(p) | (READ_ONLY if _marked(p) else 0))

    def typed(lines):
        words = shlex.split(lines[-1])
        assert words[0] == "attrib" and os.path.isfile(words[-1]), lines
        p, flags = words[-1], words[1:-1]
        named = [f[1] for f in flags]
        if any(read(p) & m and x not in named for x, m in (("h", HIDDEN), ("s", SYSTEM))):
            return                         # "Not resetting hidden file" or "Not resetting system file", and it ends 0
        to = L.file_marks(p)
        for f in flags:
            m = {"r": READ_ONLY, "h": HIDDEN, "s": SYSTEM}[f[1]]
            to = to | m if f[0] == "+" else to & ~m
        put(p, to)
    _walk(st, road, marks, put, read, typed)


def test_G18_1_P376_a_file_that_is_not_hidden_has_p370s_words_and_no_last_step(world):  # noqa: F811
    home, st = world
    os.chmod(st, 0o444)
    code, said = run("setup", "--minimal")
    assert code != 0 and len(_block(said)) == 1 and "hidden" not in said and "-h" not in _flat(said).split(), said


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


@pytest.mark.parametrize("marks", [0, *NAMES], ids=["neither", *NAMES.values()])
def test_G18_1_P376_the_copys_own_line_clears_both_marks(tmp_path, monkeypatch, marks):
    """(d) P317's line for a read-only file of Pit Board's own copy of its command."""
    from pitboard import stablecopy as SC
    p = tmp_path / "launch.py"
    p.write_text("x")
    monkeypatch.setattr(L, "file_marks", lambda path: marks | READ_ONLY if path == str(p) else 0)
    said = SC._words(str(p), "0.1.8", "0.1.6", "mark", "PermissionError", True)
    line = said.split("\n")[-1]
    flags = ["-r"] + ["-h"] * bool(marks & HIDDEN) + ["-s"] * bool(marks & SYSTEM)        # what is set and nothing else
    assert line.split()[:1 + len(flags)] == ["attrib", *flags] and line.count(" -") == len(flags), said
    are, clear = SAID[marks][:2] if marks else ("read-only", "its read-only mark")
    assert f"as Windows marks it {are}. " in said, said
    assert f"ends it: clear {clear} {WITH_THE_LINE}, then" in said, said


def _set(path, marks):
    """The file's marks set by Windows' own call, as a program sets them: these and no other."""
    import ctypes
    from ctypes import wintypes
    call = ctypes.WinDLL("kernel32", use_last_error=True).SetFileAttributesW
    call.argtypes, call.restype = [wintypes.LPCWSTR, wintypes.DWORD], wintypes.BOOL
    assert call(str(path), marks or stat.FILE_ATTRIBUTE_NORMAL), ctypes.WinError(ctypes.get_last_error())


def _typist(shell, tmp_path):
    """What types a printed step into that shell of this Windows, attrib on its PATH; what the shell printed."""
    from test_g18_3_p235_a_versions_entry_with_no_exe import _line_for, _shells, _typed
    exe = (os.path.join(ROOT, "System32", "WindowsPowerShell", "v1.0", "powershell.exe") if shell == "powershell"
           else _shells()[shell])
    assert exe, f"{shell} is not on this Windows"
    env = dict(os.environ, PATH=os.path.join(ROOT, "System32") + os.pathsep + os.environ["PATH"])
    cwd = tmp_path / "typed-here"
    cwd.mkdir()
    return lambda lines: _typed(shell, exe, [_line_for(lines, shell)], env, str(cwd))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own attrib and its own marks")
@pytest.mark.parametrize("shell", ["powershell", "bash"])
@pytest.mark.parametrize("marks", [0, *NAMES], ids=["neither", *NAMES.values()])
def test_G18_1_P376_on_windows_the_line_clears_what_is_set_and_nothing_else(tmp_path, marks, shell):
    p, other = tmp_path / "settings.json", stat.FILE_ATTRIBUTE_ARCHIVE | stat.FILE_ATTRIBUTE_NOT_CONTENT_INDEXED
    p.write_text("{}")
    typed = _typist(shell, tmp_path)
    every = HIDDEN | SYSTEM | READ_ONLY | other

    def now():
        return os.stat(p).st_file_attributes & every
    try:
        _set(p, marks | READ_ONLY | other)
        assert now() == marks | READ_ONLY | other, "the world was not made"
        back = L.hide_steps(str(p), "setup done")
        said = typed(str(L.clear_line(str(p))).split("\n"))
        assert now() == other, (hex(now()), said)
        assert bool(back) is bool(marks), back
        if back:
            said = typed([ln.strip() for ln in back[0].split("\n")[1:]])
            assert now() == marks | other, (hex(now()), said)
    finally:
        _set(p, 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' own attrib and its own marks")
@pytest.mark.parametrize("shell", ["powershell", "bash"])
@pytest.mark.parametrize("marks", [HIDDEN, HIDDEN | SYSTEM], ids=NAMES.get)
@pytest.mark.parametrize("road", ROADS)
def test_G18_1_P376_on_windows_the_printed_lines_are_typed_and_the_marks_read(
        world, tmp_path, road, marks, shell):  # noqa: F811
    typed = _typist(shell, tmp_path)
    try:
        _walk(world[1], road, marks, _set, lambda p: os.stat(p).st_file_attributes & (HIDDEN | SYSTEM), typed)
    finally:
        _set(world[1], 0)
