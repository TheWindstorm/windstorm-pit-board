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

from conftest import NO_CLAUDE_PATH
from pitboard import __version__, cli, lane as L, leave, setup as S
try:
    from pitboard import winline as W
except ImportError:                                  # RED-FIRST COPY ONLY: the old tree has no winline
    W = None
for _n in ("python_on_path", "python_word", "windows_line", "PY_FIX", "capped"):   # RED-FIRST COPY ONLY: the old
    if not hasattr(S, _n):                                                              # tree lacks these; a test
        setattr(S, _n, None)                                                            # fails on what it does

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
        w = pb / "statusline.py"
        assert w.exists() and not (pb / "statusline.sh").exists()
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
    assert err.startswith("pitboard: setup --folder DIR --undo is the old spelling of this command, which does the "
                          "same:\n  pitboard uninstall --folder DIR --apply\n"), err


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
    assert "did not answer in 10 seconds" in err and "python --version answers in a terminal" in err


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
    out = []
    bash = W.git_bash() if sys.platform == "win32" and W else shutil.which("bash")
    if bash:
        out.append(("bash", [bash, "-c"]))
    if sys.platform == "win32":
        out.append(("powershell", ["powershell", "-NoProfile", "-NonInteractive", "-Command"]))
    return out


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


@pytest.mark.parametrize("kind,shell", shells(), ids=[k for k, _ in shells()])
def test_G10_5_P191_the_line_runs_in_each_shell_with_the_segment_first(installed, kind, shell):
    rc = run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0]
    assert rc == 0
    own_bash = (W.git_bash() if sys.platform == "win32" else shutil.which("bash"))
    code, out, err = redraw(installed, shell, sample(), own_bash)
    assert code == 0, err
    seg, sep, own = out.rpartition(" · ")
    assert own == "mine" and "1 ask" in seg, out


@pytest.mark.parametrize("kind,shell", shells(), ids=[k for k, _ in shells()])
def test_G10_5_P191_a_segment_past_the_cap_is_cut_and_the_own_line_prints_alone(installed, kind, shell):
    launch = installed["pb"] / "pitboard" / "launch.py"
    launch.write_text("import subprocess, sys, time\n"
                      "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
                      "time.sleep(30)\n")
    own_bash = (W.git_bash() if sys.platform == "win32" else shutil.which("bash"))
    t0 = time.monotonic()
    code, out, err = redraw(installed, shell, sample(), own_bash)
    assert (code, out) == (0, "mine"), (out, err)
    assert time.monotonic() - t0 < 15


def test_G10_5_P191_P54_a_second_redraw_with_nothing_changed_starts_no_pit_board(installed):
    shell = shells()[0][1]
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    code, first, err = redraw(installed, shell, sample())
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
    r = subprocess.run(["sh", "-c", script], input=text.encode(), stdout=subprocess.PIPE, timeout=30)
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
@pytest.mark.skipif(sys.platform != "win32", reason="Windows job objects: the Windows leg")
def test_G10_5_P191_the_cap_cuts_once_when_pit_board_itself_already_runs_in_a_job(tmp_path):
    pidfile = tmp_path / "grandchild.pid"
    inner = ("import os, sys, time; sys.path.insert(0, %r); from pitboard import winline\n"
             "t = time.monotonic()\n"
             "code, out = winline.capped([sys.executable, '-c', 'import os, subprocess, sys, time;"
             "p = subprocess.Popen([sys.executable, \"-c\", \"import time; time.sleep(60)\"]);"
             "open(%r, \"w\").write(str(p.pid)); time.sleep(60)'], b'', seconds=2)\n"
             "print(code, round(time.monotonic() - t))\n") % (ROOT, str(pidfile))
    p, job, k = W._start_in_job([sys.executable, "-c", inner], dict(os.environ))   # Pit Board's process, in a job
    try:
        out = p.communicate(timeout=60)[0].decode().split()
    finally:
        if job is not None:
            k.CloseHandle(job)
    assert job is not None and out[0] == "124" and int(out[1]) < 10, out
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
