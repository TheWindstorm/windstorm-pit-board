"""P90 (G11.1): one view of every lane's open asks on a machine, with the lane and the ask's ID on each line. P84's
list is that view, built once; this row is the person's side of it. The view is what the count's door opens (P88),
and each ask in it can be read whole (P89): on the page as it stands, in the printed list by the command a cut line
ends with, typed as printed. The page and the list hold the same asks: no lane left out, no ask twice, none that is
closed.

Seen 2026-11-25 by the skill's owner on their own machine: they work across many lanes, but the board and the list
showed one lane, the session's own, and one coordinator kept a second list by hand for that. The row is proven only
when the owner reads every lane's asks in the view on their own machine.
"""
import html
import io
import json
import os
import re
import shlex
from urllib.parse import urlsplit
from urllib.request import url2pathname

import pytest

from conftest import before_windows_lines
from pitboard import cli

LANES = {"web-shop": "Web Shop", "api-server": "API Server", "night-batch": "Night Batch", "docs": "Docs",
         "idle-lane": "Idle Lane"}
WHY = " ".join(f"reason{i}" for i in range(55))                       # 480 characters: longer than any line
WHOLE = {                                                             # every open ask, and each word a person must reach
    ("web-shop", "A1"): ["Raise the price?", "yes, by five percent", WHY, "The courier's letter is in the shared folder."],
    ("web-shop", "A2"): ["Plug in the label printer", "Plug it into the left port", "Switch it on, then wait for the green light"],
    ("api-server", "A1"): ["May I delete the old build cache?"],
    ("api-server", "A2"): ["Deploy now or after the freeze?", "after the freeze", "Feb 1"],
    ("night-batch", "A1"): ["Skip tonight?"],
}
CLOSED = ["Old question?", "Which name for the guide?"]
LINK = re.compile("\x1b\\]8;;([^\x07\x1b]*)\x07(.*?)\x1b\\]8;;\x07", re.S)


def run(*argv, stdin="", code=0):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        got = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("COLUMNS", "100")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TMUX"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    for n, (key, name) in enumerate(LANES.items()):
        obj = {"session_id": f"00000000-0000-4000-8000-00000000090{n}", "hook_event_name": "SessionStart",
               "source": "startup", "cwd": "/home/user/project", "session_title": name}
        run("hook", "session-start", stdin=json.dumps(obj))
    run("add", "--lane", "web-shop", "--title", "Raise the price?", "--suggested", "yes, by five percent", "--why", WHY,
        "--detail", "The courier's letter is in the shared folder.")                                           # A1
    run("add", "--lane", "web-shop", "--kind", "hand", "--yours", "device", "--title", "Plug in the label printer",
        "--step", "Plug it into the left port", "--step", "Switch it on, then wait for the green light")       # A2
    run("add", "--lane", "api-server", "--kind", "permission", "--severity", "blocking",
        "--title", "May I delete the old build cache?")                                                        # A1
    run("add", "--lane", "api-server", "--kind", "decision", "--title", "Deploy now or after the freeze?",
        "--suggested", "after the freeze", "--deadline", "2031-02-01 09:00")                                   # A2
    run("add", "--lane", "night-batch", "--title", "Skip tonight?", "--suggested", "yes")                     # A1
    run("add", "--lane", "night-batch", "--title", "Old question?", "--suggested", "yes")                     # A2, closed
    run("done", "--lane", "night-batch", "A2")
    run("add", "--lane", "docs", "--title", "Which name for the guide?", "--suggested", "Field guide")        # A1, closed
    run("done", "--lane", "docs", "A1")
    return pb


def led_by(text):
    """[(lane key, ask ID)] of the printed list at its full width: what each line is led by. P155: a cut line's way
    may stand on the line under it, where it would leave the ask's own words fewer than 30 columns, and the words on
    indented lines under it where they would get fewer than 20; each is read with the line above."""
    got = []
    for ln in before_windows_lines(text).splitlines():          # PowerShell's lines after: test_G7_7_P298_on_windows_show_and_the_board_carry_it_when_they_name_pitboard
        if got and isinstance(got[-1], tuple) and (ln == f"pitboard show {got[-1][1]} --lane {got[-1][0]}"
                                                   or ln.startswith("    ")):
            continue
        key = next((k for k, n in LANES.items() if ln.startswith(n + " ")), None)
        m = re.match(r"\s+(A\d+)\s", ln[len(LANES[key]):]) if key else None
        got.append((key, m.group(1)) if m else ln)
    return got


def ways(text):
    """[(lane key, ask ID, the command)] of a printed list whose lines are cut: what each line ends with."""
    got = []
    for ln in before_windows_lines(text).splitlines():          # PowerShell's lines after: test_G7_7_P298_on_windows_show_and_the_board_carry_it_when_they_name_pitboard
        m = re.search(r"… (pitboard show (A\d+) --lane ([a-z0-9-]+))$", ln)
        got.append((m.group(3), m.group(2), m.group(1)) if m else ln)
    return got


def page_text(pb):
    with open(os.path.join(str(pb), "views", "asks.html"), encoding="utf-8") as f:
        raw = f.read()
    heads = re.findall(r'<h3><span class="lane">(.*?)</span> · <span class="id">(.*?)</span>', raw)
    return raw, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split()), [(html.unescape(n), i) for n, i in heads]


def want_by_name():
    return sorted((LANES[k], i) for k, i in WHOLE)


def test_G11_1_P90_the_page_and_the_list_hold_the_same_asks_of_every_lane_each_with_its_lane_and_id(home, monkeypatch):
    faults = []
    wide = led_by(run("list", "--all-lanes", "--sort", "stopped"))
    if sorted(map(str, wide)) != sorted(map(str, WHOLE)):
        faults.append(f"the list at 100 columns is not led by each open ask's lane and ID, once each: {wide}")
    monkeypatch.setenv("COLUMNS", "40")
    narrow = ways(run("list", "--all-lanes", "--sort", "stopped"))
    if sorted(str(w[:2]) for w in narrow) != sorted(map(str, WHOLE)):
        faults.append(f"the list at 40 columns does not name each open ask's lane and ID on its line, once each: {narrow}")
    data = json.loads(run("list", "--all-lanes", "--json"))
    if sorted((a["lane"], a["ask"]) for a in data["asks"] if a["status"] == "open") != sorted(WHOLE):
        faults.append(f"the list as JSON does not hold the same asks: {[(a['lane'], a['ask'], a['status']) for a in data['asks']]}")
    if not os.path.isfile(home / "views" / "asks.html"):
        raise AssertionError("\n".join(faults + ["no page of every lane's open asks is in Pit Board's home"]))
    raw, text, heads = page_text(home)
    if sorted(heads) != want_by_name():
        faults.append(f"the page's asks, by the lane and ID in each heading, are not the open asks once each: {sorted(heads)}")
    if f"every lane on studio-1 · {len(WHOLE)} open" not in text:
        faults.append("the page's first line does not count the open asks of every lane")
    for title in CLOSED:
        if title in text or title in run("list", "--all-lanes", "--sort", "stopped"):
            faults.append(f"a closed ask is shown: {title!r}")
    for name in ("Docs", "Idle Lane"):
        if any(h[0] == name for h in heads) or any(isinstance(w, tuple) and LANES.get(w[0]) == name for w in wide):
            faults.append(f"a lane with nothing open leads a line: {name}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G11_1_P90_each_ask_in_the_view_can_be_read_whole(home, monkeypatch):
    faults = []
    if not os.path.isfile(home / "views" / "asks.html"):
        raise AssertionError("no page of every lane's open asks is in Pit Board's home")
    raw, text, heads = page_text(home)
    for (key, ref), values in WHOLE.items():
        for v in values:
            if v not in text:
                faults.append(f"the page does not show {LANES[key]} {ref} whole: {v[:60]!r} is not on it")
    if "…" in text:
        faults.append("the page cuts something short")
    monkeypatch.setenv("COLUMNS", "40")
    for w in ways(run("list", "--all-lanes", "--sort", "stopped")):
        if not isinstance(w, tuple):
            faults.append(f"a line of the list at 40 columns is cut and does not end with the way to read it whole: {w!r}")
            continue
        key, ref, line = w
        argv = shlex.split(line)
        shown = " ".join(run(*argv[1:]).split())                       # the command, typed as printed
        for v in WHOLE.get((key, ref), ["an ask that is not open"]):
            if " ".join(v.split()) not in shown:
                faults.append(f"{line}: does not print {v[:60]!r}")
        if argv[0] != "pitboard" or "…" in shown:
            faults.append(f"{line}: is not a pitboard command, or what it prints is cut")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G11_1_P90_the_view_is_one_step_from_the_count_in_every_lane(home, monkeypatch):
    faults = []
    want = os.path.join(str(home), "views", "asks.html")
    for key in LANES:
        board = run("board", "--lane", key, "--plain")
        if "pitboard list --all-lanes" not in " ".join(board.split()) or "pitboard page" not in board:
            faults.append(f"the board in {key} does not name the two ways to every lane's asks: {board!r}")
    monkeypatch.delenv("NO_COLOR")
    for key in sorted({k for k, _ in WHOLE}):
        seg = run("status", "--lane", key, stdin="{}")
        found = LINK.findall(seg)
        target = url2pathname(urlsplit(found[0][0]).path) if len(found) == 1 else None   # P198: the system's reader
        if target is None or os.path.normcase(target) != os.path.normcase(want):
            faults.append(f"the count in {key} is not a link to the page in Pit Board's home: {seg!r}")
            continue
        raw, text, heads = page_text(home)
        if sorted(heads) != want_by_name():
            faults.append(f"the page the count in {key} leads to does not hold every lane's open asks: {sorted(heads)}")
    said = run("page")
    if want not in said.splitlines()[1].strip() or not os.path.isfile(want):
        faults.append(f"pitboard page does not give the page's place on a line of its own: {said!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def test_G11_1_P90_an_ask_closed_in_one_lane_leaves_both_views_with_the_rest_and_nothing_else_changes(home):
    if not os.path.isfile(home / "views" / "asks.html"):
        raise AssertionError("no page of every lane's open asks is in Pit Board's home")
    run("answer", "--lane", "api-server", "A1", "--answer", "yes, delete it", "--by", "operator")
    run("done", "--lane", "api-server", "A1")
    rest = sorted(k for k in WHOLE if k != ("api-server", "A1"))
    raw, text, heads = page_text(home)                                 # with no command between: written anew by the write
    assert sorted(heads) == sorted((LANES[k], i) for k, i in rest), heads
    assert sorted(map(str, led_by(run("list", "--all-lanes", "--sort", "stopped")))) == sorted(map(str, rest))
    assert "May I delete the old build cache?" not in text and f"· {len(rest)} open" in text
