"""P134 (#214, G21.4): a home's own copy acts for the home it sits in when PITBOARD_HOME is not set, where the copy's
own folder reads as a Pit Board home. Where that folder reads as not a Pit Board home, the copy acts as before, on the
default home; the plugin's own launcher is such a copy. Only where that could not be read does it stop, and it names
the folder. The variable, when set, wins.

Seen 2026-11-26 in made homes: a second Pit Board home was set up with PITBOARD_HOME. Setup's last lines gave the way
back as `~/other-pb/bin/pitboard uninstall --apply`, the copy in that home. Taken as printed in a shell where the
variable is not set, that line left the second home and the account's status line setting that names it; where the
default home was set up too, it took the default home off and left the home it was printed for.

Each line here is printed by Pit Board in a made home and then taken as printed, in twin worlds: once by a shell that
has PITBOARD_HOME as at setup (the control) and once by a shell that has no PITBOARD_HOME. The two must end the same.
Each in a world with a second home alone and in one with the default home set up too.

P58's clause (the maintainer's ruling of 2026-11-26) is held here too: where the claude command is not on the PATH,
uninstall's sentence names the copy of a home that is there, the one uninstall acted for."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

import pytest

from claude_list import CLAUDE
from conftest import (NO_CLAUDE_PATH, NOT_ON_WINDOWS_MODE, SHORT_TMP, as_agent, make_link, native, shut,
                      stand_in_claude, typed_in_the_shell, with_python)
from pitboard import __version__, folder as F, leave as L, setup as S, winline as W
from test_g18_1_p99_one_word import older, one_word_step
from test_g21_4_p23_the_uninstalls_reads import NOT_ROOT, STAND_IN, ls_of, rec_of, run
from told import step_line, told
import winform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "windstorm-pit-board@thewindstorm"
NOTHING = "nothing of Pit Board is here"
WORLDS = ["a second home alone", "the default home set up too"]
MINE = {"statusLine": {"type": "command", "command": "printf mine"}, "theme": "dark"}


def windows_step_in(text, step):
    """P216: on Windows a step is said in each shell's form, one line under each label; True when those lines stand in
    the text in that order, each on a line of its own (set in or not)."""
    lines, want = [ln.strip() for ln in text.splitlines()], step.split("\n")
    return any(lines[i:i + len(want)] == want for i in range(len(lines)))


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(F, "sessions_in", lambda folder, ps_lines=None, cwd_of=None: [])
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)


class World:
    def __init__(self, top, monkeypatch, which, pb="other-pb", folder=False):
        """A made home of its own with Pit Board in Claude Code's plugin list and a stand-in for `claude` on its PATH.
        Pit Board is set up for a home PITBOARD_HOME names, for the account or for one folder; in the second world the
        default home was set up before it. The variable stays set here, as at setup: the lines are printed with it."""
        self.top, self.home, self.said_as = top, top / "home", [str(top)]
        top.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":                          # P217: a setting can hold the short form of the same folder
            self.said_as += [s for s in [S.short_path(str(top))] if s]
        self.said_as += [s.replace("\\", "/") for s in self.said_as if "\\" in s]       # P191: the setting's "/" form
        (self.home / ".claude" / "plugins").mkdir(parents=True)
        (self.home / ".claude" / "settings.json").write_text(json.dumps(MINE))
        self.listed()
        (top / "bin").mkdir()
        stand_in_claude(top / "bin", STAND_IN)
        self.path = f"{top / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}"
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("PATH", self.path)
        monkeypatch.setenv("PITBOARD_LANE", "alpha")
        monkeypatch.setenv("COLUMNS", "500")                 # no printed line is cut at a width here
        for k in ("PITBOARD_HOME", "XDG_CONFIG_HOME", "P23_STAND_IN", "PITBOARD_LAUNCH_HOME"):
            monkeypatch.delenv(k, raising=False)
        self.default, self.other = self.home / ".pitboard", self.home / pb
        if which == WORLDS[1]:
            assert run("setup", "--minimal", "--apply")[0] == 0
        monkeypatch.setenv("PITBOARD_HOME", str(self.other))
        self.a = self.home / "work" / "a" if folder else None
        if folder:
            self.a.mkdir(parents=True)
        code, self.said = run("setup", *(("--folder", str(self.a)) if folder else ("--minimal",)), "--apply")
        assert code == 0 and (self.other / "pitboard" / "copied-from").is_file(), self.said

    def listed(self, rows=True):
        """Claude Code's plugin list: with Pit Board in it (this tree as the installed version), or without."""
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": {
            KEY: [{"scope": "user", "version": __version__, "installPath": ROOT}]} if rows else {}}))

    def flat(self, text):
        """The words without what differs between twin worlds: the made folder's name, the time in a backup's name."""
        for form in self.said_as:
            text = text.replace(form, "<top>")
        return re.sub(r"\.bak-[0-9]{8}-[0-9]{6}(-[0-9]+)?", ".bak-<time>", text)

    def take_in_powershell(self, line, variable):
        """A person's line on Windows, as printed, by Windows PowerShell 5.1 (what a stock Windows 11 opens), whose
        $HOME is the made home (USERPROFILE), with Python on the PATH as the README needs: with PITBOARD_HOME as at
        setup, or with none. The exit is the line's last program's (-Command alone gives only 0 or 1)."""
        env = with_python({"HOME": str(self.home), "PATH": self.path, "LANG": "C.UTF-8",
                           "SYSTEMROOT": os.environ["SYSTEMROOT"],
                           "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD")})   # it finds python.exe by it
        if variable:
            env["PITBOARD_HOME"] = str(self.other)
        ps = os.path.join(os.environ["SYSTEMROOT"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        r = subprocess.run([ps, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", line + "\nexit $LASTEXITCODE"],
                           env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                           cwd=str(self.home))
        return r.returncode, self.flat(r.stdout + r.stderr)

    def take(self, line, variable, python=False):
        """The printed line, as printed, by a shell whose HOME is the made home: with PITBOARD_HOME as at setup, or
        with no PITBOARD_HOME."""
        env = {"HOME": str(self.home), "PATH": self.path, "LANG": "C.UTF-8"}
        if python:          # a person's PATH holds Python, as the README needs; the made one on Windows holds none
            env = with_python(env)
        if variable:
            env["PITBOARD_HOME"] = str(self.other)
        sh = (W.git_bash() if os.name == "nt" else None) or "sh"   # a line printed for Git Bash, taken by it (P241)
        r = subprocess.run([sh, "-c", line], env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120, cwd=str(self.home))
        return r.returncode, self.flat(r.stdout + r.stderr)

    def end(self):
        """How the made home stands: both Pit Board homes (every file by name and mode, but for logs and state; the
        files' words hold times), the account's settings, Claude Code's plugin list, the one folder's record and
        settings."""
        def files(d):
            return {str(p.relative_to(d)): oct(p.stat().st_mode & 0o777) for p in sorted(d.rglob("*"))
                    if p.is_file() and not {"logs", "state"} & set(p.relative_to(d).parts)} if d.exists() else None
        s = self.home / ".claude" / "settings.json"
        reg = self.home / ".claude" / "plugins" / "installed_plugins.json"
        return {"the second home": files(self.other), "the default home": files(self.default),
                "the account's settings": self.flat(s.read_text()) if s.exists() else None,
                "Claude Code's plugin list": json.loads(reg.read_text())["plugins"].keys() and "Pit Board in it" or "no Pit Board",
                "the folder": (rec_of(self.a).exists(), ls_of(self.a).exists()) if self.a else None}


def both_ways(tmp_path, monkeypatch, which, line_of, compare_words=False, python=False, **kw):
    """The same printed line in twin worlds, taken with the variable as at setup and without it. Returns the control's
    world, exit code and words, and the faults: where the two did not end the same. python: the shell's PATH holds
    Python (take's python), as where the line runs Pit Board's sh launcher, which starts it."""
    got = []
    for variable in (True, False):
        w = World(tmp_path / ("w" if variable else "n"), monkeypatch, which, **kw)
        line = line_of(w)
        rc, said = w.take(line, variable, python=python)
        got.append((w, line, rc, said, w.end()))
    (w, line, rc, said, end), (w2, line2, rc2, said2, end2) = got
    assert w.flat(line) == w2.flat(line2), (line, line2)
    faults = []
    if rc2 != rc:
        faults.append(f"{line!r} ended exit {rc2} without the variable and exit {rc} with it: {said2[-300:]!r}")
    for what in end:
        if end2[what] != end[what]:
            faults.append(f"{line!r}: {what} does not stand as it does where the variable was set: "
                          f"{'there' if end2[what] is not None else 'gone'}, with the variable "
                          f"{'there' if end[what] is not None else 'gone'}"
                          if what.endswith("home") and (end[what] is None) != (end2[what] is None) else
                          f"{line!r}: {what} differs from where the variable was set")
    if compare_words and said2 != said:
        faults.append(f"{line!r} said without the variable: {said2[-300:]!r}; with it: {said[-300:]!r}")
    return w, rc, said, faults


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_setups_way_back_taken_as_printed_ends_as_it_does_with_the_variable(tmp_path, monkeypatch, which):
    def line_of(w):
        if os.name == "nt":                     # P184, P216: Python by its full path on the home's own launch.py
            step = winform.said([winform.own_argv(w.other, "uninstall", "--apply")])
            assert told(w.said)[1] == step, w.said
            return typed_in_the_shell(step)           # the line Git Bash takes, the shell Claude Code runs a line in
        line = w.said.rstrip().splitlines()[-1].strip()
        assert line == "~/other-pb/bin/pitboard uninstall --apply", w.said
        return line
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of)
    assert rc == 0 and not w.other.exists() and "other-pb" not in w.end()["the account's settings"], said   # the control
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_the_one_folder_way_back_taken_as_printed_ends_as_it_does_with_the_variable(tmp_path, monkeypatch, which):
    def line_of(w):
        if os.name == "nt":                     # P184, P216: the home's own launch.py, in each shell's form
            step = winform.said([winform.own_argv(w.other, "uninstall", "--folder", str(w.a), "--apply")])
            assert told(w.said)[1] == step, w.said
            return typed_in_the_shell(step)
        line = w.said.rstrip().splitlines()[-1].strip()
        assert line == f"~/other-pb/bin/pitboard uninstall --folder {w.a} --apply", w.said
        return line
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of, folder=True)
    assert rc == 0 and not rec_of(w.a).exists() and not ls_of(w.a).exists(), said                             # the control
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_the_plans_line_for_deleting_the_asks_too_taken_as_printed_says_what_it_says_with_the_variable(
        tmp_path, monkeypatch, which):
    def line_of(w):
        assert run("add", "--title", "may I go on", "--suggested", "yes", "--why", "a trial")[0] == 0
        code, said = run("uninstall")
        if os.name == "nt":                     # P184, P216: the home's own launch.py, in each shell's form
            step = winform.said([winform.own_argv(w.other, "uninstall", "--apply", "--delete-asks-and-log")])
            assert code == 0 and "at your own terminal:" in said and windows_step_in(said, step), said
            return typed_in_the_shell(step)
        found = re.search(r"at your own terminal: (\S+ uninstall --apply --delete-asks-and-log)", " ".join(said.split()))
        assert code == 0 and found and found.group(1).startswith("~/other-pb/bin/pitboard "), said
        return found.group(1)
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of, compare_words=True)
    assert rc != 0 and "runs only at your own terminal" in said and w.other.exists(), said   # no terminal: nothing deleted
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_and_P58_where_claude_was_not_found_the_sentence_names_a_copy_that_is_there_and_it_finishes(
        tmp_path, monkeypatch, which):
    def line_of(w):
        monkeypatch.setenv("PATH", NO_CLAUDE_PATH)           # no `claude` here: the leave says the one step there is
        (w.home / ".local" / "bin").mkdir(parents=True, exist_ok=True)
        make_link(w.home / "nowhere", w.home / ".local" / "bin" / CLAUDE)    # P58: and it cannot be told that it is not
        code, said = run("uninstall", "--apply")
        flat = " ".join(said.split())
        if os.name == "nt":       # P184: Python and the copy's launch.py in words, each by its full path (a line for
            found = re.search(r"put its claude command on the PATH and run Python \((.+?)\) on (.+?), with uninstall "
                              r"--apply ", flat)                          # two shells does not fit in a sentence)
            assert code == L.INCOMPLETE and found, (code, said)
            copy, shown = found.group(2), found.group(2)
            line = winform.bash([found.group(1), "-I", copy, "uninstall", "--apply"])   # sh takes Git Bash's form
        else:
            found = re.search(r"put its claude command on the PATH and run (\S+) uninstall --apply ", flat)
            assert code == L.INCOMPLETE and found, (code, said)
            shown = found.group(1)
            copy, line = os.path.expanduser(shown), shown + " uninstall --apply"
        if not os.path.isfile(copy):
            named.append(f"the sentence names {shown}, and no such copy is there")
        elif os.path.dirname(os.path.dirname(copy)) != str(w.other):
            named.append(f"the sentence names {shown}, not the copy of the home uninstall acted for")
        return line
    named = []
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of)
    faults = named + faults
    if not named:
        assert rc == 0 and not w.other.exists() and w.end()["Claude Code's plugin list"] == "no Pit Board", said  # control
    assert not faults, "\n".join(faults)


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_the_status_lines_word_after_claude_codes_own_uninstall_taken_as_printed_gives_the_same_plan(
        tmp_path, monkeypatch, which):
    def line_of(w):
        w.listed(rows=False)                                 # Claude Code's own uninstall: no row for Pit Board
        argv, env = as_agent([w.other / "bin" / "pitboard", "status"],            # on Windows by Git Bash
                             {"HOME": str(w.home), "PATH": w.path, "PITBOARD_HOME": str(w.other)})
        r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL,
                           env=env)
        if os.name == "nt":                     # P200: PowerShell's line in that one line, or a pointer to the README
            assert r.returncode == 0 and (winform.STEP_LEAD in r.stdout
                                          or winform.POINTER.format("uninstall") in r.stdout), (r.stdout, r.stderr)
            return winform.bash(winform.own_argv(w.other, "uninstall"))    # the same command, as Git Bash takes it
        assert r.returncode == 0 and " · run ~/other-pb/bin/pitboard uninstall" in r.stdout, (r.stdout, r.stderr)
        return r.stdout.split(" · run ", 1)[1].strip()
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of, compare_words=True)
    # the control
    assert rc == 0 and native("would go: ~/other-pb ") in said and NOTHING not in said and w.other.exists(), said
    assert not faults, "\n".join(faults)


@NOT_ON_WINDOWS_MODE                                       # `version` prints that step for a mode alone (P188)
@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_versions_step_for_files_open_to_others_taken_as_printed_ends_as_it_does_with_the_variable(
        tmp_path, monkeypatch, which):
    def line_of(w):
        os.chmod(w.other / "config.json", 0o666)
        code, said = run("version")
        step = [ln for ln in said.splitlines() if ln.startswith("  to close them: ")]
        assert code == 0 and len(step) == 1, said
        line = step[0].split("to close them: ", 1)[1]
        assert line == "~/other-pb/bin/pitboard setup --minimal --apply", line
        return line
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of)
    assert rc == 0 and not os.stat(w.other / "config.json").st_mode & 0o022, said                             # the control
    assert not faults, "\n".join(faults)


@NOT_ROOT
@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_the_line_after_an_uninstall_that_did_not_finish_names_its_home_and_finishes(
        tmp_path, monkeypatch, which):
    """The one line that names its home with the variable too. A folder of the home that cannot be changed stops it."""
    def line_of(w):
        opened = shut(w.other / "bin", 0o500)
        code, said = run("uninstall", "--apply")
        opened()                                             # the person puts that right
        line = step_line(said)
        if os.name == "nt":                     # P270: each shell's form, the home set for this step alone
            step = winform.said_for_home([winform.own_argv(w.other, "uninstall", "--apply")], str(w.other))
            assert code == L.INCOMPLETE and line == step, (code, said)
            return typed_in_the_shell(step)
        assert code == L.INCOMPLETE and line == f"PITBOARD_HOME={w.other} ~/other-pb/bin/pitboard uninstall --apply", (code, said)
        return line
    w, rc, said, faults = both_ways(tmp_path, monkeypatch, which, line_of)
    assert rc == 0 and not w.other.exists(), said                                                            # the control
    assert not faults, "\n".join(faults)


@pytest.fixture
def short():
    """A short folder: a printed step with a quoted path in it is then not cut at the CLI's width (pytest's own
    paths are long)."""
    top = pathlib.Path(tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP))
    yield top
    shutil.rmtree(top)


@pytest.mark.parametrize("which", WORLDS)
def test_G21_4_P134_versions_step_for_an_older_setups_line_taken_as_printed_ends_as_it_does_with_the_variable(
        short, monkeypatch, which):
    def line_of(w):
        older(w.home, w.other)                               # the setting as a setup before 0.1.4 wrote it
        code, said = run("version")
        line = one_word_step(said, w.other)
        assert "other pb" in line, line
        return line
    w, rc, said, faults = both_ways(short, monkeypatch, which, line_of, pb="other pb")
    cmd = json.loads((w.home / ".claude" / "settings.json").read_text())["statusLine"]["command"]
    assert rc == 0 and L.reads_as(cmd, S.wrapper_path(str(w.other))) is True, (said, cmd)                  # the control
    assert not faults, "\n".join(faults)


# ------------------------------------------------------------------ what does not change, and the one stop

def plan(w, launcher, **env):
    # Git Bash on Windows
    argv, env = as_agent([launcher, "uninstall"], dict({"HOME": str(w.home), "PATH": w.path}, **env))
    r = subprocess.run(argv, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL, env=env,
                       cwd=str(w.home))
    return r.returncode, r.stdout + r.stderr


def test_G21_4_P134_the_variable_wins_and_the_plugins_own_launcher_acts_on_the_default_home(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, WORLDS[1])
    third = w.home / "third-pb"
    monkeypatch.setenv("PITBOARD_HOME", str(third))
    assert run("setup", "--minimal", "--apply")[0] == 0
    rc, said = plan(w, w.other / "bin" / "pitboard", PITBOARD_HOME=str(third))     # the variable, when set, wins
    assert rc == 0 and native("would go: ~/third-pb ") in said and native("would go: ~/other-pb ") not in said, said
    rc, said = plan(w, os.path.join(ROOT, "bin", "pitboard"))                      # the plugin's own launcher: as before
    assert rc == 0 and native("would go: ~/.pitboard ") in said and native("~/other-pb") not in said, said
    assert ROOT not in said, said
    # P133: the account's status line setting runs that home's wrapper, and its own record names that settings file:
    # a home found
    assert native("would go: ~/third-pb ") in said, said
    argv, env = as_agent([os.path.join(ROOT, "bin", "pitboard"), "setup", "--minimal"],
                         {"HOME": str(w.home), "PATH": w.path})                      # Git Bash on Windows
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL,
                       env=env, cwd=str(w.home))
    assert r.returncode == 0 and "refused" not in r.stdout + r.stderr, (r.stdout, r.stderr)   # its own folder is no home
    rc, said = plan(w, w.default / "bin" / "pitboard")                             # the default home's own copy: as before
    assert rc == 0 and native("would go: ~/.pitboard ") in said and native("~/other-pb") not in said, said
    assert native("would go: ~/third-pb ") in said, said                                   # P133, as above


def test_G21_4_P134_a_marker_that_could_not_be_looked_at_stops_the_copy_and_names_the_file(tmp_path, monkeypatch):
    w = World(tmp_path, monkeypatch, WORLDS[1])
    before = w.end()
    mark = w.other / "pitboard" / "copied-from"
    os.remove(mark)
    make_link(mark, mark)                                   # there, and it cannot be looked at: a link to itself
    copy, env = as_agent([w.other / "bin" / "pitboard"], {"HOME": str(w.home), "PATH": w.path})   # Git Bash on Windows
    r = subprocess.run(copy + ["uninstall", "--apply"], capture_output=True, text=True, timeout=60, env=env)
    assert r.returncode == 1 and r.stdout == "", (r.returncode, r.stdout, r.stderr)
    assert r.stderr == f"pitboard: could not read {mark} (OSError); nothing run\n", r.stderr
    r = subprocess.run(copy + ["status"], capture_output=True, text=True, timeout=60, env=env)
    assert (r.returncode, r.stdout, r.stderr) == (0, "Pit Board cannot read its files", "")
    r = subprocess.run(copy + ["hook", "prompt"], capture_output=True, text=True, timeout=60, env=env, input="{}")
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    os.remove(mark)
    mark.write_text(f"{__version__}\n")
    os.chmod(mark, 0o644)
    assert w.end() == before                                 # nothing was changed by the three calls


def test_G21_4_P134_setups_refusal_by_a_homes_own_copy_speaks_of_no_variable_the_person_did_not_set(tmp_path, monkeypatch):
    """P132 beside it: the launcher names the home for the call; the person set no variable, so no word of it."""
    w = World(tmp_path, monkeypatch, WORLDS[0])
    (w.other / "notes-of-mine.txt").write_text("mine\n")
    if os.name == "nt":      # a person's step: the README's Windows line on that home's copy, as printed, by PowerShell
        line = ("$env:PYTHON_MANAGER_AUTOMATIC_INSTALL='0'; python -I \"$HOME\\other-pb\\pitboard\\launch.py\" "
                "setup --minimal")
        take = w.take_in_powershell
    else:
        line, take = "~/other-pb/bin/pitboard setup --minimal", w.take
    rc, said = take(line, variable=False)
    assert rc == 2 and native("home: ~/other-pb") in said, (rc, said)
    assert "Move what is not Pit Board's out of that folder, then run setup once more." in " ".join(said.split()) \
        and "\nNothing changed.\n" in said, said                                    # P20: the step in the block
    assert "PITBOARD_HOME" not in said, said
    # set by the person: its words are said
    rc, said = take(line, variable=True)
    assert rc == 2 and "Or unset PITBOARD_HOME, or set it to a new, empty folder" in said, said
