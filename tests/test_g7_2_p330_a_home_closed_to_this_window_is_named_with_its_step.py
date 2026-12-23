"""P330 (G7.2, issue 488): on Windows, a Pit Board home, or a part of it, that this window may not open is said as that,
with the one command that opens it again, by setup and by the status line.

Such a home was made from an elevated window by 0.1.5 (P329): its list lets in SYSTEM, administrators and its owner, and
the owner is the administrators' group. Where the whole home is closed, the status line's own files are closed with it
(seen 2026-12-18: "Access is denied."), so nothing of Pit Board's runs there; what still runs is the plugin's session
start, and it hands the same step on. Where only a part is closed (a file or folder an elevated window made later in a
home that is the person's), the wrapper runs and said "not read this time", which points to a later read that never works.

A folder of mode 000 stands in for the closed list on Linux and macOS; the last test makes a real list, on Windows."""
import io
import os
import subprocess
import sys

import pytest

from pitboard import setup as S, store, winline as W
from test_g18_1_p188_setup_minimal_on_windows import run, windows  # noqa: F401

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
BY_MODE = pytest.mark.skipif(IS_ROOT or os.name == "nt", reason="the part is closed by its mode here; Windows' own list "
                             "is the last test's")
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="a real access list is Windows' own")
INPUT = b'{"session_id":"abc-1","session_name":"api"}'


def step(home):
    return f'icacls "{home}" /reset /t /c'


@pytest.fixture
def shut():
    done = []

    def close(p):
        done.append((p, os.stat(p).st_mode & 0o777))
        os.chmod(p, 0)
    yield close
    for p, m in reversed(done):
        os.chmod(p, m)


@pytest.fixture
def pb(tmp_path, monkeypatch):
    home = tmp_path / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    store.ensure_home()
    (home / "pitboard").mkdir()
    (home / "pitboard" / "launch.py").write_text("import sys; sys.stdin.read(); sys.exit(3)\n")
    (home / "lanes.json").write_text("{}")
    return home


def redraw(pb):
    out = io.BytesIO()
    assert W.main(str(pb), "", stdin=io.BytesIO(INPUT), stdout=out, bash="", python=sys.executable) == 0
    return out.getvalue().decode("utf-8")


@BY_MODE
@pytest.mark.parametrize("part", ["lanes", "state", "pitboard", "pitboard/launch.py", "lanes.json"])
def test_G7_2_P330_the_status_line_names_a_closed_home_and_its_step(pb, shut, part):
    assert redraw(pb) == W.NOT_READ                              # a failure of another kind keeps its own words
    shut(pb / part)
    said = redraw(pb)
    assert W.NOT_READ not in said, said
    assert "closed to this window" in said and "Run as administrator" in said and said.endswith(step(pb)), said


@BY_MODE
def test_G7_2_P330_a_closed_lane_log_is_said_by_the_status_command_too(pb, shut, monkeypatch):
    monkeypatch.setattr(W, "on_windows", lambda: True, raising=False)
    monkeypatch.setenv("PITBOARD_LANE", "api")
    assert run("add", "--lane", "api", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    os.unlink(pb / "state" / "api.json")
    shut(pb / "lanes" / "api.jsonl")
    rc, out, _ = run("status", "--lane", "api")
    assert rc == 0 and out.rstrip("\n").endswith(step(pb)), out
    assert "closed to this window" in out


def test_G7_2_P330_a_file_another_program_holds_is_not_a_closed_home(tmp_path, monkeypatch):
    """Windows error 32 (another program holds the file) is a PermissionError as 5 (access denied) is; only 5 counts,
    and only when it is met twice: a file being replaced answers 5 for a moment."""
    met = []

    def held(e):
        def look(path):
            met.append(path)
            raise e
        return look
    e = PermissionError(13, "in use")
    e.winerror = 32
    assert W.refused("x", look=held(e), nt=True) is False
    e.winerror = 5
    assert W.refused("x", look=held(e), nt=True) is True and len(met) == 3
    assert W.refused("x", look=lambda p: None, nt=True) is False
    once = [e]
    assert W.refused("x", look=lambda p: (_ for _ in ()).throw(once.pop()) if once else None, nt=True) is False


@BY_MODE
@pytest.mark.parametrize("part", ["", "lanes"])
def test_G7_2_P330_setup_names_a_closed_home_and_its_step(windows, shut, part):
    _, pb = windows
    (pb / "lanes").mkdir(parents=True)
    shut(pb / part if part else pb)
    for args in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
        rc, out, err = run(*args)
        said = out + err
        assert rc == 6 and "Nothing changed." in said, said
        assert "Make that folder readable by this user" not in said
        assert "closed to this window" in " ".join(said.split()), said
        assert "Run as administrator" in " ".join(said.split()), said
        assert step(pb) in [ln.strip() for ln in said.split("\n")], said        # whole, alone on its line


@BY_MODE
def test_G7_2_P330_a_session_that_starts_on_a_closed_home_is_handed_the_step(pb, shut, monkeypatch):
    """The whole home closed: the status line's own files are closed too, so the session start is what can say it."""
    from pitboard import hooks, lane
    monkeypatch.setattr(W, "on_windows", lambda: True, raising=False)
    shut(pb)
    out = hooks._map_unread("session-start", lane.MapUnread("PermissionError", str(pb / "lanes.json")), "More.")
    text = out["hookSpecificOutput"]["additionalContext"]
    assert "closed to this window" in text and step(pb) in text and "More." in text, text


def test_G7_2_P330_the_wrapper_in_the_home_carries_the_words(tmp_path):
    """statusline.py imports nothing of Pit Board's: the check and its words are in its own text."""
    text = S.windows_wrapper_text("echo mine", str(tmp_path))
    assert "closed to this window" in text and "/reset /t /c" in text
    compile(text, "statusline.py", "exec")


@WINDOWS
def test_G7_2_P330_on_windows_a_real_closed_list_is_named_and_the_step_opens_it(pb):
    """The list an elevated window's mode 700 made (P329), without this account: closed. CI's runner is elevated, so
    the entry for administrators is left out here too; the owner may always put the list back. Its session may look
    into a folder past a list (the backup privilege), so a file is read."""
    f = pb / "pitboard" / "launch.py"
    assert redraw(pb) == W.NOT_READ
    # A file of an account whose entries are its own, not handed down, keeps them past /inheritance:r (seen on a Windows
    # 10 laptop, 2026-12-23): administrators, the owner's rights and this account are taken off by name.
    # The account by its own number: over ssh USERDOMAIN says WORKGROUP, and icacls knows no such account (Windows 11).
    whoami = os.path.join(os.environ["SystemRoot"], "System32", "whoami.exe")           # Git Bash has one of its own
    said = subprocess.run([whoami, "/user", "/fo", "csv", "/nh"], check=True, capture_output=True, text=True).stdout
    me = "*" + said.strip().rsplit(",", 1)[1].strip('"')
    assert me.startswith("*S-1-5-"), said
    subprocess.run(["icacls", str(f), "/inheritance:r", "/grant:r", "*S-1-5-18:F", "/remove:g", "*S-1-5-32-544",
                    "*S-1-3-4", me], check=True, capture_output=True)
    with pytest.raises(PermissionError):
        f.read_bytes()
    said = redraw(pb)
    assert said.endswith(step(pb)) and "closed to this window" in said, said
    r = subprocess.run(said[said.index("icacls "):], shell=True, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert redraw(pb) == W.NOT_READ
