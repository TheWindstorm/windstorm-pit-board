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

from claude_list import CLAUDE
from conftest import NO_CLAUDE_PATH, native
from scratch import scratch_env
from pitboard import cli, leave as L

NAME = "windstorm-pit-board@thewindstorm"
OWN_LINE = f"claude plugin uninstall {NAME} --scope user"
ASKS = "".join(json.dumps(e) + "\n" for e in ({"type": "asked", "uid": "u1"}, {"type": "asked", "uid": "u2"}))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN = '#!/bin/sh\nexit 0\n'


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
        exe = program(at / "claude")
    elif place.endswith("versions"):
        exe = program(home / place / "2.1.333")
    elif place.endswith("node"):
        exe = program(home / place / "v22.0.0" / "bin" / "claude")
    else:
        exe = program(home / place / "claude")
    calls = []

    def run(args, **kw):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")
    code, out = leave("--apply", run=run)
    assert code == L.INCOMPLETE, out
    assert calls == []                                                                 # never run by guess
    shown = str(exe).replace(str(home), "~")
    said = flat(out)
    assert f"it is at {shown}" in said, said
    line = f"{shown} plugin uninstall {NAME} --scope user && ~/.pitboard/bin/pitboard uninstall --apply"
    assert [r for r in rows_of(out) if r.strip() == line], out                         # one line to type, whole
    assert (home / ".pitboard" / "bin" / "pitboard").exists() and asks_kept(home)      # the copy the line runs is there
    assert "Claude Code was not found on this account" not in said


def lock(path):
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0)
    return path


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
    "a file that is not a program": lambda h: plain(h / ".local" / "bin" / CLAUDE),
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
    os.symlink(to, path)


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
@pytest.mark.parametrize("what", sorted(UNREAD))
def test_G18_3_P58_a_place_that_could_not_be_read_is_never_taken_as_not_here(home, what):
    made = UNREAD[what](home)
    try:
        code, out = leave("--apply")
        assert code == L.INCOMPLETE, out
        stays(home, out)
    finally:
        if made is not None:
            made.chmod(0o700)


@pytest.mark.parametrize("what", ["a folder of the PATH that may not be entered", "a file on the PATH that is no program",
                                  "a system place that may not be entered", "a folder of the PATH that leads nowhere",
                                  "a folder on the way to a folder of the PATH leads nowhere",
                                  "a folder of the PATH through a link and back"])
def test_G18_3_P58_a_place_outside_the_home_that_could_not_be_read_is_never_taken_as_not_here(
        home, tmp_path, monkeypatch, what):
    at = tmp_path / "at"
    at.mkdir()
    if what.startswith("a file"):
        plain(at / "claude")
    if what.startswith("a folder on the way"):
        at = tmp_path / "gone-link"
        os.symlink(tmp_path / "nowhere", at)
        monkeypatch.setenv("PATH", f"{at / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    elif what.endswith("leads nowhere"):
        at = tmp_path / "gone-link"
        os.symlink(tmp_path / "nowhere", at)
        monkeypatch.setenv("PATH", f"{at}{os.pathsep}{NO_CLAUDE_PATH}")
    elif what.endswith("and back"):                          # link/.. is the folder above what the link leads to,
        (tmp_path / "far" / "deep").mkdir(parents=True)       # not the folder the link stands in
        (tmp_path / "far" / "bin").mkdir()
        plain(tmp_path / "far" / "bin" / "claude")
        os.symlink(tmp_path / "far" / "deep", tmp_path / "lnk")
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
    exe = program(home / ".local" / "bin" / "claude")
    if handed:
        monkeypatch.setattr(L, "person_env", lambda: {"PATH": NO_CLAUDE_PATH, "HOME": str(home), "CLAUDECODE": "1"})
    else:
        monkeypatch.setenv("CLAUDECODE", "1")
    code, out = leave("--apply")
    shown = str(exe).replace(str(home), "~")
    assert code == L.INCOMPLETE and f"it is at {shown}" in flat(out), out
    line = f"{shown} plugin uninstall {NAME} --scope user && ~/.pitboard/bin/pitboard uninstall --apply"
    assert [r for r in rows_of(out) if r.strip() == line], out
    assert "new terminal" not in flat(out), out


def test_G18_3_P58_outside_a_session_no_new_terminal_is_named(home):
    (home / ".local" / "bin").mkdir(parents=True)
    link(home / ".local" / "bin" / "claude", home / "nowhere")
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
    assert "it is at" not in said and "The claude command was not found on the PATH" in said, said


def test_G18_3_P58_the_systems_places_are_these_five():
    """Read from the source: a test never looks at the machine's own places, so the suite empties the list."""
    with open(os.path.join(ROOT, "pitboard", "leave.py"), encoding="utf-8") as f:
        tree = ast.parse(f.read())
    got = [ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
           and [getattr(t, "id", "") for t in n.targets] == ["SYSTEM_PLACES"]]
    assert got == [("/usr/local/bin", "/usr/bin", "/opt/homebrew/bin", "/home/linuxbrew/.linuxbrew/bin", "/snap/bin")]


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


def test_G18_3_P58_a_current_folder_that_is_gone_does_not_hide_the_place_claude_code_is_at(home, tmp_path, monkeypatch):
    exe = program(home / ".local" / "bin" / "claude")
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setenv("PATH", f"bin{os.pathsep}{NO_CLAUDE_PATH}")
    cwd.rmdir()
    code, out = leave("--apply")
    assert code == L.INCOMPLETE and f"it is at {str(exe).replace(str(home), '~')}" in flat(out), out
    assert "take them off with this line" not in flat(out), out


@pytest.mark.parametrize("what", ["a part under a folder that may not be entered", "a link into such a folder"])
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
        program(home / ".local" / "bin" / "claude")
    code, plan = leave()
    line = f"cd ~/lane && claude plugin uninstall {NAME} --scope local"
    if gone:                                                  # the plan names the same: kept, with the line
        assert code == 0 and line in flat(plan) and "Claude Code was not found on this account" in flat(plan), plan
        assert "claude plugin uninstall" not in flat(plan).split("would go: Pit Board in ")[1].split("kept:")[0], plan
    code, out = leave("--apply")
    said = flat(out)
    if gone:
        assert code == 0 and line in said and "Claude Code was not found on this account" in said, said
        assert sorted(os.listdir(home / ".pitboard")) == ["lanes", "logs"], said
    else:
        assert code == L.INCOMPLETE and (f"cd ~/lane && ~/.local/bin/claude plugin uninstall {NAME} --scope local && "
                                         "~/.pitboard/bin/pitboard uninstall --apply") in said, said
        assert (home / ".pitboard" / "bin" / "pitboard").exists()
    assert asks_kept(home)


def test_G18_3_P58_claude_code_runs_as_before(home, tmp_path, monkeypatch):
    """The first answer: with a claude on the PATH nothing here changes, and no install place is looked at."""
    program(tmp_path / "bin" / "claude")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
    monkeypatch.setattr(L, "claude_place", lambda: pytest.fail("an install place was looked at"))

    def run(args, **kw):
        listed(home)
        return subprocess.CompletedProcess(args, 0, "done\n", "")
    code, out = leave("--apply", run=run)
    assert code == 0 and f"gone: plugin {NAME} (user scope)" in out, out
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
