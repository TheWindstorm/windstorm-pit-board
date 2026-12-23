"""P254 (G21, issue 402): every line Pit Board hands a person to type is printed whole, on every system: never cut at
the width and never ended with the cut mark, however long its paths; the terminal wraps it. Other display lines may
still be cut with the mark (G6.8).

Seen 2026-12-09 on the Windows test laptop at 63623aa (the laptop walk, log lines 45 and 47): setup's step 8 hands the
line that prints the page's address, in PowerShell's form and in Command Prompt's or Git Bash's, and both were cut at
the width (100) with the cut mark by the printer every command's message goes through (cli.fit), the plugin's path
under the account's home being longer than the line. A cut line is not typable as printed.

Each step's expected text is written here from winform (the rulings' words) or from the POSIX line the test builds,
never taken from the code. Windows is stood in (os.name, sys.platform) around Pit Board's calls only; the printer runs
after, as it does in a command.
"""
import io
import os
import sys

import pytest

import winform as W
from claude_list import listed_for_the_account
from pitboard import cli, contract, leave as L, setup
from test_g21_p200_every_line_handed_to_type_is_one_form import _home, _nt

LONG = "pb-" + "h" * 90                         # a home whose own path alone is longer than the width


@pytest.fixture
def long_home(tmp_path, monkeypatch):
    user, home = tmp_path / "user", _home(tmp_path / LONG)
    (user / ".claude").mkdir(parents=True)
    listed_for_the_account(user / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    return home


def printed(text):
    """What a command prints for a message: the one printer every command's message goes through (cli._emit)."""
    buf = io.StringIO()
    cli._emit(cli.Out(text), False, 0, buf, buf)
    return buf.getvalue()


def faults_of(out, step, pad):
    """Each line of the step, set in by pad, is a whole line of what was printed; no line of it ends with the mark."""
    lines = out.rstrip("\n").split("\n")
    faults = [f"not printed whole: {pad + s!r}" for s in str(step).split("\n") if pad + s not in lines]
    cut = [ln for ln in lines if ln.endswith(contract.CUT_MARK) and ln.startswith(pad)]
    return faults + [f"a line of the step cut with the mark: {ln!r}" for ln in cut]


def _posix_way_back(home):
    copy = os.path.join(str(home), "bin", "pitboard")
    line = f"{L._shell(copy)} uninstall --apply"
    return L.person_step(line, [W.own_argv(home, "uninstall", "--apply")]), line


BUILDERS = {
    "person_step": lambda home: L.person_step(f"{L._shell(os.path.join(str(home), 'bin', 'pitboard'))} uninstall "
                                              "--apply", [W.own_argv(home, "uninstall", "--apply")]),
    "own_step": lambda home: L.own_step(f"{L._shell(os.path.join(str(home), 'bin', 'pitboard'))} page", str(home),
                                        "page"),
    "home_steps": lambda home: L.home_steps(str(home), "list", "--all-lanes"),
    "copy_line": lambda home: L.copy_line(str(home), "uninstall", "--apply"),
    "_person_path": lambda home: L._person_path(os.path.join(str(home), "pitboard", "launch.py")),
}


# copy_line is the line off Windows only (P162), so no case is made of it there; on Windows the builder is home_steps
@pytest.mark.parametrize("builder, where", [(b, w) for w in ("on windows", "here") for b in sorted(BUILDERS)
                                            if (b, w) != ("copy_line", "on windows")])
def test_G21_P254_every_builders_line_is_printed_whole_however_long_its_paths(long_home, monkeypatch, builder, where):
    if where == "on windows":
        with _nt(monkeypatch):
            step = BUILDERS[builder](long_home)
    else:
        step = BUILDERS[builder](long_home)
    assert max(len(s) for s in str(step).split("\n")) > cli.WIDTH, "the world is not long enough to be cut"
    out = printed("Run this at your own terminal:\n" + L.indented(step, "  "))
    faults = faults_of(out, step, "  ")
    assert not faults, "\n".join(faults) + f"\n--- what was printed:\n{out}"


def test_G21_P254_on_windows_setups_plan_prints_the_pages_step_whole(long_home, monkeypatch):
    """The road seen on the laptop: setup's plan, its item for the count as a link, the page's step last."""
    with _nt(monkeypatch):
        text = setup.describe([setup.link_item(str(long_home))])
    step = W.said([W.own_argv(long_home, "page")], L.NO_CMD_LINE)
    out = printed(text)
    faults = faults_of(out, step, "     ")
    assert not faults, "\n".join(faults) + f"\n--- what was printed:\n{out}"


@pytest.mark.skipif(sys.platform != "win32", reason="setup's plan on Windows itself: on the Windows leg and laptop")
def test_G21_P254_on_windows_itself_setups_plan_hands_the_pages_step_whole(long_home, capsys):
    code = cli.main(["setup", "--minimal"])
    out = capsys.readouterr()
    step = W.said([W.own_argv(long_home, "page")], L.NO_CMD_LINE)
    faults = faults_of(out.out + out.err, step, "     ")
    assert code == 0 and not faults, "\n".join(faults) + f"\n--- what was printed:\n{out.out}{out.err}"


def test_G21_P254_a_line_that_is_no_step_is_still_cut_with_the_mark(long_home):
    """G6.8 holds for every other line: one longer than the width ends with the mark."""
    long_words = "this sentence names a place and is no line to type: " + str(long_home)
    out = printed(long_words)
    assert out == long_words[: cli.WIDTH - 1] + contract.CUT_MARK + "\n", out


def test_G21_P254_a_step_kept_whole_in_one_command_is_not_kept_in_the_next(long_home, capsys):
    """What one command handed is not carried into another call in the same process: the next command's own lines
    are measured afresh (a command run after another in one process, as the tests and a launcher do)."""
    step, line = _posix_way_back(long_home)
    cli.main(["version"])                         # a command: what it kept is dropped before the next one is read
    capsys.readouterr()
    assert line not in L.KEPT, "a step built before a command was still kept after it"


COMMANDS = {"setup's plan": ["setup", "--minimal"], "setup": ["setup", "--minimal", "--apply"],
            "uninstall's plan": ["uninstall"], "the page": ["page"], "version": ["version"]}


@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_G21_P254_every_line_a_command_hands_to_type_is_read_back_whole(long_home, capsys, command):
    """The real commands, on this system, in a home whose paths are longer than the width: every line the step
    builders made for the command is a whole line of what it printed (stdout or stderr), and no line of what it printed
    that holds the home's path ends with the cut mark."""
    if command != "setup":
        assert cli.main(["setup", "--minimal", "--apply"]) == 0
        capsys.readouterr()
    cli.main(COMMANDS[command])
    out = capsys.readouterr()
    lines = [ln.strip() for ln in (out.out + out.err).split("\n")]
    faults = [f"handed but not printed whole: {s!r}" for s in sorted(L.KEPT) if s not in lines]
    faults += [f"cut with the mark: {ln!r}" for ln in lines if ln.endswith(contract.CUT_MARK) and LONG[:20] in ln
               and any(ln[:-1] in s for s in L.KEPT)]
    assert not faults, "\n".join(faults) + f"\n--- what was printed:\n{out.out}{out.err}"
