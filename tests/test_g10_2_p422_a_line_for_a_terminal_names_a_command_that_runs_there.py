"""P422 (G10.2): a line that hands a person a `pitboard` command names one that runs where it is typed.

Seen 2026-12-23 on Linux with 0.1.6: `pb` typed in a session ends its board with "Every lane's open asks: pitboard list
--all-lanes" and "As a page in a browser: pitboard page", and each, typed in a terminal of one's own, ends "command not
found": the word `pitboard` is on the PATH of a Claude Code session only.

- Those two lines always name the copy in Pit Board's own home, in the form this system's own terminal runs.
- Every other line does so where the command prints to a terminal with no `pitboard` on its PATH. In a session, and
  where a program reads the output, the short word stays; so it does where the home holds no copy.
- The page (read in a browser) and the step the alarm shows (read on a desktop or in a terminal) always name the copy.

The world is a made home whose plugin cache holds this checkout's code, set up by `setup --minimal --apply`. The lines
are taken from what was printed and run by a shell; the terminal is a real one (a pty) or, for the rare lines, a stream
that says it is one.
"""
import ast
import glob
import html
import io
import json
import os
import re
import select
import shutil
import subprocess
import time

import pytest

import test_g10_4_p362_an_older_setups_wrapper_is_said as P362
from conftest import claude_code_shell, typed_in_the_shell, with_python
from pitboard import alarm, cli, lane, leave, newer, page, render, store, updates
from scratch import scratch_env

NT = os.name == "nt"
WAYS = ("Every lane's open asks:", "As a page in a browser:")
OWN = "~/.pitboard/bin/pitboard"
LONG = "Should the release wait for the long run of the whole suite on every system that we have here today?"
BARE = leave.TYPED                                            # a bare `pitboard <command>`, no path before it


@pytest.fixture
def w(tmp_path):
    return P362.World(tmp_path, own=None)


def env_of(w, **more):
    """A terminal of the person's own: Python on the PATH, and no `pitboard`."""
    folders = [d for d in os.environ["PATH"].split(os.pathsep) if d and not os.path.exists(os.path.join(d, "pitboard"))]
    return scratch_env({"HOME": str(w.home), "USERPROFILE": str(w.home), "PATH": os.pathsep.join(folders),
                        "PITBOARD_TZ": "America/New_York", "PITBOARD_MACHINE": "studio-1", **more})


def steps_of(board):
    """What stands after each of the two lines' words, on the same line or on the lines set in below it."""
    lines, out = board.split("\n"), []
    for words in WAYS:
        at = [i for i, ln in enumerate(lines) if ln.startswith(words)]
        assert len(at) == 1, (words, board)
        rest = lines[at[0]][len(words):].strip()
        below = []
        for ln in lines[at[0] + 1:]:
            if rest or not ln.startswith("  "):
                break
            below.append(ln.strip())
        out.append(rest or "\n".join(below))
    return out


def shell(w, line):
    """The line as a person types it, in /bin/sh (Git Bash on Windows)."""
    return subprocess.run([claude_code_shell("/bin/sh"), "-c", line], env=with_python(env_of(w)), capture_output=True,
                          encoding="utf-8", cwd=str(w.home), stdin=subprocess.DEVNULL, timeout=120)


def boards(w):
    said = json.loads(w.run("hook", "user-prompt-submit", stdin=json.dumps({
        "session_id": "00000000-0000-4000-8000-000000000422", "hook_event_name": "UserPromptSubmit", "prompt": "pb",
        "session_title": "Walk One"})))
    return {"`pb` in a session": "\n".join(P362.texts(said)),
            "the board": w.run("board", "--lane", "walk-one", "--plain")}


def test_G10_2_P422_the_boards_two_lines_run_in_a_terminal_of_ones_own_and_show_the_asks(w):
    faults, page = [], w.pb / "views" / "asks.html"
    w.run("board", "--lane", "walk-one", "--plain")
    for where, board in boards(w).items():
        for words, step in zip(WAYS, steps_of(board)):
            page.unlink(missing_ok=True)
            r = shell(w, typed_in_the_shell(step))
            shown = r.stdout if words == WAYS[0] else page.read_text(encoding="utf-8") if page.exists() else ""
            if r.returncode != 0 or "Merge it?" not in shown:
                faults.append(f"{where}: {words} {step!r} ended {r.returncode}: {r.stdout}{r.stderr}")
    assert not faults, "\n".join(faults)


@pytest.mark.skipif(not NT, reason="each Windows shell's own line")
def test_G10_2_P422_on_windows_the_two_lines_run_in_powershell_and_in_command_prompt(w):
    root = os.path.join(os.environ["SYSTEMROOT"], "System32")
    faults = []
    for step in steps_of(boards(w)["the board"]):
        lines = step.split("\n")
        for label, argv in (("In PowerShell:", [os.path.join(root, "WindowsPowerShell", "v1.0", "powershell.exe"),
                                                "-NoProfile", "-NonInteractive", "-Command"]),
                            ("In Command Prompt", None)):
            at = next((i for i, ln in enumerate(lines) if ln.startswith(label)), None)
            line = lines[0] if len(lines) == 1 else lines[at + 1]
            call = argv + [line] if argv else f'"{os.path.join(root, "cmd.exe")}" /d /s /c "{line}"'
            r = subprocess.run(call, env=env_of(w), capture_output=True, encoding="utf-8", errors="replace",
                               cwd=str(w.home), stdin=subprocess.DEVNULL, timeout=120)
            if r.returncode != 0 or not r.stdout.strip():
                faults.append(f"{label} {line!r} ended {r.returncode}: {r.stdout}{r.stderr}")
    assert not faults, "\n".join(faults)


def test_G10_2_P422_the_two_lines_are_whole_at_every_width_and_as_they_were_where_the_home_holds_no_copy(w):
    for width in ("20", "30", "40", "100"):
        said = w.run("board", "--lane", "walk-one", "--plain", "--width", width)
        for step, words in zip(steps_of_wrapped(said), ("list --all-lanes", "page")):
            assert step.endswith(words) and ("pitboard" in step), (width, said)
            if not NT:
                assert step == f"{OWN} {words}", (width, said)
    shutil.rmtree(w.pb / "bin")
    shutil.rmtree(w.pb / "pitboard")
    lines = w.run("board", "--lane", "walk-one", "--plain").split("\n")
    assert f"{WAYS[0]} pitboard list --all-lanes" in lines and f"{WAYS[1]} pitboard page" in lines, lines


def steps_of_wrapped(board):
    """The command of each of the two, whole on one line: beside its words or on a line below them."""
    lines = [ln.strip() for ln in board.split("\n")]
    return [next((ln.rsplit(": ", 1)[-1] for ln in lines if re.search(rf"pitboard\S* {end}$", ln)), "no whole line")
            for end in ("list --all-lanes", "page")]


# ---------------------------------------------------------------- every other line, at a real terminal

def at_a_terminal(w, *argv, **more):
    """The command as a person runs it, the home's own copy, its output on a pty."""
    import pty
    ours, theirs = pty.openpty()
    try:
        p = subprocess.Popen([str(w.pb / "bin" / "pitboard"), *argv], env=env_of(w, COLUMNS="100", **more),
                             stdin=theirs,
                             stdout=theirs, stderr=theirs, cwd=str(w.home))
        os.close(theirs)
        said, end = b"", time.monotonic() + 60
        while time.monotonic() < end:
            if not select.select([ours], [], [], 0.2)[0]:
                if p.poll() is not None:
                    break
                continue
            try:
                part = os.read(ours, 65536)
            except OSError:                                  # Linux: the last writer is gone
                break
            if not part:
                break
            said += part
        p.wait(timeout=30)
    finally:
        os.close(ours)
    return said.decode("utf-8").replace("\r\n", "\n")


VIEWS = {"the board, a cut line": ("board", "--lane", "walk-one", "--plain"),
         "its history": ("board", "--lane", "walk-one", "--all", "--plain"),
         "the list": ("list", "--lane", "walk-one"), "every lane's list": ("list", "--all-lanes", "--sort", "stopped"),
         "setup's plan": ("setup", "--minimal"),
         "a lane that is none": ("list", "--lane", "no-such-lane")}


@pytest.mark.skipif(NT, reason="no pty on Windows: the next tests stand in for the terminal")
@pytest.mark.parametrize("view", sorted(VIEWS))
def test_G10_2_P422_at_a_terminal_every_command_that_is_handed_runs_there(w, view):
    w.run("add", "--lane", "walk-one", "--title", LONG, "--suggested", "Yes")
    said = at_a_terminal(w, *VIEWS[view])
    left = said.replace("begins with its first `pitboard add`", "")            # a word about it, no line to type
    assert not BARE.search(left), said
    typed = r" (?:show A\d+(?: --lane \S+)?|list --all-lanes|lanes|page)"
    found = sorted(set(re.findall(re.escape(OWN) + typed, said)))
    assert found, said
    for line in found:
        r = shell(w, line)
        assert r.returncode == 0 and r.stdout.strip(), (line, r.stdout, r.stderr)


@pytest.mark.skipif(NT, reason="no pty on Windows")
def test_G10_2_P422_in_a_session_on_the_path_and_to_a_program_the_short_word_stays(w):
    w.run("add", "--lane", "walk-one", "--title", LONG, "--suggested", "Yes")
    view = ("list", "--lane", "walk-one")
    assert f"{OWN} show A2" in at_a_terminal(w, *view)
    path = os.pathsep.join([str(w.d / "bin"), env_of(w)["PATH"]])
    for why, said in (("in a session", at_a_terminal(w, *view, CLAUDECODE="1")),
                      ("on the PATH", at_a_terminal(w, *view, PATH=path)),
                      ("a program reads it", w.run(*view))):
        assert "pitboard show A2" in said and OWN not in said, (why, said)


@pytest.mark.skipif(NT, reason="no pty on Windows")
def test_G10_2_P422_where_a_variable_names_another_home_the_line_names_that_home_also_with_pitboard_on_the_path(w):
    """Seen 2026-12-23 on Linux: two homes, a lane of one name in each, `pitboard` on the PATH, the second home named by
    PITBOARD_HOME: its list ended "pitboard show A1 --lane walk-one", which in the next terminal, without the variable,
    shows the first home's A1. A session keeps the short word: its variable is there for each command it runs."""
    second, theirs = w.home / "other pb", "Is the other home's question here, and is it long enough to be cut by a list?"
    var, path = {"PITBOARD_HOME": str(second)}, os.pathsep.join([str(w.d / "bin"), env_of(w)["PATH"]])
    for argv in (("setup", "--minimal", "--apply"),
                 ("add", "--lane", "walk-one", "--title", theirs, "--suggested", "Yes")):
        r = subprocess.run([str(w.d / "bin" / "pitboard"), *argv], env=env_of(w, **var), capture_output=True,
                           encoding="utf-8", cwd=str(w.home), stdin=subprocess.DEVNULL, timeout=120)
        assert r.returncode == 0, (r.stdout, r.stderr)
    for view in (("list", "--lane", "walk-one"), ("list", "--all-lanes", "--sort", "stopped"), ("board", "--lane", "walk-one", "--plain"),
                 ("board", "--lane", "walk-one", "--all", "--plain")):
        said = at_a_terminal(w, *view, PATH=path, **var)
        line = re.search(r"\S*[^\n·]*pitboard\S* show A1 --lane walk-one", said)
        assert line, said
        r = subprocess.run(["/bin/sh", "-c", line.group(0).strip()], env=env_of(w, PATH=path), capture_output=True,
                           encoding="utf-8", cwd=str(w.home), stdin=subprocess.DEVNULL, timeout=120)
        assert r.returncode == 0 and theirs in " ".join(r.stdout.split()), (view, line.group(0), r.stdout, r.stderr)
        assert "pitboard show A1" in at_a_terminal(w, *view, PATH=path, CLAUDECODE="1", **var)


# ---------------------------------------------------------------- the page and the alarm's detail

HOMES = [".pitboard"] if NT else [".pitboard", "it's  a <b> & \"c\" \u00eb"]


def in_home(w, home, *argv):
    sh = [claude_code_shell("/bin/sh")] if NT else []          # Windows itself starts no file without an ending
    r = subprocess.run([*sh, str(home / "bin" / "pitboard"), *argv], env=with_python(env_of(w)) if NT else env_of(w),
                       capture_output=True, encoding="utf-8", cwd=str(w.home), stdin=subprocess.DEVNULL, timeout=120)
    assert r.returncode == 0, (argv, r.stdout, r.stderr)
    return r.stdout


def damaged_home(w, name):
    """This home, or a copy of it by another name (its launcher acts for the home it stands in): one lane's log holds a
    line that is none, another lane has two asks of one number."""
    home = w.home / name
    if home != w.pb:
        shutil.copytree(w.pb, home)
    for title in ("The first?", "The second?"):
        in_home(w, home, "add", "--lane", "walk-two", "--title", title, "--suggested", "Yes")
    two = home / "lanes" / "walk-two.jsonl"
    two.write_bytes(two.read_bytes().replace(b'"A2"', b'"A1"'))
    with open(home / "lanes" / "walk-one.jsonl", "ab") as f:
        f.write(b"not json at all\n")
    for lane_key in ("walk-one", "walk-two"):
        (home / "state" / f"{lane_key}.json").unlink(missing_ok=True)
    return home


@pytest.mark.parametrize("name", HOMES, ids=["the default home", "a name with signs in it"][:len(HOMES)])
def test_G10_2_P422_the_pages_commands_run_in_a_terminal_of_ones_own(w, name):
    """The page is read in a browser: each command on it is typed, as shown, in a terminal with no `pitboard`."""
    home, faults = damaged_home(w, name), []
    in_home(w, home, "page")
    raw = (home / "views" / "asks.html").read_text(encoding="utf-8")
    shown = [html.unescape(x) for x in re.findall(r"<(?:p|dd)\b[^>]*>(.*?)</(?:p|dd)>", raw, re.S)]
    words = re.compile(r"In a terminal, (?:this tells them apart:\n(.*)|(.*) tells them apart\.)", re.S)
    apart = [m.group(1) or m.group(2) for m in map(words.search, shown) if m]
    seen = [x.split(render.SEEN_ASK + "\n")[1] for x in shown if render.SEEN_ASK in x]
    assert len(apart) == 2 and len(seen) == 1, shown
    for step, want in [(s, ("The first?", "The second?")) for s in apart] + [(seen[0], ("Marked as seen",))]:
        r = shell(w, typed_in_the_shell(step))
        if r.returncode != 0 or not all(x in r.stdout for x in want):
            faults.append(f"the page: {step!r} ended {r.returncode}: {r.stdout}{r.stderr}")
    assert not faults, "\n".join(faults)
    assert "--seen" not in (home / "views" / "asks.html").read_text(encoding="utf-8"), "it acted for this home"


@pytest.mark.skipif(NT, reason="there the alarm's detail names no command: the page holds the step (P200)")
@pytest.mark.parametrize("name", HOMES, ids=["the default home", "a name with signs in it"][:len(HOMES)])
def test_G10_2_P422_the_step_the_alarm_shows_runs_in_a_terminal_of_ones_own(w, name, monkeypatch):
    """The alarm shows each line of the detail through its own `clean`, which makes many spaces one and the account's
    home `~`: what is typed is the line after that."""
    home = damaged_home(w, name)
    once = json.loads(in_home(w, home, "alarm", "--waits"))["once"]
    monkeypatch.setenv("HOME", str(w.home))
    step = alarm.clean(once[0]["detail"][-1], 400)
    r = shell(w, step)
    assert r.returncode == 0 and "Marked as seen" in r.stdout, f"{step!r} ended {r.returncode}: {r.stdout}{r.stderr}"
    assert json.loads(in_home(w, home, "alarm", "--waits"))["once"] == [] and str(w.home) not in step


def test_G10_2_P422_the_page_stands_as_it_is_while_nothing_changed(term):
    """The page is compared with the words it should hold (page.says), so both are made by one builder; a home with no
    copy gets the bare word off Windows, never a path."""
    pb, d = term / ".pitboard", {"not_events": 1, "lost": [], "seen": False}
    (pb / "views").mkdir()
    for there in (True, False):
        words = page._log_said("walk-one", d)
        (pb / "views" / "asks.html").write_text(page.text(words), encoding="utf-8")
        assert page.says(page._log_said("walk-one", d)) and page.says(render.log_said("walk-one", d))
        twice = page._to_answer(asks(1)[0], {"A1"})
        if not NT:
            assert (OWN in words and OWN in twice) is there and bool(BARE.search(words + twice)) is not there
        shutil.rmtree(pb / "bin", ignore_errors=True)


# ---------------------------------------------------------------- the rare lines, in this process

class Terminal(io.StringIO):
    def isatty(self):
        return True


@pytest.fixture
def term(tmp_path, monkeypatch):
    """A home with a copy of the launcher, and a command that prints to a terminal with no `pitboard` on its PATH."""
    home = tmp_path / "home"
    for part in ("bin", "pitboard"):
        (home / ".pitboard" / part).mkdir(parents=True)
    (home / ".pitboard" / "bin" / "pitboard").write_text("#!/bin/sh\n")
    (home / ".pitboard" / "pitboard" / "launch.py").write_text("")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("PATH", str(tmp_path))
    for name in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CONFIG_DIR", "COLUMNS", *leave.IN_SESSION):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setitem(cli._RUN, "out", Terminal())
    return home


def asks(n, title="Merge it?", **more):
    return [dict({"ask": f"A{i}", "uid": f"u{i}", "status": "open", "kind": "question", "severity": "blocking",
                  "title": title, "asked_at": "2026-12-23T10:00:00.000Z", "lane": "walk-one"}, **more)
            for i in range(1, n + 1)]


def rare(home):
    """Every place that hands a command and is not reached above: its words, made as the product makes them."""
    from datetime import timezone
    tz, twice = timezone.utc, [dict(a, ask="A1") for a in asks(2)]
    board = lambda a, **k: render.board_open(a, "Walk One", tz, plain=True, **k)            # noqa: E731
    pin = home / ".pitboard" / "update" / "pin"
    pin.parent.mkdir()
    pin.write_text("0.0.1\n")
    got = {"names": "99.0.0", "rows": [], "cat": "thewindstorm"}
    pinned = newer._line(got)
    pin.unlink()
    held = newer._line(dict(got, rows=[(None, "99.0.0", "user", None)]))
    e = store.NotKnown(str(home / "log"), OSError("full"), OSError("full"))
    a = asks(1)[0]
    return {
        "more than fit": board(asks(40)), "more than fit, by --lane": board(asks(40), lane="walk-one"),
        "one ID, two asks": board(twice), "two IDs, four asks": board(twice + [dict(x, ask="A2") for x in twice]),
        "another lane's board": board([], elsewhere=("other", 2)), "its name's lane": board(asks(1), also=("other", 2)),
        "history's last line": render.board_history(asks(1), "Walk One", tz, plain=True),
        "a pin": pinned[1], "an older one held": held[1],
        "the log not known": cli._log_failed(e), "which lane": lane.which(),
        "a damaged log's step": "\n".join(cli._seen_step("walk-one", 100)),
        "the segment of a damaged log": cli._segment_words("walk-one", {"not_events": 1, "lost": [], "seen": False}),
        "what an ask stops": "\n".join(cli._unsaid_lines(type("C", (), {"key": "walk-one"}), a)),
        "stopped work that can wait": "\n".join(cli._unsaid_lines(type("C", (), {"key": "walk-one"}), dict(
            a, severity="can-wait", stops="the deploy"))),
        "updates off": "\n".join(updates_off())}


def updates_off():
    real = updates.state
    updates.state = lambda: ("off", "thewindstorm", [("DISABLE_AUTOUPDATER", "the shell")], None)
    try:
        return updates.version_lines()[1]
    finally:
        updates.state = real


@pytest.mark.skipif(NT, reason="Windows says what to type in place of `pitboard`: the next test")
def test_G10_2_P422_the_rare_lines_too_name_the_homes_copy_at_a_terminal(term):
    bad = {k: v for k, v in rare(term).items() if v and (BARE.search(v) or OWN + " " not in v)}
    assert not bad, "\n".join(f"{k}: {v}" for k, v in bad.items())
    cli._RUN["out"] = io.StringIO()                           # a program reads it
    shutil.rmtree(term / ".pitboard" / "update")
    bad = {k: v for k, v in rare(term).items() if v and (not BARE.search(v) or OWN in v)}
    assert not bad, "\n".join(f"{k}: {v}" for k, v in bad.items())


def test_G10_2_P422_on_windows_a_terminal_without_pitboard_gets_every_shells_line_for_it(term, monkeypatch):
    """Stood in elsewhere: at such a terminal the words for `pitboard` never speak of Git Bash alone, and name the
    home's own copy for each shell; to a program P298's words stay, byte for byte."""
    monkeypatch.setattr(leave, "_windows", lambda: True)
    monkeypatch.setattr(leave, "ps_pitboard", lambda home: "& 'C:\\py.exe' -I 'C:\\pb\\launch.py'")
    step = "In PowerShell:\nPS\nIn Command Prompt:\nCMD"
    monkeypatch.setattr(leave, "home_steps", lambda home, *words: leave.kept(step))
    home, text = str(term / ".pitboard"), "`pitboard show A1`"
    assert leave.ps_beside(text, home) == f"{text}\nIn this terminal, in place of `pitboard`, type:\n{step}"
    cli._RUN["out"] = io.StringIO()
    assert leave.ps_beside(text, home).split("\n")[1:] == [leave.PS_IN_PLACE, leave.ps_pitboard(home)]
    board = f"{text}\nAs a page in a browser: {leave.ps_pitboard(home)} page"
    assert leave.ps_beside(board, home).endswith(f"\n{leave.PS_IN_PLACE}\n{leave.ps_pitboard(home)}")


# ---------------------------------------------------------------- and no new line forgets it

# The bare `pitboard <command>` texts the code still holds outside leave.typed, by file and how many. hooks.py is not
# counted: a session reads its words. render.py: the reminder, which a session reads. cli.py: two for a home with no
# copy, one word about `add`, one for a session, two that leave.own_step turns. leave.py: the usage line, the plan's
# title, one typed in a session, and marks of files. setup.py, oldwrapper.py: the first or
# last line of a file setup writes.
LEFT = {"render.py": 9, "cli.py": 6, "leave.py": 7, "setup.py": 3, "oldwrapper.py": 1}


def bare_in(path):
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    docs = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef))
            and n.body and isinstance(n.body[0], ast.Expr)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs and BARE.search(n.value)]


def test_G10_2_P422_a_new_line_that_names_pitboard_is_looked_at():
    root = os.path.dirname(os.path.abspath(cli.__file__))
    found = {os.path.basename(p): bare_in(p) for p in sorted(glob.glob(os.path.join(root, "*.py")))
             if os.path.basename(p) != "hooks.py"}
    counts = {k: len(v) for k, v in found.items() if v}
    assert counts == LEFT, ("a line a person types goes through leave.typed or leave.own_line (P422); any other is "
                            f"counted in LEFT: {json.dumps(found, indent=1)}")


@pytest.mark.parametrize("module", [leave, render], ids=lambda m: m.__name__)
def test_G10_2_P422_the_printers_new_names_take_no_other_names_place(module):
    """leave.py is long: a name made twice at its top would take the first one's place, for Windows' own code too."""
    with open(module.__file__, encoding="utf-8") as f:
        body = ast.parse(f.read()).body
    names = [n.name for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    names += [t.id for n in body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)]
    assert not {n for n in names if names.count(n) > 1} and render.HELD == leave.SPACE
