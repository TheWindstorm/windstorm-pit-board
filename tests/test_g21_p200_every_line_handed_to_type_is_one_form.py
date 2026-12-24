"""P200 (G21, issue 280): on Windows, every line Pit Board hands a person to type is P184's form, built by P216's one
builder: each program by its full path (Python on launch.py or leave.py, never the sh launcher, never a bare
`pitboard`, which a Windows terminal does not have), each shell's own quoting, PowerShell's line first, a folder by
pushd, nothing joined by && or || outside the chained form.

Seen 2026-12-05 on CI's Windows runner (run 47537759951) and read in the code at 0.1.5's head: besides the step P184
built, the lines Pit Board hands on Windows named the sh launcher in single quotes or joined a bare cd and claude's
uninstall with &&. Read again at 03a8f9e (2026-12-06), road by road: the status line's step, the step for a status line
setting an older setup wrote, the line kept for the day claude comes back, the page's lines that name a bare
`pitboard`, and the README's lines for a terminal of your own.

Ruled by the skill's owner on 2026-12-06:
- the status line holds one line, so on Windows its step is PowerShell's line, whole, when the whole message fits the
  width (G6.8's width: COLUMNS, else 100), and else a short pointer to the README's Windows lines: never a cut command
  (a pasted half line with an open quote leaves PowerShell waiting at >>). The door's notes follow the same rule;
- every other line goes through the builder; where a bare `pitboard ...` was said, the home's own line is said;
- the README carries, for a terminal of your own on Windows, the lines in PowerShell and in Command Prompt, the home
  written as the person's own folder; its mv lines are labelled for PowerShell and Git Bash, and say that Command
  Prompt is not covered.

Each road's expected form is written here from winform (the rulings' words), never taken from the code. Windows is
stood in (os.name, sys.platform) around Pit Board's calls only. On the Windows leg, the status line's whole line is run
in Windows PowerShell 5.1 and in PowerShell 7, and what Pit Board prints back names the home, byte for byte.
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
from conftest import PWSH
from pitboard import cli, launch, leave as L, page, store
from test_g21_launch import world  # noqa: F401  (the fixture)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REMOVED = "Pit Board was removed by Claude Code"
STEP_LEAD = " · run in PowerShell: "
POINTER = {"version": " · Pit Board's version step: see its README, Windows",
           "uninstall": " · Pit Board's uninstall step: see its README, Windows",
           "page": " · Pit Board's page step: see its README, Windows"}
PLUGIN = "windstorm-pit-board@thewindstorm"


@contextlib.contextmanager
def _nt(monkeypatch):
    """Windows stood in around Pit Board's call only: pytest builds a red test's report after the test, and on Python
    3.9 and 3.10 a Path made while os.name is "nt" is a WindowsPath, which POSIX refuses (the run stops)."""
    with monkeypatch.context() as m:
        m.setattr(os, "name", "nt")
        m.setattr(sys, "platform", "win32")
        yield


def _home(top):
    """A home with the launcher (bin/pitboard, which no Windows shell runs) and copies of Pit Board's own launch.py and
    leave.py, as setup leaves them there: the line handed is run on the Windows leg, so the copy it names is real."""
    (top / "pitboard").mkdir(parents=True, exist_ok=True)
    (top / "bin").mkdir(exist_ok=True)
    (top / "bin" / "pitboard").write_text("#!/bin/sh\n")
    for name in ("launch.py", "leave.py"):
        shutil.copyfile(os.path.join(ROOT, "pitboard", name), str(top / "pitboard" / name))
    return top


def own_argv(home, *words):
    """The home's own copy as a Windows shell runs it: Python by its full path on the home's launch.py (P184)."""
    return [sys.executable, "-I", os.path.join(str(home), "pitboard", "launch.py")] + list(words)


def own_step(home, *words):
    return W.said([own_argv(home, *words)], L.NO_CMD_LINE)


def sh_launcher_named(text, home):
    return os.path.join(str(home), "bin", "pitboard") in text or "bin/pitboard" in text


BARE = re.compile(r"(?:^|[\s`'\"(])pitboard (?:page|show|list|uninstall|version|setup)\b")


def holds_block(text, step, pad=""):
    """The step's lines stand in the text as a block, each set in by pad, none cut or joined to other words."""
    want = [pad + s for s in step.split("\n")]
    lines = text.split("\n")
    return any(lines[i:i + len(want)] == want for i in range(len(lines) - len(want) + 1))


def status_step_faults(message, head, home, sub, width):
    """The status line's message on Windows: its head, then PowerShell's whole line when the whole message fits the
    width, else the pointer; never a cut command, never the sh launcher."""
    faults = []
    whole = head + STEP_LEAD + W.ps(own_argv(home, sub))
    want = whole if len(whole) <= width else head + POINTER[sub]
    if message != want:
        faults.append(f"at width {width} the status line is {message!r}, not {want!r}")
    if sh_launcher_named(message, home):
        faults.append(f"it names the sh launcher, which no Windows shell runs: {message!r}")
    if "& '" in message and not message.endswith(" " + sub):
        faults.append(f"it holds a cut PowerShell line: {message!r}")
    return faults


# ------------------------------------------------------------------ the status line (the owner's ruling B)
@pytest.fixture
def stable(world, monkeypatch):  # noqa: F811 - the fixture of test_g21_launch, as the stable copy of the home
    world.install(world.version("0.1.0"), "0.1.0")
    _home(world.pb)
    monkeypatch.setattr(launch, "__file__", str(world.pb / "pitboard" / "launch.py"))
    return world


def _unreadable(w):
    p = w.pb / "update" / "pin"
    if p.exists():
        p.unlink()
    p.mkdir(parents=True)


def _removed(w):
    (w.claude / "plugins" / "installed_plugins.json").write_text('{"version": 2, "plugins": {}}')


def _gone(w):
    shutil.rmtree(w.installed[-1][1]["installPath"])     # P64: the list's row left, its version folder gone


STATUS_ROADS = {
    "files unread": (_unreadable, "Pit Board cannot read its files", "version"),
    "removed by claude code": (_removed, REMOVED, "uninstall"),
    "installed folder gone": (_gone, "Pit Board's installed folder is gone", "version"),   # P231 (G10.4)
}


@pytest.mark.parametrize("width", [200, 80])
@pytest.mark.parametrize("road", sorted(STATUS_ROADS))
def test_G21_P200_on_windows_the_status_lines_step_is_powershells_whole_line_or_the_pointer(
        stable, monkeypatch, capsys, road, width):
    make, head, sub = STATUS_ROADS[road]
    make(stable)
    monkeypatch.setenv("COLUMNS", str(width))
    with _nt(monkeypatch):
        code = launch.main(["status"])
    out, err = capsys.readouterr()
    assert code == 0 and err == "", (code, err)
    faults = status_step_faults(out, head, stable.pb, sub, width)
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("road", sorted(STATUS_ROADS))
def test_G21_P200_on_windows_where_leave_py_cannot_be_read_the_status_line_is_the_fixed_line_with_its_step(
        stable, monkeypatch, capsys, road):
    """Ruled 2026-12-06 by the skill's owner: where the builder in the leave.py beside the launcher cannot be read, the
    status line still says where the step is, never nothing and never a line in another form. Since P232 (the owner's
    word of 2026-12-08) leave.py holds the words of every road where no version runs, so where it cannot be read no
    road's head can be said: the status line is the one fixed line for the home's copy, with its step, the same on
    every road. At width 200."""
    make, head, sub = STATUS_ROADS[road]
    make(stable)
    beside = stable.pb / "pitboard" / "leave.py"
    beside.unlink()
    beside.mkdir()                                   # there, and not a file that can be read
    monkeypatch.setenv("COLUMNS", "200")
    with _nt(monkeypatch):
        code = launch.main(["status"])
    out, err = capsys.readouterr()
    want = (f"Pit Board's copy in {stable.pb} is not whole ({beside} could not be loaded: "
            f"{'PermissionError' if os.name == 'nt' else 'IsADirectoryError'}); nothing run · to put it back, take away "
            f"{beside}, then run: claude plugin list, then start a new Claude Code session: its hooks write the copy again")
    assert code == 0 and err == "", (code, err)
    assert out == want, f"the status line is {out!r}, not {want!r}"


@pytest.mark.parametrize("width", [200, 80])
def test_G21_P200_on_windows_the_status_line_for_asks_it_could_not_read_names_the_step_by_the_same_rule(
        tmp_path, monkeypatch, width):
    home = _home(tmp_path / "pb")
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    monkeypatch.setenv("COLUMNS", str(width))
    head = "Pit Board could not read its asks (the lane map: PermissionError)"
    with _nt(monkeypatch):
        out = cli._unread(types.SimpleNamespace(), "the lane map: PermissionError")
    faults = status_step_faults(out.message, head, home, "version", width)
    assert not faults, "\n".join(faults)


def test_G21_P200_on_windows_a_command_after_claude_codes_uninstall_hands_the_homes_own_step(stable, monkeypatch, capsys):
    """Not the status line: a command at a terminal, where there is room, gets the builder's whole step."""
    _removed(stable)
    with _nt(monkeypatch):
        code = launch.main(["version"])
    out, err = capsys.readouterr()
    step = own_step(stable.pb, "uninstall")
    assert code == 1 and not sh_launcher_named(err, stable.pb) and holds_block(err, step, "  "), err


@pytest.mark.parametrize("width", [200, 80])
def test_G21_P200_on_windows_the_doors_note_names_the_page_step_by_the_status_lines_rule(tmp_path, monkeypatch, width):
    home = _home(tmp_path / "pb")
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    monkeypatch.setenv("COLUMNS", str(width))
    monkeypatch.setattr(page, "behind", lambda: True)
    monkeypatch.setattr(page, "rebuild_quietly", lambda: False)
    monkeypatch.setattr(page, "age_text", lambda: None)
    monkeypatch.setattr(page, "seen", lambda: (None, None))
    monkeypatch.setattr(page, "written", lambda: None)
    with _nt(monkeypatch):
        _, note = page.door()
    faults = status_step_faults(note, "asks page not written", home, "page", width)
    assert not BARE.search(note), note
    assert not faults, "\n".join(faults)


# ------------------------------------------------------------------ the other roads (the owner's ruling A)
@pytest.fixture
def win(tmp_path, monkeypatch):
    user, home = tmp_path / "user", _home(tmp_path / "pb home")
    (user / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(user))
    monkeypatch.setenv("USERPROFILE", str(user))
    monkeypatch.setenv("PITBOARD_HOME", str(home))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "CLAUDE_CONFIG_DIR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    return types.SimpleNamespace(user=user, home=home, tmp=tmp_path)


def _setting_written_by_an_older_setup(w, monkeypatch):
    from pitboard import setup as S
    wrapper = S.wrapper_path(str(w.home))
    os.makedirs(os.path.dirname(wrapper), exist_ok=True)
    open(wrapper, "w").close()
    settings = S.claude_settings_path()
    os.makedirs(os.path.dirname(settings), exist_ok=True)
    with open(settings, "w") as f:
        f.write('{"statusLine": {"type": "command", "command": %s}}' % __import__("json").dumps(wrapper))
    monkeypatch.setattr(L, "setting_kind", lambda cmd, wpath, userhome=None: "ours")
    monkeypatch.setattr(L, "reads_as", lambda cmd, wpath, userhome=None: False)
    return "\n".join(cli._setting_lines(str(w.home))), [own_argv(w.home, "setup", "--minimal", "--apply")], "    "


def _claude_found_nowhere(w, monkeypatch):
    folder = w.tmp / "a folder"
    folder.mkdir()
    monkeypatch.setattr(L, "claude_place", lambda: (None, None))
    monkeypatch.setattr(L, "_path_folders", lambda: [])
    text, _ = L.no_claude(L.Census(), [str(w.home)], f"claude plugin uninstall {PLUGIN} --scope local", str(folder))
    return text, [["pushd", str(folder)], ["claude", "plugin", "uninstall", PLUGIN, "--scope", "local"]], ""


def _passing(w, monkeypatch):
    return "\n".join(page.passing(env={}, tmux=None)), [own_argv(w.home, "page")], "  "


def _to_answer(w, monkeypatch):
    a = {"ask": "A1", "lane": "web shop", "kind": "question"}
    return page._to_answer(a, {"A1"}), [own_argv(w.home, "show", "A1", "--lane", "web shop")], ""


def _page_not_written(w, monkeypatch):
    def refuse(**_):
        raise OSError(13, "Permission denied")
    monkeypatch.setattr(page, "rebuild", refuse)
    monkeypatch.setattr(page, "age_text", lambda: None)
    monkeypatch.setattr(page, "seen", lambda: (None, None))
    out = cli.cmd_page(types.SimpleNamespace(json=False, width=None))
    return str(out.message), [own_argv(w.home, "list", "--all-lanes")], "  "


def _own_file_in_the_pages_place(w, monkeypatch):
    def refuse(**_):
        raise page.NotOurs("views/asks.html in Pit Board's home is a file that is not known as a page Pit Board wrote",
                           str(w.home / "views" / "asks.html"))
    monkeypatch.setattr(page, "rebuild", refuse)
    monkeypatch.setattr(page, "behind", lambda: True)
    monkeypatch.setattr(page, "_lanes_now", lambda: None)
    return "\n".join(cli._page_late(100)), [own_argv(w.home, "page")], "  "


ROADS = {
    "a status line setting an older setup wrote": _setting_written_by_an_older_setup,
    "claude found nowhere, the line for the day it comes back": _claude_found_nowhere,
    "the page's last line in setup's plan": _passing,
    "the page's line for an ask whose number was given twice": _to_answer,
    "the page could not be written": _page_not_written,
    "the board, with a file of the person's in the page's place": _own_file_in_the_pages_place,
}


@pytest.mark.parametrize("road", sorted(ROADS))
def test_G21_P200_on_windows_every_line_handed_to_type_is_one_form(win, monkeypatch, road):
    with _nt(monkeypatch):
        text, cmds, pad = ROADS[road](win, monkeypatch)
    step = W.said(cmds, L.NO_CMD_LINE)
    faults = []
    if sh_launcher_named(text, win.home):
        faults.append("it names the sh launcher, which no Windows shell runs")
    if BARE.search(text):
        faults.append("it names a bare `pitboard`, which a Windows terminal does not have")
    if re.search(r"(?:^|\n)\s*cd ", text):
        faults.append("it changes folder with cd, which keeps Command Prompt's drive (pushd, P184)")
    if not holds_block(text, step, pad):
        faults.append(f"it does not hold the step whole, as the builder says it:\n{step}")
    assert not faults, "\n".join(faults) + f"\n--- what it said:\n{text}"


def test_G21_P200_on_windows_setups_word_after_a_setting_it_could_not_read_back_names_no_bare_pitboard(win, monkeypatch):
    """cli.py:1119: setup applied its steps but could not read the status line setting back; the sentence for the
    person named a bare `pitboard uninstall`. Inside a sentence the home's own copy is said in words (P184)."""
    from pitboard import setup as S
    for name, value in (("plan_minimal", lambda **k: []), ("ask_first", lambda items: None), ("must_hear", lambda i, h: []),
                        ("apply", lambda items: []), ("read_back", lambda s, w: None), ("describe", lambda *a: "a\nb"),
                        ("record_fault", lambda h: None)):
        monkeypatch.setattr(S, name, value)
    monkeypatch.setattr(cli, "_make_home", lambda s: None)
    monkeypatch.setattr(cli, "_own_eyes", lambda *a: False)
    monkeypatch.setattr(L, "foreign", lambda h: [])
    monkeypatch.setattr(L, "home_read", lambda h: ([], []))         # P283: setup reads its home here
    args = types.SimpleNamespace(folder=None, undo=False, minimal=True, apply=True, no_auto_update=False)
    with _nt(monkeypatch):
        with pytest.raises(cli.Fail) as e:
            cli.cmd_setup(args)
    said = "\n".join(e.value.tell or [])
    assert "status line setting" in said, said
    assert not BARE.search(said) and not sh_launcher_named(said, win.home), said


@pytest.mark.skipif(sys.platform == "win32", reason="setup --folder refuses on Windows, so the folder road is not "
                    "made there; read on Linux and macOS with no_claude's answer in Windows' shape")
def test_G21_P200_the_folder_road_hands_no_claudes_step_whole(monkeypatch, tmp_path):
    """leave.py:1269: the folder road kept line [1] of no_claude's answer as its step. On Windows that answer's step is
    several lines (PowerShell's first, under its label), so the step handed was the label alone. Out of reach on
    Windows today (setup --folder refuses there); read on every system with no_claude's answer in Windows' shape."""
    from test_g18_1_folder import _world, ls_of, run
    from test_g18_1_p158_an_uninstall_that_did_part_of_its_work import not_on_the_path, set_up
    w = _world(tmp_path, monkeypatch)
    home, pb, lane = w
    (lane / ".claude").mkdir()
    ls_of(lane).write_text('{"model": "y"}\n')
    set_up(lane)
    not_on_the_path(w, monkeypatch, tmp_path)
    place = str(home / ".local" / "bin" / "claude")
    step = W.said([["pushd", str(lane)], [place, "plugin", "uninstall", PLUGIN, "--scope", "local"],
                   own_argv(pb, "uninstall", "--apply")])
    assert step.split("\n")[0] == W.PS_LABEL, step                       # the shape the road meets on Windows
    monkeypatch.setattr(L, "no_claude", lambda census, homes, cmd, where=None: (
        f"{L.NO_CLAUDE}; it is at {place}, so Claude Code's own entry for the plugin stays until this is run:\n{step}",
        L.INCOMPLETE))
    rc, out, err = run("uninstall", "--apply")                 # the whole uninstall: P58's road (homes known)
    text = out if not err.strip() else out + err
    assert rc == L.INCOMPLETE, text
    assert holds_block(text, step, "    "), f"the step is not handed whole:\n{step}\n--- what it said:\n{text}"


def test_G21_P200_on_windows_claude_codes_config_folder_line_is_the_builders(win, monkeypatch):
    """With CLAUDE_CONFIG_DIR set, claude is not run and the line is handed by the builder, run without that
    variable while the window keeps its own (P169, ruled 2026-12-08): each shell under its own name, PowerShell first.
    Each form's run in its shell: test_g18_1_p169_the_plugin_line_under_another_config_folder.py."""
    step = L.Steps([["claude", "plugin", "uninstall", PLUGIN, "--scope", "user"]], "CLAUDE_CONFIG_DIR")
    own = f"claude plugin uninstall {PLUGIN} --scope user"
    assert step.split("\n") == [
        W.PS_LABEL, f"$pitboardKept = $env:CLAUDE_CONFIG_DIR; try {{ Remove-Item Env:CLAUDE_CONFIG_DIR; {own} }} "
                    "finally { $env:CLAUDE_CONFIG_DIR = $pitboardKept }",
        W.CMD_LABEL, f'cmd /c "set CLAUDE_CONFIG_DIR=& {own}"',
        W.BASH_LABEL, f"env -u CLAUDE_CONFIG_DIR {own}"], step


# ------------------------------------------------------------------ the README (the owner's ruling A, C)
README = os.path.join(ROOT, "README.md")
README_WORDS = [["uninstall"], ["uninstall", "--apply"], ["uninstall", "--apply", "--delete-asks-and-log"],
                ["version"], ["page"]]
PS_OWN = '$env:PYTHON_MANAGER_AUTOMATIC_INSTALL=\'0\'; python -I "$HOME\\.pitboard\\pitboard\\launch.py"'   # P259
CMD_OWN = 'python -I "%USERPROFILE%\\.pitboard\\pitboard\\launch.py"'


def _readme():
    with open(README, encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("words", [" ".join(w) for w in README_WORDS])
def test_G21_P200_the_readme_gives_each_line_for_a_terminal_of_your_own_on_windows(words):
    lines = _readme().split("\n")
    faults = []
    for shell, own in (("PowerShell", PS_OWN), ("Command Prompt", CMD_OWN)):
        if f"{own} {words}" not in lines:
            faults.append(f"no line for {shell}: {own} {words}")
    assert not faults, "\n".join(faults)


def test_G21_P200_the_readmes_windows_lines_say_where_they_are_for():
    text = _readme()
    assert "On Windows, at a terminal of your own" in text and "In PowerShell:" in text and \
        "In Command Prompt:" in text, "the README's Windows lines are not labelled by shell"
    assert "see its README, Windows" not in text or "**On Windows" in text


def test_G21_P200_the_readmes_mv_lines_are_labelled_for_powershell_and_git_bash():
    paras = _readme().split("\n\n")
    faults = []
    for p in paras:
        if "`mv ~/.pitboard/" in p:
            if "PowerShell or Git Bash" not in p or "Command Prompt" not in p:
                faults.append(p[:160] + "...")
    assert not faults, "an mv line not labelled for PowerShell and Git Bash, with Command Prompt said not covered:\n" + \
        "\n".join(faults)


def test_G21_P200_the_readmes_status_line_words_are_the_status_lines():
    text = _readme()
    assert POINTER["uninstall"].strip(" ·") in text, "the README does not quote the pointer the status line shows"


# ------------------------------------------------------------------ the whole line, run (the Windows leg)
@pytest.mark.skipif(sys.platform != "win32", reason="the shells of Windows run only on Windows: the form is read above "
                                                    "on every system")
@pytest.mark.parametrize("shell", ["powershell.exe", PWSH])
def test_G21_P200_on_windows_the_status_lines_whole_line_runs_in_powershell(stable, monkeypatch, capsys, shell):
    exe = shutil.which(shell)
    assert exe, f"{shell} is not on this Windows; the ruling names it, so the line was not run in it"
    _unreadable(stable)
    monkeypatch.setenv("COLUMNS", "1000")    # wide enough for any runner's paths (A13): the width rule is read above
    assert launch.main(["status"]) == 0
    out, _ = capsys.readouterr()
    assert STEP_LEAD in out, out
    line = out.split(STEP_LEAD, 1)[1]
    env = dict(os.environ, PITBOARD_HOME=str(stable.pb), HOME=str(stable.home), USERPROFILE=str(stable.home))
    env.pop("COLUMNS", None)
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + line
    r = subprocess.run([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                       capture_output=True, timeout=120)
    said = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    assert "could not read" in said and str(stable.pb) in said, said     # Pit Board's own copy answered, whole path
