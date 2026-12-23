"""P370 (G18.1): on Windows a settings file with the read-only mark cannot be written, and every road says that: setup's
plan and its --apply, uninstall's plan and its --apply.

Read 2026-12-23 in what the Windows 10 laptop's whole run printed: uninstall --apply named the mark in its census, and
its numbered block then told the person to take Pit Board's wrapper out of the settings file by hand, which that file
refuses too, and which leaves their own status line out. Uninstall's plan ended 0 and said the setting would go. Setup
said "no write permission on the file" and "Give yourself write permission there", and the person had it.

On Windows the mark is the real one (os.chmod sets and clears it). Elsewhere Windows is stood in: a settings file at
444 reads as marked, and a rename onto it is refused, as Windows refuses it. On Linux and macOS themselves a read-only
file does not stop a rename: P250's test reads that nothing there names the mark."""
import errno
import io
import json
import os
import stat
import sys

import pytest

import modes
from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, make_link
from pitboard import cli
from pitboard import leave as L
from told import WITH_THE_LINE, told

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}


def _marked(path):
    return os.path.exists(path) and not os.stat(path).st_mode & stat.S_IWRITE


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    st.write_text(json.dumps(MINE, indent=2) + "\n")
    listed_for_the_account(home / ".claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    if os.name != "nt":                                          # Windows stood in
        real = os.replace

        def replace(src, dst, *a, **k):
            if _marked(dst):
                raise PermissionError(errno.EACCES, "Access is denied (planted)", str(dst))
            return real(src, dst, *a, **k)
        monkeypatch.setattr(os, "replace", replace)
        monkeypatch.setattr(L, "read_only_mark", lambda p: os.path.isfile(p) and _marked(p))
    yield home, st
    modes.chmod_files(st.parent, 0o666 if os.name == "nt" else 0o600)     # so that pytest can take the folder away


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def _flat(text):
    return " ".join(text.split())


def _block(text):
    """The numbered block, printed last: [(an item's words, the lines to type under it)]."""
    lines = text.rstrip("\n").split("\n")
    at = max(i for i, ln in enumerate(lines) if ln.startswith("tell the person 1 of "))
    items = []
    for ln in lines[at:]:
        if ln.startswith("tell the person "):
            items.append([ln.partition(": ")[2], []])
        elif ln.startswith("    "):
            items[-1][1].append(ln[4:])
        else:
            assert ln.startswith("  "), text
            items[-1][0] = (items[-1][0] + " " + ln.strip()).strip()
    return items


def _clears(lines, path):
    """The attrib line for that file and no other: one line where every shell takes it, else each shell's own form."""
    p = os.path.realpath(path) if os.path.islink(path) else str(path)
    if len(lines) != 1:
        assert lines[0] == "In PowerShell:" and lines[2] == "In Command Prompt or Git Bash:" and len(lines) == 4, lines
    typed = [ln for ln in lines if not ln.startswith("In ")]
    return all(ln.startswith("attrib -r ") and ln[len("attrib -r "):].strip("'\"") == p for ln in typed)


@pytest.mark.parametrize("apply", [[], ["--apply"]], ids=["the plan", "--apply"])
def test_G18_1_P370_setup_says_the_file_is_read_only_and_never_that_the_person_has_no_permission(world, apply):
    home, st = world
    os.chmod(st, 0o444)
    before = st.read_bytes()
    code, said = run("setup", "--minimal", *apply)
    assert code != 0 and "Nothing changed." in said, said
    assert "the file is read-only: " in said and "ermission" not in said, said
    (words, lines), = _block(said)
    assert f"is read-only. Clear its read-only mark {WITH_THE_LINE}, then run setup once more." in words, said
    assert _clears(lines, st), said
    assert st.read_bytes() == before and _marked(st) and not (home / ".pitboard").exists()


@pytest.mark.parametrize("apply", [[], ["--apply"]], ids=["the plan", "--apply"])
def test_G18_1_P370_uninstall_gives_the_step_for_the_read_only_file_and_then_itself_again(world, apply):
    home, st = world
    own = st.read_bytes()
    assert run("setup", "--minimal", "--apply")[0] == 0
    os.chmod(st, 0o444)
    before = st.read_bytes()
    code, said = run("uninstall", *apply)
    assert code == L.INCOMPLETE, said
    assert ("could not be written (PermissionError): the file is read-only; its step is in the numbered block below"
            if apply else "cannot be written: the file is read-only; its step is in the numbered block below") \
        in _flat(said), said
    assert "wrapper out" not in said and "own status line is back" not in said and "put back byte" not in said, said
    (words, lines), (then, again) = _block(said)
    assert words.endswith("is read-only. Clear its read-only mark:"), said
    assert _clears(lines, st), said
    assert then == "Then, with that done, run Pit Board's own uninstall --apply again:", said
    assert again and "uninstall" in again[-1] and "--apply" in again[-1], said
    assert st.read_bytes() == before and _marked(st) and (home / ".pitboard").is_dir()
    os.chmod(st, 0o666 if os.name == "nt" else 0o600)            # the step done; the shells type it below
    code, said = run("uninstall", "--apply")
    assert code == 0 and st.read_bytes() == own and not (home / ".pitboard").exists(), said


def test_G18_1_P370_a_link_to_a_read_only_file_names_that_file_on_every_road(world, tmp_path):
    home, st = world
    kept = tmp_path / "dotfiles"
    kept.mkdir()
    real = kept / "settings.json"
    st.rename(real)
    before = real.read_text()
    make_link(str(real), str(st))
    os.chmod(real, 0o444)
    for argv in (["setup", "--minimal"], ["setup", "--minimal", "--apply"]):
        code, said = run(*argv)
        (words, lines), = _block(said)
        assert code != 0 and f"is read-only. Clear its read-only mark {WITH_THE_LINE}" in words, said
        assert _clears(lines, st) and "ermission" not in said, said
    os.chmod(real, 0o600)
    assert run("setup", "--minimal", "--apply")[0] == 0
    os.chmod(real, 0o444)
    for argv in (["uninstall"], ["uninstall", "--apply"]):
        code, said = run(*argv)
        assert code == L.INCOMPLETE and "ermission" not in said, said
        assert _clears(_block(said)[0][1], st) and len(_block(said)) == 2, said
    os.chmod(real, 0o600)
    assert run("uninstall", "--apply")[0] == 0 and os.path.islink(st) and real.read_text() == before    # P144


def test_G18_1_P370_the_step_stands_first_on_every_road_that_ends_unfinished(world, monkeypatch):
    """Claude Code's own step, the line that names its program by its place, and a run something else stopped too: the
    read-only file's step is in the block on each, once, and first."""
    home, st = world
    assert run("setup", "--minimal", "--apply")[0] == 0
    h = str(home / ".pitboard")
    for steps, line, kept in (([("Run it yourself:", "x")], None, True), ([], "y", True), ([], None, False), ([], "y", False)):
        census = L.Census(True)
        census.clear, census.steps, census.claude_line = [("clear", "attrib")], steps, line
        census.held = [(h, "a status line setting still runs its wrapper; fix that file")] if kept else []
        _, tell, last = L.held_steps(census, [h], True)
        assert tell[0] == "clear\nattrib" and last and tell[-1].endswith(str(last)), tell
        assert not any("wrapper out" in t for t in tell), tell
    os.chmod(st, 0o444)
    real = L.settings_back

    def and_something_else(path, home, entry, census, *a, **k):  # a failure of its own in the same run: next_step's road
        census.failed = True
        return real(path, home, entry, census, *a, **k)
    monkeypatch.setattr(L, "settings_back", and_something_else)
    code, said = run("uninstall", "--apply")
    got = _block(said)
    assert code == L.INCOMPLETE and len(got) == 2 and _clears(got[0][1], st), said
    assert got[1][1] and "uninstall" in got[1][1][-1], said


@pytest.mark.skipif(sys.platform != "win32", reason="the mark on a folder, which Windows sets and does not heed")
def test_G18_1_P370_a_folder_with_the_mark_is_never_called_read_only(world):
    """Windows puts the mark on folders of its own accord and lets everything be written in them."""
    home, st = world
    os.chmod(st.parent, 0o444)
    assert os.stat(st.parent).st_file_attributes & stat.FILE_ATTRIBUTE_READONLY and not L.read_only_mark(str(st.parent))
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0 and "read-only" not in said, said
    code, said = run("uninstall", "--apply")
    assert code == 0 and "read-only" not in said, said
    os.chmod(st.parent, 0o777)


@pytest.mark.parametrize("left", ["a backup", "the record", "the wrapper", "none", "not known"])
def test_G18_1_P370_a_step_to_take_the_wrapper_out_says_where_the_persons_own_line_stands(world, left):
    """The person changed Pit Board's entry, so uninstall leaves it to them. The block says where their own status line
    from before setup stands, by its place, or that there was none; the line itself is never printed. Tried by hand
    2026-12-23: with the entry emptied, the uninstall after it ended 0 and named the backup, never what was in it."""
    home, st = world
    if left == "none":
        st.write_text('{"model": "x"}\n')
    assert run("setup", "--minimal", "--apply")[0] == 0
    record = home / ".pitboard" / "setup-record.json"
    baks = [p for p in st.parent.iterdir() if p.name.startswith("settings.json.bak-")]
    assert len(baks) == 1
    if left in ("the record", "the wrapper", "not known"):
        baks[0].unlink()
    if left in ("the wrapper", "not known"):
        record.unlink()
    wrapper = home / ".pitboard" / L.wrapper_name()
    if left == "not known":
        text = wrapper.read_text(encoding="utf-8").split("\n")
        wrapper.write_text("\n".join(L.MARK + "null" if ln.startswith(L.MARK) else ln for ln in text), encoding="utf-8")
    d = json.loads(st.read_text())
    d["statusLine"]["command"] = "env A=1 " + d["statusLine"]["command"]
    st.write_text(json.dumps(d))
    code, said = run("uninstall", "--apply")
    assert code == L.INCOMPLETE and "echo mine" not in said, said
    words, line = told(said)
    want = {"a backup": f"Your own status line from before setup is in {L._short(str(baks[0]))}.",
            "the record": f"Your own status line from before setup is in {L._short(str(record))}, which goes with Pit "
                          "Board: copy it out first.",
            "the wrapper": f"Your own status line from before setup is in {L._short(str(wrapper))}, which goes with Pit "
                           "Board: copy it out first.",
            "none": "You had no status line of your own before setup.",
            "not known": "Whether you had a status line of your own before setup could not be read."}[left]
    assert words == [f"{want} Take Pit Board's wrapper out of statusLine.command in "
                     f"{L._short(str(st))}, then run:"], said
    assert line and "uninstall" in line


@pytest.mark.skipif(sys.platform != "win32", reason="each shell of Windows types the printed line on Windows")
@pytest.mark.parametrize("shell", ["powershell", "bash"])
@pytest.mark.parametrize("road", ["setup", "uninstall", "uninstall --apply"])
def test_G18_1_P370_on_windows_the_printed_line_is_typed_and_the_same_command_again_ends_0(world, shell, road, tmp_path):
    from test_g18_3_p235_a_versions_entry_with_no_exe import _line_for, _shells, _typed
    root = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows"
    exe = (os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe") if shell == "powershell"
           else _shells()[shell])
    assert exe, f"{shell} is not on this Windows"
    home, st = world
    own = st.read_bytes()
    if road != "setup":
        assert run("setup", "--minimal", "--apply")[0] == 0
    os.chmod(st, 0o444)
    argv = ["setup", "--minimal", "--apply"] if road == "setup" else road.split()
    code, said = run(*argv)
    assert code != 0, said
    line = _line_for(_block(said)[0][1], shell)
    env = dict(os.environ, PATH=os.path.join(root, "System32") + os.pathsep + os.environ["PATH"])
    cwd = tmp_path / "typed-here"
    cwd.mkdir()
    typed = _typed(shell, exe, [line], env, str(cwd))
    assert not _marked(st), f"the line did not clear the mark\n{typed}"
    code, said = run(*argv)
    assert code == 0, said
    code, said = run("uninstall", "--apply")
    assert st.read_bytes() == own, said
