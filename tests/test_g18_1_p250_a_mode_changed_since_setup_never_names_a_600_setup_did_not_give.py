"""P250 (G18.1, #398, the maintainer's ruling 2026-12-09, read while the Windows test laptop's sitting was read): where
the person's settings file has a mode other than the one it had before setup, uninstall leaves it and says so, and never
says setup gave it 600 where setup did not.

Since 0.1.5 (P26) setup writes an existing settings file at the mode it had, so the record's before_mode is also the
mode setup gave. Only setups of 0.1.3 and 0.1.4 wrote it 600, and only a record one of them wrote last shows that: a
file at 600 is put back to its earlier mode there, and nowhere else.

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

from conftest import NO_CLAUDE_PATH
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
def test_G18_1_P250_a_file_at_600_is_put_back_only_where_a_0_1_3_or_0_1_4_record_shows_pit_board_made_it(world):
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
    assert "back to 664" not in flat, out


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


def test_G18_1_P250_the_read_only_words_and_line_where_the_mark_is_set(tmp_path):
    """Every system reads the words and the line the census gives where Windows' read-only mark is read as set (the
    mark stood in, each shell's form built as on Windows), and that a refusal with no mark keeps today's words."""
    p = str(tmp_path / "a folder" / "settings.json")
    said = L.refused_why(p, PermissionError(13, "x"), mark=True)
    head, *lines = said.split("\n")
    assert head == ("could not be written (PermissionError): the file is read-only. Clear its read-only mark with the "
                    "line below, then run the same uninstall again"), said
    assert lines == ["In PowerShell:", f"attrib -r '{p}'", "In Command Prompt or Git Bash:", f'attrib -r "{p}"'], said
    assert L.refused_why(p, PermissionError(13, "x"), mark=False) == "could not be written (PermissionError)"


# ------------------------------------------------------------------ Windows itself (the Windows legs, the laptop)
@pytest.mark.skipif(sys.platform != "win32", reason="the read-only mark that stops a rename is Windows' own; every "
                    "system reads the words and the line above")
@pytest.mark.parametrize("shell", ["powershell", "pwsh", "cmd", "bash"])
def test_G18_1_P250_on_windows_a_read_only_settings_file_is_named_and_its_line_clears_it(world, shell, tmp_path):
    from test_g18_3_p235_a_versions_entry_with_no_exe import _line_for, _shells, _typed
    exe = _shells()[shell]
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
    lines = out.split("\n")
    at = next(i for i, x in enumerate(lines) if "the file is read-only" in x)
    block = []
    for x in lines[at + 1:]:
        if not x.startswith("      "):
            break
        block.append(x[6:])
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
