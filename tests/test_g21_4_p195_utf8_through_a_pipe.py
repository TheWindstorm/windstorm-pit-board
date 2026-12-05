"""P195 (G21.4): every program the launcher reaches writes UTF-8, and every program Pit Board reads is read as UTF-8.

Read 2026-12-05 in the 0.1.5 release head: Python on Windows writes a pipe in the console's code page (cp1252 on
GitHub's runner, strict) and reads a program's output in it too. cli.main sets its own streams to UTF-8 first, but
`pitboard uninstall` never reaches it: the launcher runs leave.py's main itself, and neither sets its streams (the
launcher runs Python with -I, so PYTHONUTF8 is not read). An agent's Bash runs it through a pipe: a path holding a
character outside cp1252 stopped it with UnicodeEncodeError. And Claude Code's output was read with text=True and no
encoding, so in cp1252: its error mark "✘" was read as "âœ˜" and shown so, and a "●" stopped the read.

The first test runs the launcher's uninstall as an agent runs it, on every system; its red can only be seen where a
pipe is not UTF-8 (CI's Windows leg), where the path stops it first. The second runs it with every path plain and its
output UTF-8, as a console takes it, so the garbled mark shows alone there, with no stop. The third runs it through a
pipe with every path plain and a "●" in Claude Code's output, so the read stop shows alone there. The fourth makes the
launcher's own stdout cp1252 strict before it starts, so the writing half is red on every system. The fifth hands
leave.py an answer whose reader failed (None), on every system: it is said, never shown empty. The sixth reads the
code: each program Pit Board reads as text, and each main the launcher reaches.
"""
import ast
import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import NO_CLAUDE_PATH
from pitboard import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK_LINE = "✘ Failed to uninstall plugin \"windstorm-pit-board@thewindstorm\": made to fail here"
DOT_LINE = "● Checked the plugin list"
NOT_CP1252 = "ł"                                               # Polish; in cp1250, not in cp1252
STAND_IN = r'''import os, sys
args = sys.argv[1:]
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "says.txt"), "rb") as f:
    says = f.read()
if args[:2] == ["plugin", "uninstall"]:
    sys.stderr.buffer.write(says)                              # Claude Code writes UTF-8 whatever the console's page
    sys.stderr.buffer.flush()
    sys.exit(1)
sys.exit(0)
'''


def _stand_in(folder, says):
    """A stand-in claude on the PATH: a .cmd on Windows (PATHEXT finds it), a sh file elsewhere, both running a
    Python file beside it that prints `says` as Claude Code's error."""
    folder.mkdir()
    (folder / "claude_stand_in.py").write_text(STAND_IN, encoding="utf-8")
    (folder / "says.txt").write_bytes(says.encode("utf-8"))
    if sys.platform == "win32":
        (folder / "claude.cmd").write_text('@"%s" "%s" %%*\r\n' % (sys.executable, folder / "claude_stand_in.py"),
                                           encoding="ascii")
    else:
        p = folder / "claude"
        p.write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, folder / "claude_stand_in.py"),
                     encoding="utf-8")
        p.chmod(0o755)


def _installed(tmp_path, folder):
    """A made account with Pit Board installed for the user, and Pit Board's home outside the account's home under
    `folder`."""
    home = tmp_path / "home"
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), v / "bin")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}), encoding="utf-8")
    pb = tmp_path / folder / "pb"
    (pb / "lanes").mkdir(parents=True)
    proj = tmp_path / "proj"
    proj.mkdir()
    env = {"PATH": str(tmp_path / "standin") + os.pathsep + NO_CLAUDE_PATH, "HOME": str(home),
           "USERPROFILE": str(home), "PITBOARD_MACHINE": "studio-1", "PITBOARD_HOME": str(pb)}
    if sys.platform == "win32":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "PATHEXT", "COMSPEC") if k in os.environ})
        env.update(HOMEDRIVE=os.path.splitdrive(str(home))[0], HOMEPATH=os.path.splitdrive(str(home))[1])
    return {"home": home, "v": v, "pb": pb, "proj": proj, "env": env, "tmp": tmp_path}


@pytest.fixture
def installed(tmp_path):
    """Pit Board's home under a folder whose name holds a character outside cp1252, so the plan prints it whole."""
    return _installed(tmp_path, "kie" + NOT_CP1252 + "basa")


@pytest.fixture
def installed_plain(tmp_path):
    """Pit Board's home under a folder whose name is plain ASCII, so nothing Pit Board writes itself can stop."""
    return _installed(tmp_path, "kielbasa")


def _uninstall(installed, *more):
    """The launcher as bin/pitboard starts it, from the person's project folder, its output pipes as in an agent's
    Bash: (exit code, its whole output read as UTF-8)."""
    r = subprocess.run([sys.executable, "-I", str(installed["v"] / "pitboard" / "launch.py"), "uninstall", *more],
                       cwd=str(installed["proj"]), env=installed["env"], stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")


STOPS = ("Traceback", "UnicodeEncodeError", "UnicodeDecodeError", "âœ", "�")


@pytest.mark.parametrize("says", [MARK_LINE + "\n", DOT_LINE + "\n" + MARK_LINE + "\n"], ids=["mark", "dot-and-mark"])
def test_G21_4_P195_the_launchers_uninstall_through_a_pipe_writes_and_reads_utf8(installed, says):
    _stand_in(installed["tmp"] / "standin", says)
    code, said = _uninstall(installed)                             # the plan: it prints Pit Board's home whole
    assert [s for s in STOPS if s in said] == [] and NOT_CP1252 in said, said
    code, said = _uninstall(installed, "--apply")                 # Claude Code's own error, read and relayed whole
    assert [s for s in STOPS if s in said] == [], said
    assert MARK_LINE in said, said


def _launcher_with_streams(installed, encoding, *args):
    """The launcher run in a child whose stdout and stderr are `encoding`, strict, before the launcher starts: (its
    whole output read as UTF-8). cp1252 is what Windows' Python gives a pipe; UTF-8 is what a console takes (PEP 528),
    where every character reaches the person as it is."""
    launch = str(installed["v"] / "pitboard" / "launch.py")
    prog = ("import io, runpy, sys\n"
            "for n in ('stdout', 'stderr'):\n"
            "    s = getattr(sys, n)\n"
            "    setattr(sys, n, io.TextIOWrapper(s.buffer, encoding=%r, errors='strict', line_buffering=True))\n"
            "sys.argv = [%r] + %r\n"
            "runpy.run_path(%r, run_name='__main__')\n") % (encoding, launch, ["uninstall", *args], launch)
    r = subprocess.run([sys.executable, "-I", "-c", prog], cwd=str(installed["proj"]), env=installed["env"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    return (r.stdout + r.stderr).decode("utf-8", "replace")


def test_G21_4_P195_claude_codes_error_mark_is_read_whole_where_every_path_is_plain(installed_plain):
    """The reading half alone: every path plain ASCII, so no write can stop, and the launcher's output UTF-8 as a
    console takes it. Claude Code's "✘", read in cp1252, comes back as "âœ˜" and reaches the person so. (Through a
    cp1252 pipe the same three characters are written back as Claude Code's own bytes, so only a console shows it.)"""
    _stand_in(installed_plain["tmp"] / "standin", MARK_LINE + "\n")
    said = _launcher_with_streams(installed_plain, "utf-8", "--apply")
    assert [s for s in ("Traceback", "UnicodeEncodeError", "UnicodeDecodeError") if s in said] == [], said
    assert "âœ" not in said and MARK_LINE in said, said


def test_G21_4_P195_a_character_cp1252_cannot_read_never_stops_the_uninstall(installed_plain):
    """The read stop alone: every path plain ASCII, through a pipe as an agent runs it, and Claude Code's output
    holding "●" (its last byte, 0x8f, is no character in cp1252): read in cp1252 the read itself stops with
    UnicodeDecodeError and the uninstall goes no further; read as UTF-8, Claude Code's error line comes through whole."""
    _stand_in(installed_plain["tmp"] / "standin", DOT_LINE + "\n" + MARK_LINE + "\n")
    code, said = _uninstall(installed_plain, "--apply")
    assert [s for s in ("Traceback", "UnicodeEncodeError", "UnicodeDecodeError") if s in said] == [], said
    assert MARK_LINE in said, said


def test_G21_4_P195_an_answer_that_could_not_be_read_is_said_never_shown_empty(monkeypatch):
    """A reader that failed hands back None (on Windows, "●" read in cp1252 did): leave.py says Claude Code's answer
    could not be read, with whatever else was read, and never takes the missing answer for an empty one."""
    from pitboard import leave as L
    monkeypatch.setattr(L, "other_config", lambda: None)
    monkeypatch.setattr(L, "claude_path", lambda: "claude")
    words = "Claude Code's answer could not be read"

    def answers(code, out, err):
        return lambda argv, **kw: subprocess.CompletedProcess(argv, code, out, err)

    for out, err in ((None, None), ("", None), (None, "")):
        ok, tail, missing = L.claude(["plugin", "uninstall", "x"], ".", answers(1, out, err))
        assert (ok, missing) == (False, False) and tail.startswith(words), (out, err, tail)
    ok, tail, missing = L.claude(["plugin", "uninstall", "x"], ".", answers(1, None, MARK_LINE + "\n"))
    assert tail.startswith(words) and MARK_LINE in tail, tail          # what could be read is said too
    said = []
    assert L.claude(["plugin", "uninstall", "x"], ".", answers(0, None, None), said)[0] is True
    assert said == [words]


def test_G21_4_P195_the_launcher_sets_its_own_streams_before_it_writes(installed):
    """The launcher's stdout and stderr made cp1252 strict before it starts, as Windows' Python gives a pipe: on
    every system, the plan (which prints Pit Board's home, a path holding ł) is written whole, as UTF-8."""
    _stand_in(installed["tmp"] / "standin", MARK_LINE + "\n")
    said = _launcher_with_streams(installed, "cp1252")
    assert [s for s in STOPS if s in said] == [] and NOT_CP1252 in said, said


# ------------------------------------------------------------------------------------------------- the code, read

MAINS = ("launch.py", "leave.py", "cli.py")                      # each main the launcher reaches, each with its copy
READS_AS_TEXT = ("text", "universal_newlines")


def _call_name(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""


def text_reads_without_utf8(name, source):
    """Each call that runs a program and reads it as text without encoding="utf-8" and errors="replace": a list of
    "<file>:<line>"."""
    found = []
    for node in ast.walk(ast.parse(source, name)):
        if not isinstance(node, ast.Call):
            continue
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        texty = any(isinstance(kw.get(k), ast.Constant) and kw[k].value is True for k in READS_AS_TEXT) \
            or "encoding" in kw
        if not texty or _call_name(node) not in ("run", "Popen", "check_output", "call", "check_call"):
            continue
        enc, err = kw.get("encoding"), kw.get("errors")
        if not (isinstance(enc, ast.Constant) and enc.value == "utf-8" and isinstance(err, ast.Constant)
                and err.value == "replace"):
            found.append(f"{name}:{node.lineno}")
    return found


def mains_that_write_before_their_streams(name, source):
    """A main whose first statement after its docstring and the floor check does not set its streams: its name."""
    for node in ast.parse(source, name).body:
        if isinstance(node, ast.FunctionDef) and node.name == "main":
            calls = [_call_name(n) for n in ast.walk(node) if isinstance(n, ast.Call)]
            if "_utf8_streams" not in calls[:4]:
                return [f"{name}: main"]
    return []


def test_G21_4_P195_every_program_pit_board_reads_is_read_as_utf8_and_every_main_sets_its_streams():
    found, mains = [], []
    for name in sorted(os.listdir(os.path.join(ROOT, "pitboard"))):
        if name.endswith(".py"):
            with open(os.path.join(ROOT, "pitboard", name), encoding="utf-8") as f:
                source = f.read()
            found += text_reads_without_utf8(name, source)
            if name in MAINS:
                mains += mains_that_write_before_their_streams(name, source)
    assert found == [] and mains == []
    import inspect
    from pitboard import cli, launch, leave
    copies = {m.__name__: inspect.getsource(m._utf8_streams) for m in (cli, launch, leave)}
    assert len(set(copies.values())) == 1, copies                  # one rule, written where each stands alone


def test_G21_4_P195_the_readers_find_each_fault():
    good = ('import subprocess\ndef f():\n    subprocess.run(["x"], capture_output=True, text=True, '
            'encoding="utf-8", errors="replace")\n    subprocess.run(["x"], capture_output=True)\n')
    assert text_reads_without_utf8("good.py", good) == []           # bytes, read as bytes, stand
    planted = {
        "text=True alone": good.replace(', encoding="utf-8", errors="replace"', ""),
        "no errors": good.replace(', errors="replace"', ""),
        "another encoding": good.replace('encoding="utf-8"', 'encoding="cp1252"'),
        "universal_newlines": good.replace('text=True, encoding="utf-8", errors="replace"', "universal_newlines=True"),
        "Popen": good.replace('subprocess.run(["x"], capture_output=True, text=True, encoding="utf-8", '
                              'errors="replace")', 'subprocess.Popen(["x"], text=True)'),
    }
    for why, text in planted.items():
        assert text != good, why
        assert text_reads_without_utf8("planted.py", text) == ["planted.py:3"], why
    main_ok = "def main(argv=None):\n    \"\"\"d\"\"\"\n    _utf8_streams()\n    print(1)\n"
    assert mains_that_write_before_their_streams("m.py", main_ok) == []
    assert mains_that_write_before_their_streams("m.py", main_ok.replace("    _utf8_streams()\n", "")) == ["m.py: main"]
