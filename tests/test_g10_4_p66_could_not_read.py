"""P66 (G10.4), the first layer: a read Pit Board cannot make is never shown as nothing.

Seen 2026-11-24 and again 2026-11-26 in made homes (the code of 0.1.2, of the 0.1.3 release head and of the cure
branch): with two asks open, the status line printed nothing, exit 0, byte for byte what it prints when nothing is
open, when the lanes folder could not be read, when the lane map could not be read, and when the lane's cache had to
be built again and could not be written; `status --json` said ok with no ask; the board said "unexpected error".

What holds now:
- The status line shows `Pit Board could not read its asks (WHY)` and the one command that says more, and nothing
  only when it read and nothing is open. `status --json` says ok false, with null for the asks and the ids, never an
  empty list. Exit 0 both ways: the wrapper shows what a run that ends 0 printed.
- A read that can be made another way is made: a cache or a lock that cannot be written does not hide the asks, the
  log is read.
- Each of these reads has three answers in the store (there, not there, could not be read), and a read that fails
  once is made again before anything is said.
- The board, `lanes` and `list --all-lanes` say what could not be read, in their own line, never "no lane yet".
- `version` names what the status line could not read, so the segment's one command says why.

A test that needs a file its own account cannot read is skipped for root.
"""
import io
import json
import os
import shutil
import subprocess
import time

import pytest

from conftest import IS_ROOT, native, shut, unreadable

import modes
import winform as W
from pitboard import cli, lane as L, launch, leave, store as s

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID = "00000000-0000-4000-8000-000000000201"
KEY = "api-server"
LINE_IN = {"session_id": SID, "session_name": "API Server"}
ASKS = "🔴 RED 2 asks (word) · oldest under 1 min · type pb"
NOT_ROOT = pytest.mark.skipif(IS_ROOT, reason="root reads a file of mode 000")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    pb = tmp_path / "home" / ".pitboard"                 # the default home, so a path is said in its short form
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)       # as the wrapper hands them over: a segment may be kept
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", "API Server")
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))     # as the launcher's copy sets it
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "PITBOARD_HUB_URL", "PITBOARD_TZ"):
        monkeypatch.delenv(k, raising=False)
    if hasattr(s, "AGAIN_SECONDS"):
        monkeypatch.setattr(s, "AGAIN_SECONDS", 0)
    yield pb
    modes.chmod_folders(tmp_path / "home", 0o700)         # the test's own folders: pytest can clear them (P79)


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    return code, out.getvalue(), err.getvalue()


def line(*argv):
    return run("status", *argv, stdin=json.dumps(LINE_IN, separators=(",", ":")))


def world(home, asks=2):
    """A session with its lane, the launcher's copy in the home, and open asks; the cache is fresh."""
    L.resolve(SID, "API Server")
    for title in ("Merge now?", "Ship it?")[:asks]:
        assert run("add", "--lane", KEY, "--title", title, "--suggested", "yes")[0] == 0
    (home / "bin").mkdir()
    (home / "bin" / "pitboard").write_text("#!/bin/sh\n")
    if os.name == "nt":                                   # P200: on Windows the copy the step names is launch.py
        (home / "pitboard").mkdir()
        shutil.copyfile(os.path.join(ROOT, "pitboard", "launch.py"), str(home / "pitboard" / "launch.py"))
    assert line() == (0, ASKS if asks == 2 else "", ""), "the world before any fault"
    seg = home / "state" / (SID + ".seg")
    if seg.exists():
        seg.unlink()


def seg(why):
    """The status line for a read it could not make; on Windows the step by P200's rule (ruling B)."""
    head = f"Pit Board could not read its asks ({why})"
    if os.name == "nt":
        return W.status_line(head, os.environ["PITBOARD_HOME"], "version")
    return head + " · run ~/.pitboard/bin/pitboard version"


def closed(home):
    """P330: on Windows a home with a part closed to this window is said so, with the step that opens it: `version`
    would read no more than the status line did."""
    return ('Pit Board: its home is closed to this window. In a Command Prompt opened with "Run as administrator", '
            f'run: icacls "{home}" /reset /t /c')


def own_copy(home):
    """The home's copy the status line's step names: on Windows launch.py (P200), elsewhere the launcher."""
    return home / "pitboard" / "launch.py" if os.name == "nt" else home / "bin" / "pitboard"


def put(path, text):
    path.write_text(text)


def row(home, value):
    m = json.loads((home / "lanes.json").read_text())
    m[SID] = value
    (home / "lanes.json").write_text(json.dumps(m))


def stale(home):
    (home / "state" / (KEY + ".json")).unlink()          # the cache must be built again from the log


UNREAD = {     # name: (the one change, the words in the segment's brackets, needs an account that is not root)
    "the lanes folder, no permission": (lambda h: shut(h / "lanes"), "lane's log: PermissionError", True),
    "the lane's log behind a cache that must be built again, no permission":
        (lambda h: (stale(h), shut(h / "lanes" / (KEY + ".jsonl"))), "lane's log: PermissionError", True),
    "the lane map, no permission": (lambda h: shut(h / "lanes.json"), "lane map: PermissionError", True),
    "the lane map, cut short": (lambda h: put(h / "lanes.json", (h / "lanes.json").read_text()[:40]),
                                "lane map: not JSON", False),
    "the lane map, an empty answer": (lambda h: put(h / "lanes.json", ""), "lane map: not JSON", False),
    "the lane map, not an object": (lambda h: put(h / "lanes.json", '["a", "list"]'), "lane map: not an object", False),
    "this session's row, the field missing": (lambda h: row(h, {"lane_name": "API Server"}),
                                              "lane map: no lane in this session's row", False),
    "this session's row, not an object": (lambda h: row(h, "api-server"),
                                          "lane map: no lane in this session's row", False),
    "this session's row, a lane that is no key": (lambda h: row(h, {"lane": "Not A Key!"}),
                                                  "lane map: no lane in this session's row", False),
}


@pytest.mark.parametrize("name", sorted(UNREAD))
def test_G10_4_P66_the_status_line_says_a_read_it_cannot_make(home, name):
    change, why, not_root = UNREAD[name]
    if not_root and IS_ROOT:
        pytest.skip("root reads a file of mode 000")
    world(home)
    change(home)
    faults = []
    words = closed(home) if os.name == "nt" and "no permission" in name else seg(why)
    got = line()
    if got != (0, words, ""):
        faults.append(f"the status line: {got!r}, wanted {(0, words, '')!r}")
    code, out, err = line("--json")
    try:
        d = json.loads(out)
    except ValueError:
        d = {"not JSON": out}
    want = {"ok": False, "exit": 0, "message": words, "ids": None, "asks": None, "data": {"could_not_read": why}}
    if (code, err) != (0, "") or d != want:
        faults.append(f"status --json: exit {code}, {d!r}, wanted {want!r}")
    try:
        kept = os.path.lexists(home / "state" / (SID + ".seg"))
    except OSError:
        kept = False
    if kept:
        faults.append("a segment was kept for the wrapper: a could-not-read is read again at every redraw")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P66_an_error_of_any_other_kind_is_said_too(home, monkeypatch):
    world(home)

    def boom(*a, **k):
        raise RuntimeError("disk on fire")
    monkeypatch.setattr(s, "read_state", boom)
    faults = []
    got = line()
    if got != (0, seg("RuntimeError"), ""):
        faults.append(f"the status line: {got!r}")
    d = json.loads(line("--json")[1] or "{}")
    if (d.get("ok"), d.get("asks"), d.get("ids"), d.get("data")) != (False, None, None, {"could_not_read": "RuntimeError"}):
        faults.append(f"status --json: {d!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P66_the_one_command_is_named_only_while_its_copy_is_there(home):
    world(home)
    put(home / "lanes.json", "{not json")
    assert line()[1] == seg("lane map: not JSON")
    own_copy(home).unlink()
    assert line() == (0, "Pit Board could not read its asks (lane map: not JSON)", "")


def test_G10_4_P66_a_session_start_that_set_the_lane_by_the_environment_says_an_unread_map(home, monkeypatch):
    world(home)
    put(home / "lanes.json", "{not json")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)     # no session id on the input: the environment's is read
    got = run("status", stdin="{}")
    assert got == (0, seg("lane map: not JSON"), ""), got


def no_lock(home):
    os.remove(home / "lanes" / (KEY + ".lock"))
    shut(home / "lanes", 0o500)


WRITES = {     # a write that cannot be made, each with the cache to build again: the log is read, the asks are shown
    "the state folder cannot be written": lambda h: (stale(h), shut(h / "state", 0o500)),
    "the state folder cannot be read or written": lambda h: shut(h / "state"),
    "the lane's lock cannot be made": lambda h: (stale(h), no_lock(h)),
}


@NOT_ROOT
@pytest.mark.parametrize("name", sorted(WRITES))
def test_G10_4_P66_a_write_that_cannot_be_made_does_not_hide_the_asks(home, monkeypatch, name):
    world(home)
    WRITES[name](home)
    faults = []
    got = line()
    if got != (0, ASKS, ""):
        faults.append(f"the status line: {got!r}")
    d = json.loads(line("--json")[1] or "{}")
    if (d.get("ok"), d.get("ids")) != (True, ["A1", "A2"]):
        faults.append(f"status --json: ok {d.get('ok')!r}, ids {d.get('ids')!r}")
    monkeypatch.setenv("PITBOARD_LANE", KEY)
    code, out, err = run("board", "--plain")
    if code != 0 or "· 2 open ·" not in out or err:
        faults.append(f"the board: exit {code}, {out[:80]!r}, {err!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P66_a_page_that_fails_does_not_hide_the_asks(home, monkeypatch):
    """Not plain, so the count is a link to the page: a fault in the page's own code leaves the segment, no link."""
    from pitboard import page
    world(home)
    monkeypatch.delenv("NO_COLOR")
    whole = line()[1]

    def boom():
        raise RuntimeError("the page")
    monkeypatch.setattr(page, "door", boom)
    code, out, err = line()
    assert (code, err) == (0, "") and "2 asks (word)" in out and "\x1b]8;;" not in out and "\x1b]8;;" in whole, out


# ---------------------------------------------------------------- controls: read, and nothing to show

def test_G10_4_P66_control_nothing_open_is_still_nothing(home):
    world(home)
    for n in ("A1", "A2"):
        assert run("done", n, "--lane", KEY)[0] == 0
    assert line() == (0, "", "")
    d = json.loads(line("--json")[1])
    assert (d["ok"], d["ids"], d["asks"], d["message"]) == (True, [], [], "")


def test_G10_4_P66_control_a_session_the_map_does_not_hold_is_never_said_as_a_failed_read(home):
    """P346: until then it printed nothing."""
    world(home)
    other = json.dumps({"session_id": "00000000-0000-4000-8000-000000000299"})
    assert run("status", stdin=other) == (0, "Pit Board: this session is not recorded yet", "")
    os.remove(home / "lanes.json")                        # a map that is not there is an empty one: by the name
    assert line() == (0, ASKS, "")


def test_G10_4_P66_control_a_lane_with_no_log_is_a_lane_with_no_ask(home):
    L.resolve(SID, "API Server")
    assert line() == (0, "", "")
    world_log = home / "lanes" / (KEY + ".jsonl")
    assert not world_log.exists()


@NOT_ROOT
def test_G10_4_P66_control_a_cache_that_is_whole_answers_for_a_log_that_cannot_be_opened(home):
    world(home)
    shut(home / "lanes" / (KEY + ".jsonl"))               # its size is still read; the cache was built from it
    assert line() == (0, ASKS, "")


@NOT_ROOT
def test_G10_4_P66_control_a_cache_that_cannot_be_opened_is_built_again(home):
    world(home)
    shut(home / "state" / (KEY + ".json"))
    assert line() == (0, ASKS, "")


def test_G10_4_P66_control_a_segment_is_kept_when_the_read_was_made(home):
    world(home)
    assert line() == (0, ASKS, "") and (home / "state" / (SID + ".seg")).exists()


# ---------------------------------------------------------------- the store: three answers, and a second read

@NOT_ROOT
def test_G10_4_P66_the_stores_reads_have_three_answers(home):
    world(home)
    faults = []
    unread = getattr(s, "Unread", None)
    if unread is None:
        faults.append("the store has no answer of its own for a read that could not be made")
        unread = OSError
    elif issubclass(unread, OSError):
        faults.append("the store's own answer is an OSError: a reader that takes OSError for 'not there' would take it too")
    if s.log_size("no-such-lane") != 0 or s.read_from("no-such-lane") != ([], 0, 0):
        faults.append("a log that is not there is not an empty one")
    opened = shut(home / "lanes" / (KEY + ".jsonl"))
    try:
        s.read_from(KEY)
        faults.append("a log that cannot be opened was read")
    except unread as e:
        want = native("the lane's log could not be read (PermissionError): ~/.pitboard/lanes/api-server.jsonl")
        if str(e) != want:
            faults.append(f"the log's read says {str(e)!r}")
    opened()
    opened = shut(home / "lanes")
    for what, read, want in (
            ("the log's size", lambda: s.log_size(KEY),
             native("the lane's log could not be read (PermissionError): ~/.pitboard/lanes/api-server.jsonl")),
            ("the lanes folder", s.lane_keys,
             native("the lanes folder could not be read (PermissionError): ~/.pitboard/lanes"))):
        try:
            got = read()
            faults.append(f"{what}: read as {got!r}")
        except unread as e:
            if str(e) != want or (getattr(e, "what", None), getattr(e, "why", None)) != (want[4:].split(" could")[0], "PermissionError"):
                faults.append(f"{what}: says {str(e)!r} ({getattr(e, 'what', None)!r}, {getattr(e, 'why', None)!r})")
    opened()
    os.rename(home / "lanes", home / "lanes-away")
    if s.lane_keys() != []:
        faults.append("a lanes folder that is not there is not an empty one")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def flaky(real, wanted, fails, calls, error=None):
    def read(p, *a, **k):
        if wanted(p):
            calls.append(p)
            if len(calls) <= fails:
                raise error or PermissionError(13, "planted", str(p))
        return real(p, *a, **k)
    return read


@pytest.mark.parametrize("fails", [1, 2])
def test_G10_4_P66_a_read_that_fails_once_is_made_again_before_anything_is_said(home, monkeypatch, fails):
    """Each read alone: it fails once and the asks are shown; it fails twice and that is said, after two reads and
    one short wait, no third read."""
    world(home)
    stale(home)
    faults = []
    waits = []
    monkeypatch.setattr(s, "AGAIN_SECONDS", 0.05, raising=False)
    monkeypatch.setattr(s.time, "sleep", waits.append)
    log = str(home / "lanes" / (KEY + ".jsonl"))
    for what, mod, name, wanted, why, error in (
            ("the log's size", os.path, "getsize", lambda p: str(p) == log, "lane's log: PermissionError", None),
            ("the lane map", L, "_load", lambda p: True, "lane map: PermissionError", None),
            ("the lane map, not JSON", L, "_load", lambda p: True, "lane map: not JSON", ValueError("planted"))):
        calls = []
        del waits[:]
        real = getattr(mod, name, None)
        if real is None:
            faults.append(f"{what}: no read of its own to make again")
            continue
        with monkeypatch.context() as m:
            m.setattr(mod, name, flaky(real, wanted, fails, calls, error))
            got = line()
        want = (0, ASKS, "") if fails == 1 else (0, seg(why), "")
        if got != want:
            faults.append(f"{what}, failing {fails} time(s): {got!r}")
        if fails == 2 and (len(calls), waits) != (2, [0.05]):
            faults.append(f"{what}, failing twice: {len(calls)} read(s), waits {waits!r}")
        if fails == 1 and waits != [0.05]:
            faults.append(f"{what}, failing once: waits {waits!r}")
    del waits[:]
    if (s.log_size("no-such-lane"), s.read_from("no-such-lane"), waits) != (0, ([], 0, 0), []):
        faults.append(f"a log that is not there: read again, or not an empty one (waits {waits!r})")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P66_a_second_read_of_the_lanes_folder_and_of_the_log(home, monkeypatch):
    world(home)
    faults = []
    monkeypatch.setattr(s.time, "sleep", lambda t: None)
    for what, mod, name, wanted, read, want in (
            ("the lanes folder", os, "listdir", lambda p: str(p) == str(home / "lanes"), s.lane_keys, [KEY]),
            ("the lane's log", s, "_open_log", lambda p: True, lambda: len(s.read_from(KEY)[0]), 2)):
        real = getattr(mod, name, None)
        if real is None:
            faults.append(f"{what}: no read of its own to make again")
            continue
        for fails in (1, 2):
            calls = []
            with monkeypatch.context() as m:
                m.setattr(mod, name, flaky(real, wanted, fails, calls))
                try:
                    got = read()
                except Exception as e:  # noqa: BLE001
                    got = type(e).__name__
            if got != (want if fails == 1 else "Unread") or len(calls) != 2:
                faults.append(f"{what}, failing {fails} time(s): {got!r} after {len(calls)} read(s)")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


# ---------------------------------------------------------------- the commands' own words

@NOT_ROOT
def test_G10_4_P66_the_board_and_the_lists_say_what_could_not_be_read(home, monkeypatch):
    world(home)
    shut(home / "lanes")
    folder = native("the lanes folder could not be read (PermissionError): ~/.pitboard/lanes")
    faults = []

    def check(what, got, want):
        code, out, err = got
        for word in ("unexpected error", "no lane yet", "Traceback", "Errno", "0 lanes"):
            if word in out + err:
                faults.append(f"{what}: says {word!r}")
        if got != want:
            faults.append(f"{what}: {got!r}, wanted {want!r}")

    check("the board, no lane known", run("board", "--plain"),
          (3, "", native("pitboard: which lane? Pass --lane KEY. The lanes folder could not be read "
                         "(PermissionError):\n"
                         "  ~/.pitboard/lanes\n"
                         'Your own key: this session\'s first Pit Board line says it (you are lane "..." (key ...)),\n'
                         "and the session start set it as PITBOARD_LANE.\n")))
    check("lanes", run("lanes"), (1, "", f"pitboard: {folder}\n"))
    check("list --all-lanes", run("list", "--all-lanes"), (1, "", f"pitboard: {folder}\n"))
    monkeypatch.setenv("PITBOARD_LANE", KEY)
    log = native("pitboard: the lane's log could not be read (PermissionError): ~/.pitboard/lanes/api-server.jsonl\n")
    check("the board, its lane known", run("board", "--plain"), (14, "", log))      # P126: 14, the lane's log's
    check("list, its lane known", run("list"), (14, "", log))
    code, out, err = run("board", "--json")
    d = json.loads(out or "{}")
    if (code, d.get("ok"), d.get("message")) != (14, False, log.strip()):
        faults.append(f"board --json: exit {code}, {d!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def version_lines():
    code, out, err = run("version")
    assert code == 0 and err == "", (code, err)
    return out.splitlines()


STATE_SHUT = "the state folder cannot be written: {} (asks are read from the logs each time)"


@NOT_ROOT
@pytest.mark.skipif(os.name == "nt", reason="mode 000 and 500 shut nothing on Windows; the same promise there, with "
                    "access lists: test_G10_4_P274_on_windows_version_names_a_log_it_cannot_open_and_a_state_folder_it_"
                    "cannot_write_into")
def test_G10_4_P66_version_names_what_the_status_line_could_not_read(home):
    world(home)
    other = "00000000-0000-4000-8000-000000000202"
    L.resolve(other, "Web Shop")
    assert run("add", "--lane", "web-shop", "--title", "Go?", "--suggested", "yes")[0] == 0
    faults = []

    def said(what, want):
        lines = version_lines()
        if want not in lines:
            faults.append(f"{what}: version does not say {want!r}")
        if lines[-1].startswith(("the lane", "the state", "1 lane", "2 lane")):
            faults.append(f"{what}: the status line's own line is not last")

    whole = [ln for ln in version_lines() if "could not be read" in ln and "lane" in ln or "state folder" in ln]
    if whole:
        faults.append(f"a whole home: version says {whole!r}")
    os.chmod(home / "lanes" / "web-shop.jsonl", 0)
    said("one log", "1 lane's log could not be read: pitboard list --all-lanes names it")
    os.chmod(home / "lanes" / (KEY + ".jsonl"), 0)
    said("two logs", "2 lanes' logs could not be read: pitboard list --all-lanes names them")
    os.chmod(home / "state", 0o500)
    said("the state folder", STATE_SHUT.format("~/.pitboard/state"))
    os.chmod(home / "lanes", 0)
    said("the lanes folder", "the lanes folder could not be read (PermissionError): ~/.pitboard/lanes")
    put(home / "lanes.json", "{not json")
    said("the lane map", "the lane map could not be read (not JSON): ~/.pitboard/lanes.json")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_4_P274_version_tries_the_state_folder_and_leaves_nothing_in_it(home, monkeypatch):
    """P274: whether the state folder can be written is answered by making a file there and taking it away, never by
    os.access, which on Windows does not read an access list. Stood in on every system: os.access says yes to all, and
    the system refuses the new file, then only its removal."""
    world(home)
    st, real_open, real_remove = str(home / "state"), os.open, os.remove
    monkeypatch.setattr(os, "access", lambda *a, **k: True)
    there, shown = sorted(os.listdir(st)), leave._short(st)
    assert not [ln for ln in version_lines() if "state folder" in ln], "a whole home"
    assert sorted(os.listdir(st)) == there, "the file it tried with is taken away"

    def refuse(what, real):
        def f(path, *a, **k):
            if os.path.dirname(os.fspath(path)) == st:
                raise PermissionError(13, what)
            return real(path, *a, **k)
        return f
    with monkeypatch.context() as m:
        m.setattr(os, "open", refuse("no new file", real_open))
        assert STATE_SHUT.format(shown) in version_lines()
    assert sorted(os.listdir(st)) == there
    with monkeypatch.context() as m:
        m.setattr(os, "remove", refuse("no removal", real_remove))
        lines = version_lines()
    left = sorted(set(os.listdir(st)) - set(there))
    assert len(left) == 1 and [ln for ln in lines if ln.startswith("the state folder: ") and left[0] in ln
                               and "could not be taken away (PermissionError)" in ln], (left, lines)
    old = time.time() - 2 * s.TMP_LEFT_SECONDS
    os.utime(os.path.join(st, left[0]), (old, old))
    s.clear_leftovers()                                    # P62: named as a cut write's, so taken away as one
    assert sorted(os.listdir(st)) == there


@pytest.mark.skipif(os.name != "nt", reason="an access list that refuses while os.access says yes is Windows' own; the "
                    "rest: test_G10_4_P274_version_tries_the_state_folder_and_leaves_nothing_in_it")
def test_G10_4_P274_on_windows_version_names_a_log_it_cannot_open_and_a_state_folder_it_cannot_write_into(home):
    """P274: each world made with a real access list, and proved made: a read deny on one lane's log; a deny on making
    files and folders in the state folder. version says each, and nothing once it is given back."""
    world(home)
    st, log = home / "state", home / "lanes" / (KEY + ".jsonl")
    said = STATE_SHUT.format(leave._short(str(st)))
    one = "1 lane's log could not be read: pitboard list --all-lanes names it"
    bad = lambda: [ln for ln in version_lines() if ln in (said, one)]               # noqa: E731
    there = sorted(os.listdir(st))
    assert bad() == [], "a whole home"
    give_back = unreadable(log)
    try:
        with pytest.raises(PermissionError):
            open(log, "rb").close()
        assert os.access(log, os.R_OK), "os.access says yes: the world the row is about"
        assert bad() == [one]
    finally:
        give_back()
    assert bad() == []
    subprocess.run(["icacls", str(st), "/deny", "*S-1-1-0:(WD,AD)"], check=True, capture_output=True)
    try:
        with pytest.raises(PermissionError):
            open(st / "tried.txt", "w").close()
        assert os.access(st, os.W_OK | os.X_OK), "os.access says yes: the world the row is about"
        assert bad() == [said]
    finally:
        subprocess.run(["icacls", str(st), "/remove:d", "*S-1-1-0"], check=True, capture_output=True)
    assert bad() == [] and sorted(os.listdir(st)) == there
