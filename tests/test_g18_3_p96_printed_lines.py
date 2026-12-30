"""P96 (G18.3): every command line Pit Board prints for a person to type quotes each value it did not write, so the
line typed as printed does what it says; a plugin name or a scope from Claude Code's plugin list that does not have
the shape Claude Code gives them is named as unusual, with no line to type.

Seen 2026-11-25 on 0.1.3's code: `pitboard uninstall` prints a line to type for each Pit Board plugin it finds in
Claude Code's plugin list, built from that list's plugin name and scope as they are. A name or scope holding
characters a shell reads specially made the printed line, typed as printed, do something else.

Every printed line here is run as printed, by a shell, in a made home whose own path holds a space and a quote, with
a stand-in `claude` that records where it ran and each argument it got.
"""
import io
import json
import os
import re
import subprocess

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, stand_in_claude, claude_code_shell, with_python, make_link
from pitboard import cli, launch, leave as L

NAME = "windstorm-pit-board@thewindstorm"
STAND_IN = """#!/usr/bin/env python3
import os, sys
if os.environ.get("STAND_IN_FAILS"):
    sys.stderr.write("stand-in: failed on purpose\\n")
    sys.exit(1)
with open(os.environ["STAND_IN_LOG"], "a", encoding="utf-8") as f:
    f.write("cwd=%s\\n" % os.path.realpath(os.getcwd()))
    for a in sys.argv[1:]:
        f.write("arg=%s\\n" % a)
    f.write("end\\n")
"""
# what a shell would do with each of these if it read them: make the file MARK in the folder it runs in
SHELL = ["$(touch MARK)", "`touch MARK`", "; touch MARK", "x' ; touch MARK ; '", "| touch MARK", "a b", "&touch MARK"]
if os.name == "nt":                                          # no name there holds a |
    SHELL.remove("| touch MARK")


@pytest.fixture
def world(tmp_path, monkeypatch):
    home = tmp_path / "ho me's"                               # the home's own path needs quoting
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text('{"model": "x"}\n')
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    bindir = tmp_path / "bin"
    bindir.mkdir()
    stand_in_claude(bindir, STAND_IN)
    with_claude = f"{bindir}{os.pathsep}{NO_CLAUDE_PATH}"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    monkeypatch.delenv("STAND_IN_FAILS", raising=False)
    monkeypatch.setenv("STAND_IN_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["setup", "--minimal", "--apply"], stdout=out, stderr=err) == 0, err.getvalue()
    return home, tmp_path, with_claude


def registry(home, plugins):
    p = home / ".claude" / "plugins" / "installed_plugins.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": 2, "plugins": plugins}))


def leave(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = L.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def printed(text):
    """Every `claude plugin uninstall` line in the text, as a person would copy it: from its `cd` when it has one,
    to the end of the census row, or the whole of a row of its own (P28's marks keep a line to type whole there)."""
    found = []
    for ln in text.splitlines():
        m = re.search(r"((?:cd .* && )?claude plugin uninstall .*?)\)?$", ln)
        if m:
            found.append(m.group(1).replace(" there, then its settings back", ""))
    return found


def typed(line, world, cwd):
    """Run the line as printed; what the stand-in recorded: [(the folder it ran in, its arguments)]."""
    home, tmp, with_claude = world
    log = tmp / "calls.log"
    if log.exists():
        log.unlink()
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", line], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       timeout=60, env=with_python(dict(os.environ, PATH=with_claude, STAND_IN_LOG=str(log))))
    calls, cur = [], None
    for ln in (log.read_text().splitlines() if log.exists() else []):
        if ln.startswith("cwd="):
            cur = [ln[4:], []]
        elif ln.startswith("arg="):
            cur[1].append(ln[4:])
        elif ln == "end":
            calls.append((cur[0], cur[1]))
    return r.returncode, calls


def marks(tmp):
    return [os.path.join(d, n) for d, _, names in os.walk(tmp) for n in names if n == "MARK"]


def test_G18_3_P96_every_printed_line_typed_as_printed_does_what_it_says_and_an_unusual_name_gets_no_line(
        world, monkeypatch):
    home, tmp, with_claude = world
    (home / ".local" / "bin").mkdir(parents=True)             # P58: whether Claude Code is here cannot be told
    make_link(tmp / "nowhere", home / ".local" / "bin" / "claude")
    faults = []

    # ---- (a) values Pit Board did not write, of the usual shape for the name and of every shape for a path. On Windows
    # each such line is printed once for every shell there, and P216's Windows tests type each in its own shell
    # (test_g18_p216_every_line_runs_in_each_windows_shell.py): here it is the one sh line of Linux and macOS
    for n, bad in enumerate(SHELL if os.name != "nt" else []):
        repo = tmp / f"repo {n} {bad}"                        # a project folder whose path a shell would read
        lane = tmp / f"lane {n} {bad}"
        (lane / ".claude").mkdir(parents=True)
        repo.mkdir()
        (lane / ".claude" / L.FOLDER_RECORD).write_text(json.dumps({"plugin": NAME, "home": str(home / ".pitboard")}))
        registry(home, {NAME: [{"scope": "user"}, {"scope": "project", "projectPath": str(repo)}]})
        want = {"user": (str(home), ["plugin", "uninstall", NAME, "--scope", "user"]),
                "project": (str(repo), ["plugin", "uninstall", NAME, "--scope", "project"]),
                "local": (str(lane), ["plugin", "uninstall", NAME, "--scope", "local"])}
        monkeypatch.setenv("PATH", NO_CLAUDE_PATH)            # the plan; then an apply with no claude: "run yourself"
        texts = [leave()[1], leave("--folder", str(lane))[1], leave("--folder", str(lane), "--apply")[1]]
        monkeypatch.setenv("PATH", with_claude)
        monkeypatch.setenv("STAND_IN_FAILS", "1")             # an apply whose claude fails: "run yourself"
        texts.append(leave("--apply")[1])
        monkeypatch.delenv("STAND_IN_FAILS")
        lines = [ln for text in texts for ln in printed(text)]
        scopes = {ln.rsplit(" ", 1)[1] for ln in lines}
        if scopes != {"user", "project", "local"} or len(lines) < 5 or not [
                ln for ln in lines if ln.startswith("cd ") and ln.endswith("local")]:
            faults.append(f"{bad!r}: the lines to type are not all printed: {lines}")
        for ln in lines:
            scope = ln.rsplit(" ", 1)[1]
            code, calls = typed(ln, world, str(lane) if scope == "local" and not ln.startswith("cd ") else str(home))
            where, args = want.get(scope, (None, None))
            if code != 0 or calls != [(os.path.realpath(where), args)]:
                faults.append(f"{bad!r}: typed as printed, {ln!r} did: exit {code}, {calls}")
        if marks(tmp):
            faults.append(f"{bad!r}: a printed line ran what the path holds: {marks(tmp)}")
            for m in marks(tmp):
                os.remove(m)

    # ---- (b) a name or a scope of another shape than Claude Code gives: named as unusual, no line, no call
    for bad in SHELL:
        for what, plugins, folder_plugin in (
                ("name", {"windstorm-pit-board@x" + bad: [{"scope": "user"}]}, "windstorm-pit-board@x" + bad),
                ("scope", {NAME: [{"scope": "user" + bad}]}, None)):
            registry(home, plugins)
            lane = tmp / f"odd lane {what} {SHELL.index(bad)}"
            (lane / ".claude").mkdir(parents=True)
            runs = [(), ("--apply",)]
            if folder_plugin:
                (lane / ".claude" / L.FOLDER_RECORD).write_text(
                    json.dumps({"plugin": folder_plugin, "home": str(home / ".pitboard")}))
                runs = [(), ("--folder", str(lane)), ("--folder", str(lane), "--apply"), ("--apply",)]
            monkeypatch.setenv("PATH", with_claude)
            log = tmp / "calls.log"
            if log.exists():
                log.unlink()
            for argv in runs:
                code, text = leave(*argv)
                if "claude plugin uninstall" in text or "unusual" not in text:
                    faults.append(f"an unusual {what} ({bad!r}), uninstall {' '.join(argv)}: a line to type is "
                                  f"printed, or it is not named as unusual: {text[-600:]!r}")
                if "--apply" in argv and code == 0:
                    faults.append(f"an unusual {what} ({bad!r}), uninstall {' '.join(argv)}: exit 0 with it left")
            if log.exists():
                faults.append(f"an unusual {what} ({bad!r}): Claude Code's uninstall was run with it: {log.read_text()!r}")
            if marks(tmp):
                faults.append(f"an unusual {what} ({bad!r}): something ran: {marks(tmp)}")
            assert os.path.exists(home / ".pitboard" / "bin" / "pitboard") or "--apply" in runs[-1]
    assert not faults, "\n".join(faults[:12])


def words(text, home):
    """The words a shell makes of the text, with HOME as given (so a ~ is opened as a shell opens it)."""
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", "printf '%s\\n' " + text], env={"HOME": str(home), "PATH": NO_CLAUDE_PATH},
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    return r.stdout.splitlines()


PRINTED_COMMAND_IS_P184S_ON_WINDOWS = (
    "on Windows the step that names Pit Board's own command is a python line by full path, said for each shell, "
    "not one sh word: P184's Windows tests hold it there (test_g21_p184_windows_lines_name_python.py)")


@pytest.mark.skipif(os.name == "nt", reason=PRINTED_COMMAND_IS_P184S_ON_WINDOWS)
def test_G18_3_P96_the_printed_path_of_pit_boards_own_command_is_one_shell_word(world, monkeypatch):
    """The two places that print the launcher copy's path as a command: the leave's line when `claude` is not on
    the PATH, and the launcher's own "run ..." hint. Whatever the home's path holds, a shell reads each as the one
    word that is the copy's path."""
    home, tmp, with_claude = world
    copy = str(home / ".pitboard" / "bin" / "pitboard")
    registry(home, {NAME: [{"scope": "user"}]})
    (home / ".local" / "bin").mkdir(parents=True)             # P58: whether Claude Code is here cannot be told
    make_link(tmp / "nowhere", home / ".local" / "bin" / "claude")
    code, text = leave("--apply")                              # no claude on the PATH
    m = re.search(r"on the PATH and run (.*) uninstall --apply ", text)
    assert m and words(m.group(1), home) == [copy], text[-700:]
    for other in (tmp / "pit bo'ard", home / "my boards", tmp / "$(touch MARK)", tmp / "plain"):
        (other / "bin").mkdir(parents=True)
        (other / "bin" / "pitboard").write_text("")
        monkeypatch.setenv("PITBOARD_HOME", str(other))
        hint = L._copy_cmd(launch._home(), "version")
        assert hint.startswith(" · run "), hint
        assert words(hint[len(" · run "):], home) == [str(other / "bin" / "pitboard"), "version"], hint
        assert words(L._shell(str(other / "bin")), home) == [str(other / "bin")], L._shell(str(other / "bin"))
    assert not marks(tmp)
    assert L._copy_cmd(launch._home(), "version") == f" · run {tmp}/plain/bin/pitboard version"      # no quoting where none is needed
    monkeypatch.setenv("HOME", str(tmp / "plain"))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp / "plain" / ".pitboard"))
    (tmp / "plain" / ".pitboard" / "bin").mkdir(parents=True)
    (tmp / "plain" / ".pitboard" / "bin" / "pitboard").write_text("")
    assert L._copy_cmd(launch._home(), "version") == " · run ~/.pitboard/bin/pitboard version"


def test_G18_3_P96_setup_for_one_folder_refuses_a_plugin_name_of_another_shape_before_anything_changes(world):
    """The one value of this kind that a person hands to Pit Board: `setup --folder DIR --plugin NAME`. A name of
    another shape never reaches the folder's record, Claude Code's command or a printed line."""
    home, tmp, with_claude = world
    lane = tmp / "lane"
    lane.mkdir()

    def tree():
        return sorted(os.path.join(d, n) for d, _, names in os.walk(tmp) for n in names)

    before = tree()
    for bad in SHELL + ["windstorm-pit-board", "@thewindstorm", "x@-y"]:      # an empty one is the default plugin
        for more in ((), ("--apply",)):
            out, err = io.StringIO(), io.StringIO()
            code = cli.main(["setup", "--folder", str(lane), "--plugin", "windstorm-pit-board@x" + bad if bad in SHELL
                             else bad, *more], stdout=out, stderr=err)
            said = out.getvalue() + err.getvalue()
            assert code != 0 and "name@catalog" in said and "Nothing changed." in said, (bad, more, code, said)
            assert max(len(ln) for ln in said.splitlines()) <= 100 and "…" not in said, said
    assert tree() == before and not (tmp / "calls.log").exists()
