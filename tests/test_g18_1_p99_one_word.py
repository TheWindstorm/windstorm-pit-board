"""P99 (G18.1): the status line setting is one shell word. Claude Code hands statusLine.command to /bin/sh -c as it
stands (read on 2.1.331 and 2.1.332), so a home whose path holds a space, a dollar sign, a double quote or a backslash
must be written so that a shell still takes it as one path; setup reads the setting back that way before it says Done,
`pitboard version` makes the same read, and uninstall and a later setup still know the forms older versions wrote."""
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, SHORT_TMP, claude_code_shell, native, typed_in_the_shell, with_python
from pitboard import __version__, cli, leave, setup as S
import winform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PLANTED = {"a space": "pb home", "a percent sign": "pb%home%s", "a dollar sign": "pb$HOME$x", "a double quote": 'pb"home',
           "a backslash": "pb\\home", "a single quote": "pb'home"}
# What a home's path cannot be on Windows: a name Windows does not hold, or one with a character setup refuses there.
NO_SUCH_NAME = "Windows holds no file or folder whose name has this character"
REFUSED_THERE = ("on Windows setup refuses a home whose path holds this character, in words, before its first "
                 "write, so no line is ever written for one")


def on_windows(names, no_name, refused):
    """The planted names as parameters: on Windows those that cannot be a home's path there are skipped, by name."""
    why = {**dict.fromkeys(no_name, NO_SUCH_NAME), **dict.fromkeys(refused, REFUSED_THERE)}
    assert set(why) <= set(names)
    skip = {k: [pytest.mark.skipif(sys.platform == "win32", reason=words)] for k, words in why.items()}
    return [pytest.param(v, id=k, marks=skip.get(k, [])) for k, v in names.items()]


INPUT = b'{"session_id":"s-p99","cwd":"/"}'


@pytest.fixture
def made(monkeypatch, request):
    """A person's home and a Pit Board home whose own folder name holds the planted character, under a short folder:
    a printed step with a path in it is then not cut at the CLI's width (pytest's own paths are long)."""
    top = pathlib.Path(tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP))
    home, pb = top / "home", top / request.param
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    os.chmod(home / ".claude", 0o755)
    old = os.umask(0)
    os.umask(old | 0o022)
    (home / ".claude" / "settings.json").write_text(json.dumps(
        {"theme": "dark", "statusLine": {"type": "command", "command": "printf mine", "padding": 0}}))
    yield home, pb
    os.umask(old)
    shutil.rmtree(top)


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


def command(home):
    return json.loads((home / ".claude" / "settings.json").read_text())["statusLine"]["command"]


def as_claude_code_runs_it(cmd, home):
    """/bin/sh -c with the setting as one string and the status line's input on stdin. On Windows the child also has
    SYSTEMROOT and COMSPEC, as every Windows process has (Claude Code's own included): Git Bash runs a .cmd through
    cmd.exe, which it finds by them, and with neither it says "Not a directory" (read on a Windows 11 machine,
    2026-12-06)."""
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    if os.name == "nt":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "COMSPEC") if k in os.environ})
    return subprocess.run([claude_code_shell("/bin/sh"), "-c", cmd], input=INPUT, capture_output=True, timeout=30, cwd=str(home),
                          env=env)


@pytest.mark.parametrize("made", on_windows(PLANTED, ["a double quote"], ["a dollar sign"]), indirect=True)
def test_G18_1_P99_the_status_line_setting_is_read_as_one_path_whatever_the_homes_path_holds(made):
    """Setup, then the setting run exactly as Claude Code runs it: the wrapper runs, and the person's own status line,
    which the wrapper carries on, is shown. One planted character at a time."""
    home, pb = made
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    code, out, err = run("setup", "--minimal", "--apply")
    assert code == 0 and "Done: " in out, (out, err)
    r = as_claude_code_runs_it(command(home), home)
    assert r.returncode == 0 and r.stdout.decode().endswith("mine"), (command(home), r.returncode, r.stdout, r.stderr)
    assert S.reads_as(command(home), S.wrapper_path(str(pb))) is True       # setup's own read-back agrees with the shell
    code, out, _ = run("setup", "--minimal")                                # a second setup knows its own line
    assert "status line setting: " in out and "keep (already points at the wrapper)" in out, out
    code, out, _ = run("version")                                           # the same read: nothing to say
    assert code == 0 and "status line setting" not in out, out


def older(home, pb):
    """The setting as every version before 0.1.4 wrote it: the wrapper's full path as plain text."""
    p = home / ".claude" / "settings.json"
    d = json.loads(p.read_text())
    d["statusLine"]["command"] = S.wrapper_path(str(pb))
    p.write_text(json.dumps(d))


def one_word_step(said, pb):
    """The line `version` prints under its words on an older setup's setting, as a shell takes it. On Windows (P200)
    the step stands on lines of its own under those words, in each shell's form: read whole here, and the line for Git
    Bash given back."""
    lines = said.splitlines()
    at = lines.index("status line setting: written by an older setup, and not read as one path here")
    if os.name == "nt":
        step = winform.said([winform.own_argv(pb, "setup", "--minimal", "--apply")])
        want = ["  to write it as one word:"] + ["    " + ln for ln in step.split("\n")]
        assert lines[at + 1:at + 1 + len(want)] == want, said
        return typed_in_the_shell(step)
    line = lines[at + 1].split("to write it as one word: ", 1)[1]
    assert line.endswith(" setup --minimal --apply"), line
    return line


@pytest.mark.parametrize("made", ["pb home"], indirect=True)
def test_G18_1_P99_setup_says_done_only_after_it_read_the_setting_back(made, monkeypatch):
    """(b) Three answers. Read back as the wrapper's path: Done. Written in a form a shell does not take as one path
    (planted: the writer made to write the path plain): NOT done, exit 6. The file unreadable after the write
    (planted): could not be read back, exit 6, never Done."""
    home, pb = made
    monkeypatch.setattr(leave, "one_word", lambda path: path)               # the fault 0.1.3 had, planted
    if S.CMD_RUNS:                          # P217: on Windows setup writes the .cmd's path; the same fault, planted there
        monkeypatch.setattr(S, "speaker_word", lambda home, short=None: (S.speaker_path(home).replace("\\", "/"), None))
    monkeypatch.setattr(S, "plan_minimal", _no_guard(S.plan_minimal))
    with pytest.raises(cli.Fail) as e:
        cli.cmd_setup(_args(apply=True))
    assert e.value.code == 6 and "NOT done" in str(e.value) and "is not taken as the path" in str(e.value), str(e.value)
    assert "Done: " not in str(e.value)
    monkeypatch.undo()
    monkeypatch.setenv("HOME", str(home)); monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setattr(S, "read_back", lambda *a: None)                    # the read that could not be made
    older(home, pb)
    with pytest.raises(cli.Fail) as e:
        cli.cmd_setup(_args(apply=True))
    assert e.value.code == 6 and "could not be read back" in str(e.value) and "Done: " not in str(e.value)


def _args(apply=False):
    import argparse
    return argparse.Namespace(folder=None, undo=False, minimal=True, apply=apply, plugin=None, lane=None, json=False,
                              no_auto_update=False)


def _no_guard(plan):
    """plan_minimal with its own first check taken out, so that the planted writer's line reaches the file."""
    def planted(*a, **k):
        real = leave.reads_as
        leave.reads_as = lambda *x, **y: True
        try:
            return plan(*a, **k)
        finally:
            leave.reads_as = real
    return planted


@pytest.mark.parametrize("made", ["pb home"], indirect=True)
def test_G18_1_P99_an_older_setups_line_is_known_and_written_again_as_one_word(made):
    """(c) A home with a space that 0.1.3 set up: the setting is the plain path. version says it is not read as one
    path and prints the step; the step, run as printed, writes it as one word; uninstall knew it as its own before."""
    home, pb = made
    reg = home / ".claude" / "plugins" / "installed_plugins.json"           # the install, as Claude Code records it
    reg.parent.mkdir()
    reg.write_text(json.dumps({"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
        {"scope": "user", "version": __version__, "installPath": ROOT}]}}))
    assert run("setup", "--minimal", "--apply")[0] == 0
    older(home, pb)
    assert as_claude_code_runs_it(command(home), home).returncode != 0      # the fault, as a person meets it
    code, out, _ = run("version")
    step = one_word_step(out, pb)
    code, out, _ = run("setup", "--minimal")
    older_words = ("an older setup's line shows nothing when no Python starts" if S.CMD_RUNS  # P217: Windows' own
                   else "an older setup wrote it in a form that is not read as one path here")
    assert older_words in out and "printf mine" not in out, out
    r = subprocess.run([claude_code_shell("/bin/sh"), "-c", step], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=str(home),
                       env=with_python({"PATH": NO_CLAUDE_PATH, "HOME": str(home), "PITBOARD_HOME": str(pb),
                                        "PITBOARD_MACHINE": "studio-1"}))
    assert r.returncode == 0, (r.stdout, r.stderr)
    r = as_claude_code_runs_it(command(home), home)
    assert r.returncode == 0 and r.stdout.decode().endswith("mine"), (command(home), r.stdout, r.stderr)
    assert leave._original_from_wrapper(S.wrapper_path(str(pb))) == "printf mine"     # the person's own line, kept


# ---------------------------------------------------------------- (c) uninstall's three answers; the person's own words

@pytest.fixture
def lived(monkeypatch):
    """A person's home whose own path holds a space, Pit Board's home in its default place under it, set up by this
    version; the person's own status line command was there before."""
    top = pathlib.Path(tempfile.mkdtemp(prefix="pb", dir=SHORT_TMP))
    home = top / "ho me"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    os.chmod(home / ".claude", 0o755)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    old = os.umask(0)
    os.umask(old | 0o022)
    yield home, home / ".pitboard"
    os.umask(old)
    shutil.rmtree(top)


def own(home, cmd="printf mine"):
    (home / ".claude" / "settings.json").write_text(json.dumps(
        {"theme": "dark", "statusLine": {"type": "command", "command": cmd, "padding": 0}}))


def put(home, value):
    p = home / ".claude" / "settings.json"
    d = json.loads(p.read_text())
    d["statusLine"]["command"] = value
    p.write_text(json.dumps(d))
    return p.read_bytes()


def leave_run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = leave.main(list(argv), stdin=io.StringIO(""), stdout=out, stderr=err,
                      run=lambda args, **kw: subprocess.CompletedProcess(args, 0, "", ""))
    return code, out.getvalue() + err.getvalue()


SETTING_NAMES = "statusline.cmd" if os.name == "nt" else "statusline.sh"    # the file setup's setting names here (P217)


@pytest.mark.parametrize("form", ["the plain path an older setup wrote", "one word, as this version writes it",
                                  "the tilde form"])
def test_G18_1_P99_uninstall_knows_its_own_line_in_every_form(lived, form):
    """Ours, in a form a known version wrote or the tilde form: taken out, and the person's own line is back."""
    home, pb = lived
    own(home)
    assert run("setup", "--minimal", "--apply")[0] == 0
    wpath = S.wrapper_path(str(pb))
    if form.startswith("the plain"):
        put(home, wpath)
    elif form.startswith("the tilde"):
        put(home, "~/.pitboard/" + SETTING_NAMES)
    elif os.name == "nt":                                                   # P217: the .cmd, by a path that is one word
        word = command(home)                # which of Windows' two names a folder has in it hangs on when it was made
        assert re.fullmatch(r"[A-Za-z0-9_.:/~-]+", word) and os.path.samefile(word, S.speaker_path(str(pb))), word
    else:
        assert command(home) == leave.one_word(wpath) != wpath
    code, out = leave_run("--apply")
    assert code == 0 and native("gone: status line setting in ~/.claude/settings.json") in out, out
    assert command(home) == "printf mine"
    assert not pb.exists()


@pytest.mark.parametrize("value,words", [
    (f"~/.pitboard/{SETTING_NAMES} --mine", "in a form setup did not write, so you changed it: left as it is"),
    (7, "statusLine.command could not be read; the file was not touched"),
    (f"'~/.pitboard/{SETTING_NAMES}", "statusLine.command could not be read; the file was not touched")],
    ids=["changed by the person", "not text", "a quote left open"])
def test_G18_1_P99_a_line_the_person_changed_or_that_cannot_be_read_is_kept_and_named(lived, value, words):
    """The other two answers: the file is not touched, the line says which answer it is and where, the wrapper the
    setting still runs stays, the run ends as not complete (exit 11), and the setting's own text is never printed."""
    home, pb = lived
    own(home)
    assert run("setup", "--minimal", "--apply")[0] == 0
    raw = put(home, value)
    for argv in ((), ("--apply",)):
        code, out = leave_run(*argv)
        assert words in " ".join(out.split()), out
        assert "--mine" not in out
        assert (home / ".claude" / "settings.json").read_bytes() == raw
    assert code == leave.INCOMPLETE and os.path.exists(S.wrapper_path(str(pb)))
    code, out, err = run("version")
    assert "status line setting: " in out and "--mine" not in out, out
    if isinstance(value, str) and "--mine" in value:
        code, out, err = run("setup", "--minimal")
        assert "keep (it names the wrapper in a form setup did not write: yours, left as it is)" in out, out
    else:
        code, out, err = run("setup", "--minimal", "--apply")
        assert code == 6 and "could not be read" in err and "Nothing changed." in err, (out, err)
        assert (home / ".claude" / "settings.json").read_bytes() == raw


def test_G18_1_P99_no_line_printed_or_logged_holds_the_persons_own_status_line_command(lived):
    """The read-back's own words (the maintainer's ruling, 2026-11-25): a status line command can hold a secret as a
    value can. Setup says that a command of the person's own is there and where it is kept, never the command. A
    made-up secret inside it reaches no printed or logged line of setup, status, version or uninstall; it stays where
    it is kept: the wrapper, setup's record and the settings file's backup."""
    home, pb = lived
    secret = "p99" + "-made-" + "up-" + "word"
    own(home, f"printf mine; : KEEP={secret}")
    said = []
    for argv in (("setup", "--minimal"), ("setup", "--minimal", "--apply"), ("setup", "--minimal", "--apply"),
                 ("version",), ("setup", "--minimal")):
        code, out, err = run(*argv)
        assert code == 0, (argv, out, err)
        said.append(out + err)
    plan, done = said[0], said[1]
    assert "your own status line command is kept" in plan and "the backup made beside this file" in plan, plan
    bak = [n for n in os.listdir(home / ".claude") if n.startswith("settings.json.bak-")]
    assert len(bak) == 1 and native(f"the backup ~/.claude/{bak[0]}") in done, (bak, done)
    if os.name == "nt":                                                   # no sh wrapper there: the setting's own line
        r = as_claude_code_runs_it(command(home), home)
    else:
        r = subprocess.run(["/bin/sh", str(pb / "statusline.sh")], input=INPUT, capture_output=True, timeout=30,
                           cwd=str(home), env={"PATH": os.environ["PATH"], "HOME": str(home)})
    said.append(r.stdout.decode() + r.stderr.decode())                      # the status line itself
    assert r.stdout.decode().endswith("mine")
    kept = [pathlib.Path(S.wrapper_path(str(pb))), pb / "setup-record.json", home / ".claude" / bak[0]]
    assert all(secret in p.read_text() for p in kept), [p.name for p in kept if secret not in p.read_text()]
    logged = "".join(p.read_text(errors="replace") for p in (pb / "logs").glob("*")) if (pb / "logs").is_dir() else ""
    for argv in ((), ("--apply",)):
        code, out = leave_run(*argv)
        said.append(out)
    assert code == 0 and command(home) == f"printf mine; : KEEP={secret}"   # put back whole
    for text in said + [logged]:
        assert secret not in text and "KEEP=" not in text, text


ODD = {"a newline": "a\nb", "a tab": "a\tb", "a carriage return": "a\rb", "a bell": "a\x07b", "a letter with an accent": "caf\u00e9",
       "an emoji": "a\U0001F600b", "a no-break space": "a\u00a0b", "U+2028": "a\u2028b", "a star": "a*b", "a semicolon": "a;b",
       "an ampersand": "a&b", "brackets": "a[b]?", "braces": "a{b,c}", "parentheses": "a(b)", "angle brackets": "a<b>",
       "a bar": "a|b", "an equals sign": "A=b", "backticks": "a`b`", "an exclamation mark": "a!b"}


@pytest.mark.parametrize("name", on_windows(ODD, ["a newline", "a tab", "a carriage return", "a bell", "a star",
                                                  "brackets", "angle brackets", "a bar"], ["backticks"]))
def test_G18_1_P99_no_character_tried_is_refused_and_each_is_run_as_one_path(tmp_path, name):
    """(a), the other half: the refusal before the first write is a guard, and no character tried needs it. With each
    of these in the home's path, the word setup would write is run by /bin/sh -c as the wrapper in that very home."""
    home = tmp_path / name
    home.mkdir()
    wrapper = pathlib.Path(S.wrapper_path(str(home)))
    if os.name == "nt":                    # the two files setup writes there: the .cmd starts the Python file beside it
        wrapper.write_text("import sys\nsys.stdout.write('ran')\n")
        pathlib.Path(S.speaker_path(str(home))).write_text(f'@"{sys.executable}" "%~dp0{wrapper.name}"\n')
    else:
        wrapper.write_text("#!/bin/sh\nprintf ran\n")
    wrapper.chmod(0o755)
    word = S.wrapper_word(str(home))
    assert leave.reads_as(word, str(wrapper)) is True
    r = as_claude_code_runs_it(word, tmp_path)
    assert (r.returncode, r.stdout, r.stderr) == (0, b"ran", b"")
    assert sorted(x.name for x in tmp_path.iterdir()) == [name]      # nothing in the name made a file

