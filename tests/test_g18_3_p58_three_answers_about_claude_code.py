"""P58 (G18.3): the leave tells three answers apart about Claude Code. It runs; it is not on the PATH but is at one of
its own install places, named with the one line to run; it is not on the account, and then Pit Board's own files go by
its record as in a full leave, while Claude Code's own list entry and the plugin's code stay and are named with the
line for the day it comes back. A place that could not be read is never taken as "not here", and the asks and the
log stay in every one."""
import ast
import io
import json
import os
import subprocess
import sys

import pytest

import winform
from claude_list import CLAUDE, listed_for_the_account
from conftest import NO_CLAUDE_PATH, native, make_link
from scratch import scratch_env
from pitboard import cli, leave as L

NAME = "windstorm-pit-board@thewindstorm"
OWN_LINE = f"claude plugin uninstall {NAME} --scope user"
ASKS = "".join(json.dumps(e) + "\n" for e in ({"type": "asked", "uid": "u1"}, {"type": "asked", "uid": "u2"}))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = '#!/bin/sh\nexit 0\n'
WINDOWS = os.name == "nt"
# P241: on Windows a person's own token may look up a name in a folder it may not list (Bypass traverse checking is
# every account's by default), so the program's name is looked up there and its answer is true: such a world has no
# place that could not be read on Windows, and what Windows does instead is held by the twin test named here.
TWIN = "test_G18_3_P241_on_windows_a_folder_that_may_not_be_listed_still_answers_for_a_name_in_it"
LISTED_NOT = (f"on Windows a folder that may not be listed still answers for a name in it (Bypass traverse checking "
              f"is every account's), so this world has no place that could not be read there; held by {TWIN}")


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude" / "plugins").mkdir(parents=True)
    st = h / ".claude" / "settings.json"
    st.write_text('{"statusLine": {"type": "command", "command": "echo mine"}}\n')
    for k, v in {"HOME": str(h), "PATH": NO_CLAUDE_PATH}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.setattr(L, "_FOUND", {})
    listed_for_the_account(h / ".claude")             # P63 (c): Pit Board installed, as on the README's road
    o, e = io.StringIO(), io.StringIO()
    assert cli.main(["setup", "--minimal", "--apply"], stdout=o, stderr=e) == 0, e.getvalue()
    (h / ".pitboard" / "lanes").mkdir(exist_ok=True)
    (h / ".pitboard" / "lanes" / "api.jsonl").write_text(ASKS)
    (h / ".pitboard" / "logs").mkdir(exist_ok=True)
    (h / ".pitboard" / "logs" / "pitboard.log").write_text("a line\n")
    listed(h, {"scope": "user", "version": "0.1.4", "installPath": "/x"})
    return h


def listed(h, *rows):
    p = h / ".claude" / "plugins" / "installed_plugins.json"
    p.write_text(json.dumps({"version": 2, "plugins": {NAME: list(rows)} if rows else {}}))
    return p


def leave(*argv, run=None):
    o, e = io.StringIO(), io.StringIO()
    L._FOUND.clear()
    code = L.main(list(argv), stdin=io.StringIO(""), stdout=o, stderr=e, run=run)
    return code, o.getvalue()


def program(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(RUN)
    path.chmod(0o755)
    return path


def asks_kept(h):
    return ((h / ".pitboard" / "lanes" / "api.jsonl").read_text() == ASKS
            and (h / ".pitboard" / "logs" / "pitboard.log").read_text() == "a line\n")


def flat(text):
    return " ".join(text.split())


def holds_step(out, step):
    """The step's lines stand in the output one after another, each whole (set in by any padding)."""
    want, got = [x.strip() for x in step.split("\n")], [x.strip() for x in out.splitlines()]
    return any(got[i:i + len(want)] == want for i in range(len(got)))


def at_a_place(home, exe, scope="user", where=None):
    """P58's second answer for Claude Code at a place of its own, as this system shows it: (the sentence's words, the
    step to type). Linux and macOS: the place under ~, one line. Windows (P184, P216): the full path, no ~, and the
    step in each shell's own form, its commands built from the rulings' words (winform), never from the code."""
    # P247 (ruled 2026-12-09): one command, Pit Board's own, told which claude to run; no &&, no cd or pushd (the
    # uninstall runs that claude in the folder each install is for). The same for a versions entry with no .exe:
    # PowerShell starts the launcher, and the launcher starts the program by its full path.
    if not WINDOWS:
        shown = str(exe).replace(str(home), "~")
        return f"it is at {shown}", f"~/.pitboard/bin/pitboard uninstall --apply --claude {shown}"
    again = [sys.executable, "-I", str(home / ".pitboard" / "pitboard" / "launch.py"), "uninstall", "--apply"]
    return f"it is at {exe}", winform.said([again + ["--claude", str(exe)]])


def rows_of(text):
    return [r for r in text.splitlines() if r.startswith("  ")]


def test_G18_3_P58_with_claude_code_gone_the_leave_is_whole_and_what_is_claude_codes_stays_named(home):
    """Nothing of Claude Code on the account: the plan says what --apply does, Pit Board's own files go, the asks and the
    log stay, the plugin's row and code stay untouched and are named with the line for the day it comes back."""
    reg = home / ".claude" / "plugins" / "installed_plugins.json"
    cache = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / "0.1.4"
    (cache / "bin").mkdir(parents=True)
    before, calls = reg.read_bytes(), []

    def run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")
    code, plan = leave(run=run)
    assert code == 0, plan
    assert (home / ".pitboard" / "bin" / "pitboard").exists()                          # a plan changes nothing
    code, out = leave("--apply", run=run)
    assert code == 0, out
    assert calls == []                                                                 # nothing of Claude Code was run
    assert sorted(os.listdir(home / ".pitboard")) == ["lanes", "logs"]                 # Pit Board's own files went
    assert asks_kept(home), out
    assert reg.read_bytes() == before and (cache / "bin").is_dir()                     # Claude Code's: untouched
    assert json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]["command"] == "echo mine"
    for text in (plan, out):
        said = flat(text)
        assert f"kept: plugin {NAME} (user scope) (Claude Code was not found on this account" in said, said
        assert OWN_LINE in said and "comes back" in said and native("~/.claude/plugins") in said, said
        assert "run yourself" not in said and "would go: plugin" not in said and "gone: plugin" not in said, said
    assert [r for r in rows_of(out) if r.strip() == OWN_LINE], out                     # the line stands on its own
    assert not [r for r in rows_of(plan) + rows_of(out) if "not finished" in r]


@pytest.mark.parametrize("place", [".local/bin", ".claude/local", ".claude/local/node_modules/.bin", ".npm-global/bin",
                                   ".bun/bin", ".volta/bin", "Library/pnpm", ".local/share/pnpm", ".asdf/shims",
                                   ".nix-profile/bin", "n/bin",
                                   ".local/share/claude/versions", ".nvm/versions/node", "system"])
def test_G18_3_P58_at_an_install_place_the_path_and_the_one_line_are_named_and_nothing_of_pit_boards_goes(
        home, tmp_path, monkeypatch, place):
    if place == "system":
        at = tmp_path / "sys"
        monkeypatch.setattr(L, "SYSTEM_PLACES", (str(at),))
        exe = program(at / CLAUDE)
    elif place.endswith("versions"):
        exe = program(home / place / "2.1.333")
    elif place.endswith("node"):
        exe = program(home / place / "v22.0.0" / "bin" / CLAUDE)
    else:
        exe = program(home / place / CLAUDE)
    calls = []

    def run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")
    code, out = leave("--apply", run=run)
    assert code == L.INCOMPLETE, out
    assert calls == []                                                                 # never run by guess
    words, step = at_a_place(home, exe)
    said = flat(out)
    assert words in said, said
    assert holds_step(out, step), (step, out)                                          # the step to type, whole
    assert (home / ".pitboard" / "bin" / "pitboard").exists() and asks_kept(home)      # the copy the line runs is there
    assert "Claude Code was not found on this account" not in said


def lock(path):
    """A folder this account may not list. Linux and macOS: no mode bits. Windows (P241): a real deny entry on listing
    (RD) for this account; it is seen by a process with a person's ordinary token (as_a_person)."""
    path.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        r = subprocess.run(["icacls", str(path), "/deny", os.environ["USERNAME"] + ":(RD)"], capture_output=True,
                           text=True, stdin=subprocess.DEVNULL, timeout=60)
        assert r.returncode == 0, (r.stdout, r.stderr)
    else:
        path.chmod(0)
    return path


def unlock(path):
    """The lock taken off again, and that checked: the folder lists for a person's ordinary token."""
    if WINDOWS:
        r = subprocess.run(["icacls", str(path), "/remove:d", os.environ["USERNAME"]], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)
        assert r.returncode == 0, (r.stdout, r.stderr)
        assert as_a_person(LISTS_IT, str(path)).returncode == 0, "the deny is still on " + str(path)
    else:
        path.chmod(0o700)
        os.listdir(path)


# P241: an elevated Windows account (a CI runner's, an admin's over ssh) holds the backup and restore privileges, and
# with them a folder is listed whatever its deny entries say. A person's ordinary token does not hold them, so a world
# with a deny entry runs its code in a child that has removed both from its own token first.
PERSON = r"""
import ctypes, sys
from ctypes import wintypes as W
a, k = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
class LUID(ctypes.Structure): _fields_ = [("Low", W.DWORD), ("High", W.LONG)]
class LA(ctypes.Structure): _fields_ = [("Luid", LUID), ("Attr", W.DWORD)]
class TP(ctypes.Structure): _fields_ = [("Count", W.DWORD), ("P", LA * 1)]
k.GetCurrentProcess.restype = W.HANDLE
a.OpenProcessToken.argtypes = [W.HANDLE, W.DWORD, ctypes.POINTER(W.HANDLE)]
a.AdjustTokenPrivileges.argtypes = [W.HANDLE, W.BOOL, ctypes.c_void_p, W.DWORD, ctypes.c_void_p, ctypes.c_void_p]
h = W.HANDLE()
assert a.OpenProcessToken(k.GetCurrentProcess(), 0x0020 | 0x0008, ctypes.byref(h)), ctypes.get_last_error()
for name in ("SeBackupPrivilege", "SeRestorePrivilege"):
    l = LUID()
    assert a.LookupPrivilegeValueW(None, name, ctypes.byref(l)), ctypes.get_last_error()
    assert a.AdjustTokenPrivileges(h, False, ctypes.byref(TP(1, (LA * 1)(LA(l, 0x4)))), 0, None, None)
    assert ctypes.get_last_error() in (0, 1300), ctypes.get_last_error()     # 1300: it was not held at all
"""
LISTS_IT = "import os, sys\nos.listdir(sys.argv[1])\n"
LEAVES = ("import io, sys\n"
          f"sys.path.insert(0, {ROOT!r})\n"
          "from pitboard import leave\n"
          "leave.SYSTEM_PLACES = ()\n"
          "sys.exit(leave.main(['--apply'], stdin=io.StringIO('')))\n")


def as_a_person(code, *argv, env=None):
    """Python code run in a child whose token holds what a person's ordinary token holds (PERSON), on Windows only."""
    assert WINDOWS
    return subprocess.run([sys.executable, "-I", "-c", PERSON + code] + list(argv), capture_output=True, text=True,
                          encoding="utf-8", stdin=subprocess.DEVNULL, timeout=120, env=env)


def leave_as_a_person(home):
    r = as_a_person(LEAVES, env=scratch_env({"HOME": str(home), "USERPROFILE": str(home), "PATH": NO_CLAUDE_PATH}))
    return r.returncode, r.stdout + r.stderr


LISTS = ("a list of versions that cannot be read", "a list of nodes that cannot be read")
NAMED_IN = ("a folder that may not be entered: .local/bin", "a folder that may not be entered: .claude/local",
            "a folder that may not be entered: node_modules", "a folder that may not be entered: .npm-global")


UNREAD = {
    "a folder that may not be entered: .local/bin": lambda h: lock(h / ".local" / "bin"),
    "a folder that may not be entered: .claude/local": lambda h: lock(h / ".claude" / "local"),
    "a folder that may not be entered: node_modules": lambda h: lock(h / ".claude" / "local" / "node_modules" / ".bin"),
    "a folder that may not be entered: .npm-global": lambda h: lock(h / ".npm-global" / "bin"),
    "a list of versions that cannot be read": lambda h: lock(h / ".local" / "share" / "claude" / "versions"),
    "a list of nodes that cannot be read": lambda h: lock(h / ".nvm" / "versions" / "node"),
    "a link that leads nowhere": lambda h: link(h / ".local" / "bin" / CLAUDE, h / "nowhere"),
    "a versions folder that is a link that leads nowhere":
        lambda h: link(h / ".local" / "share" / "claude" / "versions", h / "nowhere"),
    # a name that is no program's name on this system: on Windows a bare claude (npm's script for another shell; a
    # file named claude.exe is a program there by its name), P243 from P241
    "a file that is not a program": lambda h: plain(h / ".local" / "bin" / "claude"),
    "a folder where the program is": lambda h: (h / ".local" / "bin" / CLAUDE).mkdir(parents=True),
    "a folder on the way that is a link that leads nowhere: .local/bin": lambda h: link(h / ".local" / "bin", h / "gone"),
    "a folder on the way that is a link that leads nowhere: .local": lambda h: link(h / ".local", h / "gone"),
    "a folder on the way that is a link through a file": lambda h: link(h / ".local", h / ".claude" / "settings.json" / "x"),
    "a tree that is a link that leads nowhere: .nvm": lambda h: link(h / ".nvm", h / "gone"),
    "a tree that is a link that leads nowhere: .local/share/claude":
        lambda h: link(h / ".local" / "share" / "claude", h / "gone"),
    "a link on the way that leads to itself": lambda h: link(h / ".npm-global", h / ".npm-global"),
    "a link that leads to itself": lambda h: link(h / ".local" / "bin" / CLAUDE, h / ".local" / "bin" / CLAUDE),
}


def link(path, to):
    path.parent.mkdir(parents=True, exist_ok=True)
    make_link(to, path)


def plain(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("notes\n")
    path.chmod(0o644)


def stays(home, out):
    said = flat(out)
    assert "Claude Code was not found on this account" not in said, said
    assert (home / ".pitboard" / "bin" / "pitboard").exists(), out                     # the way to run it again stays
    assert (home / ".pitboard" / "pitboard" / "leave.py").exists(), out
    assert asks_kept(home), out
    assert "put its claude command on the PATH" in said and "does not take Claude Code for gone" in said, said


# The worlds that plant a thing where the program would be name it as Claude Code's program is named on this system
# (claude_list.CLAUDE: claude.exe on Windows, where a bare claude at a place is not taken, P197).
@pytest.mark.parametrize("what", [pytest.param(w, marks=pytest.mark.skipif(WINDOWS, reason=LISTED_NOT))
                                  if w in NAMED_IN else w for w in sorted(UNREAD)])
def test_G18_3_P58_a_place_that_could_not_be_read_is_never_taken_as_not_here(home, what):
    made = UNREAD[what](home)
    try:
        if WINDOWS and what in LISTS:                          # the deny is seen only with a person's own token
            assert as_a_person(LISTS_IT, str(made)).returncode != 0, "the deny was not seen"
            code, out = leave_as_a_person(home)
        else:
            code, out = leave("--apply")
        assert code == L.INCOMPLETE, out
        stays(home, out)
    finally:
        if made is not None and what in NAMED_IN + LISTS:
            unlock(made)


@pytest.mark.parametrize("what", [
    pytest.param("a folder of the PATH that may not be entered", marks=pytest.mark.skipif(WINDOWS, reason=LISTED_NOT)),
    "a file on the PATH that is no program",
    pytest.param("a system place that may not be entered", marks=pytest.mark.skipif(WINDOWS, reason=LISTED_NOT)),
    "a folder of the PATH that leads nowhere", "a folder on the way to a folder of the PATH leads nowhere",
    pytest.param("a folder of the PATH through a link and back", marks=pytest.mark.skipif(
        WINDOWS, reason="Windows takes .. out of a path as text, so lnk\\..\\bin names the folder beside lnk, whatever "
                        "lnk leads to: Pit Board reads the folder Windows reads, and this world has no other there"))])
def test_G18_3_P58_a_place_outside_the_home_that_could_not_be_read_is_never_taken_as_not_here(
        home, tmp_path, monkeypatch, what):
    at = tmp_path / "at"
    at.mkdir()
    if what.startswith("a file"):
        plain(at / "claude")
    if what.startswith("a folder on the way"):
        at = tmp_path / "gone-link"
        make_link(tmp_path / "nowhere", at)
        monkeypatch.setenv("PATH", f"{at / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    elif what.endswith("leads nowhere"):
        at = tmp_path / "gone-link"
        make_link(tmp_path / "nowhere", at)
        monkeypatch.setenv("PATH", f"{at}{os.pathsep}{NO_CLAUDE_PATH}")
    elif what.endswith("and back"):                          # link/.. is the folder above what the link leads to,
        (tmp_path / "far" / "deep").mkdir(parents=True)       # not the folder the link stands in
        (tmp_path / "far" / "bin").mkdir()
        plain(tmp_path / "far" / "bin" / "claude")
        make_link(tmp_path / "far" / "deep", tmp_path / "lnk")
        monkeypatch.setenv("PATH", f"{tmp_path / 'lnk'}/../bin{os.pathsep}{NO_CLAUDE_PATH}")
    elif what.startswith("a system"):
        monkeypatch.setattr(L, "SYSTEM_PLACES", (str(at),))
    else:
        monkeypatch.setenv("PATH", f"{at}{os.pathsep}{NO_CLAUDE_PATH}")                # which() passes over such a one
    if "entered" in what:
        at.chmod(0)
    try:
        code, out = leave("--apply")
        assert code == L.INCOMPLETE, out
        stays(home, out)
    finally:
        if at.is_dir():
            at.chmod(0o700)


@pytest.mark.parametrize("name", ["CLAUDECODE", "CLAUDE_CODE_SESSION_ID"])
@pytest.mark.parametrize("handed", [False, True])
def test_G18_3_P58_inside_a_claude_code_session_it_is_never_taken_for_gone(home, monkeypatch, name, handed):
    """A person asks Claude to take Pit Board off and the leave runs in its session: every place is empty, and Claude
    Code is here all the same. Seen in the environment as it is, and in the one the launcher was handed (P56)."""
    if handed:
        monkeypatch.setattr(L, "person_env", lambda: {"PATH": NO_CLAUDE_PATH, "HOME": str(home), name: "1"})
    else:
        monkeypatch.setenv(name, "1")
    code, out = leave("--apply")
    assert code == L.INCOMPLETE, out
    stays(home, out)
    said = flat(out)
    assert f"This command runs inside Claude Code ({name} is set), so Pit Board does not take Claude Code for gone" in said
    assert "or run this in a new terminal that Claude Code did not start" in said, said


@pytest.mark.parametrize("handed", [False, True])
def test_G18_3_P58_inside_a_session_a_place_that_holds_it_is_still_the_answer(home, monkeypatch, handed):
    exe = program(home / ".local" / "bin" / CLAUDE)
    if handed:
        monkeypatch.setattr(L, "person_env", lambda: {"PATH": NO_CLAUDE_PATH, "HOME": str(home), "CLAUDECODE": "1"})
    else:
        monkeypatch.setenv("CLAUDECODE", "1")
    code, out = leave("--apply")
    words, step = at_a_place(home, exe)
    assert code == L.INCOMPLETE and words in flat(out), out
    assert holds_step(out, step), (step, out)
    assert "new terminal" not in flat(out), out


def test_G18_3_P58_outside_a_session_no_new_terminal_is_named(home):
    (home / ".local" / "bin").mkdir(parents=True)
    link(home / ".local" / "bin" / CLAUDE, home / "nowhere")
    code, out = leave("--apply")
    assert code == L.INCOMPLETE and "new terminal" not in flat(out), out
    assert "leads nowhere, so Pit Board does not take Claude Code for gone" in flat(out), out


@pytest.mark.parametrize("tail", ["", os.sep])
def test_G18_3_P58_a_folder_of_the_path_is_the_same_folder_with_and_without_its_last_slash(
        home, tmp_path, monkeypatch, tail):
    """Claude Code is in a folder of the PATH, and it could not be started (its interpreter is gone, say): its own place
    is not named as one outside the PATH."""
    exe = program(home / ".local" / "bin" / CLAUDE)
    monkeypatch.setenv("PATH", f"{home / '.local' / 'bin'}{tail}{os.pathsep}{NO_CLAUDE_PATH}")

    def run(args, **kw):
        raise FileNotFoundError(args[0])
    code, out = leave("--apply", run=run)
    said = flat(out)
    assert code == L.INCOMPLETE and exe.exists(), out
    assert "it is at" not in said and "not found on the PATH" not in said, said                   # P400: it is there,
    there = os.path.join("~", ".local", "bin", CLAUDE) + " is there and could not be started"     # and that is said;
    assert os.path.normcase(there) in os.path.normcase(said), said    # Windows finds claude.exe as claude.EXE (PATHEXT)


def test_G18_3_P58_the_systems_places_are_these_five():
    """Read from the source: a test never looks at the machine's own places, so the suite empties the list."""
    with open(os.path.join(ROOT, "pitboard", "leave.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    got = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
           and [getattr(t, "id", "") for t in n.targets] == ["SYSTEM_PLACES"]]
    assert got == [("/usr/local/bin", "/usr/bin", "/opt/homebrew/bin", "/home/linuxbrew/.linuxbrew/bin", "/snap/bin")]


@pytest.mark.skipif(WINDOWS, reason="Windows does not let a folder be removed while a process stands in it, so a "
                                     "current folder that is gone cannot be made there")
def test_G18_3_P58_a_current_folder_that_is_gone_and_a_path_that_names_it_is_never_not_here(home, tmp_path, monkeypatch):
    """The PATH holds a relative folder and the current folder has been removed: that place could not be looked at."""
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setenv("PATH", f"bin{os.pathsep}{NO_CLAUDE_PATH}")
    cwd.rmdir()
    code, out = leave("--apply")
    assert code == L.INCOMPLETE, out
    stays(home, out)


@pytest.mark.skipif(WINDOWS, reason="Windows does not let a folder be removed while a process stands in it, so a "
                                     "current folder that is gone cannot be made there")
def test_G18_3_P58_a_current_folder_that_is_gone_does_not_hide_the_place_claude_code_is_at(home, tmp_path, monkeypatch):
    exe = program(home / ".local" / "bin" / CLAUDE)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setenv("PATH", f"bin{os.pathsep}{NO_CLAUDE_PATH}")
    cwd.rmdir()
    code, out = leave("--apply")
    assert code == L.INCOMPLETE and f"it is at {str(exe).replace(str(home), '~')}" in flat(out), out
    assert "take them off with" not in flat(out), out


@pytest.mark.skipif(not WINDOWS, reason="a fact of Windows: on Linux and macOS a folder that may not be entered hides the "
                                         "names in it, held by the worlds that name this test's reason")
@pytest.mark.parametrize("planted", [True, False])
def test_G18_3_P241_on_windows_a_folder_that_may_not_be_listed_still_answers_for_a_name_in_it(home, planted):
    """P241: what Windows does in the worlds of a folder that may not be entered. .local/bin with a real deny on listing
    (RD), the leave run with a person's ordinary token (as_a_person), which is seen to be refused the listing. The name
    is still looked up there (Bypass traverse checking is every account's): with claude.exe in it, the code says where
    it is; with none, its answer that Claude Code was not found is the true one, with that answer's exit. The deny is
    taken off after, and that is checked."""
    bin_ = home / ".local" / "bin"
    bin_.mkdir(parents=True)
    exe = program(bin_ / CLAUDE) if planted else None
    lock(bin_)
    try:
        assert as_a_person(LISTS_IT, str(bin_)).returncode != 0, "the deny was not seen"
        code, out = leave_as_a_person(home)
    finally:
        unlock(bin_)
    said = flat(out)
    if planted:
        words, step = at_a_place(home, exe)
        assert code == L.INCOMPLETE and words in said and holds_step(out, step), out
    else:
        assert code == 0 and "Claude Code was not found on this account" in said, out
    assert asks_kept(home), out



BARE = {  # where a bare claude stands, and whether Claude Code's program (claude.exe) is at a place too
    "a bare claude at an install place": (".local/bin", None),
    "a bare claude in a folder of the PATH": ("on the PATH", None),
    "a bare claude beside claude.exe at another place": (".local/bin", ".npm-global/bin"),
}


@pytest.mark.skipif(not WINDOWS, reason="a fact of Windows: there a file is a program by its name alone, so a file "
                                         "that is no program is a bare claude; on Linux and macOS it is a claude "
                                         "with no run bit, held by P58's worlds of a file that is not a program")
@pytest.mark.parametrize("where", sorted(BARE))
def test_G18_3_P243_on_windows_a_bare_claude_at_a_place_is_never_not_here(home, tmp_path, monkeypatch, where):
    """P243: on Windows a bare claude (npm's script for another shell) at a place the leave looks at, with no
    claude.exe or claude.cmd found at any place, is said as a place that could not be read, never "not found on this
    account"; it is never run. A claude.exe at another place is still the answer (P197 stands)."""
    at, beside = BARE[where]
    if at == "on the PATH":
        folder = tmp_path / "on-path"
        monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{NO_CLAUDE_PATH}")
    else:
        folder = home / at
    plain(folder / "claude")
    exe = program(home / beside / CLAUDE) if beside else None
    calls = []

    def run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")
    code, out = leave("--apply", run=run)
    assert calls == [], calls                                                          # never run
    assert code == L.INCOMPLETE, out
    if exe is None:
        stays(home, out)
    else:
        words, step = at_a_place(home, exe)
        assert words in flat(out) and holds_step(out, step), out
        assert "Claude Code was not found on this account" not in flat(out), out
        assert asks_kept(home), out

@pytest.mark.parametrize("what", [
    pytest.param("a part under a folder that may not be entered", marks=pytest.mark.skipif(WINDOWS, reason=LISTED_NOT)),
    "a link into such a folder"])
def test_G18_3_P58_a_part_of_the_way_that_cannot_be_looked_at_is_unread(home, tmp_path, what):
    """The walk itself: a place can change between the first look, which said "not there", and the walk over its parts."""
    shut = tmp_path / "shut"
    shut.mkdir()
    link(tmp_path / "way", shut / "inside")
    shut.chmod(0)
    try:
        with pytest.raises(L.Unread):
            L._leads_nowhere(str((shut if what.startswith("a part") else tmp_path / "way") / "inside" / "claude"))
    finally:
        shut.chmod(0o700)


def test_G18_3_P58_the_launcher_drops_the_name_and_the_leave_still_sees_the_session(home):
    """The launcher keeps only named variables (P56), so the name is gone from the process's own environment by then:
    it is read in the one the launcher was handed. Every place is empty here, the machine's own ones too."""
    code = ("import os, sys, __main__\n"
            f"sys.path.insert(0, {ROOT!r})\n"
            "from pitboard import launch, leave\n"
            "leave.SYSTEM_PLACES = ()\n"
            "launch.keep_named()\n"
            "__main__.HANDED = launch.HANDED\n"
            "assert 'CLAUDECODE' not in os.environ\n"
            "sys.exit(leave.main(['--apply']))\n")
    env = scratch_env({"HOME": str(home), "PATH": NO_CLAUDE_PATH})                                  # P233
    for extra, want in (({"CLAUDECODE": "1"}, L.INCOMPLETE), ({"CLAUDE_CODE_SESSION_ID": "s-1"}, L.INCOMPLETE), ({}, 0)):      # last: without it the leave is whole
        r = subprocess.run([sys.executable, "-B", "-c", code],
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, env={**env, **extra})
        assert r.returncode == want, (extra, r.stdout, r.stderr)
        assert (home / ".pitboard" / "bin" / "pitboard").exists() == bool(extra) and asks_kept(home), r.stdout


def test_G18_3_P58_a_place_is_looked_at_and_never_run(home):
    """A program at a place that would write a file, if run: the leave does not run it (it looks, and no more)."""
    exe = home / ".local" / "bin" / CLAUDE
    program(exe).write_text(f"#!/bin/sh\ntouch {home}/was-run\n")
    code, out = leave("--apply")
    assert code == L.INCOMPLETE and not (home / "was-run").exists(), out


@pytest.mark.parametrize("gone", [True, False])
def test_G18_3_P58_a_folder_install_the_settings_go_back_and_the_line_names_the_folder(home, gone):
    """A folder's own install, with Claude Code gone or at a place: the folder's settings go back either way, and the
    line to type has the cd to that folder in it. Gone: the folder's row is no reason to stop the home's own step."""
    lane = home / "lane"
    (lane / ".claude").mkdir(parents=True)
    (lane / ".claude" / L.FOLDER_RECORD).write_text(json.dumps({"plugin": NAME, "home": str(home / ".pitboard")}))
    (lane / ".claude" / "settings.local.json").write_text("{}\n")
    listed(home, {"scope": "local", "version": "0.1.4", "installPath": "/x", "projectPath": str(lane)})
    if not gone:
        exe = program(home / ".local" / "bin" / CLAUDE)
    code, plan = leave()
    own = ["claude", "plugin", "uninstall", NAME, "--scope", "local"]
    # the line for the day Claude Code comes back: cd and && on Linux and macOS; on Windows (P200) pushd and each
    # shell's own form, built from the rulings' words (winform)
    line = winform.said([["pushd", str(lane)], own]) if WINDOWS else f"cd ~/lane && {' '.join(own)}"
    if gone:                                                  # the plan names the same: kept, with the line
        assert code == 0 and holds_step(plan, line) and "Claude Code was not found on this account" in flat(plan), plan
        assert "claude plugin uninstall" not in flat(plan).split("would go: Pit Board in ")[1].split("kept:")[0], plan
    code, out = leave("--apply")
    said = flat(out)
    if gone:
        assert code == 0 and holds_step(out, line) and "Claude Code was not found on this account" in said, said
        assert sorted(os.listdir(home / ".pitboard")) == ["lanes", "logs"], said
    else:
        _, step = at_a_place(home, exe, scope="local", where=lane)
        assert code == L.INCOMPLETE and holds_step(out, step), (step, out)
        assert (home / ".pitboard" / "bin" / "pitboard").exists()
    assert asks_kept(home)


def test_G18_3_P58_claude_code_runs_as_before(home, tmp_path, monkeypatch):
    """The first answer: with a claude on the PATH nothing here changes, and no install place is looked at. The claude
    planted is a command this system really starts: a sh script on Linux and macOS, a .cmd on Windows (P241), and it
    is started once here to show that."""
    if WINDOWS:
        exe = tmp_path / "bin" / "claude.cmd"
        exe.parent.mkdir(parents=True)
        exe.write_text("@exit /b 0\r\n")
    else:
        exe = program(tmp_path / "bin" / "claude")
    assert subprocess.run([str(exe)], stdin=subprocess.DEVNULL, capture_output=True, timeout=60).returncode == 0
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setattr(L, "claude_place", lambda: pytest.fail("an install place was looked at"))

    calls = []

    def run(args, **kw):
        calls.append(args[0])
        listed(home)
        return subprocess.CompletedProcess(args, 0, "done\n", "")
    code, out = leave("--apply", run=run)
    assert code == 0 and f"gone: plugin {NAME} (user scope)" in out, out
    assert calls and {os.path.normcase(c) for c in calls} == {os.path.normcase(str(exe))}, calls   # by its full path
    assert asks_kept(home) and sorted(os.listdir(home / ".pitboard")) == ["lanes", "logs"]


def test_G18_3_P58_the_asks_are_deleted_only_by_the_persons_own_word(home):
    """With Claude Code gone, only the plain --apply is here: the flag that deletes the asks still needs a person at a
    terminal, and without one everything stays."""
    code, out = leave("--apply", "--delete-asks-and-log")
    assert code != 0 and asks_kept(home), out


@pytest.mark.parametrize("what", ["a folder where the program is", "a link that leads to itself"])
def test_G18_3_P197_with_windows_stood_in_a_place_named_claude_exe_that_could_not_be_read_is_never_not_here(
        home, monkeypatch, what):
    """P58 with P197's names, on every leg: with Windows stood in (L.WINDOWS), a folder, or a link that leads to itself,
    at .local/bin/claude.exe is a place that could not be read, never "not here". Red on the code before P197, which
    looked only at a file named claude there."""
    monkeypatch.setattr(L, "WINDOWS", True, raising=False)
    monkeypatch.delenv("PATHEXT", raising=False)
    at = home / ".local" / "bin" / "claude.exe"
    if what.startswith("a folder"):
        at.mkdir(parents=True)
    else:
        link(at, at)
    code, out = leave("--apply")
    assert code == L.INCOMPLETE, out
    stays(home, out)
