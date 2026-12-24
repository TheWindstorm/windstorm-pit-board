"""P88 (G10.2): the count in the status line is a door. Where the terminal passes links it is an OSC 8 link to a page
Pit Board keeps in its own home: every lane's open asks on this computer, each one whole, in the two lists of P92.
The page is one file of mode 600 with no script and no outside address, written anew on every write; every value an
agent or another program wrote goes onto it only as text, and into the link only encoded.

Seen 2026-11-25 by the skill's owner on their own machine, the first time they used the board: the red count showed
in the status line, they clicked it, and nothing opened. Nothing on the screen said how to open the asks.

The home here has a space, a percent sign and a letter outside ASCII in its path, so the link has something to
encode. A title, a step, a why, a suggested answer, a detail and a lane's name each carry markup; one title and one
step carry a script.
"""
import io
import json
import os
import re
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import url2pathname

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, NOT_ON_WINDOWS_MODE, make_link, shut

from pitboard import cli, lane, leave, page as page_module, timefmt
from told import told
import winform as W

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(leave.__file__)))   # the running copy

A = ("00000000-0000-4000-8000-000000000188", "API Server")
B = ("00000000-0000-4000-8000-000000000189", '<i>Web</i> & "Shop"')
EVIL_TITLE = 'Ship <script>alert("t")</script> & <b>bold</b> now?'
EVIL_STEP = "Open <img src=x onerror=alert(1)> then </li></ol><h1>big</h1><script>steal()</script>"
EVIL_WHY = '</p><a href="https://example.invalid/x">click here</a> because \'quoted\' "twice"'
EVIL_SUGGESTED = '<iframe src="https://example.invalid/"></iframe> yes'
EVIL_DETAIL = "<style>body{display:none}</style> &amp; &lt;not a tag&gt; <!-- hidden --> ]]>"
TAGS = {"html", "head", "meta", "title", "style", "body", "h1", "h2", "h3", "p", "section", "dl", "dt", "dd", "ol",
        "li", "span"}
ATTRS = {"charset", "http-equiv", "content", "name", "lang", "class"}
LINK = re.compile("\x1b\\]8;;([^\x07\x1b]*)\x07(.*?)\x1b\\]8;;\x07", re.S)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "pb home 100% né"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    return pb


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


def own_line(launch, word):
    """The person's `page` line: on Linux and macOS the word (the home's copy, or a bare pitboard); on Windows (P184,
    P216) Python by its full path on that launch.py, in each shell's own form, by the rule written on its own in
    winform.py."""
    if os.name == "nt":
        return W.said([[sys.executable, "-I", launch, "page"]], leave.NO_CMD_LINE)
    return word + " page"


def door_note(note, home):
    """A door's note with the page's step: `pitboard page` on Linux and macOS; on Windows by P200's rule for the
    status line (ruling B, written on its own in winform.py) while the home holds its own copy, else the note alone:
    the command only while its copy is there (P96)."""
    if os.name != "nt":
        return note + ": pitboard page"
    return W.status_line(note, str(home), "page") if os.path.isfile(os.path.join(str(home), "pitboard", "launch.py")) \
        else note


def lane_of(who):
    """Start a session under this name and read its lane's key back."""
    obj = {"session_id": who[0], "hook_event_name": "SessionStart", "cwd": "/home/user/project",
           "session_title": who[1], "source": "startup"}
    run("hook", "session-start", stdin=json.dumps(obj))
    row = lane.read_map()[who[0]]
    assert row["lane_name"] == who[1], row
    return row["lane"]


class Read(HTMLParser):
    """The page as a browser takes it: every tag with its attributes, and every piece of text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.text, self.inside, self.style, self.other = [], [], [], "", []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self.inside.append(tag)

    def handle_endtag(self, tag):
        if tag in self.inside:
            while self.inside.pop() != tag:
                pass

    def handle_data(self, data):
        if self.inside[-1:] == ["style"]:
            self.style += data
        else:
            self.text.append(data)

    def handle_comment(self, data):
        self.other.append("comment: " + data)

    def handle_decl(self, decl):
        if decl.lower() != "doctype html":
            self.other.append("declaration: " + decl)

    def unknown_decl(self, data):
        self.other.append("declaration: " + data)

    def handle_pi(self, data):
        self.other.append("instruction: " + data)


def read_page(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    r = Read()
    r.feed(raw)
    r.close()
    return r, " ".join(" ".join(r.text).split())


def page_faults(path, where):
    """What a page may never hold, whatever was planted in an ask."""
    faults = []
    r, text = read_page(path)
    bad = sorted({t for t, _ in r.tags} - TAGS)
    if bad:
        faults.append(f"{where}: the page holds tags that are not its own: {bad}")
    odd = sorted({k for _, at in r.tags for k in at} - ATTRS)
    if odd:
        faults.append(f"{where}: the page holds attributes that are not its own: {odd}")
    refresh = [at for t, at in r.tags if t == "meta" and "http-equiv" in at]
    if refresh != [{"http-equiv": "refresh", "content": "60"}]:
        faults.append(f"{where}: the one meta line with http-equiv is not the plain reload: {refresh}")
    if re.search(r"url\(|@import|expression\(|https?:|//", r.style, re.I):
        faults.append(f"{where}: the page's style names an address")
    if r.other:
        faults.append(f"{where}: the page holds a comment or a declaration: {r.other[:2]}")
    return faults, text


def page_mode_faults(path, where):
    """The page is 600 in a folder of 700 (P88). Checked in the tests named ..._mode, which do not run on Windows
    (P267)."""
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if mode != 0o600 or stat.S_IMODE(os.stat(os.path.dirname(path)).st_mode) != 0o700:
        return [f"{where}: the page's mode is {mode:o}, or its folder's is not 700"]
    return []


def test_G10_2_P88_the_count_links_to_a_page_of_every_lanes_open_asks_and_planted_markup_is_shown_as_text(home, monkeypatch):
    faults = []
    a, b = lane_of(A), lane_of(B)
    run("add", "--lane", a, "--kind", "question", "--title", "Which region first?", "--suggested", "eu")          # A1
    run("add", "--lane", a, "--kind", "hand", "--yours", "login", "--title", "Sign in to the registry",
        "--step", "Open the registry", "--step", EVIL_STEP, "--why", "The token ran out")                         # A2
    run("add", "--lane", a, "--kind", "permission", "--title", "Delete the old branch?")                          # A3
    run("add", "--lane", b, "--kind", "decision", "--title", EVIL_TITLE, "--why", EVIL_WHY,
        "--suggested", EVIL_SUGGESTED, "--detail", EVIL_DETAIL)                                                   # A1
    run("add", "--lane", b, "--kind", "hand", "--yours", "card", "--title", "Pay the invoice", "--step", "Pay it")  # A2
    run("add", "--lane", b, "--kind", "question", "--title", "An ask that is closed", "--suggested", "yes")        # A3
    run("done", "--lane", b, "A3")

    # (1) the status line: the count is a link, and its target is the page in Pit Board's own home
    seg = run("status", "--lane", b, stdin="{}")
    plain = run("status", "--lane", b, "--plain", stdin="{}")
    found = LINK.findall(seg)
    if "\x1b]8" in plain or "\x07" in plain:
        faults.append(f"the plain status line holds a link: {plain!r}")
    if len(found) != 1:
        raise AssertionError("\n".join(faults + [f"the status line holds no link, or more than one: {seg!r}"]))
    url, shown = found[0]
    parts = urlsplit(url)
    target = url2pathname(parts.path)                                # P198: this system's own reader of the address
    want = os.path.join(str(home), "views", "asks.html")
    if parts.scheme != "file" or os.path.normcase(target) != os.path.normcase(want):
        faults.append(f"the link does not name the page in Pit Board's home: {url!r}, not {want!r}")
    if not re.fullmatch(r"[A-Za-z0-9._~/%:-]+", url):
        faults.append(f"the link's address is not encoded: {url!r}")
    if "2 asks" not in shown or LINK.sub("", seg).strip("\x1b[0m ") != "":
        faults.append(f"the count is not what the link shows, or something stands outside the link: {seg!r}")
    js = json.loads(run("status", "--lane", b, "--json", stdin="{}"))["data"]
    if js.get("page") != want or js.get("link") != url:
        faults.append(f"status --json does not name the page and the link: {js}")

    # (2) the page, opened from the link: one file, no script, no outside address, every lane's open asks (its mode
    # 600: the sibling test below)
    if not os.path.isfile(target):
        raise AssertionError("\n".join(faults + [f"the link's target is not a file: {target!r}"]))
    more, text = page_faults(target, "the page")
    faults += more
    for name, value in (("title", EVIL_TITLE), ("step", EVIL_STEP), ("why", EVIL_WHY), ("suggested", EVIL_SUGGESTED),
                        ("detail", EVIL_DETAIL), ("lane's name", B[1])):
        if " ".join(value.split()) not in text:
            faults.append(f"the page does not show the planted {name} as text, whole: {value!r}")
    for value in ("Which region first?", "eu", "Sign in to the registry", "Open the registry", "The token ran out",
                  "Delete the old branch?", "Pay the invoice", "Pay it", "API Server", "studio-1", "your own login",
                  "your card or money", "PERMISSION", "A1", "A2", "A3"):
        if value not in text:
            faults.append(f"the page does not show {value!r}")
    if "An ask that is closed" in text:
        faults.append("the page shows an ask that is closed")
    if not re.search(r"YOUR WORD · 3\b", text) or not re.search(r"YOUR HANDS · 2\b", text) \
            or text.find("YOUR WORD") > text.find("YOUR HANDS") or text.count("YOUR WORD ·") != 1:
        faults.append("the page does not show the two lists, each once, each with its count")
    # The page's times are in the zone asked for (PITBOARD_TZ, New York) where this Python reads it; where it cannot
    # (Windows with no zone list), in the machine's own zone, named by its offset where it has no short name (P185).
    asked = timefmt._zoneinfo("America/New_York") is not None
    here = datetime.now(timezone.utc).astimezone(timefmt.zone())
    zone_label = r"E[SD]?T" if asked else re.escape(timefmt.label(here))
    if not re.search(r"Written \w{3} \w{3} \d{1,2} \d{4} \d{1,2}:\d{2} [AP]M " + zone_label + r"(?!\w)", text):
        faults.append(f"the page does not say when it was written, with its day and its zone ({zone_label})")

    odd = page_module.text("a\x1b[31mred\x07\x9b b")           # a control character is a mark, never itself
    if odd != "a\ufffd[31mred\ufffd\ufffd b":
        faults.append(f"a control character goes onto the page as itself: {odd!r}")

    # (3) written anew on every write, with no other command between
    run("add", "--lane", a, "--kind", "question", "--title", "A fourth ask, just recorded", "--suggested", "ok")   # A4
    run("answer", "--lane", a, "A1", "--answer", "eu")
    more, text = page_faults(target, "the page after two more writes")
    faults += more
    if "A fourth ask, just recorded" not in text or "Which region first?" in text:
        faults.append("the page was not written anew by an add and an answer")
    if EVIL_TITLE not in text:
        faults.append("the page lost another lane's ask at a write in this one")

    # (4) one step from the count, for a terminal that passes no link: the board names the command; the command
    # gives the page's place and its address on lines of their own
    monkeypatch.setenv("PITBOARD_LANE", a)                   # the lane's own session; P426: the other form names a lane
    boards = {"Answer: ": run("board", "--plain").splitlines()}
    monkeypatch.delenv("PITBOARD_LANE")
    boards["Answer in lane "] = run("board", "--lane", a, "--plain").splitlines()
    for last, board in boards.items():
        way = [i for i, ln in enumerate(board)
               if ln.endswith(": pitboard list --all-lanes") or ln.endswith(": pitboard page")]
        answer = [i for i, ln in enumerate(board) if ln.startswith(last)]
        if len(answer) != 1 or way != [answer[0] - 2, answer[0] - 1] \
                or not board[way[0]].endswith("pitboard list --all-lanes"):    # each command last on a line of its own
            faults.append(f"the open board does not name the two commands for every lane, each last on a line of its "
                          f"own, the two lines above the answer line: {board[-4:]}")
    narrow = run("board", "--lane", a, "--plain", "--width", "30").splitlines()
    if "pitboard page" not in " ".join(narrow) or "pitboard list --all-lanes" not in " ".join(narrow):
        faults.append(f"a board 30 columns wide cuts a command for every lane: {narrow}")
    said = [ln.strip() for ln in run("page").splitlines()]
    if want not in said or url not in said:
        faults.append(f"`pitboard page` does not print the page's place and its address on lines of their own: {said}")
    assert not faults, "\n".join(faults)


@NOT_ON_WINDOWS_MODE
def test_G10_2_P88_the_count_links_to_a_page_of_every_lanes_open_asks_and_planted_markup_is_shown_as_text_mode(home):
    """The page the count links to is 600 in a folder of 700, when first written and when written anew."""
    a, b = lane_of(A), lane_of(B)
    run("add", "--lane", a, "--kind", "question", "--title", "Which region first?", "--suggested", "eu")
    run("add", "--lane", b, "--kind", "decision", "--title", EVIL_TITLE, "--why", EVIL_WHY,
        "--suggested", EVIL_SUGGESTED)
    target = os.path.join(str(home), "views", "asks.html")
    faults = page_mode_faults(target, "the page")
    run("add", "--lane", a, "--kind", "question", "--title", "A fourth ask, just recorded", "--suggested", "ok")
    run("answer", "--lane", a, "A1", "--answer", "eu")
    faults += page_mode_faults(target, "the page after two more writes")
    assert not faults, "\n".join(faults)


def written_with_a_lane_unread(home):
    """Two lanes; the second's state goes and its lines are made unreadable while the first writes. Gives
    the page's path."""
    a, b = lane_of(A), lane_of(B)
    run("add", "--lane", a, "--title", "Readable ask?", "--suggested", "yes")
    run("add", "--lane", b, "--title", "Hidden ask?", "--suggested", "yes")
    os.remove(os.path.join(str(home), "state", b + ".json"))
    opened = shut(os.path.join(str(home), "lanes", b + ".jsonl"))
    try:
        run("add", "--lane", a, "--title", "Second readable ask?", "--suggested", "yes")
    finally:
        opened()
    return os.path.join(str(home), "views", "asks.html")


def test_G10_2_P88_a_lane_that_cannot_be_read_is_named_on_the_page_never_left_out_in_silence(home):
    if IS_ROOT:
        pytest.skip("root reads every file")
    faults, text = page_faults(written_with_a_lane_unread(home), "the page")
    assert not faults, faults
    assert "Second readable ask?" in text and "Hidden ask?" not in text
    assert re.search(r"1 lane could not be read: .*Web.*Its asks are not shown here", text), text


@NOT_ON_WINDOWS_MODE
def test_G10_2_P88_a_lane_that_cannot_be_read_is_named_on_the_page_never_left_out_in_silence_mode(home):
    if IS_ROOT:
        pytest.skip("root reads every file")
    faults = page_mode_faults(written_with_a_lane_unread(home), "the page")
    assert not faults, faults


def test_G10_2_P88_a_page_that_cannot_be_written_never_fails_a_write_and_the_doors_say_how_old_it_is(home, monkeypatch):
    from pitboard import page
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    target = os.path.join(str(home), "views", "asks.html")
    old = os.stat(target).st_mtime - 3 * 3600
    os.utime(target, (old, old))

    def broken(*args, **kw):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(page, "build", broken)
    out = run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")      # the write itself holds
    assert out.startswith("A2")
    assert "Second ask?" in run("list", "--lane", a)
    _, text = read_page(target)
    assert "First ask?" in text and "Second ask?" not in text                           # the old page is still there
    seg = run("status", "--lane", a, stdin="{}")
    assert LINK.search(seg) and re.search(r"asks page not written anew, 3 h old", seg), repr(seg)
    said = run("page", code=1)
    assert "could not be written anew" in said and "3 h old" in said and "OSError" in said, said


def uninstall(home, apply=True):
    census = leave.Census()
    leave.home_off(str(home), census, apply)
    return census, [" ".join(str(x) for x in row) for row in census.rows]


def entry(p):
    """What is at `p` itself, never what a link points to."""
    if os.path.islink(p):
        return "link to " + os.readlink(p)
    return "folder" if os.path.isdir(p) else f"file of {os.path.getsize(p)} bytes" if os.path.exists(p) else "nothing"


def tree(root):
    return sorted((os.path.relpath(os.path.join(d, n), root), entry(os.path.join(d, n)))
                  for d, dirs, files in os.walk(root) for n in dirs + files)


def test_G10_2_P88_the_page_is_pit_boards_own_and_goes_with_the_home(home):
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    views = os.path.join(str(home), "views")
    left = os.path.join(views, "asks.html.4242.1764100000000000000.tmp")    # what a write cut before its rename leaves:
    with open(left, "w", encoding="utf-8", newline="\n") as f:              # a whole page under a write's own name
        f.write(leave.PAGE_MARK + "\n<title>cut</title>\n")
    assert os.path.isfile(os.path.join(views, "asks.html"))
    assert leave.foreign(str(home)) == []
    old = time.time() - 3600
    os.utime(left, (old, old))
    run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")   # the next write takes the old one away
    assert sorted(os.listdir(views)) == ["asks.html"], os.listdir(views)
    census, rows = uninstall(home)
    assert not os.path.exists(views), rows
    assert census.code == 0


PLANTS = ("a link inside views", "a folder inside views", "a file without the page's line",
          "asks.html that is the person's own file", "a link named views")


def plant(home, outside, what):
    """Put `what` there as a person would; returns its path."""
    views = os.path.join(str(home), "views")
    if what == "a link named views":
        if os.path.isdir(views) and not os.path.islink(views):
            for n in os.listdir(views):
                os.remove(os.path.join(views, n))
            os.rmdir(views)
        make_link(os.path.join(outside, "folder"), views)
        return views
    os.makedirs(views, mode=0o700, exist_ok=True)
    p = os.path.join(views, {"a link inside views": "persons-link.html", "a folder inside views": "persons-folder",
                             "a file without the page's line": "persons-notes.html",
                             "asks.html that is the person's own file": "asks.html"}[what])
    if what == "a link inside views":
        make_link(os.path.join(outside, "file.html"), p)
    elif what == "a folder inside views":
        os.mkdir(p)
        with open(os.path.join(p, "kept.txt"), "w") as f:
            f.write("the person's words\n")
    else:
        if os.path.lexists(p):
            os.remove(p)
        with open(p, "w") as f:
            f.write("<!doctype html><title>the person's own page</title>\n")
    return p


def outside_of(tmp_path):
    outside = tmp_path / "outside"
    (outside / "folder").mkdir(parents=True)
    (outside / "folder" / "kept.txt").write_text("the person's words\n")
    (outside / "file.html").write_text(leave.PAGE_MARK + "\nthe person's own, although it begins like a page\n")
    return str(outside)


@pytest.mark.parametrize("which", PLANTS + ("all four inside views at once",))
def test_G10_2_P88_in_views_only_a_plain_file_with_the_pages_first_line_is_pit_boards(home, tmp_path, which):
    """The maintainer's limit (P120): a link named views, a link inside it, a folder inside it, or a file without the
    line is the person's: kept and named at every door, nothing behind a link touched, and each door gives one step
    that this test takes."""
    faults = []
    outside = outside_of(tmp_path)
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    whats = PLANTS[:4] if which.startswith("all") else (which,)
    mine = {w: plant(home, outside, w) for w in whats}
    was = {w: entry(p) for w, p in mine.items()}
    inside_was = {w: tree(p) for w, p in mine.items() if os.path.isdir(p) and not os.path.islink(p)}
    outside_was = tree(outside)
    blocks = any(w in whats for w in ("a link named views", "asks.html that is the person's own file"))

    out = run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")       # a write holds, whatever is there
    if blocks:                                                 # a home with its own copy: the person's line names it
        copy = os.path.join(str(home), "bin", "pitboard")
        launch = os.path.join(str(home), "pitboard", "launch.py")   # on Windows (P184, P216) the copy a line runs
        for f in (copy, launch):
            os.makedirs(os.path.dirname(f), exist_ok=True)
            open(f, "w").close()
        got = told(run("page", code=1))
        if not got or got[1] != own_line(launch, leave._shell(copy)):
            faults.append(f"{which}: with the home's own copy there, the step is not typed from it: {got!r}")
        for f in (copy, launch):
            os.remove(f)
    if not out.startswith("A2") or "Second ask?" not in run("list", "--lane", a):
        faults.append(f"{which}: an add did not hold: {out!r}")
    seg = run("status", "--lane", a, stdin="{}")
    said = run("page", code=1 if blocks else 0)
    lines = [ln.strip() for ln in said.splitlines()]
    if blocks:
        if LINK.search(seg) or door_note("asks page not written", home) not in seg:
            faults.append(f"{which}: the status line links to a page that is not Pit Board's, or does not name the command: {seg!r}")
        named = mine.get("a link named views") or mine["asks.html that is the person's own file"]
        got = told(said)                                       # P20: the step, in the numbered block printed last
        bare = own_line(os.path.join(ROOT, "pitboard", "launch.py"), "pitboard")   # no copy: the running one
        if named not in lines or not got or got[1] != bare or "Move it somewhere else" not in got[0][-1]:
            faults.append(f"{which}: `pitboard page` does not name the entry on a line of its own with the one step: {said!r}")
    else:
        if not LINK.search(seg) or door_note("not known as Pit Board's own", home) not in seg:      # 1 entry, or more
            faults.append(f"{which}: the status line does not link to the page and name the unknown entries: {seg!r}")
        _, text = read_page(os.path.join(str(home), "views", "asks.html"))
        if "Second ask?" not in text:
            faults.append(f"{which}: the page stood still for the person's entries")
        for w, p in mine.items():
            if not any(ln.startswith(p + " (") for ln in lines):
                faults.append(f"{which}: `pitboard page` does not name {w} with what it is: {said!r}")
        if "not known as Pit Board's own (a file of yours, or a page write that was cut)" not in " ".join(lines) \
                or "then move it somewhere else." not in " ".join(lines):
            faults.append(f"{which}: `pitboard page` does not say what the entries are, or gives no step: {said!r}")
    found = leave.foreign(str(home))
    for w, p in mine.items():
        rel = os.path.relpath(p, str(home)).replace(os.sep, "/")    # P204: the home's read names each with "/"
        if not any(f.rstrip("/") == rel for f in found):
            faults.append(f"{which}: the home's own read does not name {w} as not Pit Board's: {found}")

    # uninstall, the plan and then --apply, in a copy of the home's state: each entry as it was, and named
    _, plan = uninstall(home, apply=False)
    census, rows = uninstall(home, apply=True)
    for w, p in mine.items():
        if entry(p) != was[w] or (w in inside_was and tree(p) != inside_was[w]):
            faults.append(f"{which}: after uninstall {w} is {entry(p)}, not {was[w]}")
    if tree(outside) != outside_was:
        faults.append(f"{which}: something behind a link was changed")
    if [r.replace("would go", "gone") for r in plan] != rows:
        faults.append(f"{which}: the plan and --apply differ: {plan} / {rows}")
    kept = [r for r in rows if r.startswith("kept") and "views" in r]
    if not kept:
        faults.append(f"{which}: uninstall names nothing in views as kept: {rows}")
    elif "a link named views" not in whats and ("not known as Pit Board's own" not in kept[0] or " yours to " in kept[0]):
        faults.append(f"{which}: the kept line calls the entries the person's, or does not say what is known: {kept[0]!r}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)


def the_step_taken(home, tmp_path, what):
    """What the door says is planted where the page goes; the step is taken: it is moved somewhere else, then
    `pitboard page`. Gives the lane, what `pitboard page` said and the page's path."""
    outside = outside_of(tmp_path)
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    mine = plant(home, outside, what)
    run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")
    aside = tmp_path / "a place of the person's own"
    aside.mkdir()
    os.rename(mine, str(aside / os.path.basename(mine)))                 # the step: move it somewhere else,
    said = run("page")                                                    # then: pitboard page
    return a, said, os.path.join(str(home), "views", "asks.html")


@pytest.mark.parametrize("what", PLANTS)
def test_G10_2_P88_the_one_step_each_door_gives_is_taken_and_the_page_is_written(home, tmp_path, what):
    a, said, target = the_step_taken(home, tmp_path, what)
    faults, text = page_faults(target, "the page after the step")
    assert not faults, faults
    assert "Second ask?" in text and "not known as Pit Board's own" not in said, said
    seg = run("status", "--lane", a, stdin="{}")
    assert LINK.search(seg) and "pitboard page" not in seg, repr(seg)
    assert leave.foreign(str(home)) == []


@NOT_ON_WINDOWS_MODE
@pytest.mark.parametrize("what", PLANTS)
def test_G10_2_P88_the_one_step_each_door_gives_is_taken_and_the_page_is_written_mode(home, tmp_path, what):
    faults = page_mode_faults(the_step_taken(home, tmp_path, what)[2], "the page after the step")
    assert not faults, faults


CUT = r"""
import os, sys
from pitboard import page
how, real = sys.argv[1], os.open
if how == "named":
    page._nameless = lambda *a: False                 # a system without a file that has no name
def cut(path, flags, mode=0o777, **kw):
    fd = real(path, flags, mode, **kw)
    nameless = getattr(os, "O_TMPFILE", 0)
    if how == "nameless" and nameless and flags & nameless == nameless:
        os._exit(9)                                   # ended between making the file and its first byte
    if how == "named" and flags & os.O_EXCL and str(path).endswith(".tmp"):
        os._exit(9)
    return fd
os.open = cut
page.rebuild()
os._exit(3)                                           # the write was not cut: the test says so
"""


@pytest.mark.parametrize("how", ("nameless", "named"))
def test_G10_2_P88_a_write_cut_before_its_first_byte_never_stops_the_next_write(home, how):
    """The process ends between making the file and its first byte. Where the system has a file without a name,
    nothing with a name is left. Where it has none, an empty file is left: nothing in it says whose it is, so it is
    kept and named with true words at every door, the next write lands all the same, and the step clears it."""
    if how == "nameless":
        probe = getattr(os, "O_TMPFILE", None)
        try:
            os.close(os.open(str(home.parent), probe | os.O_WRONLY, 0o600))
        except (TypeError, OSError):
            pytest.skip("this system has no file without a name here")
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    views = os.path.join(str(home), "views")
    repo = os.path.dirname(os.path.dirname(os.path.abspath(cli.__file__)))
    got = subprocess.run([sys.executable, "-c", CUT, how], env=dict(os.environ, PYTHONPATH=repo, PYTHONDONTWRITEBYTECODE="1"),
                         capture_output=True, text=True, timeout=60)
    assert got.returncode == 9, (got.returncode, got.stderr)
    left = sorted(n for n in os.listdir(views) if n != "asks.html")
    if how == "nameless":
        assert left == [], left
    else:
        assert len(left) == 1 and re.fullmatch(r"asks\.html\.\d+\.\d+\.tmp", left[0]) \
            and os.path.getsize(os.path.join(views, left[0])) == 0, left
        old = time.time() - 3600
        os.utime(os.path.join(views, left[0]), (old, old))
    run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")           # the next write lands
    _, text = read_page(os.path.join(views, "asks.html"))
    assert "Second ask?" in text
    if how == "nameless":
        assert leave.foreign(str(home)) == []
        return
    assert sorted(n for n in os.listdir(views) if n != "asks.html") == left          # kept: not shown to be ours
    seg = run("status", "--lane", a, stdin="{}")
    assert LINK.search(seg) and door_note("1 entry beside the asks page not known as Pit Board's own", home) in seg, repr(seg)
    said = run("page")
    assert os.path.join(views, left[0]) + " (an empty file)" in [ln.strip() for ln in said.splitlines()], said
    assert "not known as Pit Board's own (a file of yours, or a page write that was cut)" in " ".join(said.split()), said
    _, plan = uninstall(home, apply=False)
    kept = [r for r in plan if r.startswith("kept") and "views" in r]
    assert kept and leave._one_form(f"views/{left[0]}") + " (an empty file)" in kept[0] and "not known as Pit Board's own " \
        "(a file of yours, or a page write that was cut)" in kept[0] and " yours to " not in kept[0], kept or plan
    os.remove(os.path.join(views, left[0]))                                           # the step
    assert "not known" not in run("page") and "pitboard page" not in run("status", "--lane", a, stdin="{}")
    census, rows = uninstall(home)
    assert not os.path.exists(views) and census.code == 0, rows


def test_G10_2_P88_a_write_never_takes_a_name_that_is_there_and_two_writers_both_land(home, monkeypatch):
    from pitboard import page
    a = lane_of(A)
    run("add", "--lane", a, "--title", "First ask?", "--suggested", "yes")
    views = os.path.join(str(home), "views")
    monkeypatch.setattr(page.time, "time_ns", lambda: 1764100000000000000)           # every name this write tries
    taken = os.path.join(views, f"asks.html.{os.getpid()}.1764100000000000000.tmp")  # is one a person holds
    with open(taken, "w") as f:
        f.write("the person's words\n")
    for nameless in (True, False):
        if not nameless:
            monkeypatch.setattr(page, "_nameless", lambda *a: False)
        with pytest.raises(FileExistsError):
            page.rebuild()
        with open(taken) as f:
            assert f.read() == "the person's words\n"
    out = run("add", "--lane", a, "--title", "Second ask?", "--suggested", "yes")    # and a write still holds
    assert out.startswith("A2")


def test_G10_2_P88_setups_plan_says_whether_a_link_passes_here_and_names_the_one_line(home, monkeypatch):
    """(c): read from tmux by its own formats, never from a setting; said, never changed. Seen 2026-11-25 on a tmux
    3.4 server of the maintainer's own, a pty standing for the terminal: without the line no link reached the
    terminal, with it the link did, and the feature list of the attached terminal held `hyperlinks` exactly then."""
    from pitboard import page
    faults, asked = [], []

    def tmux_of(version, feats):
        def ask(pane, fmt):
            asked.append((pane, fmt))
            return version if "version" in fmt else feats
        return ask

    line = "  " + page.TMUX_LINE
    way = ["without a link, the page's address for a browser is printed by:", "  pitboard page"]
    if os.name == "nt":       # P378: the home's own copy, that setup is still to make, in each shell's form
        way = ["without a link, the page's address for a browser is printed by (it works once setup has run "
               "with --apply):"]
        way += ["  " + ln for ln in own_line(os.path.join(str(home), "pitboard", "launch.py"), "").split("\n")]
    if page.TMUX_LINE != 'set -as terminal-features ",*:hyperlinks"':                # as tried on that tmux
        faults.append(f"the one line is not the one that was seen to turn it on: {page.TMUX_LINE!r}")
    for version, feats, want, with_line in (
            ("3.4", "bpaste,ccolour,clipboard,cstyle,focus,title", "does not pass a link", True),
            ("3.4", "bpaste,ccolour,clipboard,hyperlinks,cstyle,focus,title", "tmux 3.4 passes a link", False),
            ("3.6a", "", "does not pass a link", True),
            ("3.4", "bpaste,hyperlinksx,title", "does not pass a link", True),       # another feature's name
            ("3.3a", "bpaste,hyperlinksx", "passes no link to the terminal", False),
            ("2.9", "", "passes no link to the terminal", False),
            (None, None, "could not be asked", False),
            ("3.4", None, "could not be asked", False),
            ("3.4\x1b[31m\nred", "title", "does not pass a link", True)):
        said = page.passing({"TMUX_PANE": "%7"}, tmux_of(version, feats))
        case = f"tmux {version!r} with {feats!r}"
        if not any(want in ln for ln in said):
            faults.append(f"{case}: the plan does not say {want!r}: {said}")
        if (line in said) != with_line:
            faults.append(f"{case}: the one line is {'not ' if with_line else ''}there on a line of its own: {said}")
        if said[-len(way):] != way:
            faults.append(f"{case}: the last lines are not the way without a link: {said[-len(way):]}")
        if not any(ln.startswith("not seen by Pit Board:") for ln in said):
            faults.append(f"{case}: what was not seen is not said")
        for ln in said:
            long = len(ln) > 96 and (os.name != "nt" or ln not in way)       # a Windows line to type is never cut
            if long or "`" in ln or "$(" in ln or re.search("[\x00-\x1f\x7f-\x9f\u2028\u2029]", ln):
                faults.append(f"{case}: a line is too long for the plan, or carries what a line of ours never does: {ln!r}")
    if {f for _, f in asked} != {"#{version}", "#{client_termfeatures}"} or {p for p, _ in asked} != {"%7"}:
        faults.append(f"tmux was asked something else than its version and the attached terminal's features: {set(asked)}")

    def never(pane, fmt):
        raise AssertionError("tmux was asked outside tmux")
    for env, want in (({"TERM_PROGRAM": "iTerm.app"}, "iTerm2"), ({"KITTY_WINDOW_ID": "3"}, "Kitty"),
                      ({"TERM_PROGRAM": "WezTerm"}, "WezTerm"), ({"TERM_PROGRAM": "Apple_Terminal"}, "passes none"),
                      ({}, "FORCE_HYPERLINK=1")):
        said = page.passing(env, never)
        if not any(want in ln for ln in said) or line in said or said[-len(way):] != way:
            faults.append(f"outside tmux with {env}: {said}")

    # through the command: the plan holds the item, and nothing is made for it, with --apply too
    listed_for_the_account(os.path.join(os.environ["HOME"], ".claude"))   # P63 (c): Pit Board installed, as on the README's road
    monkeypatch.delenv("TMUX", raising=False)
    monkeypatch.setenv("TMUX_PANE", "%7")
    monkeypatch.setattr(cli, "_tmux", tmux_of("3.4", "bpaste,title"))
    plan = run("setup", "--minimal").splitlines()
    shown = os.path.join(str(home), "views", "asks.html")
    head = [i for i, ln in enumerate(plan) if re.fullmatch(r"\d+\. the count as a link: " + re.escape(shown), ln)]
    typed = ["   " + ln for ln in way[1:] if ln.strip() != leave.NO_CMD_LINE]     # that sentence is wrapped
    if len(head) != 1 or "     " + page.TMUX_LINE not in plan or not set(typed) <= set(plan):
        faults.append(f"`setup --minimal` does not show the item with the one line and the command on lines of their own: {plan}")
    if os.path.lexists(str(home)):
        faults.append("the plan made something")
    done = run("setup", "--minimal", "--apply")
    if "the count as a link" not in done or os.path.lexists(os.path.join(str(home), "views")):
        faults.append(f"--apply does not show the item, or made the page's folder for it: {done!r}")
    conf = [p for p in (os.path.expanduser("~/.tmux.conf"), os.path.expanduser("~/.config/tmux/tmux.conf")) if os.path.lexists(p)]
    if conf:
        faults.append(f"setup made a settings file of tmux: {conf}")
    assert not faults, f"{len(faults)} faults\n" + "\n".join(faults)
