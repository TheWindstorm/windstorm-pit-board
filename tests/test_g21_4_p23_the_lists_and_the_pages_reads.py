"""P23 (G11.1, G10.2), fifth layer: the reads that `pitboard list --all-lanes`, the page of every lane's asks and the
status line's door to it hang a word on have three answers.

Each read below was seen with two answers in a made home (2026-11-26, on the tree before this layer; the 0.1.3
release has neither the list of every lane nor the page), and "could not be read" was taken for "nothing there":
  - a lane whose log could not be read was named in a last line and ALSO counted among the lanes with nothing open:
    "no open ask in 2 lanes" above "2 lanes could not be read: alpha, beta", with `"ok": true` and no ask in the
    JSON; the page said "0 open" and "Nothing waits on you in 2 lanes." under its own warning;
  - a page in a folder that could not be entered was "There is no page." in `pitboard page`;
  - a lanes folder that could be entered and not listed was "nothing changed since the page was written": the
    status line showed the new count as a link to the old page, and the note "asks page not written anew" was
    never made.
Each test fails one read and asks for the third answer, said as that, and for no word of "none".
Windows gives a file no POSIX mode: there a read is failed by Windows' own failure (conftest WinWorld), chosen by the
call the product makes: a log not opened (shut_file), a page not looked at (hide_file) and not written anew over
(hold_open), a lanes folder not listed (shut_folder).
"""
import io
import json
import os
import re
import time

import pytest

from conftest import IS_ROOT, NO_POSIX_MODES

from pitboard import cli, lane

NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root opens a file of mode 000 and lists any folder")
A = ("00000000-0000-4000-8000-000000000231", "Alpha")
B = ("00000000-0000-4000-8000-000000000232", "Beta")
C = ("00000000-0000-4000-8000-000000000233", "Gamma")
LINK = re.compile("\x1b\\]8;;([^\x07\x1b]*)\x07(.*?)\x1b\\]8;;\x07", re.S)
SHUT = []                                       # (path, the mode it had): every one is put back after each test
WIN = [None]                                    # Windows: this test's WinWorld; every world is taken back too
FOLDERS = []                                    # a log with a folder in its place: the log is put back after each test
HOW = ["no permission", "a folder in its place"]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch, request):
    pb = tmp_path / "pb"
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("COLUMNS", "200")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TMUX", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    del SHUT[:]
    del FOLDERS[:]
    WIN[0] = request.getfixturevalue("win_world") if NO_POSIX_MODES else None
    yield pb
    reopen(pb)
    WIN[0] = None


def close(home, path, mode=0):
    SHUT.append((str(path), os.stat(path).st_mode & 0o7777))
    os.chmod(path, mode)


def reopen(home):
    if WIN[0] is not None:
        WIN[0].reopen()
    while SHUT:
        path, mode = SHUT.pop()
        os.chmod(path, mode)
    while FOLDERS:
        log = FOLDERS.pop()
        os.rmdir(log)
        os.rename(log + ".aside", log)


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    except BaseException as e:  # noqa: BLE001 - a fault of its own, not the test's end
        code = f"RAISED {type(e).__name__}: {e}"
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def lane_of(who):
    """Start a session under this name and read its lane's key back."""
    obj = {"session_id": who[0], "hook_event_name": "SessionStart", "cwd": "/home/user/project",
           "session_title": who[1], "source": "startup"}
    assert run("hook", "session-start", stdin=json.dumps(obj))[0] == 0
    return lane.read_map()[who[0]]["lane"]


def ask(key, title):
    code, out, err = run("add", "--lane", key, "--title", title, "--suggested", "yes", "--stops-nothing", "--why", "a trial")
    assert code == 0, (out, err)
    return out.split()[0]


def shut_log(home, key, how="no permission"):
    """A lane's log that cannot be read; its cache goes too, so that nothing stands in for the log. A folder in its
    place on every system; no permission: mode 000, and on Windows a deny of reading its data."""
    cache = home / "state" / (key + ".json")
    if cache.exists():
        cache.unlink()
    log = str(home / "lanes" / (key + ".jsonl"))
    if how == "a folder in its place":
        os.rename(log, log + ".aside")
        os.mkdir(log)
        FOLDERS.append(log)
    elif WIN[0] is not None:
        WIN[0].shut_file(home / "lanes" / (key + ".jsonl"))        # the log is opened by name
    else:
        close(home, home / "lanes" / (key + ".jsonl"))


def held(home, target):
    """The page seen and not written anew over: views/ at mode 500; on Windows the page held open (os.replace onto it
    refused). Its time is set before: a file held open takes no new time there."""
    if WIN[0] is not None:
        WIN[0].hold_open(target)
    else:
        close(home, home / "views", 0o500)


def page_text(home):
    with open(home / "views" / "asks.html", encoding="utf-8") as f:
        raw = f.read()
    title = re.search(r"<title>(.*?)</title>", raw, re.S).group(1)
    h1 = re.search(r"<h1>(.*?)</h1>", raw, re.S).group(1)
    body = " ".join(re.sub(r"<[^>]+>", " ", raw.split("</h1>", 1)[1]).split())
    return title, h1, body


# ---------------------------------------------------------------- list --all-lanes

@pytest.mark.parametrize("how", HOW)
def test_G21_4_P23_a_lane_that_could_not_be_read_is_never_counted_among_the_lanes_with_nothing_open(home, how):
    """Seen: both lane logs at mode 000: "no open ask in 2 lanes", then "2 lanes could not be read: alpha, beta",
    exit 0, and in the JSON "ok": true with no ask."""
    if how == "no permission" and IS_ROOT:
        pytest.skip("root opens a file of mode 000")
    faults = []
    a, b = lane_of(A), lane_of(B)
    ask(a, "First ask?")
    ask(b, "Second ask?")
    run("answer", "A1", "--lane", a, "--answer", "yes", "--by", "operator")

    def look(label, flags, want_none, unread, shown):
        code, out, err = run("list", "--all-lanes", *flags)
        rows = out.rstrip("\n").split("\n")
        word = "ask" if "--all" in flags else "open ask"
        if code != 0:
            faults.append(f"{label}: exit {code!r}: {err.strip()!r}")
        if any(re.fullmatch(rf"no {word} in \d+ lanes?", r) for r in rows) and unread:
            faults.append(f"{label}: a lane that was not read is counted among the lanes with nothing: {rows!r}")
        if want_none and want_none not in rows:
            faults.append(f"{label}: wanted the line {want_none!r}; the lines: {rows!r}")
        if not want_none and any(r.startswith(f"no {word} in") for r in rows):
            faults.append(f"{label}: a 'no {word}' line was said with no lane read: {rows!r}")
        last = f"{len(unread)} lane{'' if len(unread) == 1 else 's'} could not be read: {', '.join(unread)}"
        if unread and rows[-1] != last:
            faults.append(f"{label}: the last line is {rows[-1]!r}, wanted {last!r}")
        d = json.loads(run("list", "--all-lanes", "--json", *flags)[1])
        if (d["ok"], d["data"].get("unread"), d["ids"]) != (not unread, unread, shown):
            faults.append(f"{label}: the JSON says ok {d['ok']!r}, unread {d['data'].get('unread')!r}, ids {d['ids']!r}; "
                          f"wanted ok {not unread!r}, unread {unread!r}, ids {shown!r}")

    look("every lane read (a control)", (), None, [], ["A1"])
    shut_log(home, b, how)                                              # the lane with the open ask cannot be read
    look("one lane of two not read, nothing open in the other", (), "no open ask in the 1 lane that could be read", [b], [])
    look("the same, --all", ("--all",), None, [b], ["A1"])
    shut_log(home, a, how)
    look("no lane read", (), None, [a, b], [])
    look("no lane read, --all", ("--all",), None, [a, b], [])
    (home / "lanes" / (lane_of(C) + ".jsonl")).touch()                  # a third lane, read: its log holds no ask
    look("two of three not read, no ask in the third", (), "no open ask in the 1 lane that could be read", [a, b], [])
    look("the same, --all", ("--all",), "no ask in the 1 lane that could be read", [a, b], [])
    reopen(home)
    run("answer", "A1", "--lane", b, "--answer", "yes", "--by", "operator")
    code, out, _ = run("list", "--all-lanes")                           # the control: every lane read, nothing open
    assert code == 0 and out == "no open ask in 3 lanes\n"
    assert json.loads(run("list", "--all-lanes", "--json")[1])["ok"] is True
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- the page's own words

@pytest.mark.parametrize("how", HOW)
def test_G21_4_P23_the_page_never_says_nothing_waits_in_a_lane_it_could_not_read(home, how):
    """Seen: both lane logs at mode 000: the page's title and heading said "0 open", and under its warning
    "Nothing waits on you in 2 lanes."."""
    if how == "no permission" and IS_ROOT:
        pytest.skip("root opens a file of mode 000")
    faults = []
    a, b = lane_of(A), lane_of(B)
    ask(a, "First ask?")
    ask(b, "Second ask?")
    run("answer", "A1", "--lane", a, "--answer", "yes", "--by", "operator")

    def look(label, unread, nothing):
        code, out, err = run("page")
        if code != 0:
            faults.append(f"{label}: `page` ended {code!r}: {err.strip()!r}")
            return
        title, h1, body = page_text(home)
        tail = f" · {unread} lane{'' if unread == 1 else 's'} not read" if unread else ""
        if title != f"Pit Board · 0 open asks{tail}":
            faults.append(f"{label}: the title is {title!r}")
        if not h1.endswith(f" · 0 open{tail}"):
            faults.append(f"{label}: the heading is {h1!r}")
        said = re.findall(r"Nothing waits on you[^.]*\.", body)
        if said != ([nothing] if nothing else []):
            faults.append(f"{label}: the page says {said!r}, wanted {[nothing] if nothing else []!r}")
        if unread and f"{unread} lane{'' if unread == 1 else 's'} could not be read" not in body:
            faults.append(f"{label}: the page's warning is not there")

    shut_log(home, b, how)
    look("one lane of two not read, nothing open in the other", 1, "Nothing waits on you in the 1 lane that could be read.")
    shut_log(home, a, how)
    look("no lane read", 2, None)
    reopen(home)
    run("answer", "A1", "--lane", b, "--answer", "yes", "--by", "operator")
    look("every lane read, nothing open (a control)", 0, "Nothing waits on you in 2 lanes.")
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- pitboard page: the page that is there

@NOT_ROOT
def test_G21_4_P23_a_page_that_could_not_be_looked_at_is_never_no_page(home, monkeypatch):
    """Seen: views/ at mode 000, the page in it: `pitboard page` said it could not be written anew, then
    "There is no page."."""
    from pitboard import page
    faults = []
    a = lane_of(A)
    ask(a, "First ask?")
    target = str(home / "views" / "asks.html")
    assert os.path.isfile(target)
    ways = [("views/ at mode 000", 0), ("views/ at mode 600", 0o600)]
    if NO_POSIX_MODES:                                  # not looked at (stat) and not written anew over (os.replace)
        ways = [("the page held open and hidden", None)]
    for label, mode in ways:
        reopen(home)
        if mode is None:
            WIN[0].hold_open(target)
            WIN[0].hide_file(target)
        else:
            close(home, home / "views", mode)
        code, out, err = run("page")
        rows = err.rstrip("\n").split("\n")
        if code != 1 or "could not be written anew" not in err:
            faults.append(f"{label}: exit {code!r}: {err.strip()!r}")
        if "There is no page." in rows:
            faults.append(f"{label}: said 'There is no page.'; it is there")
        want = ["Whether a page is there could not be seen (PermissionError):", "  " + target]
        if not any(rows[i:i + 2] == want for i in range(len(rows))):
            faults.append(f"{label}: the third answer is not said: {rows!r}")
        if rows[-2:] != ["Next step: read the same asks in this terminal with", "  pitboard list --all-lanes"]:
            faults.append(f"{label}: the next step is not the last thing said: {rows[-2:]!r}")
        seg = run("status", "--lane", a, stdin="{}")[1]
        if "asks page not written: pitboard page" in seg:
            faults.append(f"{label}: the status line says the page is not written; it is there")
        if "asks page could not be looked at: pitboard page" not in seg or LINK.search(seg):
            faults.append(f"{label}: the status line's third answer is not said (or a link is made): {seg!r}")
    reopen(home)
    old = time.time() - 3 * 3600 - 60
    os.utime(target, (old, old))
    held(home, target)                                                  # a control: seen, and cannot be written anew
    code, out, err = run("page")
    assert code == 1 and "The page there is 3 h old:" in err and "There is no page." not in err, err
    reopen(home)
    os.remove(target)                                                   # the control: none there, and none can be made

    def broken(*args, **kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(page, "build", broken)
    code, out, err = run("page")
    assert code == 1 and "There is no page." in err.split("\n"), err
    assert "asks page not written: pitboard page" in run("status", "--lane", a, stdin="{}")[1]
    assert not faults, "\n".join(faults)


# ---------------------------------------------------------------- the status line's door: is the page behind the lanes

@NOT_ROOT
def test_G21_4_P23_lanes_that_could_not_be_listed_are_never_no_change_since_the_page_was_written(home):
    """Seen: lanes/ at mode 300, a later ask in a lane, the page old: the status line showed the count of 2 as a
    link to the page that holds 1, with no note."""
    faults = []
    a = lane_of(A)
    ask(a, "First ask?")
    target = str(home / "views" / "asks.html")

    def old_page(hours=3):
        """The page was written three hours ago, and the lane map before it: only a lane's log is newer."""
        t = time.time() - hours * 3600 - 60
        os.utime(target, (t, t))
        os.utime(home / "lanes.json", (t - 7200, t - 7200))

    def seg():
        return run("status", "--lane", a, stdin="{}")[1]

    assert LINK.search(seg()) and "asks page" not in seg()              # the control: the page is there and is not behind
    ask(a, "Second ask?")
    ways = [("lanes/ at mode 300", home / "lanes", 0o300), ("lanes/ at mode 100", home / "lanes", 0o100)]
    if NO_POSIX_MODES:                                  # listed by os.listdir; each log is still read by its name
        ways = [("lanes/ denied its listing", home / "lanes", None)]
    for label, path, mode in ways:
        reopen(home)
        old_page()
        close(home, path, mode) if mode is not None else WIN[0].shut_folder(path)
        got = seg()
        if "2 asks" not in got:
            faults.append(f"{label}: the count is not shown: {got!r}")
        if not re.search(r"asks page not written anew, 3 h old", got):
            faults.append(f"{label}: the count links an old page and no note says so: {got!r}")
    reopen(home)
    old_page()
    held(home, target)                                                  # a control: the note's own world
    assert re.search(r"asks page not written anew, 3 h old", seg())
    reopen(home)
    got = seg()                                                         # the control: all can be read, the page is written anew
    assert LINK.search(got) and "asks page" not in got, got
    assert not faults, "\n".join(faults)
