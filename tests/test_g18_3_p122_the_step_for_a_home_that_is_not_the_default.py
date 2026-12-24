"""P122 (G18.3): the one next step of an unfinished uninstall finishes for a home that is not the default one too.

Seen 2026-11-26 in made homes, on the local head only (the step lines are not in a release yet): Pit Board's home was a
folder other than ~/.pitboard (PITBOARD_HOME at setup). An uninstall that one failed removal left unfinished ended with
"Next step: put right what the lines above name, then run" and `~/other-pb/bin/pitboard uninstall --apply`. Taken as
printed in a shell where the variable is not set, that line said "nothing of Pit Board is here" and ended exit 0, with
the home and what was left in it still there: a home's own copy reads PITBOARD_HOME and, without it, acts on the
default home. So the line now names the home it is for.

Each world here ends an uninstall on one failed removal, takes away the fault and takes the printed line as printed, by
a shell that has no PITBOARD_HOME.
"""
import os
import re
import shlex
import shutil
import subprocess

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, stand_in_claude
from pitboard import folder as F, leave as L
from test_g21_4_p23_the_uninstalls_reads import STAND_IN, ls_of, rec_of, run
from told import step_line, told
from winform import LABELS

SHELLS = [s for s in ("sh", "bash", "dash") if shutil.which(s)]
NOTHING = "nothing of Pit Board is here"


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)


def made(tmp_path, monkeypatch, name, pb="other-pb", folder=False, at_uninstall=True):
    """A made home of its own, the stand-in for `claude` first on its PATH, with Pit Board set up for a home that
    PITBOARD_HOME names (pb=None: the default home, no variable): for the account, or for one folder. The variable is
    left set as `at_uninstall` says. Returns (home, Pit Board's home, the folder or None, the PATH)."""
    top = tmp_path / name
    home = top / "home"
    (home / ".claude").mkdir(parents=True)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    (top / "bin").mkdir()
    stand_in_claude(top / "bin", STAND_IN)
    path = f"{top / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", path)
    for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "P23_STAND_IN"):
        monkeypatch.delenv(k, raising=False)
    other = home / pb if pb else home / ".pitboard"
    if pb:
        monkeypatch.setenv("PITBOARD_HOME", str(other))
    a = home / "work" / "a" if folder else None
    if folder:
        a.mkdir(parents=True)
    assert run("setup", *(("--folder", str(a)) if folder else ("--minimal",)), "--apply")[0] == 0
    if pb and not at_uninstall:
        monkeypatch.delenv("PITBOARD_HOME")
    (other / "state").mkdir(mode=0o700, exist_ok=True)
    (other / "state" / "api.json").write_text("1\n")           # something of Pit Board's own whose removal will fail
    return home, other, a, path


def stopped(monkeypatch, other):
    """`pitboard uninstall --apply` with one removal failing; the step it prints, from its last two lines."""
    return stopped_with_text(monkeypatch, other)[0]


def stopped_with_text(monkeypatch, other):
    """As stopped, and all it printed: (the step, the text)."""
    target, real, fired = os.path.normcase(os.path.normpath(str(other / "state" / "api.json"))), os.remove, []

    def fail(path, *a, **kw):
        if os.path.normcase(os.path.normpath(str(path))) == target:   # Windows: "state/api.json" joined to the home
            fired.append(str(path))
            raise PermissionError(13, "Permission denied", str(path))
        return real(path, *a, **kw)
    with monkeypatch.context() as m:
        m.setattr(os, "remove", fail)
        code, text = run("uninstall", "--apply")
    assert fired, f"the failure made for state/api.json never fired: {text}"
    print(f"the failure made for state/api.json fired on {fired[0]}")
    line = step_line(text)                                    # P20: in the numbered block printed last
    assert code == L.INCOMPLETE and line, (code, text)
    assert other.exists() and (other / "pitboard" / "leave.py").is_file(), text
    return line, text


def take(shell, line, home, path):
    """The printed line, as printed, by a shell whose HOME is the made home and which has no PITBOARD_HOME."""
    r = subprocess.run([shell, "-c", line], env={"HOME": str(home), "PATH": path, "LANG": "C.UTF-8"},
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, cwd=str(home))
    return r.returncode, r.stdout + r.stderr


SET_IN_WORDS = re.compile(r"set PITBOARD_HOME to (.+?) first, in the window you type the line in")


def on_windows(tmp_path, monkeypatch):
    """The same worlds on Windows, where the step is a person's line in each shell's own form (P184, P216): every form
    the step prints is run in its own shell (PowerShell's by Windows PowerShell, and by pwsh where it is installed,
    Command Prompt's by cmd.exe, Git Bash's by Git Bash), each in a world of its own, doing what the printed
    words say in the order they say it, and the step is seen to finish for that home. A part said
    only in words, with no line for it in that shell, is a fault (P270): the test then does that part by hand, as the
    words say, so the line is still run. The folder world is not here: setup --folder refuses on Windows (P191).
    The faults, every one."""
    from test_g18_p216_every_line_runs_in_each_windows_shell import _form_for, _run_in, _shells, forms
    faults, n, shells = [], 0, _shells()            # found before a made world's PATH, which holds no PowerShell
    worlds = [("set up for the account", dict()),
              ("launch.py gone, so the step is leave.py's own line", dict()),   # on Windows the launcher is launch.py
              ("a home whose name holds a space and a quote", dict(pb="other pb's")),
              ("the default home (the control)", dict(pb=None))]
    for label, kw in worlds:
        for shell, exe in shells.items():
            if exe is None and shell == "pwsh":       # not part of Windows; its form is PowerShell's, run above
                continue
            if exe is None:
                faults.append(f"{label}: no {shell} on this Windows")
                continue
            n += 1
            home, other, a, path = made(tmp_path, monkeypatch, f"win{n}", **kw)
            if label.startswith("launch.py gone"):
                os.remove(other / "pitboard" / "launch.py")
            line, text = stopped_with_text(monkeypatch, other)
            form = _form_for(shell, forms(line)) if line.split("\n")[0] in LABELS else [line]
            if not form:
                faults.append(f"{label}: the step has no line for {shell}: {line!r}")
                continue
            env = {k: v for k, v in os.environ.items() if k != "PITBOARD_HOME"}    # the window holds no PITBOARD_HOME
            words = SET_IN_WORDS.search(" ".join(told(text)[0]))
            if words:
                if not any("PITBOARD_HOME" in x for x in form):
                    faults.append(f"{label}, {shell}: the step says \"set PITBOARD_HOME to {words.group(1)} first\" in "
                                  f"words only, with no line for it in this shell (P270)")
                env["PITBOARD_HOME"] = words.group(1)                 # done by hand, as the words say, first
            said = _run_in(shell, exe, form, env, str(home))
            if NOTHING in said or other.exists():
                faults.append(f"{label}, {shell}: the step, taken as printed ({form!r}), did not take that home off: "
                              f"{said[-300:]!r}")
    return faults


def test_G18_3_P122_the_step_of_a_home_that_is_not_the_default_names_it_and_finishes_as_printed(tmp_path, monkeypatch):
    if os.name == "nt":
        faults = on_windows(tmp_path, monkeypatch)
        assert not faults, "\n".join(faults)
        return
    faults = []
    worlds = [(f"set up for the account, the step taken by {s}", dict(), s) for s in SHELLS]
    worlds += [("set up for one folder, uninstall without the variable", dict(folder=True, at_uninstall=False), "sh"),
               ("the launcher gone, so the step is leave.py's own line", dict(), "sh"),
               ("a home whose name holds a space and a quote", dict(pb="other pb's"), "sh")]
    for i, (label, kw, shell) in enumerate(worlds):
        home, other, a, path = made(tmp_path, monkeypatch, f"w{i}", **kw)
        if label.startswith("the launcher gone"):
            os.remove(other / "bin" / "pitboard")
        line = stopped(monkeypatch, other)
        tool = "python3 -I " if label.startswith("the launcher gone") else ""
        rest = " --apply" if tool else " uninstall --apply"
        if not line.startswith(f"PITBOARD_HOME={shlex.quote(str(other))} {tool}") or not line.endswith(rest) \
                or ("pitboard/leave.py" if tool else "bin/pitboard") not in line:
            faults.append(f"{label}: the step does not name the home it is for: {line!r}")
        rc, said = take(shell, line, home, path)
        if rc != 0 or NOTHING in said:
            faults.append(f"{label}: the step, taken as printed ({line!r}), ended exit {rc}: {said[-300:]!r}")
        if other.exists():
            faults.append(f"{label}: after the step, taken as printed, the home is still there: {sorted(os.listdir(other))}")
        if a is not None and (rec_of(a).exists() or ls_of(a).exists()):
            faults.append(f"{label}: after the step the folder still holds Pit Board's record or settings")

    # controls: the default home's step is the line it was, with the variable not set and with it naming that home
    for i, named in enumerate((False, True)):
        home, pb, _, path = made(tmp_path, monkeypatch, f"d{i}", pb=None)
        if named:
            monkeypatch.setenv("PITBOARD_HOME", str(pb))
        line = stopped(monkeypatch, pb)
        assert line == "~/.pitboard/bin/pitboard uninstall --apply", (named, line)
        rc, said = take("sh", line, home, path)
        assert rc == 0 and not pb.exists(), (named, rc, said)
    assert not faults, "\n".join(faults)
