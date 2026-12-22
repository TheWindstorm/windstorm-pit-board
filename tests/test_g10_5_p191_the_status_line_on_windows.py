"""P191 (W-SEGMENT, 0.1.6): on Windows, setup writes statusline.py and sets the status line to one line that both of
Windows' shells read alike, `<python> -I "<home>/statusline.py"`.

Claude Code 2.1.336 on Windows runs a statusLine command in Git Bash when it finds it, and in PowerShell when it does
not (read in its own program, not yet seen run). The sh wrapper ran in neither as written: no /bin/sh for PowerShell,
and python3 there is the Microsoft Store's alias. Until 0.1.6 setup stopped on Windows in its own words (P180).

Most of these run on every system with sys.platform "win32" around setup; the line itself is run by a real shell: bash
everywhere (on Windows, Git Bash), PowerShell on the Windows leg.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

from capped import again_while_cut
from claude_list import listed_for_the_account, taken_off_by_claude_code
from conftest import NO_CLAUDE_PATH
from pitboard import __version__, cli, lane as L, leave, setup as S, winline as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID = "491fc210-0721-4fac-a44f-4ddaab42d465"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def as_windows(m):
    """Windows stood in for, around setup and uninstall only."""
    m.setattr(sys, "platform", "win32")
    for name in ("getuid", "geteuid"):
        m.delattr(os, name, raising=False)
    m.setitem(sys.modules, "pwd", None)
    m.setitem(sys.modules, "grp", None)


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS",
              "PITBOARD_LAUNCH_NS", "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME"):
        monkeypatch.delenv(k, raising=False)
    py = sys.executable.replace("\\", "/")
    if " " in py:                                   # a runner's Python under a folder with a space: not this test's
        pytest.skip("this Python's path holds a space")
    monkeypatch.setattr(S, "python_on_path", lambda: ("no", "stood in: no python on the PATH"))
    monkeypatch.setattr(S, "py_runs", lambda: False)
    return {"home": home, "pb": home / ".pitboard", "tmp": tmp_path, "py": py}


def setting(home):
    return json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]["command"]


def test_G10_5_P191_setup_on_windows_writes_the_python_wrapper_and_the_one_line_setting(world, monkeypatch):
    home, pb = world["home"], world["pb"]
    with monkeypatch.context() as m:
        as_windows(m)
        rc, out, err = run("setup", "--minimal")
        assert rc == 0, err
        assert "Nothing changed" in out and not pb.exists()
        rc, out, err = run("setup", "--minimal", "--apply")
        assert rc == 0, err
        taken_off_by_claude_code(home / ".claude")    # P63 (c): then Claude Code's own uninstall took the plugin off
        w = pb / "statusline.py"
        assert w.exists() and not (pb / "statusline.sh").exists()
        if S.CMD_RUNS:                                         # P217: where cmd.exe runs, the .cmd beside it
            assert setting(home) == S.speaker_word(str(pb))[0] and (pb / "statusline.cmd").exists()
        else:
            assert setting(home) == f'{world["py"]} -I "{str(w).replace(os.sep, "/")}"'
        assert leave.reads_as(setting(home), str(w)) is True and leave.setting_kind(setting(home), str(w)) == "ours"
        assert leave.marked(str(pb), "statusline.py")
        assert S.original_from_wrapper(str(w)) == "echo mine"
        rc, out, err = run("setup", "--minimal")               # a second run keeps the setting it wrote
        assert rc == 0 and "keep (already points at the wrapper)" in out, out + err
        rc, out, err = run("uninstall", "--apply")
        assert rc == 0, out + err
    assert setting(home) == "echo mine" and not w.exists()


def test_G10_5_P191_setup_folder_on_windows_refuses_in_its_own_words(world, monkeypatch):
    home = world["home"]
    (home / "proj").mkdir()
    with monkeypatch.context() as m:
        as_windows(m)
        for apply in ((), ("--apply",)):
            rc, out, err = run("setup", "--folder", str(home / "proj"), *apply)
            assert rc == 2 and "could not be counted" in err and "Windows has no ps" in err and "Nothing changed" in err
    assert not (home / "proj" / ".claude").exists()


# ------------------------------------------------------------------ (b) the python on the PATH: three answers
class Ran:
    def __init__(self, out=b"", code=0, raises=None):
        self.out, self.code, self.raises = out, code, raises

    def __call__(self, argv, **k):
        if self.raises:
            raise self.raises
        return subprocess.CompletedProcess(argv, self.code, self.out, None)


@pytest.mark.parametrize("where,ran,said", [
    ("C:\\Python314\\python.exe", Ran(b"Python 3.14.2\r\n"), "yes"),
    ("C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe", Ran(b"Python 3.13.1\r\n"), "yes"),
    (None, Ran(), "no"),
    ("C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\python.exe",
     Ran(b"Python was not found; run without arguments to install from the Microsoft Store\r\n", 9009), "no"),
    ("C:\\Python38\\python.exe", Ran(b"Python 3.8.10\r\n"), "no"),
    ("C:\\Python314\\python.exe", Ran(raises=subprocess.TimeoutExpired(["python"], 10)), "could not tell"),
    ("C:\\Python314\\python.exe", Ran(raises=PermissionError(13, "Access is denied")), "could not tell"),
    ("C:\\Python314\\python.exe", Ran(b"hello\r\n"), "could not tell"),
    ("C:\\Python314\\python.exe", Ran(b"", 1), "could not tell"),
], ids=["real", "store-python-real", "none", "store-alias", "below-floor", "timeout", "error", "not-a-version",
        "exit-1-silent"])
def test_G10_5_P191_the_python_on_the_path_has_three_answers(where, ran, said):
    got, detail = S.python_on_path(which=lambda name: where, run=ran)
    assert got == said, (got, detail)
    assert detail


def test_G10_5_P191_a_python_that_could_not_be_told_stops_setup_and_takes_no_fallback():
    tried = []
    with pytest.raises(S.Stop) as e:
        S.python_word(probe=lambda: ("could not tell", "python --version did not answer in 10 seconds"),
                      exe="C:\\Python314\\python.exe", short=lambda p: tried.append(p))
    assert "could not tell" in str(e.value) and "did not answer in 10 seconds" in str(e.value)
    assert "Nothing changed" in str(e.value) and e.value.tell and tried == []


# ------------------------------------------------------------------ (iv) every form of setup, said on Windows
@pytest.mark.parametrize("argv,code,words", [
    (("setup",), 2, "this release has setup --minimal only"),
    (("setup", "--apply"), 2, "this release has setup --minimal only"),
    (("setup", "--undo"), 2, "setup --undo goes with --folder DIR"),
], ids=["whole-account-plan", "whole-account-apply", "undo-without-folder"])
def test_G10_5_P191_every_other_form_of_setup_refuses_on_windows_in_its_own_words(world, monkeypatch, argv, code, words):
    home = world["home"]
    before = (home / ".claude" / "settings.json").read_bytes()
    with monkeypatch.context() as m:
        as_windows(m)
        got, out, err = run(*argv)
    assert got == code and words in err, (got, out, err)
    assert (home / ".claude" / "settings.json").read_bytes() == before and not (home / ".pitboard").exists()


def test_G10_5_P191_setup_folder_undo_on_windows_says_it_is_the_old_spelling_of_uninstall(world, monkeypatch):
    home = world["home"]
    (home / "proj").mkdir()
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(os, "kill", lambda *a: (_ for _ in ()).throw(AssertionError("os.kill on Windows")))
        got, out, err = run("setup", "--folder", str(home / "proj"), "--undo")
    assert err.startswith("pitboard: setup --folder DIR --undo is the old spelling of this command. It does the same "
                          "as:\n  "), err
    assert "\n  pitboard " not in err and "uninstall --folder " in err, err     # P163: never a bare `pitboard`


# ------------------------------------------------------------------ P20: setup's two new stops, made to happen whole
def _stops_then_settles(world, monkeypatch, said, exe=None):
    """setup --minimal, the plan and --apply, on Windows with the PATH's python as `said`: each ends 6 with one
    block and changes nothing; then the step as printed (a python on the PATH that answers) and setup ends 0."""
    from test_g6_3_p20_one_block import block_faults
    home = world["home"]
    before = (home / ".claude" / "settings.json").read_bytes()
    faults = []
    with monkeypatch.context() as m:
        as_windows(m)
        m.setattr(S, "python_on_path", lambda: said)
        m.setattr(S, "py_runs", lambda: False)
        if exe:
            m.setattr(sys, "executable", exe)
            m.setattr(S, "short_path", lambda p: None)
        for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply")):
            code, out, err = run(*argv)
            faults += [f"{' '.join(argv)}: {f}" for f in ([f"exit {code}"] if code != 6 else []) + block_faults(err)]
        last = err
    faults += [] if (home / ".claude" / "settings.json").read_bytes() == before else ["the setting changed"]
    faults += [] if not (home / ".pitboard" / "statusline.py").exists() else ["the wrapper was written"]
    with monkeypatch.context() as m:                                     # the step, as printed: python answers
        as_windows(m)
        m.setattr(S, "python_on_path", lambda: ("yes", "C:\\Python314\\python.exe"))
        code, out, err = run("setup", "--minimal", "--apply")
    faults += [] if code == 0 else [f"setup once more after the step: exit {code}\n{out}{err}"]
    assert not faults, "\n".join(faults) + "\n" + last
    return last


def test_G10_5_P191_P20_a_python_that_could_not_be_told_ends_with_one_block_and_its_step_works(world, monkeypatch):
    err = _stops_then_settles(world, monkeypatch, ("could not tell", "python --version did not answer in 10 seconds"))
    flat = " ".join(err.split())                                        # the block wraps its sentence at 100
    assert "did not answer in 10 seconds" in flat and "check that python answers with its version" in flat   # P273


def test_G10_5_P191_P20_a_python_setup_cannot_name_ends_with_one_block_and_its_step_works(world, monkeypatch):
    err = _stops_then_settles(world, monkeypatch, ("no", "there is no python on the PATH"),
                              exe="C:\\Program Files\\Python314\\python.exe")
    assert "there is no python on the PATH" in err and "Add python.exe to PATH" in err


# ------------------------------------------------------------------ (a) a Python path with a space: its short form
@pytest.mark.parametrize("exe,short,word", [
    ("C:\\Python314\\python.exe", None, "C:/Python314/python.exe"),
    ("C:\\Program Files\\Python314\\python.exe", "C:\\PROGRA~1\\PYTHON~1\\python.exe", "C:/PROGRA~1/PYTHON~1/python.exe"),
    ("C:\\Program Files\\Python314\\python.exe", None, None),
    ("C:\\Program Files\\Python314\\python.exe", "C:\\Program Files\\Python314\\python.exe", None),
], ids=["no-space", "short-form", "no-short-form", "short-form-with-space"])
def test_G10_5_P191_a_python_path_with_a_space_is_written_by_its_short_form_or_setup_stops(exe, short, word):
    probe = lambda: ("no", "there is no python on the PATH")   # noqa: E731
    if word:
        assert S.python_word(probe=probe, exe=exe, short=lambda p: short) == word
    else:
        with pytest.raises(S.Stop) as e:
            S.python_word(probe=probe, exe=exe, short=lambda p: short)
        assert S.PY_FIX in e.value.tell[0] and "Nothing changed" in str(e.value)
    assert S.python_word(probe=lambda: ("yes", "C:\\Python314\\python.exe"), exe=exe, short=lambda p: 1 / 0) == "python"


@pytest.mark.parametrize("odd", ["$", "`", '"'])
def test_G10_5_P191_a_home_path_neither_shell_passes_whole_is_refused_before_any_write(tmp_path, monkeypatch, odd):
    monkeypatch.setattr(sys, "platform", "win32")
    with pytest.raises(ValueError) as e:
        S.windows_line(str(tmp_path / f"pb{odd}home"), word="python")
    assert repr(odd) in str(e.value) and "Nothing changed" in str(e.value)


# ------------------------------------------------------------------ the line, run by real shells
def shells():
    """Each shell there is, by its full path, read once when the file is collected: a test's world narrows the PATH,
    and Windows starts a program by the PATH of the process that starts it (seen on CI's Windows leg, 2026-12-05:
    "The system cannot find the file specified" for a bare powershell)."""
    out = []
    bash = W.git_bash() if sys.platform == "win32" else shutil.which("bash")
    if bash:
        out.append(("bash", [bash, "-c"]))
    ps = shutil.which("powershell") if sys.platform == "win32" else None
    if ps:
        out.append(("powershell", [ps, "-NoProfile", "-NonInteractive", "-Command"]))
    return out


SHELLS = shells()
OWN_BASH = W.git_bash() if sys.platform == "win32" else shutil.which("bash")


@pytest.mark.parametrize("given,there,git,want", [
    ("D:\\Tools\\bash.exe", {"D:\\Tools\\bash.exe", W.GIT_BASH_PLACES[0]}, None, "D:\\Tools\\bash.exe"),
    ("D:\\Tools\\SH.EXE", {"D:\\Tools\\SH.EXE"}, None, "D:\\Tools\\SH.EXE"),
    ("D:\\Tools\\python.exe", {"D:\\Tools\\python.exe", W.GIT_BASH_PLACES[0]}, None, W.GIT_BASH_PLACES[0]),
    ("D:\\Gone\\bash.exe", {W.GIT_BASH_PLACES[1]}, None, W.GIT_BASH_PLACES[1]),
    ("Tools\\bash.exe", {"Tools\\bash.exe", W.GIT_BASH_PLACES[0]}, None, W.GIT_BASH_PLACES[0]),
    (None, {W.GIT_BASH_PLACES[0], W.GIT_BASH_PLACES[1]}, None, W.GIT_BASH_PLACES[0]),
    (None, {"E:\\Git\\bin\\bash.exe"}, "E:\\Git\\cmd\\git.exe", "E:\\Git\\bin\\bash.exe"),
    (None, {"E:\\Git\\bin\\bash.exe"}, "E:\\Git\\bin\\git.exe", "E:\\Git\\bin\\bash.exe"),
    (None, {"E:\\Git\\bin\\bash.exe"}, "E:\\Git\\mingw64\\bin\\git.exe", None),
    (None, set(), None, None),
], ids=["given", "given-sh-any-case", "given-not-a-bash", "given-not-there", "given-not-absolute", "standard-place-first",
        "two-above-git", "git-in-bin", "git-in-mingw64", "none"])
def test_G10_5_P191_git_bash_is_found_as_claude_code_finds_it(given, there, git, want):
    """In Claude Code's own order (read in the programs of 2.1.280 and 2.1.336, 2026-12-05): the variable when it names
    a bash or sh by an absolute path (2.1.336) that is there, else on; Git for Windows' two standard places; bin\\bash.exe two folders above the git on the PATH.
    A git found deeper, in <Git>\\mingw64\\bin, leads to no bash that way, as in Claude Code's code."""
    environ = {} if given is None else {"CLAUDE_CODE_GIT_BASH_PATH": given}
    assert W.git_bash(environ, which=lambda n: git if n == "git" else None, isfile=lambda p: p in there) == want


PF7 = "C:\\Program Files\\PowerShell\\7\\pwsh.exe"
STORE = "C:\\Users\\you\\AppData\\Local\\Microsoft\\WindowsApps\\pwsh.exe"
STORE_TARGET = "C:\\Program Files\\WindowsApps\\Microsoft.PowerShell_7.5.4.0_x64__8wekyb3d8bbwe\\pwsh.exe"
DOTNET = "C:\\Users\\you\\.dotnet\\tools\\pwsh.exe"
PS5 = "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
PS_ENV = {"ProgramFiles": "C:\\Program Files", "LOCALAPPDATA": "C:\\Users\\you\\AppData\\Local",
          "USERPROFILE": "C:\\Users\\you", "SYSTEMROOT": "C:\\Windows"}


@pytest.mark.parametrize("on_path,there,links,want", [
    ({"pwsh": "D:\\ps\\pwsh.exe", "powershell": PS5}, {"D:\\ps\\pwsh.exe", PF7, PS5}, {}, "D:\\ps\\pwsh.exe"),
    ({"pwsh": STORE}, {STORE, STORE_TARGET, PS5}, {STORE: STORE_TARGET}, STORE_TARGET),
    ({"pwsh": STORE}, {STORE, PS5}, {}, STORE),
    ({"powershell": PS5}, {PF7, DOTNET, PS5}, {}, PF7),
    ({"powershell": PS5}, {STORE, STORE_TARGET, DOTNET, PS5}, {STORE: STORE_TARGET}, STORE_TARGET),
    ({"powershell": PS5}, {DOTNET, PS5}, {}, DOTNET),
    ({"powershell": PS5}, {PS5}, {}, PS5),
    ({"powershell": "D:\\old\\powershell.exe"}, {"D:\\old\\powershell.exe"}, {}, "D:\\old\\powershell.exe"),
    ({}, set(), {}, None),
], ids=["pwsh-on-path", "store-alias-followed", "store-alias-not-followed-runs-itself", "program-files-7-before-5-1",
        "windowsapps-followed", "dotnet-tools", "windows-powershell-5-1", "powershell-on-path-last", "none"])
def test_G10_5_P191_powershell_is_picked_in_claude_codes_order(on_path, there, links, want):
    """In Claude Code 2.1.336's order (its m(), read in its program on a Linux machine, 2026-12-05; not seen on
    Windows): pwsh on the PATH, its Store alias followed to its file; then pwsh 7 in Program Files, the WindowsApps
    pwsh followed, and .dotnet\\tools; then Windows PowerShell 5.1 in System32; then powershell on the PATH; else none.
    A Store alias Python cannot follow (os.readlink reads symlinks and junctions only) is run itself: it starts the
    same pwsh, never a 5.1 while a pwsh is there. Whether Bun's readlink follows one was not read."""
    def readlink(p):
        if p in links:
            return links[p]
        raise OSError(22, "not a link Python can read", p)
    assert W.power_shell(PS_ENV, which=on_path.get, isfile=lambda p: p in there, readlink=readlink) == want


@pytest.mark.parametrize("env,bypass", [({}, True), ({"CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY": "1"}, False)],
                         ids=["bypass", "respect-execution-policy"])
def test_G10_5_P191_in_powershell_the_own_command_runs_with_claude_codes_arguments(env, bypass):
    """As Claude Code 2.1.336 runs a status line in PowerShell (read, 2026-12-05): -NoProfile -NonInteractive,
    -ExecutionPolicy Bypass unless CLAUDE_CODE_POWERSHELL_RESPECT_EXECUTION_POLICY is set, then -Command with
    ${CLAUDE_PROJECT_DIR}, ${CLAUDE_PLUGIN_ROOT} and ${CLAUDE_PLUGIN_DATA} written ${env:NAME}, and one line after it
    that sets only the exit code. Without Bypass a person's .ps1 stops at Windows' default Restricted policy."""
    argv = W.own_argv("& ${CLAUDE_PROJECT_DIR}/s.ps1 ${CLAUDE_PLUGIN_ROOT} ${CLAUDE_PLUGIN_DATA} $HOME", None,
                      powershell=PS5, environ=env)
    assert argv == [PS5, "-NoProfile", "-NonInteractive"] + (["-ExecutionPolicy", "Bypass"] if bypass else []) + [
        "-Command", "& ${env:CLAUDE_PROJECT_DIR}/s.ps1 ${env:CLAUDE_PLUGIN_ROOT} ${env:CLAUDE_PLUGIN_DATA} $HOME"
        "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }"]


def test_G10_5_P191_with_neither_shell_the_own_command_is_not_run():
    """No Git Bash and no PowerShell: Claude Code stops with an error and shows no own line; the wrapper runs
    nothing and shows the segment alone."""
    ran = []
    assert W.run_own("echo mine", b"{}", bash=None, powershell="", run=lambda *a, **k: ran.append(a)) == b""
    assert ran == []


@pytest.mark.parametrize("command,want", [
    ("~/statusline.sh", "bash ~/statusline.sh"),
    ("  C:/Users/you/s.sh --x", "bash   C:/Users/you/s.sh --x"),
    ('"C:/Users/you b/s.sh" x', 'bash "C:/Users/you b/s.sh" x'),
    ("'C:/a b/s.sh'", "bash 'C:/a b/s.sh'"),
    ("my\\ dir/s.sh", "bash my\\ dir/s.sh"),
    ("s.sh.bak", "s.sh.bak"),
    ("echo s.sh", "echo s.sh"),
    ("bash s.sh", "bash s.sh"),
], ids=["home", "spaces-kept", "double-quoted", "single-quoted", "escaped-space", "not-sh", "sh-not-first", "bash-already"])
def test_G10_5_P191_a_first_word_ending_in_sh_runs_with_bash_before_it(command, want):
    """As Claude Code 2.1.336 does on Windows (its _Ts, read 2026-12-05): the first word, read through quotes and
    backslashes, ends in .sh: "bash " goes before the command as it was given."""
    assert W.own_argv(command, "C:\\Git\\bin\\bash.exe") == ["C:\\Git\\bin\\bash.exe", "-c", want]


@pytest.mark.skipif(not OWN_BASH, reason="needs a bash")
def test_G10_5_P191_statusline_shell_in_the_settings_is_not_read(installed, monkeypatch):
    """A belief about Claude Code 2.1.336, read in its program 2026-12-05: its settings schema's statusLine has no
    shell key, and the parsed settings it runs from drop unknown keys, so Claude Code's own pick decides. A later
    Claude Code that adds the key makes this a question to read again, not a pass."""
    s = installed["home"] / ".claude" / "settings.json"
    d = json.loads(s.read_text())
    d["statusLine"]["shell"] = "powershell"
    s.write_text(json.dumps(d))
    out = io.BytesIO()
    assert W.main(str(installed["pb"]), "echo $((6*7))", stdin=io.BytesIO(sample()), stdout=out, bash=OWN_BASH,
                  python=sys.executable) == 0
    assert out.getvalue().decode("utf-8").rpartition(" · ")[2] == "42", out.getvalue()


def test_G10_5_P191_on_cis_windows_leg_both_shells_run():
    """CI's world only: GitHub's Windows runner has Git for Windows, so there both shells run, Git Bash found as
    Claude Code finds it and PowerShell; a missing Git Bash there must not pass by running fewer shells. A person's
    computer may have no Git Bash: that road, PowerShell alone, is its own world (the PowerShell-only tests below)."""
    if not os.environ.get("GITHUB_ACTIONS"):
        pytest.skip("CI's world only: a computer of a person's may have no Git Bash")
    kinds = [k for k, _ in SHELLS]
    assert kinds == (["bash", "powershell"] if sys.platform == "win32" else ["bash"]), (kinds, OWN_BASH)


@pytest.fixture
def installed(world, monkeypatch):
    """setup on Windows (stood in), and Pit Board's version folder installed where the launcher looks."""
    home = world["home"]
    with monkeypatch.context() as m:
        as_windows(m)
        assert run("setup", "--minimal", "--apply")[0] == 0
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), v / "bin")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}))
    L.resolve(SID, "API Server")
    return world


def redraw(world, shell, data, own_bash=None):
    env = {k: v for k, v in os.environ.items() if k not in ("PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME")}
    if own_bash:
        env["CLAUDE_CODE_GIT_BASH_PATH"] = own_bash
    r = subprocess.run(shell + [setting(world["home"])], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=env, timeout=60)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace")


def sample(name="API Server"):
    return json.dumps({"session_id": SID, "session_name": name, "cwd": "/x", "model": {"id": "m"}},
                      separators=(",", ":")).encode()                   # compact, as Claude Code sends it


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_5_P191_the_line_runs_in_each_shell_with_the_segment_first(installed, kind, shell):
    rc = run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0]
    assert rc == 0
    own_bash = OWN_BASH
    code, out, err = again_while_cut(lambda: redraw(installed, shell, sample(), own_bash),   # P142: a cut is made
                                     lambda got: "1 ask" in got[1])                        # again
    assert code == 0, err
    seg, sep, own = out.rpartition(" · ")
    assert own == "mine" and "1 ask" in seg, out


@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_5_P191_a_segment_past_the_cap_is_cut_and_the_own_line_prints_after_the_mark(installed, kind, shell):
    launch = installed["pb"] / "pitboard" / "launch.py"
    launch.write_text("import subprocess, sys, time\n"
                      "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                      "time.sleep(30)\n")
    own_bash = OWN_BASH
    t0 = time.monotonic()
    code, out, err = redraw(installed, shell, sample(), own_bash)   # one try on purpose: the planted 30 s part is
    assert (code, out) == (0, S.NOT_READ + " · mine"), (out, err)   # cut every time, and the cut is the point (P231)
    assert time.monotonic() - t0 < 15


POWERSHELL = shutil.which("powershell") if sys.platform == "win32" else None


@pytest.mark.skipif(not POWERSHELL, reason="the PowerShell-only world is a Windows one")
def test_G10_5_P191_with_no_git_bash_the_own_command_runs_in_powershell_and_the_segment_shows(installed, monkeypatch):
    """A person's computer with no Git Bash (Part 0: Claude Code 2.1.336 did not require it): the wrapper runs the
    person's own command in PowerShell, as Claude Code would, and the segment still shows first."""
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    monkeypatch.setenv("PATH", os.path.dirname(POWERSHELL) + os.pathsep + os.environ.get("PATH", ""))
    def once():
        out = io.BytesIO()
        assert W.main(str(installed["pb"]), "Write-Output mine", stdin=io.BytesIO(sample()), stdout=out, bash="",
                      python=sys.executable) == 0
        return out.getvalue().decode("utf-8")
    text = again_while_cut(once, lambda t: "1 ask" in t)          # P142: a run the cap cut is made again
    seg, sep, own = text.rpartition(" · ")
    assert own == "mine" and "1 ask" in seg, text


# How Claude Code 2.1.336 starts a status line command (read in its program on a Linux machine, 2026-12-05; Bun's
# spawn keeps Node's rules, so node stands in for it here): with Git Bash, spawn(command, [], {shell: <bash.exe>}),
# which gives bash the arguments -c and the command; with no Git Bash, PowerShell with -NoProfile -NonInteractive
# -ExecutionPolicy Bypass -Command and the command, one line added after it that only sets the exit code. Its _Ts
# (bash) and rJs (PowerShell) are copied below as read.
CLAUDE_CODES_WAY = r"""
const {spawn} = require("child_process");
const spec = JSON.parse(require("fs").readFileSync(process.argv[2], "utf8"));
function _Ts(e) {  // Claude Code's own, as read: the first word ends in .sh -> "bash " before the command
  let n = e.trim(), i = "", o = 0;
  while (o < n.length) {
    let s = n.charAt(o);
    if (s === '"' || s === "'") { let a = n.indexOf(s, o + 1); if (a === -1) { i += n.slice(o + 1); break }
      i += n.slice(o + 1, a); o = a + 1 }
    else if (s === "\\" && o + 1 < n.length) { i += n[o + 1]; o += 2 }
    else if (/\s/.test(s)) break;
    else { i += s; o++ }
  }
  return i.endsWith(".sh") ? `bash ${e}` : e;
}
function rJs(e) {
  for (let o of ["CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA"])
    e = e.replaceAll("${" + o + "}", () => "${env:" + o + "}");
  return e;
}
const p = spec.bash
  ? spawn(_Ts(spec.command), [], {shell: spec.bash, windowsHide: true})
  : spawn(spec.powershell, ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
      rJs(spec.command) + "\n; if (-not $?) { if ($LASTEXITCODE -eq 2) { exit 2 } }"], {windowsHide: true});
const out = [];
p.stdout.on("data", (b) => out.push(b));
p.on("close", () => process.stdout.write(Buffer.concat(out)));
p.stdin.on("error", () => {});  // a command that never reads its input, as Claude Code allows
p.stdin.end(spec.input);
"""
NODE = shutil.which("node")
# A double quote, a single quote, a backslash and a percent sign in each shell's own words.
QUOTED = {"bash": r'''echo "dq\"x sq'y bs\\z 50%"''', "powershell": r"""Write-Output 'dq"x sq''y bs\z 50%'"""}


def claude_codes_way(tmp_path, kind, shell, command, data):
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"command": command, "input": data.decode("utf-8"),
                                "bash": shell[0] if kind == "bash" else None,
                                "powershell": shell[0] if kind == "powershell" else None}), encoding="utf-8")
    script = tmp_path / "claude-codes-way.js"
    script.write_text(CLAUDE_CODES_WAY, encoding="utf-8")
    return W._trim(subprocess.run([NODE, str(script), str(spec)], stdout=subprocess.PIPE, timeout=60).stdout)


def the_wrappers_way(kind, shell, command, data):
    if kind == "bash":
        return W.run_own(command, data, bash=shell[0])
    return W.run_own(command, data, bash=None, powershell=shell[0])


NEEDS_NODE = pytest.mark.skipif(not NODE and not (sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS")),
                                reason="Claude Code's way is run by node here")


@NEEDS_NODE
@pytest.mark.parametrize("kind,shell", SHELLS, ids=[k for k, _ in SHELLS])
def test_G10_5_P191_an_own_command_with_quotes_a_backslash_and_a_percent_prints_as_claude_code_prints_it(
        tmp_path, kind, shell):
    data = sample()
    theirs = claude_codes_way(tmp_path, kind, shell, QUOTED[kind], data)
    ours = the_wrappers_way(kind, shell, QUOTED[kind], data)
    assert ours == theirs, (ours, theirs)
    assert b"50%" in ours and b"\\" in ours and b"'" in ours, ours
    if kind == "bash":
        assert ours == b"dq\"x sq'y bs\\z 50%", ours


@NEEDS_NODE
@pytest.mark.skipif(not OWN_BASH, reason="needs a bash")
def test_G10_5_P191_a_sh_file_with_no_first_line_runs_as_claude_code_runs_it(tmp_path):
    """A .sh with no #! line and no run bit: Claude Code puts "bash " before it (_Ts) and it runs; so must the
    wrapper."""
    sh = tmp_path / "plain.sh"
    sh.write_bytes(b"echo plain\n")
    command, data, shell = sh.as_posix(), sample(), [OWN_BASH, "-c"]
    theirs = claude_codes_way(tmp_path, "bash", shell, command, data)
    ours = the_wrappers_way("bash", shell, command, data)
    assert (ours, theirs) == (b"plain", b"plain")


@NEEDS_NODE
@pytest.mark.parametrize("kind,shell", [s for s in SHELLS if s[0] == "powershell"])
def test_G10_5_P191_in_powershell_the_project_folder_in_braces_prints_as_claude_code_prints_it(tmp_path, monkeypatch,
                                                                                             kind, shell):
    """PowerShell reads ${CLAUDE_PROJECT_DIR} as a variable of its own, empty; Claude Code writes it ${env:...}
    first (rJs), so the folder prints. So must the wrapper."""
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", "C:\\work\\api")
    command, data = "Write-Output \"in ${CLAUDE_PROJECT_DIR}\"", sample()
    theirs = claude_codes_way(tmp_path, kind, shell, command, data)
    ours = the_wrappers_way(kind, shell, command, data)
    assert (ours, theirs) == (b"in C:\\work\\api", b"in C:\\work\\api")


def test_G10_5_P191_P54_a_second_redraw_with_nothing_changed_starts_no_pit_board(installed):
    shell = SHELLS[0][1]
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    for _ in range(2):                    # P86: the first of all keeps its compiled code in update, one of the inputs
        code, first, err = again_while_cut(lambda: redraw(installed, shell, sample()),   # P142: a run the cap cut
                                           lambda got: "1 ask" in got[1])               # keeps no segment: again
    assert code == 0 and first, err
    assert (installed["pb"] / "state" / f"{SID}.seg").exists(), (os.listdir(installed["pb"] / "state"), err)
    launch = installed["pb"] / "pitboard" / "launch.py"
    st = os.stat(launch)
    mark = installed["tmp"] / "started"
    real = launch.read_bytes()
    launch.write_bytes(b"open(%r, 'a').write('x')\n" % str(mark).encode() + real)
    os.utime(launch, ns=(st.st_atime_ns, st.st_mtime_ns))       # the kept segment names the copy: as it was
    code, second, err = redraw(installed, shell, sample())
    assert (code, second) == (0, first) and not mark.exists(), err


def test_G10_5_P191_P54_status_keeps_the_segment_where_python_has_no_environb(installed, monkeypatch):
    """Windows' Python has no os.environb: the name the wrapper hands over is read from os.environ there."""
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    monkeypatch.delattr(os, "environb", raising=False)
    monkeypatch.setenv("PITBOARD_HOME", str(installed["pb"]))
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", "API Server")
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(sample().decode()))
    out = io.StringIO()
    rc = cli.main(["status"], stdout=out, stderr=io.StringIO())
    assert rc == 0 and "1 ask" in out.getvalue(), out.getvalue()
    assert (installed["pb"] / "state" / f"{SID}.seg").exists()


# ------------------------------------------------------------------ the cut, as the sh wrapper cuts
CUTS = [
    '{"session_id":"abc-1","session_name":"Plain"}',
    '{"session_id":"abc-1","session_name":"Say \\"hi\\" now"}',
    '{"session_id":"abc-1","session_name":"ends in \\\\"}',
    '{"session_id":"abc-1","session_name": "space after colon"}',
    '{"session_id":"abc-1","session_name":null}',
    '{"session_id":"abc-1"}',
    '{"session_id":"ABC","session_name":"x"}',
    '{"session_id":"a","session_id":"b","session_name":"x"}',
    '{"session_id":"abc-1","session_name":"x","o":{"session_name":"y"}}',
    '{"session_id":"abc-1","session_name":"unclosed',
    '{"session_id":"abc-1","session_name":"é·1 \\\\\\"q"}',
]


@pytest.mark.skipif(not shutil.which("sh"), reason="the sh wrapper's own cut needs sh")
@pytest.mark.parametrize("text", CUTS)
def test_G10_5_P191_the_windows_wrapper_cuts_the_id_and_name_as_the_sh_wrapper_does(tmp_path, text):
    script = "\n".join(["in=$(cat; printf x); in=${in%x}"] + S.segment_read_lines(str(tmp_path))[1:7]
                       + ['printf "%s|%s|%s" "$sid" "$nm" "$nok"'])
    cut = tmp_path / "cut.sh"                  # a file, not -c: a Windows command line would carry its quotes
    cut.write_bytes(script.encode("utf-8"))    # its own way (seen on CI's Windows leg, 2026-12-05: 'Plain"')
    r = subprocess.run(["sh", str(cut)], input=text.encode(), stdout=subprocess.PIPE, timeout=30)
    sid, nm, nok = r.stdout.decode().split("|")
    got = W.cut_id_and_name(text)
    assert (got[0], got[2]) == (sid, nok == "1") and (not got[2] or got[1] == nm), (got, (sid, nm, nok))


# ------------------------------------------------------------------ the kept segment's checks
def kept(tmp_path, head=None, name="API Server", seg="SEG", deps=(), end=b"\n"):
    st = tmp_path / "state"
    st.mkdir(exist_ok=True)
    head = head or f"{W.SEG_MARK} {__version__} 2000 1000 0 {len(deps)}"
    body = b"\n".join([head.encode(), name.encode(), seg.encode()] + [d.encode() for d in deps]) + end
    (st / "s1.seg").write_bytes(body)
    os.utime(st / "s1.seg", ns=(1500 * 10**9, 1500 * 10**9))
    return W.kept_segment(str(tmp_path), "s1", "API Server", now=1500, plain=False)


def test_G10_5_P191_the_kept_segment_is_shown_only_when_every_check_holds(tmp_path):
    old, gone = tmp_path / "old", tmp_path / "gone"
    old.write_text("x")
    os.utime(old, ns=(1000 * 10**9, 1000 * 10**9))
    assert kept(tmp_path, deps=(f"+ {old}", f"- {gone}")) == "SEG"
    assert kept(tmp_path, head=f"{W.SEG_MARK} {__version__} 1500 1000 0 0") is None          # true until now: no more
    assert kept(tmp_path, head=f"{W.SEG_MARK} {__version__} 2000 1600 0 0") is None          # kept after now
    assert kept(tmp_path, head=f"{W.SEG_MARK} {__version__} 2000 1000 1 0") is None          # NO_COLOR otherwise
    assert kept(tmp_path, head=f"{W.SEG_MARK} {__version__} 2000 1000 0 3", deps=(f"- {gone}",)) is None
    assert kept(tmp_path, name="Another") is None
    assert kept(tmp_path, deps=(f"- {old}",)) is None                                        # came since
    assert kept(tmp_path, deps=(f"+ {gone}",)) is None                                       # went since
    os.utime(old, ns=(1500 * 10**9, 1500 * 10**9))
    assert kept(tmp_path, deps=(f"+ {old}",)) is None                                        # the same time: changed
    assert kept(tmp_path, deps=("? x",)) is None
    assert kept(tmp_path, end=b"") is None                                                   # its last line not ended
    assert W.kept_segment(str(tmp_path), "none", "API Server", now=1500, plain=False) is None


# ------------------------------------------------------------------ (d) the cap, nested in a job of the test's own
def _job_inner(root, pidfile, errfile):
    """The code Pit Board's process runs in the job test. The grandchild's code is made first and put in whole with
    %r, so no path's quotes end the string around it."""
    child = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
             "open(%r, 'w').write(str(p.pid)); time.sleep(60)") % pidfile
    return ("import os, sys, time, traceback; sys.path.insert(0, %r)\n"
            "try:\n"
            "    from pitboard import winline\n"
            "    t = time.monotonic()\n"
            "    code, out = winline.capped([sys.executable, '-c', %r], b'', seconds=2)\n"
            "    print(code, round(time.monotonic() - t))\n"
            "except BaseException:\n"
            "    open(%r, 'w').write(traceback.format_exc())\n") % (root, child, errfile)


def test_G10_5_P191_the_job_tests_code_compiles_with_a_windows_path():
    """A syntax error in the job test's code ends its process before the try that writes what failed: no output and
    no file (seen on CI's Windows leg, 2026-12-05: ([], '')). So its code and the grandchild's are compiled here, on
    every leg, with a Windows path."""
    import ast
    t = "D:\\a\\_temp\\t0\\"
    inner = _job_inner("D:\\a\\pit-board", t + "grandchild.pid", t + "inner-error.txt")
    calls = [n for n in ast.walk(ast.parse(inner)) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "capped"]
    child = calls[0].args[0].elts[2].value
    compile(child, "child", "exec")
    assert repr(t + "grandchild.pid") in child


@pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects: the Windows leg")
def test_G10_5_P191_the_cap_cuts_once_when_pit_board_itself_already_runs_in_a_job(tmp_path):
    pidfile = tmp_path / "grandchild.pid"
    errfile = tmp_path / "inner-error.txt"     # Pit Board's process has no stderr here (P54): it writes what failed
    inner = _job_inner(ROOT, str(pidfile), str(errfile))
    p, job, k = W._start_in_job([sys.executable, "-c", inner], dict(os.environ))   # Pit Board's process, in a job
    try:
        out = p.communicate(timeout=60)[0].decode().split()
    finally:
        if job is not None:
            k.CloseHandle(job)
    said = errfile.read_text() if errfile.exists() else ""
    assert job is not None and len(out) == 2 and out[0] == "124" and int(out[1]) < 10, (out, said)
    from pitboard import folder as F
    deadline = time.monotonic() + 10
    while F._lives_on_windows(int(pidfile.read_text())) and time.monotonic() < deadline:
        time.sleep(0.2)
    assert not F._lives_on_windows(int(pidfile.read_text()))


def test_G10_5_P191_the_cap_cuts_a_child_that_runs_past_it(tmp_path):
    t0 = time.monotonic()
    assert W.capped([sys.executable, "-c", "import time; time.sleep(30)"], b"", seconds=1) == (124, b"")
    assert time.monotonic() - t0 < 10
    assert W.capped([sys.executable, "-c", "import sys; sys.stdout.write(sys.stdin.read())"], b"in", seconds=20) \
        == (0, b"in")
