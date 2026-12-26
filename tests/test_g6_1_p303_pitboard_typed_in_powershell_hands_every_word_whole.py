"""P303 (G6.1, issue 457): `pitboard` typed in PowerShell runs Pit Board, with every word as it was typed.

Read 2026-12-14 on Windows 11: a pitboard.ps1 that handed an ask's words to python.exe as arguments stored 'say "hi"'
as "say hi", exit 0: Windows PowerShell 5.1 drops double quotes on the way to a native program. So the words go as JSON
in one environment variable, and pitboard/from_powershell.py alone reads it.

On Windows the lines are typed in PowerShell itself (5.1, and 7 where it is installed); the starter's own rules are
read on every system.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from pitboard import from_powershell as fp

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ON_WINDOWS = sys.platform == "win32"
PS51 = "C:\\WINDOWS\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
STAND_IN = "import json, sys\nsys.stdout.write(json.dumps([sys.argv[1:], sys.stdin.read()]))\nsys.exit(5)\n"
# what is typed after `pitboard`, and the words that arrive
TYPED = {
    "a double quote": ("add --title 'say \"hi\"'", ["add", "--title", 'say "hi"']),
    "a backslash before a double quote": ("add --title 'a \\\" b'", ["add", "--title", 'a \\" b']),
    "a trailing backslash": ("add --title 'C:\\dir\\' --why x", ["add", "--title", "C:\\dir\\", "--why", "x"]),
    "an empty value": ("add --title '' --why x", ["add", "--title", "", "--why", "x"]),
    "a -name:value word": ("add -name:value --title x", ["add", "-name:value", "--title", "x"]),
    "a --name:value word": ("add --name:value", ["add", "--name:value"]),
    "a name with = and a value": ("add '--title=a b'", ["add", "--title=a b"]),
    "a quoted word that ends with a colon": ("add --title 'Then:' next", ["add", "--title", "Then:", "next"]),
    "a double quote inside single quotes": ("answer A1 --answer '\"'", ["answer", "A1", "--answer", '"']),
    "a single quote doubled": ("add --title 'it''s'", ["add", "--title", "it's"]),
    "words with a comma": ("withdraw A1,A2", ["withdraw", "A1,A2"]),
    "letters outside ASCII": ("add --title 'caf\u00e9 \u2713 \u65e5'", ["add", "--title", "caf\u00e9 \u2713 \u65e5"]),
    "signs a shell reads": ("add --title '$x `n %PATH% & | < > ^ !'", ["add", "--title", "$x `n %PATH% & | < > ^ !"]),
    "numbers typed bare": ("add --title 007 1e3 0x10 1.50 2kb 5d", ["add", "--title", "007", "1e3", "0x10", "1.50", "2kb", "5d"]),
    "a line break": ("add --title 'one\ntwo'", ["add", "--title", "one\ntwo"]),
    "no word at all": ("", []),
    "one word": ("list", ["list"]),
}


def shells():
    found = [PS51] if os.path.isfile(PS51) else []
    pwsh = shutil.which("pwsh")
    return found + ([pwsh] if pwsh else [])


in_powershell = pytest.mark.skipif(not ON_WINDOWS, reason="PowerShell: the Windows leg")
each_shell = pytest.mark.parametrize("shell", shells() or [PS51], ids=lambda s: os.path.basename(s))


@pytest.fixture
def copy(tmp_path):
    """The plugin's own folders, in a folder whose name holds a space."""
    top = tmp_path / "a plugin"
    for d in ("bin", "pitboard"):
        shutil.copytree(os.path.join(ROOT, d), top / d, ignore=shutil.ignore_patterns("__pycache__"))
    return top


def stand_in(copy, text=STAND_IN):
    """A launcher that prints the words and the input it was given, whole by P129's rule."""
    (copy / "pitboard" / "launch.py").write_bytes(text.encode() + b"\n" + fp.END + b"\n")


def typed(shell, copy, line, env=None, before="", stdin=subprocess.DEVNULL):
    """The line typed in this PowerShell, from a file with a BOM, so its letters are read as they stand."""
    file = copy.parent / "typed.ps1"
    with open(file, "w", encoding="utf-8-sig", newline="") as f:     # the script's own line ends, as they are written here
        f.write(f"$env:PATH = '{copy / 'bin'};' + $env:PATH\n{before}\n{line}\nexit $LASTEXITCODE\n")
    e = dict(os.environ, PITBOARD_HOME=str(copy.parent / "pb"), PITBOARD_MACHINE="win", PITBOARD_TZ="UTC", **(env or {}))
    e.pop("PITBOARD_LANE", None)
    return subprocess.run([shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(file)],
                          capture_output=True, encoding="utf-8", errors="replace", env=e, timeout=120, stdin=stdin)


@in_powershell
@each_shell
@pytest.mark.parametrize("case", TYPED)
def test_G6_1_P303_on_windows_every_word_arrives_as_it_was_typed(copy, shell, case):
    stand_in(copy)
    line, words = TYPED[case]
    r = typed(shell, copy, "pitboard " + line)
    assert r.returncode == 5 and json.loads(r.stdout)[0] == words, (r.returncode, r.stdout, r.stderr)


@in_powershell
@each_shell
def test_G6_1_P303_on_windows_an_ask_typed_in_powershell_is_recorded_whole(copy, shell):
    title = 'Say "hi" to caf\u00e9, or C:\\dir\\'
    r = typed(shell, copy, f"pitboard add --lane api --title '{title}' --suggested 'yes \"now\"'")
    assert r.returncode == 0 and "A1 recorded" in r.stdout and title in r.stdout, (r.returncode, r.stdout, r.stderr)
    log = (copy.parent / "pb" / "lanes" / "api.jsonl").read_text(encoding="utf-8").splitlines()
    data = [json.loads(x) for x in log if '"A1"' in x][0]["data"]
    assert (data["title"], data["suggested"]) == (title, 'yes "now"')


@in_powershell
@each_shell
def test_G6_1_P303_on_windows_words_on_standard_input_go_through(copy, shell):
    stand_in(copy)
    r = typed(shell, copy, "'title: say \"hi\"' | pitboard add --words -",
              before="$OutputEncoding = [System.Text.UTF8Encoding]::new($false)")
    words, given = json.loads(r.stdout)
    given = given.removeprefix("\u00ef\u00bb\u00bf").removeprefix("\ufeff")     # where the console's code page is UTF-8,
    # PowerShell 5.1 sends a byte order mark first: `add --words -` drops it (cli.parse_words, P295 (c)), this stand-in
    # shows it: three letters where Python reads in the Windows code page, one where it reads UTF-8 (Python 3.15)
    assert words == ["add", "--words", "-"] and given.strip() == 'title: say "hi"', (r.stdout, r.stderr)


@in_powershell
@each_shell
def test_G6_1_P303_on_windows_words_too_long_for_one_variable_stop_and_record_nothing(copy, shell):
    r = typed(shell, copy, "pitboard add --lane api --title ('x' * 32767) --suggested yes")
    assert r.returncode == 2 and "nothing was" in r.stderr, (r.returncode, r.stdout[-300:], r.stderr[-300:])
    assert not (copy.parent / "pb").exists()


def start(copy, *argv, **env):
    e = {k: v for k, v in os.environ.items() if k not in ("PITBOARD_LANE", fp.NAME)}
    e.update(PITBOARD_HOME=str(copy.parent / "pb"), PITBOARD_MACHINE="studio-1", **env)
    return subprocess.run([sys.executable, "-I", *argv], capture_output=True, encoding="utf-8", env=e, timeout=60,
                          stdin=subprocess.DEVNULL)


def test_G6_1_P303_the_starter_hands_the_words_on_and_takes_the_variable_out(copy):
    stand_in(copy, "import json, os, sys\nprint(json.dumps([sys.argv[1:], os.environ.get('" + fp.NAME + "'), "
                   "os.environ.get('PITBOARD_WORDS_WHOLE')]))\nsys.exit(5)\n")
    words = ["add", "--title", 'a "b" \\', ""]
    r = start(copy, str(copy / "pitboard" / "from_powershell.py"), **{fp.NAME: json.dumps(words)})
    assert (r.returncode, json.loads(r.stdout)) == (5, [words, None, "1"]), r.stderr


def test_G6_1_P303_a_variable_left_behind_runs_nothing(copy):
    """Any other start of Pit Board takes its words from its own command line only."""
    left = {fp.NAME: json.dumps(["add", "--lane", "api", "--title", "left", "--suggested", "yes"])}
    r = start(copy, str(copy / "pitboard" / "launch.py"), "list", "--all-lanes", **left)
    assert "left" not in r.stdout + r.stderr and not (copy.parent / "pb" / "lanes").exists(), (r.stdout, r.stderr)


@pytest.mark.parametrize("value", [None, "", "{", '"add"', "[1]"])
def test_G6_1_P303_words_that_did_not_arrive_stop_it(copy, value):
    r = start(copy, str(copy / "pitboard" / "from_powershell.py"), **({} if value is None else {fp.NAME: value}))
    assert r.returncode == 2 and "nothing was run or recorded" in r.stderr and not r.stdout, (r.stdout, r.stderr)


@pytest.mark.parametrize("how", ["empty", "cut", "gone"])
def test_G6_1_P303_a_launcher_that_is_not_whole_is_never_run(copy, how):
    p = copy / "pitboard" / "launch.py"
    whole = p.read_bytes()
    p.unlink() if how == "gone" else p.write_bytes(b"" if how == "empty" else whole[:len(whole) // 2])
    r = start(copy, str(copy / "pitboard" / "from_powershell.py"), **{fp.NAME: '["list"]'})
    assert r.returncode == 12 and "own launcher " in r.stderr and not r.stdout, (r.returncode, r.stdout, r.stderr)


def test_G6_1_P303_the_line_the_starter_looks_for_is_launch_pys_last():
    with open(os.path.join(ROOT, "pitboard", "launch.py"), "rb") as f:
        assert f.read().rstrip().endswith(fp.END)


def test_G6_1_P303_the_shim_never_hands_a_word_as_an_argument():
    with open(os.path.join(ROOT, "bin", "pitboard.ps1"), encoding="ascii") as f:      # 5.1 reads ASCII one way only
        text = f.read()
    runs = [ln.strip() for ln in text.split("\n") if "& $python" in ln]
    assert runs == ["if ($MyInvocation.ExpectingInput) { $input | & $python $more -I $start } "
                    "else { & $python $more -I $start }"], runs
