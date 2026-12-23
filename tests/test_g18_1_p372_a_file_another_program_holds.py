"""P372 (G18.1, Windows): a file another program has open gets a step that can work.

Seen 2026-12-23 on a Windows 10 laptop of ours: with settings.json, or Pit Board's own statusline.py, held open by
another program, setup said "Give yourself read permission on that file". The person had it; the program was in the way.
Windows' refusal reaches Python as one and the same error in both cases, so there the step names both causes. On Linux
and macOS an open file stops no read, and the step stays as it was."""
import io
import json
import os
import sys

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, unreadable
from pitboard import cli, leave as L, setup as S

CLOSE = "Close any program that has that file open, or "
needs_modes = pytest.mark.skipif(os.name != "nt" and os.geteuid() == 0, reason="root reads every file")


@pytest.fixture
def user(tmp_path, monkeypatch):
    (tmp_path / ".claude").mkdir()
    listed_for_the_account(tmp_path / ".claude")
    (tmp_path / ".claude" / "settings.json").write_text('{"model": "x"}')
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(tmp_path))
    for k in ("PITBOARD_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    return tmp_path


def run(*argv):
    out = io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=out), " ".join(out.getvalue().split())


@needs_modes
@pytest.mark.parametrize("system", ["win32", "linux", "darwin"])
def test_G18_1_P372_the_step_names_the_other_program_on_windows_only(user, monkeypatch, system):
    if os.name == "nt" and system != "win32":
        pytest.skip("the other systems' words are read there")
    own = user / "statusline.py"
    own.write_text("x")
    for p in (own, user / ".claude" / "settings.json"):
        unreadable(p)
    monkeypatch.setattr(S, "python_on_path", lambda: ("yes", "python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    monkeypatch.setattr(sys, "platform", system)
    close = CLOSE if system == "win32" else ""
    want = {True: close + "give yourself read permission on that file, then run setup once more.",
            False: "Give yourself read permission on that file, then run setup once more."}[system == "win32"]
    with pytest.raises(S.Stop) as e:
        S._file_item("status line wrapper", str(own), b"y", 0o755)
    assert e.value.tell[0].endswith(". " + want), e.value.tell
    with pytest.raises(S.Stop) as e:
        S.plan_minimal(home=str(user / ".pitboard"))
    assert e.value.tell[0].endswith(". " + want), e.value.tell
    step = L.wrapper_stop(str(own), L.Unread("it could not be read"))[1]
    assert step == ((CLOSE + "let" if system == "win32" else "Let") + " your account read that file; if you cannot, "
                    "move it out of Pit Board's home (do not delete it)")


@pytest.mark.skipif(os.name != "nt", reason="a file held open stops a read on Windows only")
@pytest.mark.parametrize("which", ["the settings file", "the wrapper"])
def test_G18_1_P372_on_windows_the_step_is_done_and_setup_then_ends_0(user, which):
    """The file is really held, by a handle that shares nothing. The step's first half is then done: it is let go."""
    import ctypes
    from ctypes import wintypes
    st, own = user / ".claude" / "settings.json", user / ".pitboard" / "statusline.py"
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0, said
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                              wintypes.DWORD, wintypes.HANDLE)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    held = k.CreateFileW(str(st if which == "the settings file" else own), 0x80000000, 0, None, 3, 0, None)
    assert held != wintypes.HANDLE(-1).value, ctypes.get_last_error()
    try:
        got = [run("setup", "--minimal"), run("setup", "--minimal", "--apply")]
    finally:
        assert k.CloseHandle(held)
    for code, said in got:
        assert code == 6 and "Nothing changed." in said, said
        assert CLOSE + "give yourself read permission on that file, then run setup once more." in said, said
    code, said = run("setup", "--minimal", "--apply")
    assert code == 0, said
    assert json.loads(st.read_text())["model"] == "x"
