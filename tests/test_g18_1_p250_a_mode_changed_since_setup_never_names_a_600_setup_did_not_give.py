"""P250 (G18.1, #398, the maintainer's ruling 2026-12-09, read while the Windows test laptop's sitting was read): where
the person's settings file has a mode other than the one it had before setup, uninstall leaves it and says so, and never
says setup gave it 600 where setup did not.

Since 0.1.5 (P26) setup writes an existing settings file at the mode it had, so the record's before_mode is also the
mode setup gave. Only setups of 0.1.3 and 0.1.4 wrote it 600, and only a record one of them wrote last shows that.
P347 (2026-12-22, the maintainer's ruling, stricter): there too the file is never left more open than it was found, so it
stays 600 and the census hands the line that gives it its earlier mode back.

On Windows os.chmod only sets or clears the read-only mark: os.stat reads 666 or 444, and a changed mode is the mark.
Seen 2026-12-09 on the Windows test laptop at dbd8aa4 (Python 3.14.2): with the settings file made read-only after
setup, os.replace onto it was refused (PermissionError, WinError 5), uninstall ended 11 with "could not be written
(PermissionError)", the file whole, a settings.json.<pid>.tmp of uninstall's left beside it, and no line saying the
file was read-only or how to clear that. There uninstall now says the file is read-only and hands the attrib line in
each shell's own form; a refusal with no mark set keeps its words. On Linux a read-only file does not stop the rename
(only the folder's mode counts), so it gets no such words."""
import io
import json
import os
import stat
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, PWSH
from pitboard import cli
from pitboard import leave as L

MINE = {"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}
POSIX_ONLY = pytest.mark.skipif(os.name == "nt", reason="on Windows a mode reads 666 or 444 only, and a changed mode "
                                "is the read-only mark: test_G18_1_P250_on_windows_a_read_only_settings_file_is_named_"
                                "and_its_line_clears_it")


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    st = home / ".claude" / "settings.json"
    st.write_text(json.dumps(MINE, indent=2) + "\n")
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    yield home, st
    if st.exists():
        os.chmod(st, 0o666 if os.name == "nt" else 0o644)    # a read-only file on Windows: pytest can clean it


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


def _set_up_then_another_key(home, st, before):
    """Setup over a file of mode `before`, then the person changes another key, so the file is not setup's bytes."""
    os.chmod(st, before)
    assert run("setup", "--minimal", "--apply")[0] == 0
    assert mode(st) == before                                    # P26: setup kept it; it gave no 600
    rec = json.loads((home / ".pitboard" / "setup-record.json").read_text())
    entry, = [e for e in rec["files"] if e.get("path") == str(st)]
    assert entry["before_mode"] == before
    d = json.loads(st.read_text())
    d["model"] = "y"
    st.write_text(json.dumps(d, indent=2) + "\n")
    os.chmod(st, before)


def _leftovers(st):
    return sorted(p.name for p in st.parent.iterdir() if p.name.endswith(".tmp"))


@POSIX_ONLY
def test_G18_1_P250_a_mode_changed_since_setup_never_names_a_600_setup_did_not_give(world):
    home, st = world
    _set_up_then_another_key(home, st, 0o664)
    os.chmod(st, 0o640)                                          # the person's own choice since
    code, out, err = run("uninstall", "--apply")
    flat = " ".join(out.split())
    assert "600 setup gave" not in flat and "setup gave it" not in flat, out
    assert "its mode (640) is not the 664 it had before setup: it was changed since setup, left as it is" in flat, \
        (out, err)
    assert code == 0, (out, err)
    assert mode(st) == 0o640 and json.loads(st.read_text()) == dict(MINE, model="y")


@POSIX_ONLY
def test_G18_1_P250_a_file_at_600_is_said_to_be_pit_boards_doing_only_where_a_0_1_3_or_0_1_4_record_shows_it(world):
    """A record a setup of 0.1.5 or later wrote last (here this one's) cannot show that Pit Board made the file 600:
    since 0.1.5 setup keeps the mode. The file stays 600 and the census says why."""
    home, st = world
    _set_up_then_another_key(home, st, 0o664)
    os.chmod(st, 0o600)
    code, out, err = run("uninstall", "--apply")
    flat = " ".join(out.split())
    assert code == 0, (out, err)
    assert mode(st) == 0o600 and json.loads(st.read_text()) == dict(MINE, model="y")
    assert ("its mode (600) is not the 664 it had before setup, and nothing shows that Pit Board made it 600: left as "
            "it is") in flat, out
    assert "back to 664" not in flat and "made it 600, and" not in flat and "chmod" not in flat, out


@POSIX_ONLY
def test_G18_1_P250_on_linux_and_macos_a_read_only_settings_file_does_not_stop_uninstall(world):
    """Only the folder's mode decides a rename here: a 444 file is put back like any other, at its own mode."""
    home, st = world
    _set_up_then_another_key(home, st, 0o664)
    os.chmod(st, 0o444)
    code, out, err = run("uninstall", "--apply")
    flat = " ".join(out.split())
    assert code == 0, (out, err)
    assert mode(st) == 0o444 and json.loads(st.read_text()) == dict(MINE, model="y")
    assert "read-only" not in flat and "attrib" not in flat, out


def test_G18_1_P250_a_refused_write_leaves_no_file_of_uninstalls_beside_the_settings_file(world, monkeypatch):
    """Every leg: the rename onto the settings file is refused (planted), the read-only mark is not set. The census
    keeps its words and names the error; no read-only words; the file whole; no temporary file left."""
    home, st = world
    before = 0o666 if os.name == "nt" else 0o664
    _set_up_then_another_key(home, st, before)
    bytes_before = st.read_bytes()
    real = os.replace

    def refused(src, dst, *a, **k):
        if os.path.abspath(str(dst)) == os.path.abspath(str(st)):
            raise PermissionError(13, "Permission denied (planted)", str(dst))
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, "replace", refused)
    code, out, err = run("uninstall", "--apply")
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE, (out, err)
    assert "status line setting in" in flat and "could not be written (PermissionError)" in flat, out
    assert "read-only" not in flat and "attrib" not in flat, out
    assert st.read_bytes() == bytes_before and mode(st) == before
    assert _leftovers(st) == [], out


def test_G18_1_P250_a_temporary_file_of_ours_that_cannot_be_taken_away_is_named_never_silent(world, monkeypatch):
    """The maintainer's ruling 2026-12-09: a cleanup that still fails is never silent. The rename onto the settings
    file is refused and so is every delete of the temporary file beside it, both tries (planted). The census names that
    file by its absolute path, with the error's name, as left by Pit Board, and the run does not say it left nothing."""
    home, st = world
    before = 0o666 if os.name == "nt" else 0o664
    _set_up_then_another_key(home, st, before)
    tmp = os.path.abspath(f"{st}.{os.getpid()}.tmp")
    real_replace, real_unlink = os.replace, os.unlink

    def refused(src, dst, *a, **k):
        if os.path.abspath(str(dst)) == os.path.abspath(str(st)):
            raise PermissionError(13, "Permission denied (planted)", str(dst))
        return real_replace(src, dst, *a, **k)

    def kept_on(p, *a, **k):
        if os.path.abspath(str(p)) == tmp and os.path.exists(tmp):
            raise PermissionError(13, "Permission denied (planted)", str(p))
        return real_unlink(p, *a, **k)

    monkeypatch.setattr(os, "replace", refused)
    monkeypatch.setattr(os, "unlink", kept_on)
    code, out, err = run("uninstall", "--apply")
    monkeypatch.undo()
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE, (out, err)
    assert os.path.exists(tmp), out
    assert (f"kept: {tmp} (Pit Board's own temporary file, a copy of what it was writing to the settings file beside "
            "it; its row above says how it stands; deleting it was refused (PermissionError), and it can be deleted)") \
        in flat, out
    rows = [r for r in out.split("\n") if r.startswith("  kept: ")]
    assert any("status line setting in" in r for r in rows[:[i for i, r in enumerate(rows) if tmp in r][0]]), out
    assert "delete it yourself" not in flat, out
    assert "nothing of Pit Board is here" not in flat, out
    assert L.LEFT_TMP == [], "a run's leftovers are said by that run once, never carried to the next"


def test_G18_1_P250_write_atomic_takes_its_own_temporary_file_away_when_the_rename_is_refused(tmp_path, monkeypatch):
    target = tmp_path / "settings.json"
    target.write_text("theirs\n")

    def refused(src, dst, *a, **k):
        raise PermissionError(13, "Permission denied (planted)", str(dst))

    monkeypatch.setattr(os, "replace", refused)
    with pytest.raises(PermissionError):
        L.write_atomic(str(target), "ours\n", 0o600)
    assert target.read_text() == "theirs\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["settings.json"]


def test_G18_1_P250_a_read_only_temporary_file_of_ours_is_taken_away_too(tmp_path, monkeypatch):
    """Seen on the Windows legs (CI run 48253581777): the temporary file is written at the file's own mode, 444, and
    Windows refuses to delete a file with the read-only mark, so it stayed. Windows' refusal stood in on every system:
    a delete is refused while the file's own write bit is off. Both deletes are ours: after a refused rename, and of a
    leftover of this process id before the write."""
    real_unlink = os.unlink

    def as_windows(p, *a, **k):
        if os.path.exists(p) and not os.stat(p).st_mode & stat.S_IWRITE:
            raise PermissionError(13, "Access is denied (planted)", str(p))
        return real_unlink(p, *a, **k)

    def refused(src, dst, *a, **k):
        raise PermissionError(13, "Access is denied (planted)", str(dst))

    target = tmp_path / "settings.json"
    target.write_text("theirs\n")
    leftover = tmp_path / f"settings.json.{os.getpid()}.tmp"
    leftover.write_text("an earlier run's\n")
    os.chmod(leftover, 0o444)
    monkeypatch.setattr(os, "unlink", as_windows)
    monkeypatch.setattr(os, "replace", refused)
    with pytest.raises(PermissionError):
        L.write_atomic(str(target), "ours\n", 0o444)
    assert target.read_text() == "theirs\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["settings.json"]


def test_G18_1_P250_a_folder_at_the_temporary_files_name_is_never_changed(tmp_path, monkeypatch):
    """Seen on the macOS legs (CI run 48260126738, P65's and P87's tests): a folder stands at the temporary file's name,
    and macOS refuses to delete a folder with PermissionError, as Windows does; the write bit was set on that folder
    and its mode went from 755 to 600. Only a plain file of that name has its write bit set; anything else (a folder,
    a link) is left exactly as it is and the refusal is raised. macOS's refusal stood in on every system."""
    real_unlink = os.unlink

    def as_macos(p, *a, **k):
        if os.path.isdir(p) and not os.path.islink(p):
            raise PermissionError(1, "Operation not permitted (planted)", str(p))
        return real_unlink(p, *a, **k)

    target = tmp_path / "settings.json"
    target.write_text("theirs\n")
    folder = tmp_path / f"settings.json.{os.getpid()}.tmp"
    folder.mkdir()
    os.chmod(folder, 0o755)
    was = mode(folder)
    monkeypatch.setattr(os, "unlink", as_macos)
    with pytest.raises(OSError):
        L.write_atomic(str(target), "ours\n", 0o600)
    assert mode(folder) == was and folder.is_dir() and target.read_text() == "theirs\n"


@pytest.mark.parametrize("unread", [FileNotFoundError, PermissionError], ids=["gone", "unreadable"])
def test_G18_1_P250_a_refused_delete_whose_name_cannot_be_read_changes_nothing(tmp_path, monkeypatch, unread):
    """Where the delete is refused and what stands at the name cannot be read (gone between the two calls, or a folder
    that cannot be read), the first refusal is raised, the same error, and nothing is changed: no write bit is set."""
    tmp = tmp_path / "settings.json.1.tmp"
    tmp.write_text("x")
    refused = PermissionError(1, "Operation not permitted (planted)", str(tmp))
    chmods = []

    def no_delete(p, *a, **k):
        raise refused

    def no_read(p, *a, **k):
        raise unread(2, "cannot be read (planted)", str(p))

    monkeypatch.setattr(os, "unlink", no_delete)
    monkeypatch.setattr(os, "lstat", no_read)
    monkeypatch.setattr(os, "chmod", lambda *a, **k: chmods.append(a))
    with pytest.raises(OSError) as e:
        L._unlink_ours(str(tmp))
    monkeypatch.undo()
    assert e.value is refused and chmods == []
    assert tmp.read_text() == "x"


def test_G18_1_P250_the_read_only_words_and_line_where_the_mark_is_set(tmp_path, monkeypatch):
    """Every system reads the words of the census row and the step it leaves for the numbered block where Windows'
    read-only mark is read as set (the mark stood in, each shell's form built as on Windows), and that a refusal with
    no mark leaves neither. P370: the row's step stands in the block, not under the row."""
    p = str(tmp_path / "a folder" / "settings.json")
    census = L.Census(True)
    assert not L.read_only_row(census, "the setting", p, PermissionError(13, "x")) and not census.rows and not census.clear
    monkeypatch.setattr(L, "read_only_mark", lambda path: path == p)
    assert L.read_only_row(census, "the setting", p, PermissionError(13, "x"))
    assert census.rows == [("kept", "the setting", "could not be written (PermissionError): the file is read-only; "
                            "its step is in the numbered block below")] and census.code == L.INCOMPLETE
    assert L.read_only_row(census, "the switch", p, L.ReadOnly(p)) and len(census.clear) == 1, "the step is said once"
    assert census.rows[1][2] == "cannot be written: the file is read-only; its step is in the numbered block below"
    (words, line), = census.clear
    assert "is read-only. Clear its read-only mark:" in words
    assert line.split("\n") == ["In PowerShell:", f"attrib -r '{p}'", "In Command Prompt or Git Bash:",
                                f'attrib -r "{p}"']


# ------------------------------------------------------------------ Windows itself (the Windows legs, the laptop)
@pytest.mark.skipif(sys.platform != "win32", reason="the read-only mark that stops a rename is Windows' own; every "
                    "system reads the words and the line above")
@pytest.mark.parametrize("shell", ["powershell", PWSH, "cmd", "bash"])
def test_G18_1_P250_on_windows_a_read_only_settings_file_is_named_and_its_line_clears_it(world, shell, tmp_path):
    from test_g18_3_p235_a_versions_entry_with_no_exe import _line_for, _shells, _typed
    # by where each is installed: the made world's PATH holds stand-ins only, where shutil.which finds no PowerShell
    # (CI run 48253581777)
    root = os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows"
    known = {"powershell": os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
             "pwsh": os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "PowerShell", "7", "pwsh.exe")}
    exe = known[shell] if shell in known and os.path.isfile(known[shell]) else _shells()[shell]
    assert exe, f"{shell} is not on this Windows"
    home, st = world
    _set_up_then_another_key(home, st, 0o666)
    os.chmod(st, 0o444)                                          # the read-only mark, as the person sets it
    bytes_before = st.read_bytes()
    code, out, err = run("uninstall", "--apply")
    flat = " ".join(out.split())
    assert code == L.INCOMPLETE, (out, err)
    assert "could not be written (PermissionError): the file is read-only" in flat, out
    assert st.read_bytes() == bytes_before and mode(st) == 0o444
    assert _leftovers(st) == [], out
    lines = out.split("\n")                                     # P370: the step stands in the block, first
    at = next(i for i, x in enumerate(lines) if x.startswith("tell the person 1 of "))
    at = next(i for i, x in enumerate(lines) if i > at and x.startswith("    ")) - 1      # its first line to type
    block = []
    for x in lines[at + 1:]:
        if not x.startswith("    "):
            break
        block.append(x[4:])
    line = _line_for(block, shell)
    assert line.startswith("attrib -r "), block
    env = dict(os.environ)
    system = os.path.join(os.environ.get("SystemRoot") or os.environ.get("SYSTEMROOT") or "C:\\Windows", "System32")
    env["PATH"] = system + os.pathsep + env["PATH"]               # a person's PATH holds Windows' own programs
    cwd = tmp_path / "typed-here"
    cwd.mkdir()
    typed = _typed(shell, exe, [line], env, str(cwd))
    assert mode(st) == 0o666, f"the line did not clear the mark\n{typed}"
    code, out, err = run("uninstall", "--apply")
    assert code == 0, (out, err)
    assert json.loads(st.read_text()) == dict(MINE, model="y") and _leftovers(st) == []
