"""P95 (G12.4): `pitboard shortcut` says, for each way a person looks at their sessions, whether a click on the count
opens the asks there, and prints the one line that gives a key for it, with the line that takes it out. The person puts
it in: Pit Board changes no setting. A view where Pit Board's own list was not seen to open is said "not tried".

Seen 2026-11-25 by the skill's owner on their own machine: the count stands at the bottom of the terminal and a click on
it opens nothing in their view, nor from a phone or another computer; `pb` works everywhere.

The real sight here: a tmux server of the test's own, whose one client is attached to a terminal (a pane of a second
tmux, whose screen is read back). The printed line goes into its settings file as printed, the key is pressed, and Pit
Board's own list opens over the session; nothing is typed into the session. Then the printed way out, and the key does
nothing. Lane names and titles planted with what a shell, tmux or a terminal would run are shown as text."""
import io
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import time

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, unreadable
from pitboard import cli

POSIX = pytest.mark.skipif(os.name == "nt", reason="there is no tmux on Windows, and Pit Board has no Herdr line there")
REAL_TMUX = shutil.which("tmux", path=os.pathsep.join(("/usr/bin", "/bin", "/usr/local/bin", "/opt/homebrew/bin")))
LESS = shutil.which("less", path=os.pathsep.join(("/usr/bin", "/bin")))
AWFUL = "a b'c\"d$HOME#{version}#(x)\\e;%z~"                # a folder's name with every sign tmux or sh reads
DEFAULTS = 'bind-key    -T prefix C-b     send-prefix\nbind-key -r -T prefix Up      select-pane -U\n'


def run(*argv, stdin="", code=0):
    out, err = io.StringIO(), io.StringIO()
    real, cli.sys.stdin = cli.sys.stdin, io.StringIO(stdin)
    try:
        got = cli.main(list(argv), stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert got == code, (argv, got, out.getvalue(), err.getvalue())
    return out.getvalue() + err.getvalue()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A made account: its home, a Pit Board home whose own copy is a file that is there, and an empty PATH."""
    home, bin_ = tmp_path / "home", tmp_path / "bin"
    bin_.mkdir()
    (home / ".pitboard" / "bin").mkdir(parents=True)
    (home / ".pitboard" / "bin" / "pitboard").write_text("#!/bin/sh\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(bin_))
    monkeypatch.setenv("COLUMNS", "100")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "TMUX", "TMUX_PANE", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    return tmp_path


def program(world, name, text="exit 0\n"):
    p = world / "bin" / name
    p.write_text("#!/bin/sh\n" + text)
    p.chmod(0o755)


def stand_in_tmux(world, version="3.4", keys=DEFAULTS, running=True, listed=True):
    """A tmux that answers as the real one does, and keeps what it was asked."""
    (world / "keys").write_text(keys)
    version_said = f"echo '{version}'" if running else "echo 'no server running' >&2; exit 1"
    keys_said = """while IFS= read -r l; do printf '%s\\n' "$l"; done < '""" + f"{world}/keys'" if listed else "exit 1"
    program(world, "tmux", f"""printf '%s\\n' "$*" >> '{world}/asked'
case "$*" in
  '-u -V') echo 'tmux {version}' ;;
  '-u display-message -p #{{version}}') {version_said} ;;
  '-u list-keys -T prefix') {keys_said} ;;
  *) exit 97 ;;
esac
""")


def asked(world):
    return (world / "asked").read_text().splitlines() if (world / "asked").exists() else []


def tree(top):
    return {os.path.join(d, n): (os.lstat(os.path.join(d, n)).st_mtime_ns, os.lstat(os.path.join(d, n)).st_size)
            for d, dirs, files in os.walk(top) for n in dirs + files}


def rows(text):
    return [ln.strip() for ln in text.splitlines()]


def part(text, view):
    """The lines of one numbered view."""
    m = re.search(rf"(?ms)^\d\. {view}\n(.*?)(?=^\d\. |\Z)", text)
    assert m, (view, text)
    return m.group(1)


def test_G12_4_P95_shortcut_says_for_each_view_whether_a_click_opens_the_asks_and_changes_nothing(world):
    """On every system: each view is named, one that was not tried says so, "opens there" stands for tmux and
    Herdr on Linux alone, and no file is made or changed."""
    if os.name != "nt":
        stand_in_tmux(world)
        program(world, "less")
        program(world, "herdr")
    before = tree(world / "home")
    said = run("shortcut")
    data = json.loads(run("shortcut", "--json"))["data"]
    assert tree(world / "home") == before, "a file was made or changed"
    flat = " ".join(said.split())
    assert "Pit Board changes no setting of your terminal, tmux or the tab app" in flat
    assert "`pb`, typed in a Claude Code session, works in every one" in flat and data["every_view"] == "pb"
    names = re.findall(r"(?m)^\d\. (.*)$", said)
    assert names == ["A terminal on this computer"] + ["tmux"] * (os.name != "nt") + [
        "Herdr, the tab app", "Another computer", "A phone"] == [v["view"] for v in data["views"]]
    for view in ("Another computer", "A phone"):
        there = " ".join(part(said, view).split())
        assert "Click: opens nothing there" in there and "Key: not tried" in there, there
    tab = " ".join(part(said, "Herdr, the tab app").split())
    assert "Click: not tried" in tab and "showing another machine: not tried" in tab and "Pit Board cannot see" in flat
    from pitboard import shortcut
    opens = {v for v, (state, _) in shortcut.SEEN.items() if state != shortcut.NOT_TRIED}
    assert opens <= {"tmux on Linux", "tmux on Linux, before 3.2", "Herdr on Linux"} and "tmux on Linux" in opens, opens
    import sys
    linux = sys.platform.startswith("linux")
    assert ("Key: opens there" in tab) == linux and said.count("Key: opens there") == (2 if linux else 0), said
    if os.name == "nt":                                    # Windows' own words for a terminal's line; no line for more
        assert "bind-key" not in said and "[[keys" not in said and "In PowerShell:" in rows(said), said
    else:
        assert "~/.pitboard/bin/pitboard list --all-lanes" in rows(said), said
        for v in data["views"]:                            # term 2: beside each line, the way to take it out
            if v.get("line"):
                got = part(said, v["view"])
                at = [got.index(x) for x in ("Put th", v["line"][0], "makes it count now", v["now"], "To take it out",)]
                assert at == sorted(at) and got.rstrip().endswith(v["out_now"]), got
        assert [bool(v.get("line")) for v in data["views"]] == [False, True, True, False, False]


@POSIX
def test_G12_4_P95_the_tmux_line_is_for_a_key_read_as_free_and_a_read_not_made_is_said(world, monkeypatch):
    """Term 1: taken: another key; all taken: said, with KEY to fill in; not read: said, never "free". tmux is asked
    three things at most, and for its keys only when a running one answered (the question itself would start one)."""
    program(world, "less")
    own = str(world / "home" / ".pitboard" / "bin" / "pitboard")

    def bound(*keys):
        return DEFAULTS + "".join(f"bind-key    -T prefix {k}       display-message taken\n" for k in keys)

    def said(**how):
        (world / "asked").unlink(missing_ok=True)
        stand_in_tmux(world, **how)
        return part(run("shortcut"), "tmux")
    line = ('bind-key {} display-popup -E -w 90% -h 90% sh -c "' + shlex.quote(own)
            + ' list --all-lanes 2>&1 | env LESS= LESSCHARSET=utf-8 TERM=screen less"')
    got = said()
    assert line.format("B") in rows(got) and "B is free" in got and "tmux unbind-key B" in rows(got), got
    assert asked(world) == ["-u display-message -p #{version}", "-u list-keys -T prefix"]
    got = said(keys=bound("B", "b", "a"))
    assert line.format("A") in rows(got) and "B is taken in tmux's prefix keys; A is free" in got, got
    assert "tmux unbind-key A" in rows(got) and "bind-key B" not in got, got
    got = said(keys=bound("B", "A", "O", "Y", "G"))
    assert line.format("KEY") in rows(got) and "B, A, O, Y, G are all taken" in got and "free key" in got, got
    for how in (dict(running=False), dict(listed=False), dict(keys="nothing of the form\n"), dict(keys="")):
        got = said(**how)
        assert line.format("B") in rows(got) and "could not be read" in got and "is free" not in got, (how, got)
        assert ("-u list-keys -T prefix" in asked(world)) == how.get("running", True), (how, asked(world))
    printed = shlex.quote(own) + " list --all-lanes 2>&1 | env LESS= LESSCHARSET=utf-8 TERM=screen less"
    got = said(keys=bound("B")
               + f'bind-key    -T prefix J       display-popup -E -h "90%" -w "90%" sh -c "{printed}"\n')
    assert "It is in place: J opens the asks" in got and "tmux unbind-key J" in rows(got) and "Put th" not in got, got
    got = said(version="3.1c")                                    # no popup before 3.2: a window of its own
    assert "bind-key B new-window sh -c" in got and "display-popup" not in got and "3.1c has no popup" in got, got
    got = said(version="master")
    assert "display-popup" in got and "version could not be read" in got and "3.2 or newer" in got, got
    (world / "bin" / "less").unlink()
    got = said()
    assert "LESS=" not in got and "read -r _" in got and "Enter closes the list" in got, got
    (world / "bin" / "tmux").unlink()
    got = part(run("shortcut"), "tmux")
    assert "tmux was not found" in got and "bind-key" not in got and "opens there" not in got, got


@POSIX
def test_G12_4_P95_there_is_no_line_for_a_copy_that_is_not_there_yet(world):
    stand_in_tmux(world)
    program(world, "herdr")
    (world / "home" / ".pitboard" / "bin" / "pitboard").unlink()
    said = run("shortcut")
    assert "bind-key" not in said and "[[keys.command]]" not in said, said
    assert any(ln.endswith("pitboard setup --minimal") for ln in rows(said)), said
    assert not asked(world) or "list-keys" not in " ".join(asked(world)[2:])


@POSIX
def test_G12_4_P95_the_block_for_the_tab_app_takes_a_key_its_file_does_not_name(world):
    program(world, "less")
    at = world / "home" / ".config" / "herdr" / "config.toml"

    def said(text=None):
        if text is not None:
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_text(text)
        return part(run("shortcut"), "Herdr, the tab app")
    got = said()
    assert "was not found here" in got and "[[keys" not in got, got
    program(world, "herdr")
    got = said()
    own = str(world / "home" / ".pitboard" / "bin" / "pitboard")
    want = ["[[keys.command]]", 'key = "prefix+shift+b"', 'type = "popup"',
            f'command = "{shlex.quote(own)} list --all-lanes 2>&1 | env LESS= LESSCHARSET=utf-8 less"', 'width = "90%"', 'height = "90%"',
            'description = "Pit Board: the asks of every lane"']
    at_ = rows(got).index(want[0])
    assert rows(got)[at_:at_ + 7] == want and "Click: not tried" in got, got
    assert "~/.config/herdr/config.toml" in got and "take it out" in got, got
    assert "herdr server reload-config" in rows(got), got
    for text, key in (('[keys]\n# help = "prefix+shift+b"\n', "prefix+shift+b"),
                      ('[keys]\nhelp = "prefix+shift+b"\n', "prefix+shift+a"),
                      ("[keys]\nhelp = ['prefix+B', \"shift+prefix+A\"]\n", "prefix+shift+o"),
                      ('[keys]\nhelp = "prefix+b"\nzoom = "shift+b"\n', "prefix+shift+b")):
        assert f'key = "{key}"' in rows(said(text)), (text, said(text))
    got = said('[keys]\nx = ["prefix+shift+b", "prefix+shift+a", "prefix+shift+o", "prefix+shift+y"]\n')
    assert "are all taken" in got and 'key = "KEY"' in rows(got), got
    got = said("\n".join(want).replace("shift+b", "f8") + "\n")
    assert "prefix+f8 is its key" in got and "Put th" not in got and "take it out" in got, got
    if not IS_ROOT:
        back = unreadable(at)
        got = said()
        back()
        assert "could not be read" in got and "is free" not in got and 'key = "prefix+shift+b"' in rows(got), got


@POSIX
def test_G12_4_P95_only_this_command_asks_tmux_for_its_keys_and_setups_plan_names_it(world, monkeypatch):
    """Never at a redraw of the status line, in a hook or in setup."""
    stand_in_tmux(world)
    monkeypatch.setenv("TMUX_PANE", "%1")
    monkeypatch.setenv("TMUX", "/nowhere,1,0")
    listed_for_the_account(world / "home" / ".claude")
    sid = "00000000-0000-4000-8000-000000000951"
    run("hook", "session-start", stdin=json.dumps({
        "session_id": sid, "hook_event_name": "SessionStart", "source": "startup", "cwd": "/", "session_title": "Web"}))
    run("add", "--lane", "web", "--title", "One?", "--suggested", "yes")
    run("status", stdin=json.dumps({"session_id": sid, "session_name": "Web"}))
    plan = run("setup", "--minimal")
    at = rows(plan).index("pitboard shortcut")              # a line to type stands on a line of its own (P254)
    assert "a key that opens the asks" in rows(plan)[at - 1] and plan.count("pitboard shortcut") == 1, plan
    assert not [a for a in asked(world) if "list-keys" in a or "-V" in a.split()], asked(world)


def test_G12_4_P95_on_windows_there_is_no_tmux_line_and_the_tab_app_is_not_tried(world, monkeypatch):
    """Windows' words, here by a stand-in for the system's name in this one module; on Windows the main test reads the
    command itself."""
    run("shortcut")
    import types
    from pitboard import shortcut
    monkeypatch.setattr(shortcut, "os", types.SimpleNamespace(name="nt", path=os.path))
    found = shortcut.views(str(world / "home" / ".pitboard"))
    assert [v["view"] for v in found] == [
        "A terminal on this computer", "Herdr, the tab app", "Another computer", "A phone"]
    assert not any(v.get("line") for v in found) and found[1]["key"].startswith("not tried"), found


# ---------------------------------------------------------------- the real tmux

class Seat:
    """Two tmux servers of this test's own, each on a socket of its own in the run's temp folder: `eyes`, whose pane is
    the terminal, and `seat`, the person's tmux, attached in it, with a program that shows what is typed into it."""

    def __init__(self, world, home, monkeypatch):
        tag = "p95-" + secrets.token_hex(4)
        self.eyes, self.seat, self.home = tag + "-eyes", tag + "-seat", home
        self.tmux = str(world / "bin" / "tmux")
        program(world, "tmux", f'exec {REAL_TMUX} "$@"\n')
        monkeypatch.setenv("PATH", f"{world / 'bin'}{os.pathsep}{NO_CLAUDE_PATH}")
        monkeypatch.setenv("SHELL", "/bin/sh")
        monkeypatch.setenv("TERM", "xterm-256color")
        monkeypatch.setenv("LC_ALL", "C.UTF-8")
        monkeypatch.delenv("COLUMNS", raising=False)
        self.sock = os.path.join(os.environ["TMUX_TMPDIR"], f"tmux-{os.getuid()}", self.seat)
        if len(os.environ["TMUX_TMPDIR"]) > 60:
            pytest.skip("this run's temp path is too long for a tmux socket")
        self.conf = os.path.join(os.environ["HOME"], ".tmux.conf")
        open(self.conf, "a").close()

    def ask(self, sock, *words):
        r = subprocess.run([self.tmux, "-L", sock, *words], capture_output=True, text=True, encoding="utf-8",
                           stdin=subprocess.DEVNULL, timeout=30)
        return r.stdout + r.stderr

    def start(self, monkeypatch):
        seat = f"{shlex.quote(self.tmux)} -L {self.seat} -f {shlex.quote(self.conf)} new-session 'echo READY; exec cat'"
        said = self.ask(self.eyes, "-f", "/dev/null", "new-session", "-d", "-x", "110", "-y", "30",
                        "env -u TMUX -u TMUX_PANE " + seat)
        self.until(lambda s: "READY" in s, "the session came up " + said)
        monkeypatch.setenv("TMUX", self.sock + ",1,0")

    def screen(self):
        return self.ask(self.eyes, "capture-pane", "-p")

    def pane(self):
        return self.ask(self.seat, "capture-pane", "-p", "-t", "0:0.0")

    def until(self, good, what, seconds=45):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            s = self.screen()
            if good(s):
                return s
            time.sleep(0.2)
        raise AssertionError(f"not seen in {seconds} s: {what}\n{self.screen()}")

    def press(self, *keys):
        for k in keys:
            self.ask(self.eyes, "send-keys", k)

    def typed(self, line):
        """A printed line, as a person types it in a shell inside this tmux."""
        r = subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, (line, r.stdout, r.stderr)

    def close(self):
        for sock in (self.seat, self.eyes):
            self.ask(sock, "kill-server")
        end = time.monotonic() + 20
        while any("no server" not in s and "error connecting" not in s for s in
                  (self.ask(x, "list-sessions") for x in (self.seat, self.eyes))):
            assert time.monotonic() < end, "a tmux server of this test is still there"
            time.sleep(0.2)


@POSIX
@pytest.mark.skipif(not REAL_TMUX, reason="no tmux on this computer: the key is seen in a real one where there is one")
@pytest.mark.parametrize("name, pager, terminal, language", [
    ("pb", True, "", ""), (AWFUL, True, "", ""), ("pb", False, "", ""), ("pb", True, "p95-none", ""), ("pb", True, "", "p95-none")],
                         ids=["a plain home", "a home with every sign", "without less", "a terminal's name the computer does not know",
                              "a language the computer does not know"])
def test_G12_4_P95_in_a_real_tmux_the_printed_line_opens_the_list_and_types_nothing(
        world, monkeypatch, name, pager, terminal, language):
    if pager and not LESS:
        pytest.skip("no less on this computer")
    home, ran = str(world / name), world / "home" / "ran"
    monkeypatch.setenv("PITBOARD_HOME", home)
    monkeypatch.setenv("PITBOARD_TZ", "UTC")
    seat = Seat(world, home, monkeypatch)
    if terminal:       # as tmux-256color, tmux's own name for it, on macOS 13: less stopped at "terminal is not fully functional"
        with open(seat.conf, "a", encoding="utf-8") as f:
            f.write(f'set -g default-terminal "{terminal}"\n')
    if language:       # as C.UTF-8 on macOS 13, or none at all over ssh: less showed every letter past ASCII as <EF><BF>
        with open(seat.conf, "a", encoding="utf-8") as f:
            f.write(f"set-environment -g LC_ALL {language}\n")
    listed_for_the_account(world / "home" / ".claude")
    run("setup", "--minimal", "--apply")
    run("hook", "session-start", stdin=json.dumps({
        "session_id": "00000000-0000-4000-8000-000000000950", "hook_event_name": "SessionStart", "source": "startup",
        "cwd": "/", "session_title": "L$(touch ~/ran) `touch ~/ran` #(touch ~/ran) #{version} <b>'\"\x1b[31m\x07"}))
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "00000000-0000-4000-8000-000000000950")
    for i, t in enumerate((
            "$(touch ~/ran) `touch ~/ran`", "#(touch ~/ran) #{version} <b>'\"", "\x1b[31mred\x1b]0;x\x07"), 1):
        run("add", "--title", f"T{i} {t}", "--suggested", "yes")
    if not pager:
        from pitboard import shortcut
        real = shortcut.winline.on_path
        monkeypatch.setattr(shortcut.winline, "on_path", lambda n, *a, **k: None if n == "less" else real(n, *a, **k))
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    monkeypatch.delenv("PITBOARD_HOME")                     # the key acts for its home by itself
    try:
        seat.start(monkeypatch)
        monkeypatch.setenv("PITBOARD_HOME", home)
        view = json.loads(run("shortcut", "--json"))["data"]["views"][1]
        said = run("shortcut")
        assert (view["state"], view["name"]) == ("free", "B") and view["line"][0] in rows(said), said
        with open(seat.conf, "a", encoding="utf-8") as f:
            f.write(view["line"][0] + "\n")
        seat.typed(view["now"])
        assert "It is in place: B opens the asks" in run("shortcut")
        before = seat.pane()
        seat.press("C-b", "B")
        s = seat.until(lambda s: all(f"T{i} " in s for i in (1, 2, 3)), "Pit Board's own list")
        flat = re.sub(r"[\s│]", "", s)                       # as the popup's lines wrap
        want = ["T1 $(touch ~/ran) `touch ~/ran`",
                "T2 #(touch ~/ran) #{version} <b>'\"", "T3 \ufffd[31mred\ufffd]0;x\ufffd",
                "L$(touch"]
        assert [w for w in want if re.sub(r"\s", "", w) not in flat] == [], s
        assert seat.pane() == before, "something was typed into the session"
        seat.press("q" if pager else "Enter")
        seat.until(lambda s: "T1 " not in s and "READY" in s, "the list is closed")
        assert seat.pane() == before and not ran.exists()
        with open(seat.conf, "w", encoding="utf-8"):          # the way out: the line deleted, and the printed command
            pass
        seat.typed(view["out_now"])
        assert "B is free" in run("shortcut")
        seat.press("C-b", "B")
        seat.press("z", "z")                                  # what is typed next still arrives, and no list came
        s = seat.until(lambda s: "zz" in s, "the letters typed after the key")
        time.sleep(1)
        assert "T1 " not in seat.screen() and "B" not in seat.pane().replace("READY", ""), s
    finally:
        seat.close()
    assert not ran.exists(), "a planted text was run"
