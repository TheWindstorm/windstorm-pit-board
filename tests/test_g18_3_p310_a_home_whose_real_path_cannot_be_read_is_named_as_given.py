"""P310: where the real path of Pit Board's home cannot be read, the lines 0.1.6 added that compare it with another
place (the copy a printed Windows line names, the uninstall step for a home on Windows, the fixed line when no version
runs) never end in an error and never judge two places the same or not by their text: the line names the given home
explicitly, and a hook keeps its text.

Read 2026-12-15 on a Windows 11 seat (a standard user, a junction the account made in its own temp folder): Python's
os.path.realpath, Path.resolve and os.stat through it raise OSError 22 with Windows error 448 ("the path cannot be
traversed because it contains an untrusted mount point") on Python 3.9, 3.13 and 3.14. Release 0.1.6 compares real
paths with no handler in leave.py's _again_argv (on Windows every output that names a pitboard line reaches it: a
command's own text, a hook's context, the status line), in leave.py's next_step on Windows (P306's line) and in
launch.py's _nowhere: each would end in a traceback, and a hook would lose its text.

The stand-in world, on every system: os.path.realpath raises that OSError for a path under the home (and for the home
itself); Windows is stood in (os.name nt) around the call only where the road is Windows' own.
"""
import builtins
import io
import os
import sys

import pytest

from pitboard import launch, leave as L
import winform as W
from test_g21_p184_windows_lines_name_python import _home, _nt, _step

UNTRUSTED = "The path cannot be traversed because it contains an untrusted mount point"


@pytest.fixture
def win(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    return home


def _refuse_under(monkeypatch, *tops):
    """os.path.realpath raises Windows' 448 for each top and every path under it, as the seat's did."""
    real = os.path.realpath
    tops = [os.path.abspath(str(t)) for t in tops]

    def realpath(p, *a, **k):
        q = os.path.abspath(os.fspath(p))
        if any(q == t or q.startswith(t + os.sep) for t in tops):
            raise OSError(22, UNTRUSTED, q, 448)
        return real(p, *a, **k)
    monkeypatch.setattr(os.path, "realpath", realpath)



def _refuse_reads_under(monkeypatch, *tops):
    """The rest of the seat's world as read 12-15 at an ssh logon (Windows 11, Python 3.10 and 3.14): through the
    link os.stat, listdir and scandir raise OSError 22 with Windows error 448, open() raises OSError 22 with no Windows
    error, so exists, isdir and isfile answer False."""
    tops = [os.path.abspath(str(t)) for t in tops]

    def refused(real_f, winerror, msg):
        def f(p, *a, **k):
            q = os.path.abspath(os.fspath(p)) if isinstance(p, (str, bytes, os.PathLike)) else None
            if q is not None and any(q == t or q.startswith(t + os.sep) for t in tops):
                raise OSError(22, msg, q, winerror)
            return real_f(p, *a, **k)
        return f
    for mod, name, winerror, msg in ((os, "stat", 448, UNTRUSTED), (os, "listdir", 448, UNTRUSTED),
                                     (os, "scandir", 448, UNTRUSTED), (builtins, "open", None, "Invalid argument"),
                                     (io, "open", None, "Invalid argument")):
        monkeypatch.setattr(mod, name, refused(getattr(mod, name), winerror, msg))

    def absent(real_f):                       # on Windows 3.12 and newer these are nt's own and do not call os.stat
        def f(p, *a, **k):
            q = os.path.abspath(os.fspath(p)) if isinstance(p, (str, bytes, os.PathLike)) else None
            if q is not None and any(q == t or q.startswith(t + os.sep) for t in tops):
                return False
            return real_f(p, *a, **k)
        return f
    for name in ("exists", "isfile", "isdir"):
        monkeypatch.setattr(os.path, name, absent(getattr(os.path, name)))

def test_G18_3_P310_the_world_stands_in_for_the_seat(win, monkeypatch):
    """The stand-in refuses the home's real path as the seat did, and leaves other places alone."""
    h = _home(win / "other-pb")
    _refuse_under(monkeypatch, h)
    with pytest.raises(OSError) as e:
        os.path.realpath(str(h / "pitboard" / "launch.py"))
    assert e.value.errno == 22 and UNTRUSTED in str(e.value)
    assert os.path.realpath(str(win)) == os.path.realpath(str(win))


@pytest.mark.parametrize("launcher", [True, False], ids=["with-launcher", "launch-py-gone"])
def test_G18_3_P310_on_windows_the_uninstall_step_for_a_home_whose_real_path_cannot_be_read_names_that_home(
        win, monkeypatch, launcher):
    """P306's line: the step for a home that is not the default one sets PITBOARD_HOME to it in each shell's form, also
    where neither real path can be read. The default home's step, its real path refused, is not judged the default by
    its text: it names the home and sets PITBOARD_HOME to it too, which is right whichever it is."""
    other = _home(win / "other-pb", launcher)
    default = _home(win / ".pitboard", launcher)
    _refuse_under(monkeypatch, other, default)
    for h in (other, default):
        target = h / "pitboard" / ("launch.py" if launcher else "leave.py")
        cmds = [[sys.executable, "-I", str(target)] + (["uninstall", "--apply"] if launcher else ["--apply"])]
        with _nt(monkeypatch):
            lines, tell, line = _step(h)
        assert line == W.said_for_home(cmds, str(h), L.NO_CMD_LINE), line


@pytest.mark.parametrize("spelling", ["trailing separator", "through a sub folder and back"])
def test_G18_3_P310_a_second_spelling_of_the_default_home_with_its_real_path_refused_gets_the_explicit_line(
        win, monkeypatch, spelling):
    """The default home given by another spelling of its path, its real path refused: the step is the explicit line
    that names the home and sets PITBOARD_HOME to it in each shell's form, never the default's line judged by text."""
    default = _home(win / ".pitboard")
    (win / "sub").mkdir()
    given = str(default) + os.sep if spelling == "trailing separator" else os.path.join(str(win), "sub", "..",
                                                                                         ".pitboard")
    _refuse_under(monkeypatch, default)
    launch_py = os.path.join(os.path.abspath(given), "pitboard", "launch.py")      # named by its full path
    cmds = [[sys.executable, "-I", launch_py, "uninstall", "--apply"]]
    with _nt(monkeypatch):
        lines, tell, line = _step(given)
    assert line == W.said_for_home(cmds, os.path.abspath(given), L.NO_CMD_LINE), line
    assert "PITBOARD_HOME" in line, line


@pytest.mark.parametrize("pitboard_home", [False, True], ids=["default-home", "pitboard-home-set"])
def test_G18_3_P310_on_windows_a_line_named_beside_a_message_names_the_given_homes_copy(win, monkeypatch,
                                                                                         pitboard_home):
    """ps_beside, the one road of every command's output, a hook's context and the status line on Windows: the
    message keeps its words and ends with PowerShell's line for Python on the given home's launch.py."""
    h = _home(win / ("other-pb" if pitboard_home else ".pitboard"))
    if pitboard_home:
        monkeypatch.setenv("PITBOARD_HOME", str(h))
    _refuse_under(monkeypatch, h)
    text = "Next: run `pitboard board` to see the asks."
    with _nt(monkeypatch):
        said = L.ps_beside(text, str(h))
        argv = L._again_argv([str(h)])
    assert said.startswith(text) and said != text, said
    assert argv[-1] == str(h / "pitboard" / "launch.py"), argv
    assert str(h / "pitboard" / "launch.py") in said, said


def test_G18_3_P310_on_windows_a_hooks_context_keeps_its_text(win, monkeypatch):
    """The hooks' context (hooks._context, P298's road) on Windows with the home's real path refused: its text is
    there, not lost to an error the hook only logs."""
    from pitboard import hooks
    h = _home(win / ".pitboard")
    monkeypatch.setenv("PITBOARD_HOME", str(h))
    _refuse_under(monkeypatch, h)
    with _nt(monkeypatch):
        out = hooks._context("UserPromptSubmit", ["A1 is open: `pitboard show A1`"])
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert ctx.startswith("A1 is open: `pitboard show A1`") and str(h / "pitboard" / "launch.py") in ctx, ctx


@pytest.mark.parametrize("own", [True, False], ids=["the-homes-copy", "a-plugin-folder"])
def test_G18_3_P310_no_version_runs_and_the_real_path_cannot_be_read_the_fixed_line_is_said(win, monkeypatch, capsys,
                                                                                            own):
    """launch.py's _nowhere (P232): leave.py cannot be loaded, and the folder's or the home's real path cannot be read:
    whether the folder is the home's is not known, so the fixed line names the folder and no folder or file to take
    away, exit 1, no traceback, for the home's own folder and for a plugin folder alike."""
    home = win / ".pitboard"
    folder = home if own else win / "cache" / "pb" / "0.1.6"
    (folder / "pitboard").mkdir(parents=True)
    (folder / "pitboard" / "launch.py").write_text("# launch\n")
    leave_py = folder / "pitboard" / "leave.py"
    leave_py.write_text("def (:\n")                                          # not whole: SyntaxError
    monkeypatch.setattr(launch, "_leave_path", lambda setup=False: str(leave_py))
    _refuse_under(monkeypatch, home, folder)
    assert launch._nowhere(["board"], None, False) == 1
    err = capsys.readouterr().err
    assert err.startswith("pitboard: Pit Board's ") and "not whole" in err and str(folder) in err, err
    assert "Pit Board's folder " + str(folder) + " is not whole" in err, err       # not known: never "copy in"
    assert "take away" not in err and "start a new Claude Code session" not in err, err   # nothing to take away


def test_G18_3_P310_in_the_seats_whole_world_no_line_ends_in_an_error(win, monkeypatch):
    """The seat's whole world (open() and stat refused too, so the home's files read as absent): the uninstall step and
    a named line still come with no error, and a hook keeps its text. Which copy they name there is a row of 0.1.7."""
    from pitboard import hooks
    h = _home(win / ".pitboard")
    monkeypatch.setenv("PITBOARD_HOME", str(h))
    _refuse_under(monkeypatch, h)
    _refuse_reads_under(monkeypatch, h)
    launch_py = str(h / "pitboard" / "launch.py")
    with pytest.raises(OSError) as e:
        open(launch_py, "rb")
    assert e.value.errno == 22 and getattr(e.value, "winerror", None) is None and not os.path.exists(launch_py)
    text = "A1 is open: `pitboard show A1`"
    with _nt(monkeypatch):
        lines, tell, line = _step(h)
        said = L.ps_beside(text, str(h))
        ctx = hooks._context("UserPromptSubmit", [text])["hookSpecificOutput"]["additionalContext"]
    assert line and said.startswith(text) and said != text, (line, said)
    assert ctx.startswith(text) and "launch.py" in ctx, ctx


# Found 2026-12-18 (read in the code): two compares from 0.1.5 on P310's own roads. leave.py's _again read the real
# paths before its Windows branch, so uninstall's road where Claude Code was not found ended in an error before its
# Windows line; launch.py's _seat compared the home a copy sits in with the default home by real path on every call,
# hooks included.

@pytest.mark.parametrize("pitboard_home", [False, True], ids=["default-home", "pitboard-home-set"])
def test_G18_3_P310_on_windows_the_copy_to_run_again_is_named_with_the_homes_real_path_refused(win, monkeypatch,
                                                                                                pitboard_home):
    """_again, which uninstall's road where Claude Code was not found calls first: on Windows, with the home's real
    path refused, it hands Python on the given home's launch.py, no error."""
    h = _home(win / ("other-pb" if pitboard_home else ".pitboard"))
    if pitboard_home:
        monkeypatch.setenv("PITBOARD_HOME", str(h))
    _refuse_under(monkeypatch, h)
    with _nt(monkeypatch):
        again = L._again([str(h)])
        argv = L._again_argv([str(h)])
    assert argv[-1] == str(h / "pitboard" / "launch.py"), argv
    assert str(h / "pitboard" / "launch.py") in str(again), again


@pytest.mark.parametrize("where", ["another-home", "the-default-home"])
def test_G18_3_P310_a_homes_copy_acts_for_its_home_when_the_default_homes_real_path_cannot_be_read(win, monkeypatch,
                                                                                                   where):
    """_seat (P134), on every launcher call with PITBOARD_HOME not set: where whether the copy's home is the default
    one cannot be told, the copy acts for the home it sits in (right whichever it is), no error."""
    own = win / ("other-pb" if where == "another-home" else ".pitboard")
    (own / "pitboard").mkdir(parents=True)
    (own / "pitboard" / "copied-from").write_text("x\n")
    for v in ("PITBOARD_HOME", "PITBOARD_LAUNCH_HOME"):
        monkeypatch.setenv(v, "")                      # put back as it was after the test, then not set for it
        monkeypatch.delenv(v)
    _refuse_under(monkeypatch, win / ".pitboard")
    assert launch._seat(str(own), ["hook", "session-start"]) is None
    assert os.environ.get("PITBOARD_HOME") == os.environ.get("PITBOARD_LAUNCH_HOME") == str(own)
    # cli.cmd_setup's read (P132, P134): the mark the launcher set is no setting of the person's, so the words never
    # call it their own PITBOARD_HOME, also where the copy sits in the default home itself
    assert not (bool(os.environ.get("PITBOARD_HOME"))
                and os.environ.get("PITBOARD_LAUNCH_HOME") != os.environ.get("PITBOARD_HOME"))
