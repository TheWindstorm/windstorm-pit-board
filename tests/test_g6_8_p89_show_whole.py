"""P89 (G6.8): `pitboard show ID` prints every word of the ask, every field, wrapped at the width and never cut, in
a terminal and in a pipe alike; the board, the list and the reminder may stay short, and any line they cut ends
with the way to read that ask whole.

Seen 2026-11-25: an ask's title, its steps and its why ended in "…" at about 100 columns in `pitboard board` and in
`pitboard show A1` alike, and `show` had no way to print a field whole. An ask whose steps are cut cannot be acted
on. The cause was the plan's own rule: all text fits 100 columns, and longer text is cut.

The ask planted here holds every text field at the longest the contract takes (a title of 120 characters, ten steps
of 200, a why of 500, a detail of 2 000): the title, the steps and the why come to more than 600 characters each
way round, and one word of the detail is wider than any line.
"""
import io
import json
import os
import re
import subprocess
from datetime import datetime, timezone

import pytest

from conftest import as_agent, before_windows_lines
from pitboard import cli, contract, leave, render, timefmt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID = "00000000-0000-4000-8000-000000000089"
KEY = "api-server"


def words(mark, size):
    """Exactly `size` characters of words, each one its own (so a lost or doubled word shows)."""
    out, n = "", 0
    while len(out) < size:
        n += 1
        out += f"{mark}{n:03d} "
    return out[:size].rstrip().ljust(size, "x")


TITLE = words("title", 120)
STEPS = [words(f"step{i}w", 200) for i in range(1, 11)]
WHY = words("why", 500)
LINK = "https://example.invalid/" + "a-very-long-path-with-no-space/" * 5 + "end"       # wider than any line
DETAIL = (words("detail", 1700) + " " + LINK + " ").ljust(1990, "y") + " last-word"
FIELDS = [TITLE, WHY, DETAIL] + STEPS


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    assert len(TITLE) == 120 and len(WHY) == 500 and len(DETAIL) == 2000 and {len(x) for x in STEPS} == {200}
    argv = ["add", "--lane", KEY, "--kind", "hand", "--yours", "login", "--title", TITLE, "--why", WHY, "--detail", DETAIL]
    for step in STEPS:
        argv += ["--step", step]
    run(*argv)                                                       # A1: every field at its longest
    run("add", "--lane", KEY, "--title", "Merge now?", "--suggested", "yes")          # A2: a short one
    run("add", "--lane", KEY, "--title", TITLE, "--suggested", WHY)                   # A3: a long suggested answer
    return tmp_path


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def squeezed(text):
    return "".join(text.split())


def whole(out, width, where, faults):
    """Every field of A1 is in `out`, word for word and in order, no line is wider than the width, none is cut."""
    lines = out.splitlines()
    wide = [ln for ln in lines if render.cols(ln) > width]
    if wide:
        faults.append(f"{where}: {len(wide)} lines are wider than {width}: {wide[0]!r}")
    if any(ln.rstrip().endswith("…") for ln in lines):
        faults.append(f"{where}: a line is cut: {[ln for ln in lines if ln.rstrip().endswith('…')][0]!r}")
    got = squeezed(out)
    for name, text in zip(["title", "why", "detail"] + [f"step {i}" for i in range(1, 11)], FIELDS):
        if squeezed(text) not in got:
            faults.append(f"{where}: the {name} is not whole")
    for name, text in (("title", TITLE), ("why", WHY), ("step 1", STEPS[0])):       # wrapped between words:
        for word in text.split():                                                   # no word of these is broken
            if not any(word in ln.split() for ln in lines):
                faults.append(f"{where}: the word {word!r} of the {name} is broken over two lines")
                break


def test_G6_8_P89_show_prints_every_word_wrapped_never_cut_and_a_cut_line_names_the_way_to_read_it_whole(
        home, monkeypatch):
    faults = []
    # (a) show: at 40 columns, at 100, wider than the short views' 100, with no width given, and through a pipe
    for width in (40, 100, 140):
        monkeypatch.setenv("COLUMNS", str(width))
        whole(run("show", "A1", "--lane", KEY), width, f"show at {width} columns", faults)
    monkeypatch.delenv("COLUMNS")
    whole(run("show", "A1", "--lane", KEY), 100, "show with no width given", faults)
    env = {k: v for k, v in os.environ.items() if k != "COLUMNS"}
    for width in (None, 40):
        argv, e = as_agent([os.path.join(ROOT, "bin", "pitboard"), "show", "A1", "--lane", KEY],   # Git Bash on Windows
                           env if width is None else dict(env, COLUMNS=str(width)))
        r = subprocess.run(argv, env=e, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                           timeout=60)
        if r.returncode != 0 or r.stderr:
            faults.append(f"show through a pipe: exit {r.returncode}: {r.stderr!r}")
        whole(r.stdout, width or 100, f"show through a pipe (COLUMNS {width})", faults)
    shown = run("show", "A1", "--lane", KEY).splitlines()
    if "title: " + TITLE.split()[0] not in shown[[ln.startswith("title: ") for ln in shown].index(True)]:
        faults.append(f"show: the title's line does not begin `title: `: {shown[:6]}")
    if json.loads(run("show", "A1", "--lane", KEY, "--json"))["asks"][0]["steps"] != STEPS:
        faults.append("show --json: the steps are not as recorded")

    # (b) the board, the list, every lane's list and the board a prompt shows: a cut line ends with the way
    def hook(name, **more):
        obj = dict({"session_id": SID, "hook_event_name": name, "cwd": "/home/user/project", "source": "startup",
                    "session_title": "API Server"}, **more)
        text = run("hook", name, stdin=json.dumps(obj))
        return json.loads(text) if text else {}

    hook("session-start")
    for width in (100, 40, 20):
        monkeypatch.setenv("COLUMNS", str(width))
        views = {"board": (run("board", "--lane", KEY), " --lane " + KEY),   # P425: no lane of the reader's own
                 "board --all": (run("board", "--lane", KEY, "--all"), " --lane " + KEY),
                 "list": (run("list", "--lane", KEY), " --lane " + KEY),
                 "list --all-lanes --sort stopped": (run("list", "--all-lanes", "--sort", "stopped"), " --lane " + KEY),
                 "the board a prompt shows": (hook("user-prompt-submit", prompt="pb")["reason"], "")}
        if width != 100:
            del views["the board a prompt shows"]              # it is drawn at 100 columns, whatever the terminal
        if "…" in run("list", "--all-lanes"):                  # P441: its asks stand in full words
            faults.append(f"list --all-lanes at {width}: a line is cut")
        for name, (text, lane) in views.items():
            lines = text.splitlines()
            # P298, P339: PowerShell's own line to type is whole on Windows, past any width: P298's tests hold it
            # and a board a prompt shows (a hook's words, read by Claude Code, not by a shell) has none (P298: commands)
            held = before_windows_lines(text) if leave.TYPED.search(text) and "prompt" not in name else text
            if max(render.cols(ln) for ln in held.splitlines()) > width:
                faults.append(f"{name} at {width}: a line is wider than the width")
            cut = [i for i, ln in enumerate(lines)             # the cut lines that are an ask's own
                   if "…" in ln and not ln.startswith(("PIT BOARD", "Answer:", "pb = open asks", "YOUR WORD", "YOUR HANDS"))]
            if not cut:
                faults.append(f"{name} at {width}: no line is cut, so nothing is tested: {lines}")
            for i in cut:
                under = squeezed("".join(lines[i + 1:i + 4]))  # too narrow for both: the way, whole, on the lines under
                if not (re.search("… pitboard show A[123]" + re.escape(lane) + "$", lines[i])
                        or lines[i].endswith("…") and re.match("pitboardshowA[123]" + re.escape(squeezed(lane)), under)):
                    faults.append(f"{name} at {width}: a cut line does not end with the way to read the ask "
                                  f"whole: {lines[i:i + 3]!r}")
            if width == 100:
                short = [ln for ln in lines if "Merge now?" in ln]
                if not short or any("pitboard show" in ln for ln in short):
                    faults.append(f"{name} at 100: the short ask's line is not as it was: {short}")
    with open(os.path.join(ROOT, "DNA-STRAND-MASTER-PLAN.md"), encoding="utf-8") as f:     # G6.8 is amended to say so
        g68 = [ln for ln in f if ln.startswith("**G6.8**")]
    for words in ("`pitboard show ID` is never cut: it prints every word of the ask, every field, wrapped at the width, "
                  "in a terminal and in a pipe alike", "that is cut ends with the way to read that ask whole"):
        if len(g68) != 1 or words not in g68[0]:
            faults.append(f"G6.8 in the plan does not say: {words}")
    assert not faults, "\n".join(faults)


def test_G6_8_P89_a_reminder_that_is_cut_ends_with_the_way_to_read_the_asks_whole():
    """The reminder for the model stays under its 3 000 characters; when even the rules and the answered asks do
    not fit, what is cut ends with the commands that show every ask and one ask whole."""
    now = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
    ts = contract.ts_of(now)
    asks = [{"ask": f"A{n}", "uid": f"{n:032x}", "status": "answered", "answered_via": "page", "answer": "y" * 900,
             "title": "t", "asked_at": ts, "kind": "question", "severity": "blocking"} for n in range(1, 6)]
    text = render.reminder_text(KEY, "API Server", "studio-1", asks, timefmt.zone("America/New_York"), now=now)
    assert len(text) < render.REMINDER_MAX_CHARS
    assert text.endswith("… (cut here: `pitboard list` shows every ask, `pitboard show <ID>` one ask whole)"), text[-120:]
    short = render.reminder_text(KEY, "API Server", "studio-1", asks[:1], timefmt.zone("America/New_York"), now=now)
    assert "cut here" not in short and "…" not in short
