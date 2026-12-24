"""P216 (G18.1, issue 294): every command Pit Board tells a person to run in their own terminal runs when pasted
whole into Windows PowerShell, Command Prompt and Git Bash, also with a home path that holds a space.

Seen 2026-12-06 in the project's CI on Windows and on a laptop of ours (Windows 11, Windows PowerShell 5.1): setup's
stop after a write printed 'C:\\...\\pitboard' uninstall --apply. Windows PowerShell does not parse that line
("Unexpected token 'uninstall'"), Command Prompt refuses it, and the file it names is the sh launcher, which no
Windows shell runs. Read in the code: setup's way back, the page line, uninstall's delete-asks line and the by-hand
lines (cd DIR && ...) had no Windows form either.

The cure, ruled by the skill's owner on 2026-12-06: one builder for every person's line (leave.Steps). On Windows it
gives Python by its full path on the home's own launch.py (P184's road), each line in the quoting of the shell it is
for: PowerShell's first, then Command Prompt and Git Bash together, or each on its own where a word needs Git Bash's
own form; a word holding % gets no Command Prompt line, and one sentence says so.

Read in the project's CI on Windows (run 47678806248), ruled the same day: with one command a line, a block pasted
whole ran Pit Board's uninstall --apply after claude's own uninstall had failed, and claude after a failed pushd
(P158's gap). A step whose later commands wait on the earlier ones is ONE line in each shell, chained: A && B in
Command Prompt and Git Bash, A; if ($?) { B } in PowerShell 5.1 and 7.

Three parts. The forms, for each world, on every system. Each road that prints a line uses the builder, with Windows
stood in (os.name, sys.platform) around the code only. On the Windows leg, each line is RUN in each shell, and what
Pit Board's own output names (the home it took off, the folder it was handed) is compared with the stand-in's path,
byte for byte: a path cut in two reaches no file, or reaches Pit Board as another path, and the compare is red.
"""
import contextlib
import os
import re
import shutil
import subprocess
import sys
import types

import pytest

import winform as W
from claude_list import listed_for_the_account, taken_off_by_claude_code
from test_g18_1_folder import PLUGIN
from conftest import PWSH, with_python
from pitboard import cli, leave as L, setup as S, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCH = os.path.join(ROOT, "pitboard", "launch.py")
PS_LABEL, BOTH_LABEL = "In PowerShell:", "In Command Prompt or Git Bash:"
CMD_LABEL, BASH_LABEL = "In Command Prompt:", "In Git Bash:"
LABELS = (PS_LABEL, BOTH_LABEL, CMD_LABEL, BASH_LABEL)
PCT_NAME, PCT_VALUE = "PBX216", "EXPANDED"

# The worlds of the owner's ruling, each a folder name that holds a space. "curly": PowerShell ends a '...' string at
# each of U+2018 to U+201B as at '; "non-ascii": an ordinary Windows home name, with one character outside cp1252;
# "percent": a name Command Prompt changes when the variable is set (the test sets it).
WORLDS = {
    "space": "pb home a b",
    "quote-dollar": "Sam's $HOME x",
    "curly": "Sam\u2019s \u2018a\u201ab\u201b files",
    "non-ascii": "Jos\u00e9 \u03a9 home",
    "percent": f"a %{PCT_NAME}% b",
}
EXE = "C:\\Program Files\\Python313\\python.exe"
REAL = sys.platform                         # before a test stands another system in
# On Windows setup refuses a home whose path holds " $ ` or a control character (W-SEGMENT: the status line setting
# cannot hold it), before it writes anything. So in the run on Windows, that world's home holds the apostrophe only,
# and the folder handed to --folder holds the whole name: ' and $ still go through every shell (ruled 2026-12-06).
HOME_ON_WINDOWS = {"quote-dollar": "Sam's x"}


def forms(text):
    """{label: lines} of a step's text, in the order the labels came, and the lines that follow no label."""
    out, at = {}, None
    for line in text.split("\n"):
        if line in LABELS:
            assert line not in out, text
            at = line
            out[at] = []
        else:
            out.setdefault(at, []).append(line)
    return out


def win_path(world, *rest):
    return "\\".join(["C:\\Users", WORLDS[world]] + list(rest))


# ------------------------------------------------------------------ the forms, every system
@pytest.mark.parametrize("world", sorted(WORLDS))
def test_G18_P216_each_shell_gets_its_own_literal_form_powershell_first(world):
    target = win_path(world, "pb", "pitboard", "launch.py")
    step = L.Steps([[EXE, "-I", target, "uninstall", "--apply"]])
    got = forms(step)
    labels = list(got)
    assert labels[0] == PS_LABEL, step
    name = WORLDS[world]
    ps_name = re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", name)      # each of the five doubled
    assert got[PS_LABEL] == [f"& '{EXE}' -I '{target.replace(name, ps_name)}' uninstall --apply"], step
    double = f'"{EXE}" -I "{target}" uninstall --apply'
    single = f"'{EXE}' -I '{target.replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}' uninstall --apply"
    if world == "percent":
        assert labels == [PS_LABEL, BASH_LABEL] and got[BASH_LABEL][0] == single, step
        assert got[BASH_LABEL][1:] == [L.NO_CMD_LINE] and "PowerShell" in L.NO_CMD_LINE, step
    elif world == "quote-dollar":
        assert labels == [PS_LABEL, CMD_LABEL, BASH_LABEL], step
        assert got[CMD_LABEL] == [double] and got[BASH_LABEL] == [single], step
    else:
        assert labels == [PS_LABEL, BOTH_LABEL] and got[BOTH_LABEL] == [double], step
    assert "&&" not in step and "||" not in step and "bin\\pitboard" not in step


@pytest.mark.parametrize("world", sorted(WORLDS))
def test_G18_P216_a_step_of_more_commands_is_one_chained_line_in_each_shell_and_then_adds_one_whole(world):
    folder = win_path(world, "work")
    cmds = [["pushd", folder], ["claude", "plugin", "uninstall", "windstorm-pit-board@thewindstorm", "--scope", "local"]]
    first = L.Steps(cmds)
    again = [EXE, "-I", win_path(world, "pb", "pitboard", "launch.py"), "uninstall", "--apply"]
    more = first.then(again)
    assert more == W.said(cmds + [again], L.NO_CMD_LINE), more                  # the rule, written on its own
    got = forms(more)
    assert all(len([x for x in v if x != L.NO_CMD_LINE]) == 1 for v in got.values()), more   # one line a shell
    assert got[PS_LABEL][0].endswith(" uninstall --apply } }") and got[PS_LABEL][0].count("; if ($?) { ") == 2, more
    for label in (BOTH_LABEL, CMD_LABEL, BASH_LABEL):
        if label in got:
            assert got[label][0].count(" && ") == 2 and got[label][0].endswith(" uninstall --apply"), more
    assert str(more) == str(L.Steps(first.cmds + [more.cmds[2]]))


def test_G18_P216_a_step_that_needs_no_quotes_is_said_once():
    assert str(L.Steps([["claude", "plugin", "list"]])) == "claude plugin list"


# ------------------------------------------------------------------ each road uses the builder (Windows stood in)
@pytest.fixture
def windows(tmp_path, monkeypatch):
    home, pb = tmp_path / "user", tmp_path / WORLDS["space"] / "pb"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(S, "python_on_path", lambda: ("yes", EXE))

    @contextlib.contextmanager
    def win():
        """Windows stood in around Pit Board's call only: pytest builds a failure's report after the test, and on
        Python 3.9 and 3.10 a Path made while os.name is "nt" is a WindowsPath, which POSIX refuses (the run stops)."""
        with monkeypatch.context() as m:
            m.setattr(sys, "platform", "win32")
            m.setattr(os, "name", "nt")
            for name in ("getuid", "geteuid"):
                m.delattr(os, name, raising=False)
            m.setitem(sys.modules, "pwd", None)
            m.setitem(sys.modules, "grp", None)
            if sys.platform != REAL:                 # P374: the owners on the way up are Windows' own answer: no fault
                m.setattr(S.winacl, "not_mine", lambda paths: ([], []))
            yield
    yield str(pb), win
    os.chmod(home, 0o755)


def test_G18_P216_setups_way_back_on_windows_is_python_on_the_homes_launch_py(windows):
    pb, win = windows
    with win():
        said = S.must_hear(S.plan_minimal(), pb)[-1]
    assert "bin" + os.sep + "pitboard" not in said and "&&" not in said, said    # the sh launcher: no Windows shell
    assert said.split("\n")[1] == PS_LABEL, said                                  # runs it
    want = L.Steps([[sys.executable, "-I", os.path.join(pb, "pitboard", "launch.py"), "uninstall", "--apply"]])
    assert said.endswith("\n" + want), said


def test_G18_P216_setups_stop_after_a_write_on_windows_names_the_way_back_in_each_shell(windows):
    pb, win = windows
    with win():
        items = S.plan_minimal()
        e = types.SimpleNamespace(items=items, at=items[2], done=[items[0]], kept=[], error=OSError(13, "refused"))
        _, tell = S.stopped_text(e, pb)
    assert "bin" + os.sep + "pitboard" not in tell[-1] and PS_LABEL in tell[-1], tell
    want = L.home_steps(pb, "uninstall", "--apply")
    assert tell[-1].endswith(":\n" + want), tell


def test_G18_P216_the_page_line_on_windows_is_python_on_the_homes_launch_py(windows):
    pb, win = windows
    with win():
        line = cli._own_line("page") if hasattr(cli, "_own_line") else f"{cli._own_word()} page"  # 0.1.6's road
        home = store.home()
    assert line.split("\n")[0] == PS_LABEL and "bin" + os.sep + "pitboard" not in line, line
    assert line == str(L.home_steps(home, "page"))


def test_G18_P216_a_folders_line_left_for_later_on_windows_adds_the_uninstall_as_a_step_of_its_own(windows, tmp_path):
    pb, win = windows
    (tmp_path / WORLDS["space"] / "pb" / "pitboard").mkdir(parents=True)
    (tmp_path / WORLDS["space"] / "pb" / "bin").mkdir(parents=True)
    for f in ("pitboard/launch.py", "pitboard/leave.py", "bin/pitboard"):
        (tmp_path / WORLDS["space"] / "pb" / f).write_text("#\n")
    folder = str(tmp_path / "work a")
    cmds = [["pushd", folder], ["claude", "plugin", "uninstall", "x@y", "--scope", "local"]]
    with win():
        by_hand = (L.person_step("posix", cmds) if hasattr(L, "person_step")         # 0.1.6's road: the line it made
                   else f"cd {L._shell(folder)} && claude plugin uninstall x@y --scope local")
        c = L.Census()
        c.left = [("Done: x. ", by_hand, True, False)]
        (text, line), = L.left_items(c, [pb])
    assert line.split("\n")[0] == PS_LABEL, line
    again = [sys.executable, "-I", os.path.join(pb, "pitboard", "launch.py"), "uninstall", "--apply"]
    assert line == W.said(cmds + [again], L.NO_CMD_LINE), line                 # one chained line in each shell
    assert forms(line)[PS_LABEL] == [W.ps_chained([W.ps(c) for c in cmds + [again]])], line


# ------------------------------------------------------------------ each line run in each shell (the Windows leg)
def _shells():
    """The four shells of the promise, as they are on this Windows: a missing one is a red, never a skip."""
    git = os.path.join(os.environ.get("ProgramFiles", "C:\\Program Files"), "Git", "bin", "bash.exe")
    return {"powershell": shutil.which("powershell.exe"), "pwsh": shutil.which("pwsh"),
            "cmd": os.environ.get("ComSpec") or shutil.which("cmd.exe"), "bash": git if os.path.isfile(git) else None}


def _form_for(shell, got):
    if shell in ("powershell", "pwsh"):
        return got.get(PS_LABEL)
    if shell == "cmd":
        return got.get(BOTH_LABEL) or got.get(CMD_LABEL)
    lines = got.get(BOTH_LABEL) or got.get(BASH_LABEL)
    return [x for x in lines if not x.startswith(L.NO_CMD_HEAD)] if lines else lines


def _run_in(shell, exe, lines, env, cwd):
    """The lines as a person pastes them, one after the other, in that shell; the bytes it printed. PowerShell is
    told to read a program's output as UTF-8, as a console set to 65001 shows it (its own default re-encodes it);
    Command Prompt's /s takes the outer quotes off, so the line goes in one more pair (it is not typing)."""
    if shell in ("powershell", "pwsh"):
        script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + "\n".join(lines)
        argv = [exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script]
        r = subprocess.run(argv, env=env, cwd=cwd, capture_output=True, timeout=120)
    elif shell == "cmd":
        r = subprocess.run(f'"{exe}" /d /s /c "{" & ".join(lines)}"', env=env, cwd=cwd, capture_output=True,
                           timeout=120)
    else:
        r = subprocess.run([exe, "-c", "\n".join(lines)], env=env, cwd=cwd, capture_output=True, timeout=120)
    return r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def _env(user, pb):
    env = {k: v for k, v in os.environ.items() if k not in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR",
                                                            "PYTHONUTF8", "PYTHONIOENCODING", "NO_COLOR", "COLUMNS")}
    env.update(HOME=str(user), USERPROFILE=str(user), PITBOARD_HOME=str(pb), PITBOARD_MACHINE="studio-1")
    env[PCT_NAME] = PCT_VALUE                                 # set, so Command Prompt would change the name
    return env


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the forms and the "
                    "roads above are read on every system")
@pytest.mark.parametrize("shell", ["powershell", PWSH, "cmd", "bash"])
@pytest.mark.parametrize("world", sorted(WORLDS))
def test_G18_1_P216_on_windows_each_line_runs_in_each_shell_and_reaches_pit_board_whole(tmp_path, world, shell):
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    user = tmp_path / "user"
    pb = tmp_path / HOME_ON_WINDOWS.get(world, WORLDS[world]) / "pb"
    folder = tmp_path / WORLDS[world] / "a folder"
    for d in (user, folder):
        d.mkdir(parents=True)
    assert str(pb).startswith(str(tmp_path)) and not any(       # a stand-in home of this test's own, no system place
        os.path.realpath(str(pb)).startswith(p) for p in L.SYSTEM_PLACES)
    which = shutil.which("claude")
    assert which is None or "stub" in which, f"a real claude is on the PATH this test hands on: {which}"
    if world in HOME_ON_WINDOWS:                             # the home that holds $: refused, nothing made, no line
        refused = tmp_path / WORLDS[world] / "pb"
        r = subprocess.run([sys.executable, "-I", LAUNCH, "setup", "--minimal", "--apply"], env=_env(user, refused),
                           cwd=str(tmp_path), capture_output=True, timeout=120)
        said = (r.stdout + r.stderr).decode("utf-8", "replace")
        assert r.returncode != 0 and "Nothing changed." in said and "keeps your asks." not in said, said
        assert not refused.exists(), said
    (user / ".claude").mkdir()
    listed_for_the_account(user / ".claude")               # P63 (c): Pit Board installed, as on the README's road
    env = _env(user, pb)
    r = subprocess.run([sys.executable, "-I", LAUNCH, "setup", "--minimal", "--apply"], env=env, cwd=str(tmp_path),
                       capture_output=True, timeout=120)
    raw = r.stdout
    assert r.returncode == 0, raw + r.stderr
    taken_off_by_claude_code(user / ".claude")             # so the uninstall below is Pit Board's own part alone
    assert str(pb).encode("utf-8") in raw, raw              # the pipe carries UTF-8, as a 65001 console shows it
    out = raw.decode("utf-8").replace("\r\n", "\n")         # Windows ends each line on the pipe with \r\n
    tail = out.split("keeps your asks.", 1)[1].split("\n")[1:]
    back = forms("\n".join(x[4:] for x in tail if x.startswith("    ")))
    assert list(back)[0] == PS_LABEL, out
    line = _form_for(shell, back)
    if shell == "cmd" and world == "percent":                 # no line is given; the one the rule keeps out is run
        assert line is None and L.NO_CMD_LINE in back.get(BASH_LABEL, []), out
        said = _run_in(shell, exe, [f'"{sys.executable}" -I "{pb}\\pitboard\\launch.py" uninstall --folder "{folder}"'],
                       env, str(tmp_path))
        # Command Prompt put the value in for %NAME%: the folder, and the home inside it, are not reached as named
        assert f"a {PCT_VALUE} b" in said and f"kept: {folder} (" not in said, said
        return
    assert line, out
    folder_step = forms(L.home_steps(str(pb), "uninstall", "--folder", str(folder)))
    said = _run_in(shell, exe, _form_for(shell, folder_step) or [], env, str(tmp_path))
    assert f"kept: {folder} (no record at {folder}\\.claude\\" in said, said                    # the argument, whole
    said = _run_in(shell, exe, line, env, str(tmp_path))
    assert f"gone: {pb}\\config.json" in said and f"gone: {pb} (Pit Board's home" in said, said  # the home, whole
    assert not pb.exists()


# ------------------------------------------------------------------ a chained step, run in each shell (the Windows leg)
# The ruling's worlds for a step whose later commands wait on the earlier ones (P158's gap), taken from the whole
# uninstall's own printed step (pushd the folder, claude's uninstall, Pit Board's uninstall again):
# claude's uninstall fails (exit 1): Pit Board's uninstall never runs, the home is still there;
# pushd to a folder that is gone: claude never runs;
# all three end well: Pit Board's uninstall runs, its files are gone;
# claude writes to stderr and ends 0: the chain goes on as for "all succeed" (the trap the skill's owner named for Windows
# PowerShell 5.1, where a program's stderr can turn $? false).
CHAIN_WORLDS = ("claude fails", "pushd to a folder that is gone", "all succeed", "stderr and exit 0")


@pytest.fixture
def uninstall_world(tmp_path, monkeypatch):
    from test_g18_1_folder import _world
    return _world(tmp_path, monkeypatch)


@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the chained forms are "
                    "read on every system above")
@pytest.mark.parametrize("shell", ["powershell", PWSH, "cmd", "bash"])
@pytest.mark.parametrize("world", CHAIN_WORLDS)
def test_G18_P216_on_windows_a_chained_step_runs_each_part_only_after_the_one_before_ended_well(
        uninstall_world, tmp_path, monkeypatch, world, shell):
    from conftest import stand_in_claude
    from test_g18_1_folder import STAND_IN, run as folder_run
    exe = _shells()[shell]
    assert exe, f"{shell} is not on this Windows; the promise names it, so this line was not run in it"
    home, pb, lane = uninstall_world
    warn = STAND_IN.replace("import json, os, sys\n", "import json, os, sys\nif os.environ.get('PB216_STDERR'):\n"
                            "    sys.stderr.write('stand-in: a warning, and the work goes on\\n'); sys.stderr.flush()\n", 1)
    assert warn != STAND_IN
    stand_in_claude(tmp_path / "bin", warn)
    rc, _, err = folder_run("setup", "--folder", str(lane), "--apply")
    assert rc == 0, err
    monkeypatch.setenv("STAND_IN_FAIL", "1")                    # the uninstall that leaves the step
    rc, out, err = folder_run("uninstall", "--apply")
    assert rc == L.INCOMPLETE and (pb / "bin" / "pitboard").exists(), out + err
    printed = (out + err).rstrip("\n").split("\n")
    block = []
    while printed and printed[-1].startswith("    "):
        block.insert(0, printed.pop()[4:])
    got = forms("\n".join(block))
    line = _form_for(shell, got)
    assert line and len(line) == 1, block                      # one line in each shell

    env = dict(os.environ)
    env.pop("STAND_IN_FAIL", None)
    if world == "claude fails":
        env["STAND_IN_FAIL"] = "1"
    elif world == "stderr and exit 0":
        env["PB216_STDERR"] = "1"
    elif world == "pushd to a folder that is gone":
        shutil.move(str(lane), str(lane) + "-moved")
    if shell == "bash":                                        # Git Bash finds a program by its name alone: a sh one
        sh = tmp_path / "bash-bin"
        sh.mkdir()
        (sh / "claude").write_bytes(('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (       # bytes: LF ends on Python 3.9 too
            sys.executable.replace("\\", "/"), str(tmp_path / "bin" / "claude_stand_in.py").replace("\\", "/"))
            ).encode("utf-8"))
        env["PATH"] = str(sh) + os.pathsep + env["PATH"]
    log = tmp_path / "calls.log"
    log.write_text("")
    said = _run_in(shell, exe, line, with_python(env), str(home))
    calls = log.read_text()
    ran = f"plugin uninstall {PLUGIN} --scope local" in calls
    gone = not (pb / "bin" / "pitboard").exists()
    if world == "claude fails":                                # Pit Board's uninstall asks claude once more for the
        n = calls.count(f"plugin uninstall {PLUGIN} --scope local")   # folder: two asks = it ran after claude failed
        assert n == 1 and not gone, f"Pit Board's uninstall ran after claude's had failed ({n} asks)\n{said}\n{calls}"
    elif world == "pushd to a folder that is gone":
        assert not ran and not gone, f"claude ran after pushd had failed\n{said}\n{calls}"
    else:
        assert ran and gone, f"the chain stopped where every part ended well ({world})\n{said}\n{calls}"
    # the form last: a line that runs right in this world is still read for its chain (what it does comes first)
    assert line[0].count(" && " if shell in ("cmd", "bash") else "; if ($?) { ") == 2, line
