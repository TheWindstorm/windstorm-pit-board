"""P123 (#206, G11.2): a path of the person's that Pit Board prints is shown by the one rule, as an ask's text is: a
control character as the visible mark, and nothing else of the path turned.

The person's values in these lines are the config folder their environment names for Claude Code
(CLAUDE_CONFIG_DIR, P56), the `claude` found on their PATH (P56), and their folders. Each test builds its own home
with a control character in one folder name, runs the command as the person does, and reads every word it printed
(of a JSON answer, its message). What is run and what is written are never passed through the rule: the `claude`
that runs is the one found, by its own path, and no file setup writes holds the mark."""
import io
import json
import os
import shutil
import re

import pytest

from claude_list import CLAUDE
from conftest import c0_cases, native, stand_in_claude

from pitboard import cli, contract
from pitboard import folder as F
from pitboard import leave

PLUGIN = "windstorm-pit-board@thewindstorm"
MARK = "�"
CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f-\x9f]")           # every C0 but tab and line feed, DEL, every C1
ONE_OF_EACH = {"C0": "\x1b", "DEL": "\x7f", "C1": "\x9b"}        # named by class only


class Tty(io.StringIO):
    def isatty(self):
        return True


class Run:
    """A stand-in for subprocess.run: records each call, and lists the plugin as set after an install."""

    def __init__(self, home):
        self.home, self.calls = home, []

    def __call__(self, argv, cwd=None, env=None, **kw):
        self.calls.append(list(argv))
        if argv[1:3] == ["plugin", "install"]:
            (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
                {"version": 2, "plugins": {argv[3]: [{"scope": "local", "projectPath": cwd, "version": "0.1.5"}]}}))

        class R:
            returncode, stdout, stderr = 0, "", ""
        return R()


def world(tmp_path, monkeypatch, c, odd):
    """A home; `odd` names which of the person's paths holds the character: "config", "path" or "folder"."""
    home, lane = tmp_path / "home", tmp_path / "w" / (f"la{c}ne" if odd == "folder" else "lane")
    bindir = tmp_path / (f"b{c}in" if odd == "path" else "bin")
    (home / ".claude" / "plugins").mkdir(parents=True)
    lane.mkdir(parents=True)
    bindir.mkdir()
    if odd == "path" and os.name == "nt":            # P290: a .cmd in a folder with such a sign is never started there,
        (bindir / CLAUDE).write_text("only to be found: nothing here starts it\n")    # so the program is an .exe
    else:
        stand_in_claude(bindir, "#!/usr/bin/env python3\n")          # a claude that does nothing and ends 0
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("COLUMNS", "250")
    for k in ("PITBOARD_HOME", "CLAUDE_CONFIG_DIR", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    if odd == "config":
        (home / f"other{c}claude").mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / f"other{c}claude"))
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    getattr(leave, "_FOUND", {}).clear()
    return home, lane, bindir


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    words = out.getvalue() + err.getvalue()
    if "--json" in argv:                     # its message is what is shown; its data are data, as the exports are
        words = json.loads(out.getvalue())["message"]
    return code, words


def faults_in(view, words, shown_as):
    faults = []
    left = CONTROL.findall(words)
    if left:
        faults.append(f"{view}: {len(left)} control character(s) written as they are")
    if shown_as not in words:
        faults.append(f"{view}: the path is not shown with the mark in the character's place ({shown_as!r})")
    return faults


def user_scope(home):
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {PLUGIN: [{"scope": "user", "version": "0.1.5", "installPath": "/x"}]}}))


@pytest.mark.parametrize("name", c0_cases(ONE_OF_EACH))
def test_G11_2_P123_another_config_folder_named_by_the_person_is_shown_with_the_mark(tmp_path, monkeypatch, name):
    c = ONE_OF_EACH[name]
    home, lane, _ = world(tmp_path, monkeypatch, c, "config")
    faults = []
    for argv in (["setup", "--folder", str(lane)], ["setup", "--folder", str(lane), "--apply"],
                 ["setup", "--folder", str(lane), "--json"]):
        code, words = run(*argv)
        assert code != 0 and "CLAUDE_CONFIG_DIR" in words, words
        faults += faults_in(" ".join(argv[:2] + argv[3:]), words, native(f"~/other{MARK}claude"))
    assert not (lane / ".claude").exists() and not (home / ".pitboard").exists()       # the refusal changed nothing
    user_scope(home)
    for argv in (["uninstall"], ["uninstall", "--json"], ["uninstall", "--apply"]):
        code, words = run(*argv)
        assert "CLAUDE_CONFIG_DIR" in words, words
        faults += faults_in(" ".join(argv), words, native(f"~/other{MARK}claude"))
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("name", c0_cases(ONE_OF_EACH))
def test_G11_2_P123_the_claude_found_on_the_persons_path_is_shown_with_the_mark_and_run_as_found(tmp_path, monkeypatch,
                                                                                                  name):
    c = ONE_OF_EACH[name]
    home, lane, bindir = world(tmp_path, monkeypatch, c, "path")
    shown_as = shutil.which("claude", path=str(bindir)).replace(c, MARK)
    faults = []
    for argv in (["setup", "--folder", str(lane)], ["setup", "--folder", str(lane), "--json"]):
        code, words = run(*argv)
        assert code == 0, words
        faults += faults_in(" ".join(argv[:2] + argv[3:]), words, shown_as)
    user_scope(home)
    for argv in (["uninstall"], ["uninstall", "--json"]):
        code, words = run(*argv)
        assert code == 0, words
        faults += faults_in(" ".join(argv), words, shown_as)
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)
    getattr(leave, "_FOUND", {}).clear()
    calls = Run(home)
    F.apply(str(lane), run=calls)                                # what runs is the claude found, by its own path
    assert calls.calls and calls.calls[0][0] == shutil.which("claude", path=str(bindir)), calls.calls


def test_G11_2_P123_the_rule_leave_py_writes_for_itself_is_contract_shown_for_every_character():
    """leave.py imports nothing else of Pit Board, so it holds the rule in two lines of its own: the same rule."""
    every = "".join(chr(n) for n in range(0x110000) if not 0xD800 <= n <= 0xDFFF)
    assert leave._shown(every) == contract.shown(every)
    assert leave._shown(every).count(MARK) == 63 + 1 and leave._shown(None) is None    # 63 turned, and the mark itself


@pytest.mark.parametrize("name", c0_cases(ONE_OF_EACH))
def test_G11_2_P123_the_persons_own_folder_is_shown_with_the_mark_by_setup_and_uninstall_for_it(tmp_path, monkeypatch,
                                                                                                 name):
    c = ONE_OF_EACH[name]
    home, lane, _ = world(tmp_path, monkeypatch, c, "folder")
    shown_as = f"la{MARK}ne"
    faults = []
    for argv in (["setup", "--folder", str(lane)], ["setup", "--folder", str(lane), "--json"],
                 ["uninstall", "--folder", str(lane)], ["uninstall", "--folder", str(lane), "--json"]):
        code, words = run(*argv)
        assert "--folder" in argv and code in (0, 11), (code, words)      # uninstall: there is no setup here to undo
        faults += faults_in(" ".join(argv[:2] + argv[3:]), words, shown_as)
    calls = Run(home)
    F.apply(str(lane), run=calls)                                # what is written is never passed through the rule
    for written in (lane / ".claude" / F.RECORD, lane / ".claude" / "settings.local.json"):
        assert MARK not in written.read_text(encoding="utf-8"), written
    assert calls.calls and calls.calls[0][-1] == "local", calls.calls
    for argv in (["uninstall", "--folder", str(lane)], ["uninstall", "--folder", str(lane), "--apply"]):
        code, words = run(*argv)
        faults += faults_in(" ".join(argv[:2] + argv[3:]) + ", after setup", words, shown_as)
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("name", c0_cases(ONE_OF_EACH))
def test_G11_2_P123_what_the_person_reads_at_their_own_terminal_before_a_change_shows_the_mark(tmp_path, monkeypatch,
                                                                                                name):
    """P28's own eyes: setup and uninstall for the folder, at a terminal, print what they will do and wait for Enter."""
    c = ONE_OF_EACH[name]
    home, lane, _ = world(tmp_path, monkeypatch, c, "folder")
    faults = []
    out = Tty()
    code, err = 0, io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = Tty("\n")
    try:
        code = cli.main(["setup", "--folder", str(lane), "--apply"], stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert leave.PRESS in out.getvalue(), (code, out.getvalue(), err.getvalue())         # it asked, at a terminal
    faults += faults_in("setup --folder --apply, at a terminal, before the change", out.getvalue(), f"la{MARK}ne")
    getattr(leave, "_FOUND", {}).clear()
    F.apply(str(lane), run=Run(home))                            # set up, so that uninstall has a change to show
    out = Tty()
    code = leave.main(["--folder", str(lane), "--apply"], stdin=Tty("\n"), stdout=out, stderr=io.StringIO(),
                      run=Run(home))
    assert leave.PRESS in out.getvalue(), (code, out.getvalue())
    faults += faults_in("uninstall --folder --apply, at a terminal", out.getvalue(), f"la{MARK}ne")
    assert not faults, f"{name}: {len(faults)} fault(s):\n" + "\n".join(faults)


@pytest.mark.parametrize("name", list(ONE_OF_EACH))
def test_G11_2_P123_the_two_ways_a_path_is_said_to_the_person_show_the_mark(tmp_path, monkeypatch, name):
    """leave._short and leave._shell say a path in every line Pit Board prints, the person's step in a "tell the
    person" block too, which is printed after a command's own lines."""
    c = ONE_OF_EACH[name]
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    under, apart = str(home / f"a{c}b" / "f"), str(tmp_path / f"x{c}y")
    assert leave._short(under) == native(f"~/a{MARK}b/f") and leave._short(apart) == apart.replace(c, MARK)
    assert leave._shell(under) == f"'{under.replace(c, MARK)}'" and leave._shell(apart) == f"'{apart.replace(c, MARK)}'"
    plain = str(home / "plain")                                                                # nothing else turned
    assert leave._short(plain) == native("~/plain")
    assert leave._shell(plain) == (f"'{plain}'" if os.name == "nt" else "~/plain")      # no shell there takes ~\plain
    assert leave._shell(str(tmp_path / "a b")) == f"'{tmp_path / 'a b'}'"
