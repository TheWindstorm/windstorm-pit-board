"""P295 part (c) (G7.7): an ask's words reach Pit Board whole or not at all.

Read 2026-12-15 on a Windows 11 test machine of ours, in Windows PowerShell 5.1 with the session start note's own line
(a console and Claude Code's PowerShell tool alike): 'say "hi"' was stored as say hi and 'a\\"b' as a"b, each with
exit 0. Windows PowerShell 5.1 rewrites double quotes on the way to a native program, and Python cannot tell from its
arguments. So:
- `--words -` reads the words on standard input, `--words FILE` from a file: one `name: value` line each, as bytes,
  read as strict UTF-8 (a byte that is not UTF-8 is refused, never replaced), a BOM at the start dropped;
- the check line `check: é✓`, on every form Pit Board prints, must arrive byte for byte (5.1's pipe is ASCII until
  $OutputEncoding is set, and makes it '??', which is valid UTF-8); on Windows outside the sh launcher, standard input
  without it is refused; a file needs none;
- on Windows outside the sh launcher, a word given as an argument is refused, every word field of every command, with
  the one next step printed: the same command with those words on standard input, filled in as they came;
- anything refused records nothing, with a code that is not 0.
The Windows leg runs the four cases of 2026-12-14 and words outside ASCII through the printed form in PowerShell.
"""
import io
import json
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import cli, leave

ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
KEY = "api"
LINE = "& 'C:\\Program Files\\Python313\\python.exe' -I 'C:\\Users\\you\\.pitboard\\pitboard\\launch.py'"
SH_LINE = "'C:\\Program Files\\Python313\\python.exe' -I 'C:\\Users\\you\\.pitboard\\pitboard\\launch.py'"
CHECK = "check: \u00e9\u2713"
QUOTES = ['say "hi"', 'a\\"b', "ends with a backslash\\", "caf\u00e9 \u2014 \u2713 \U0001F600 $HOME `n ''single''"]
ASK = ("title", "yours", "suggested", "option", "why", "detail", "step", "deadline", "stops", "stops-all",
       "held-for")
FIELDS = {"add": ASK, "update": ASK, "answer": ("answer",), "done": ("note",), "withdraw": ("reason",),
          "reopen": ("reason",)}                       # every word field of every command that takes an ask's words
EVERY = [(c, n) for c, names in FIELDS.items() for n in names]


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "UTC")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("PITBOARD_LANE", raising=False)
    monkeypatch.delenv("PITBOARD_WORDS_WHOLE", raising=False)
    return tmp_path


def windows(monkeypatch):
    """Windows, for Pit Board's one check of it, and the line it hands; nothing else of the system changes."""
    monkeypatch.setattr(leave, "_windows", lambda: True)
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: LINE)
    monkeypatch.setattr(leave, "sh_pitboard", lambda home: SH_LINE)


def run(*words, stdin=b"", real=False, monkeypatch=None):
    """cli.main as the program runs it (real: the words are this process's own command line) or as a caller hands
    them; stdin the bytes piped in."""
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(cli, "_stdin_bytes", lambda: stdin)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(stdin)))
    if real:
        monkeypatch.setattr(sys, "argv", ["pitboard"] + list(words))
        code = cli.main(stdout=out, stderr=err)
    else:
        code = cli.main(list(words), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def asks(monkeypatch):
    code, out, _ = run("list", "--all", "--lane", KEY, "--json", monkeypatch=monkeypatch)
    return json.loads(out)["asks"] if code == 0 else []


def words(*lines, check=True, crlf=False):
    nl = "\r\n" if crlf else "\n"
    return ((CHECK + nl if check else "") + nl.join(lines) + nl).encode("utf-8")


@pytest.mark.parametrize("title", QUOTES)
def test_G7_7_P295c_words_on_standard_input_are_stored_byte_for_byte(pb, monkeypatch, title):
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=words("title: " + title, "suggested: yes",
                                                                            crlf=True), monkeypatch=monkeypatch)
    assert code == 0 and out.startswith("A1 recorded"), err
    got = asks(monkeypatch)
    assert [(a["title"], a["suggested"]) for a in got] == [(title, "yes")]


def test_G7_7_P295c_every_field_of_every_command_is_read_from_words(pb, monkeypatch):
    lines = [f"{n}: {n} words" for n in FIELDS["add"] if n not in ("deadline", "stops-all", "option")]
    code, _, err = run("add", "--lane", KEY, "--kind", "hand", "--words", "-", stdin=words(*lines, "step: two"),
                       monkeypatch=monkeypatch)
    assert code == 0, err
    a = asks(monkeypatch)[0]
    assert a["title"] == "title words" and a["steps"] == ["step words", "two"] and a["stops"] == "stops words"
    assert run("update", "A1", "--lane", KEY, "--words", "-", stdin=words("why: why now"),
               monkeypatch=monkeypatch)[0] == 0
    assert asks(monkeypatch)[0]["why"] == "why now"
    for cmd, field in (("answer", "answer"), ("reopen", "reason"), ("withdraw", "reason")):
        code, _, err = run(cmd, "A1", "--lane", KEY, "--words", "-", stdin=words(f"{field}: by {cmd}"),
                           monkeypatch=monkeypatch)
        assert code == 0, (cmd, err)
    assert run("add", "--lane", KEY, "--title", "two", "--suggested", "y", monkeypatch=monkeypatch)[0] == 0
    assert run("done", "A2", "--lane", KEY, "--words", "-", stdin=words("note: finished"),
               monkeypatch=monkeypatch)[0] == 0


def test_G7_7_P295c_a_file_is_read_the_same_and_needs_no_check_line(pb, monkeypatch):
    windows(monkeypatch)
    f = pb / "words.txt"
    f.write_bytes(b"\xef\xbb\xbf" + words('title: say "hi"', "suggested: caf\u00e9", check=False))
    code, _, err = run("add", "--lane", KEY, "--words", str(f), real=True, monkeypatch=monkeypatch)
    assert code == 0, err
    assert [(a["title"], a["suggested"]) for a in asks(monkeypatch)] == [('say "hi"', "caf\u00e9")]


@pytest.mark.parametrize("changed", ["check: ??"])     # the code page's reading and any other change: P305's file
def test_G7_7_P295c_a_changed_check_line_is_refused_and_names_the_encoding_line(pb, monkeypatch, changed):
    data = (changed + "\ntitle: x\nsuggested: y\n").encode("utf-8")
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=data, monkeypatch=monkeypatch)
    assert code != 0 and asks(monkeypatch) == []
    said = out + err
    assert "the pipe changed your words: set $OutputEncoding first" in said and leave.PS_ENCODING in said.split("\n")


def test_G7_7_P295c_on_windows_standard_input_with_no_check_line_is_refused(pb, monkeypatch):
    windows(monkeypatch)
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=words("title: x", "suggested: y", check=False),
                         real=True, monkeypatch=monkeypatch)
    assert code != 0 and asks(monkeypatch) == [] and "no check line came first" in " ".join((out + err).split())
    monkeypatch.setenv("PITBOARD_WORDS_WHOLE", "1")                    # under the sh launcher: Git Bash's pipe
    code, _, err = run("add", "--lane", KEY, "--words", "-", stdin=words("title: x", "suggested: y", check=False),
                       real=True, monkeypatch=monkeypatch)
    assert code == 0, err


@pytest.mark.parametrize("data", [b"title: caf\xe9\n", b"title: x\xff\n", b"title: \xed\xa0\x80\n"])
def test_G7_7_P295c_a_byte_that_is_not_utf8_is_refused_never_replaced(pb, monkeypatch, data):
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=CHECK.encode() + b"\n" + data,
                         monkeypatch=monkeypatch)
    assert code != 0 and asks(monkeypatch) == [] and "not UTF-8" in out + err


@pytest.mark.parametrize("lines", [["title x"], ["titel: x"], ["title: "], ["title: a", "title: b"],
                                   ["answer: yes"], [CHECK, "title: x"], []])
def test_G7_7_P295c_a_line_it_cannot_take_is_refused(pb, monkeypatch, lines):
    code, out, err = run("add", "--lane", KEY, "--words", "-", stdin=words(*lines), monkeypatch=monkeypatch)
    assert code != 0 and asks(monkeypatch) == [], (lines, out, err)


def test_G7_7_P295c_a_field_given_both_ways_is_refused(pb, monkeypatch):
    code, out, err = run("add", "--lane", KEY, "--title", "a", "--words", "-", stdin=words("title: b"),
                         monkeypatch=monkeypatch)
    assert code != 0 and asks(monkeypatch) == [] and "both" in out + err


def test_G7_7_P295c_standard_input_at_a_terminal_is_refused_not_waited_on(pb, monkeypatch):
    class Tty(io.TextIOWrapper):
        def isatty(self):
            return True
    monkeypatch.setattr(sys, "stdin", Tty(io.BytesIO(b"")))
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["add", "--lane", KEY, "--words", "-"], stdout=out, stderr=err)
    assert code != 0 and "none were piped" in out.getvalue() + err.getvalue()


@pytest.mark.parametrize("command,field", EVERY)
def test_G7_7_P295c_on_windows_a_word_given_as_an_argument_is_refused_with_the_form_to_type(pb, monkeypatch,
                                                                                             command, field):
    assert run("add", "--lane", KEY, "--title", "first", "--suggested", "y", monkeypatch=monkeypatch)[0] == 0
    before = asks(monkeypatch)
    windows(monkeypatch)
    value = 'say "hi" a\\"b'
    head = [command] + ([] if command == "add" else ["A1"]) + ["--lane", KEY]
    extra = {"add": ["--title", "t"] if field != "title" else [], "answer": [], "withdraw": [], "reopen": [],
             "done": [], "update": []}[command]
    words_given = ["--" + field, value] + extra
    code, out, err = run(*head, *words_given, real=True, monkeypatch=monkeypatch)
    said = out + err
    assert code != 0, said
    assert asks(monkeypatch) == before                                        # nothing recorded, nothing changed
    fields = [(field, value)] + ([("title", "t")] if extra else [])
    order = list(FIELDS[command])
    fields.sort(key=lambda f: order.index(f[0]))
    form = leave.ps_words(LINE, head, fields)
    assert form in said and CHECK in said and "may already be changed" in said, said
    whole = form.split("\n") + leave.sh_words(SH_LINE, head, fields).split("\n")            # P369: Git Bash's form too
    assert all(len(s) <= cli.WIDTH or s in whole for s in said.split("\n")), said


def test_G7_7_P295c_on_windows_under_the_sh_launcher_arguments_are_taken(pb, monkeypatch):
    windows(monkeypatch)
    monkeypatch.setenv("PITBOARD_WORDS_WHOLE", "1")
    code, _, err = run("add", "--lane", KEY, "--title", 'say "hi"', "--suggested", "y", real=True,
                       monkeypatch=monkeypatch)
    assert code == 0 and asks(monkeypatch)[0]["title"] == 'say "hi"', err


def test_G7_7_P295c_the_code_reads_every_word_field_the_promise_names():
    assert getattr(leave, "WORD_FIELDS", None) == dict(FIELDS, note=("note",))     # a note is no ask: P156 holds it


def test_G7_7_P295c_the_sh_launcher_marks_its_python_and_the_launcher_keeps_the_mark():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "bin", "pitboard"), encoding="utf-8") as f:
        sh = f.read()
    assert "export PITBOARD_WORDS_WHOLE=1\n" in sh and sh.index("PITBOARD_WORDS_WHOLE=1") < sh.index('exec "$P"')
    from pitboard import launch
    assert "PITBOARD_WORDS_WHOLE" in launch.NAMES


def test_G7_7_P295c_the_note_gives_the_form_with_the_check_line(pb, monkeypatch):
    from pitboard import hooks
    monkeypatch.setattr(hooks, "os", type("nt", (), {"name": "nt", "environ": os.environ, "path": os.path}))
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: LINE)
    said = hooks._win_words(KEY)
    monkeypatch.undo()
    assert said.startswith(leave.WORDS_SAY + "\n" + leave.PS_ENCODING + "\n@'\n" + CHECK + "\ntitle: ")
    assert said.endswith("\n'@ | " + LINE + " add --lane " + KEY + " --words -")


# The Windows leg: the printed form, in PowerShell, as a person or an agent runs it.

def shells():
    found = [PS51] if os.path.isfile(PS51) else []
    pwsh = shutil.which("pwsh")
    return found + ([pwsh] if pwsh else [])


def ps_file(pb, shell, text, env, name):
    """Runs text as a .ps1 file saved as UTF-8 with a BOM (Windows PowerShell 5.1 reads a file with no BOM as the
    system's code page), as a person's console would run what they typed. Its last line hands on Python's exit:
    PowerShell's -File ends a script that ends without `exit` with 0, whatever its last program said."""
    path = pb / name
    text = text + "\nexit $LASTEXITCODE"
    path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    return subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=120)


def ps_env(pb):
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", NO_COLOR="1",
               PITBOARD_WORDS_WHOLE="")                     # PowerShell's road: no sh launcher before Python
    env.pop("PITBOARD_LANE", None)
    return env


def stored(pb, env):
    r = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(
        __file__))), "pitboard", "launch.py"), "list", "--all", "--lane", KEY, "--json"], capture_output=True,
        text=True, encoding="utf-8", env=dict(env, PITBOARD_WORDS_WHOLE="1"), timeout=120)
    return json.loads(r.stdout or '{"asks": []}')["asks"]


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G7_7_P295c_on_windows_the_printed_form_stores_every_case_byte_for_byte(pb, shell):
    env = ps_env(pb)
    line = leave.ps_pitboard(str(pb / "pb"))
    for i, title in enumerate(QUOTES + ["empty suggested"], 1):
        form = leave.ps_words(line, ["add", "--lane", KEY], [("title", title), ("suggested", "yes")])
        r = ps_file(pb, shell, form, env, f"add{i}.ps1")
        assert r.returncode == 0 and r.stdout.startswith(f"A{i} recorded"), (shell, title, r.returncode, r.stdout,
                                                                             r.stderr)
    assert [a["title"] for a in stored(pb, env)] == QUOTES + ["empty suggested"]


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
def test_G7_7_P295c_on_windows_the_form_without_its_encoding_line_is_refused_in_51(pb, shell):
    env = ps_env(pb)
    form = leave.ps_words(leave.ps_pitboard(str(pb / "pb")), ["add", "--lane", KEY],
                          [("title", "caf\u00e9"), ("suggested", "yes")])
    r = ps_file(pb, shell, form.split("\n", 1)[1], env, "noenc.ps1")
    if shell == PS51:                                       # 5.1's pipe is ASCII until $OutputEncoding is set
        assert r.returncode != 0 and "the pipe changed your words" in r.stdout + r.stderr, (r.returncode, r.stdout,
                                                                                            r.stderr)
        assert stored(pb, env) == []
    else:                                                   # PowerShell 7's pipe is UTF-8: whole, or refused
        got = stored(pb, env)
        assert (r.returncode == 0 and [a["title"] for a in got] == ["caf\u00e9"]) or (r.returncode != 0 and got == []), (
            r.returncode, r.stdout, r.stderr, got)


@pytest.mark.skipif(not ON_WINDOWS, reason="Windows PowerShell: the Windows leg")
@pytest.mark.parametrize("shell", shells() or [PS51])
@pytest.mark.parametrize("title", QUOTES[:3])
def test_G7_7_P295c_on_windows_words_as_arguments_in_powershell_are_refused(pb, shell, title):
    env = ps_env(pb)
    typed = "'" + title.replace("'", "''") + "'"
    r = ps_file(pb, shell, f"{leave.ps_pitboard(str(pb / 'pb'))} add --lane {KEY} --title {typed} --suggested yes",
                env, "args.ps1")
    assert r.returncode != 0 and stored(pb, env) == [], (r.returncode, r.stdout, r.stderr)
    assert CHECK in r.stdout + r.stderr, (r.returncode, r.stdout, r.stderr)


def test_G7_7_P295c_the_program_takes_the_mark_out_of_its_own_environment(pb, monkeypatch):
    """The mark reaches the Python the sh launcher runs and no further: the program reads it and takes it out, so a
    program Pit Board starts (and a shell that program starts) never carries it on."""
    windows(monkeypatch)
    monkeypatch.setenv("PITBOARD_WORDS_WHOLE", "1")
    code, _, err = run("add", "--lane", KEY, "--title", "x", "--suggested", "y", real=True, monkeypatch=monkeypatch)
    assert code == 0, err
    assert "PITBOARD_WORDS_WHOLE" not in os.environ


def sh_and_launcher():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    launcher = os.path.join(root, "bin", "pitboard")
    if ON_WINDOWS:
        from pitboard import winline
        return winline.git_bash(), launcher.replace("\\", "/")
    return shutil.which("sh"), launcher


def test_G7_7_P295c_a_shell_that_ran_pitboard_does_not_get_the_mark(pb):
    """The sh launcher exports the mark into its own process, the one that execs Python, never into the shell that
    ran it: a PowerShell, or anything else, started from that shell afterwards has it as the shell had it before."""
    sh, launcher = sh_and_launcher()
    assert sh, "no sh (on Windows, no Git Bash)"
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="m", PITBOARD_TZ="UTC",
               PITBOARD_WORDS_WHOLE="")                     # Windows' test runs give "1" unless a test says
    # The launcher runs the Python the PATH names. A stock Windows seat whose Python is unpacked in a folder has none
    # there (127, 2026-12-15): this run's own Python is put LAST, so the stand-ins still come first (rule 17).
    env["PATH"] = env.get("PATH", "") + os.pathsep + os.path.dirname(sys.executable)
    env.pop("PITBOARD_LANE", None)
    script = ('echo "before[${PITBOARD_WORDS_WHOLE-unset}]"; "$0" version >/dev/null 2>&1; echo "ran $?"; '
              'echo "after[${PITBOARD_WORDS_WHOLE-unset}]"')
    r = subprocess.run([sh, "-c", script, launcher], capture_output=True, text=True, env=env, timeout=120)
    assert r.stdout.splitlines() == ["before[]", "ran 0", "after[]"], (r.stdout, r.stderr)


def launch_py():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pitboard", "launch.py")


def real_env(pb, whole):
    env = dict(os.environ, PITBOARD_HOME=str(pb / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", NO_COLOR="1",
               PITBOARD_WORDS_WHOLE=whole)
    env.pop("PITBOARD_LANE", None)
    return env


def program(pb, whole, *words):
    return subprocess.run([sys.executable, "-I", launch_py(), *words], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=real_env(pb, whole), timeout=120)


@pytest.mark.skipif(not ON_WINDOWS, reason="the program on Windows: the Windows leg")
@pytest.mark.parametrize("command,field", EVERY)
def test_G7_7_P295c_on_the_windows_leg_the_program_refuses_each_word_given_as_an_argument(pb, command, field):
    """Windows not stood in: the program itself, its mark empty (PowerShell's road, no sh launcher before Python),
    each of the 24 word fields as an argument: refused, nothing recorded, the form to type printed."""
    assert program(pb, "1", "add", "--lane", KEY, "--title", "first", "--suggested", "y").returncode == 0
    before = program(pb, "1", "list", "--all", "--lane", KEY, "--json").stdout
    value = 'say "hi"'
    head = [command] + ([] if command == "add" else ["A1"]) + ["--lane", KEY]
    extra = ["--title", "t"] if command == "add" and field != "title" else []
    r = program(pb, "", *head, "--" + field, value, *extra)
    assert r.returncode != 0 and CHECK in r.stdout + r.stderr and "may already be changed" in r.stdout + r.stderr, (
        r.stdout, r.stderr)
    assert program(pb, "1", "list", "--all", "--lane", KEY, "--json").stdout == before


@pytest.mark.skipif(not ON_WINDOWS, reason="the program on Windows: the Windows leg")
def test_G7_7_P295c_on_the_windows_leg_the_marked_program_takes_words_as_arguments(pb):
    r = program(pb, "1", "add", "--lane", KEY, "--title", 'say "hi"', "--suggested", "y")
    assert r.returncode == 0, (r.stdout, r.stderr)
    got = json.loads(program(pb, "1", "list", "--all", "--lane", KEY, "--json").stdout)["asks"]
    assert [a["title"] for a in got] == ['say "hi"']
