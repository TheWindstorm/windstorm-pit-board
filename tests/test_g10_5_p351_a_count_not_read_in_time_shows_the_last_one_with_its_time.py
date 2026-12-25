"""P351 (G10.5, issue 511): a count that is not read within the status line's limit is shown as the last one read, with
the time of that read, and the read goes on by itself and leaves its answer for the next redraw.

Measured 2026-12-22 on a busy Windows laptop, on a Windows desktop and on a busy Mac: the read took longer than the
wrapper's 1 s at every redraw, so the line said `Pit Board: not read this time` each time and never how many asks wait.

Both wrappers are run as Claude Code starts them, each a process of its own: statusline.sh, and Windows' statusline.py
(on Windows by its job and its events; elsewhere by the same code with a file lock in their place). The slow computer
is a sleep planted in the installed code. What only Windows has is tried here with its own calls stood in, and for real
on the Windows leg.
"""
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

import pytest

import capped
from conftest import eastern_in_winter
from pitboard import __version__, cli, folder, setup as S, timefmt, winline as W
from test_g10_5_p191_the_status_line_on_windows import OWN_BASH, SID, installed, run, sample, world  # noqa: F401

LIMIT = 12                                             # the read's own limit here; 20 s as shipped
OTHER = "7d1e55aa-0000-4000-8000-000000000351"
MARK = S.NOT_READ
WRAPPERS = ["statusline.py"] + (["statusline.sh"] if os.name != "nt" else [])
TIME = r"\d{1,2}:\d\d [AP]M [A-Z0-9:+-]+"               # 4:12 PM ET, by the board's own zone
DAY = r"[A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2} \d{4} "     # Tue Dec 22 2026
HOLD = """
import os as _os, time as _time
if _os.path.exists({hold!r}):
    with open({starts!r}, "a") as _f:
        _f.write(str(_os.getpid()) + "\\n")
    with open({hold!r}) as _f:
        _s = float(_f.read())
    _time.sleep(_s)
"""


class Slow:
    """The made home with a wrapper, and an installed Pit Board whose every run can be held."""

    def __init__(self, w, wrapper):
        self.pb, self.wrapper, self.hold, self.starts = w["pb"], wrapper, w["tmp"] / "hold", w["tmp"] / "starts"
        v = w["home"] / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
        with open(v / "pitboard" / "cli.py", "a", encoding="utf-8") as f:
            f.write(HOLD.format(hold=str(self.hold), starts=str(self.starts)))
        text = (S.sh_wrapper_text("echo mine", str(self.pb)) if wrapper.endswith(".sh") else
                S.windows_wrapper_text("echo mine", str(self.pb)).replace("READ_LIMIT_SECONDS = 20", f"READ_LIMIT_SECONDS = {LIMIT}"))
        (self.pb / wrapper).write_text(text, encoding="utf-8")
        self.argv = ["sh" if wrapper.endswith(".sh") else sys.executable, str(self.pb / wrapper)]

    def held(self, seconds):
        """Every run from now on is held, and the next redraw starts one: a kept segment (P54) would stand in its place
        wherever the first run's own files are not newer than it, which is a matter of thousandths of a second."""
        self.hold.write_text(str(seconds))
        kept = self.pb / "state" / f"{SID}.seg"
        if kept.exists():
            kept.unlink()

    def start(self, data=None, **env):
        e = {k: v for k, v in os.environ.items() if not k.startswith("PITBOARD_WRAPPER_")}
        e.update(CLAUDE_CODE_GIT_BASH_PATH=OWN_BASH or "")
        p = subprocess.Popen(self.argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env=dict(e, **env), start_new_session=os.name != "nt")
        p.stdin.write(data or sample())
        p.stdin.close()
        p.stdin = None
        return p

    def end(self, p):
        out, err = p.communicate(timeout=60)
        assert p.returncode == 0 and err == b"", err
        return out.decode("utf-8")

    def redraw(self, data=None, **env):
        """(what the person sees, how long it took)"""
        t = time.monotonic()
        return self.end(self.start(data, **env)), time.monotonic() - t

    def pids(self):
        return [int(x) for x in self.starts.read_text().split()] if self.starts.exists() else []

    def last(self, sid=SID):
        return self.pb / "state" / f"{sid}-last.seg"

    def left(self, before=None, wait=40):
        """Waits until a read has left an answer newer than `before`, and has ended: its turn is free again."""
        assert until(lambda: self.last().exists() and self.last().read_bytes() != before, wait), "no answer was left"
        assert until(lambda: not any(map(lives, self.pids())), wait)

    def shown_live(self, wanted):
        """The count as it is read in time: no hold, made again only while a busy computer cut it."""
        self.hold.unlink() if self.hold.exists() else None
        return capped.again_while_cut(lambda: self.redraw()[0], lambda o: wanted in o)


def until(true, wait=40):
    end = time.monotonic() + wait
    while not true():
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def lives(pid):
    return folder._lives(pid)


def add(title):
    assert run("add", "--lane", "api-server", "--title", title, "--suggested", "yes")[0] == 0


@pytest.fixture(params=WRAPPERS)
def slow(request, installed, monkeypatch):  # noqa: F811
    monkeypatch.setattr(S, "READ_LIMIT_SECONDS", LIMIT, raising=False)
    s = Slow(installed, request.param)
    yield s
    assert until(lambda: not any(lives(p) for p in s.pids()), LIMIT + 30), "a read outlived its limit"


def test_G10_5_P351_a_count_not_read_in_time_is_the_last_one_read_with_its_time(slow):
    """Nothing read before: the mark, as now, and that read goes on. Then the ask is answered and another two come: the
    next slow redraw shows the old count, never without its time, and what that read leaves is the new count."""
    add("Pick the venue")
    slow.held(2)
    out, took = slow.redraw()
    assert out == f"{MARK} · mine" and took >= S.STATUS_CAP_SECONDS, (out, took)
    slow.left()                                                    # the read went on by itself, with no redraw
    old = slow.last().read_bytes()
    assert run("answer", "A1", "--lane", "api-server", "--by", "operator", "--answer", "yes")[0] == 0
    add("Book the hall")
    add("Send the invitations")
    out, took = slow.redraw()
    assert re.fullmatch(r".*1 ask \(word\) · oldest .*, read " + TIME + " · mine", out), out
    assert took >= S.STATUS_CAP_SECONDS
    slow.left(old)
    slow.hold.unlink()
    out = slow.shown_live("2 asks")
    assert "2 asks" in out and "read " not in out and out.endswith(" · mine"), out


def test_G10_5_P351_an_empty_answer_past_the_cap_is_said_with_its_time_never_shown_as_nothing(slow):
    """P66 with P351: the last read found no open ask. A redraw past the cap says that, with the time, and does not
    show the person's own line alone, which reads as nothing waits now."""
    slow.held(2)
    slow.redraw()
    slow.left()
    add("Pick the venue")
    out, _ = slow.redraw()
    assert re.fullmatch("no open ask, read " + TIME + " · mine", out), out


def test_G10_5_P351_two_redraws_at_once_start_one_read_and_wait_no_longer_than_the_cap(slow):
    """The same session twice: one read. Another session beside it: its read ends at the cap, so one alone goes on."""
    add("Pick the venue")
    slow.held(4)
    t = time.monotonic()
    first = slow.start()
    assert until(lambda: len(slow.pids()) == 1), "the first read did not start"
    second, third = slow.start(), slow.start(sample().replace(SID.encode(), OTHER.encode()))
    outs = [slow.end(p) for p in (first, second, third)]
    assert outs == [f"{MARK} · mine"] * 3, outs
    took = time.monotonic() - t
    assert len(slow.pids()) <= 2, "a second read for one session"
    assert until(lambda: sum(map(lives, slow.pids())) <= 1, 2), "two reads went on past the cap"
    slow.left()
    assert took < 20


def test_G10_5_P351_a_read_that_never_ends_is_ended_and_slow_redraws_never_pile_up(slow):
    slow.held(600)
    for n in range(4):
        out, took = slow.redraw()
        assert out == f"{MARK} · mine" and took < S.STATUS_CAP_SECONDS + 8, (n, out, took)
        assert sum(map(lives, slow.pids())) <= 1, n
    assert until(lambda: not any(map(lives, slow.pids())), LIMIT + 15), "it was not ended"
    assert not slow.last().exists()
    before = len(slow.pids())
    slow.redraw()                                                  # its turn went with it: the next read starts
    assert until(lambda: len(slow.pids()) > before)


@pytest.mark.skipif(os.name == "nt", reason="Claude Code's cancel there ends the program itself: a job's test below")
def test_G10_5_P351_a_redraw_that_is_cancelled_leaves_a_read_that_goes_on_under_its_limit(slow):
    """Claude Code ends a status line that still runs when the next update comes (SIGTERM, seen 2026-11-24). Under
    statusline.sh the whole group of the redraw's programs is ended here, the widest a cancel can be."""
    def cancelled():
        before = len(slow.pids())
        p = slow.start()
        assert until(lambda: len(slow.pids()) > before)
        if slow.wrapper.endswith(".sh"):
            os.killpg(p.pid, signal.SIGTERM)                       # p leads a group of its own: this redraw's alone
        else:
            p.send_signal(signal.SIGTERM)
        p.communicate(timeout=30)
    add("Pick the venue")
    slow.held(3)
    cancelled()
    slow.left()
    assert b"1 ask" in slow.last().read_bytes()
    slow.held(600)
    cancelled()
    assert until(lambda: not any(map(lives, slow.pids())), LIMIT + 15), "a cancelled redraw's read has no limit"


def test_G10_5_P351_an_old_count_names_its_day_and_one_that_cannot_be_trusted_is_not_shown(slow):
    add("Pick the venue")
    slow.held(2)
    slow.redraw()
    slow.left()
    slow.held(3)
    good = slow.last().read_bytes()
    now = int(time.time())
    head = good.split(b"\n", 1)[0].split()

    def put(raw):                                                  # once the read before it has left its own answer
        assert until(lambda: not any(map(lives, slow.pids())))
        slow.last().write_bytes(raw)
        if (slow.pb / "state" / f"{SID}.seg").exists():
            (slow.pb / "state" / f"{SID}.seg").unlink()

    def shown(change=(), data=None, **env):
        w = list(head)
        for at, v in dict(change).items():
            w[at] = str(v).encode()
        put(b" ".join(w) + b"\n" + good.split(b"\n", 1)[1])
        return slow.redraw(data, **env)[0]
    yesterday = {4: now - 86400, 7: now - 100000, 8: now - 20000}
    out = shown(yesterday)
    assert re.fullmatch(r".*1 ask .*, read " + DAY + TIME + " · mine", out), out
    assert shown({4: now + 3600}) == f"{MARK} · mine"                                      # the clock went back
    assert shown(data=sample("Another name")) == f"{MARK} · mine"                          # maybe another lane's
    assert shown(NO_COLOR="1") == f"{MARK} · mine"                                         # its colours as they were
    put(good[:-20])
    assert slow.redraw()[0] == f"{MARK} · mine"                                            # cut short


# ------------------------------------------------------------------ what `status` leaves
@pytest.fixture
def kept(installed, monkeypatch):  # noqa: F811
    """`status` as the launcher runs it for a wrapper, in this process; returns the file's two forms and the line."""
    monkeypatch.setenv("PITBOARD_HOME", str(installed["pb"]))
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", "API Server")
    monkeypatch.setenv("NO_COLOR", "1")
    eastern_in_winter(monkeypatch)
    at = datetime(2026, 12, 22, 21, 12, 5, tzinfo=timezone.utc)                             # 4:12 PM ET, a Tuesday
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(int(at.timestamp()) * 10**9))
    monkeypatch.setattr(cli, "_launch_ns", lambda: int(os.environ["PITBOARD_LAUNCH_NS"]))

    def once(data=None):
        import io
        monkeypatch.setattr(cli.sys, "stdin", io.StringIO((data or sample()).decode()))
        code, out, err = run("status")
        assert (code, err) == (0, "")
        p = installed["pb"] / "state" / f"{SID}-last.seg"
        return out, p.read_bytes().split(b"\n") if p.exists() else None
    once.home, once.at = installed["pb"], int(at.timestamp())
    return once


def test_G10_5_P351_status_leaves_its_answer_in_two_forms_with_the_time_the_read_began(kept):
    add("Pick the venue")
    out, lines = kept()
    head = lines[0].split()
    assert "1 ask" in out and b"Pick the venue" not in b"".join(lines)
    assert lines[1:] == [b"API Server", (out + ", read 4:12 PM ET").encode(),
                         (out + ", read Tue Dec 22 2026 4:12 PM ET").encode(), b""]
    assert head[:7] == [b"pitboard-seg", b"1", __version__.encode(), b"0", str(kept.at).encode(), b"1", b"0"]
    midnight = int(datetime(2026, 12, 22, 5, tzinfo=timezone.utc).timestamp())              # in the board's zone
    assert [int(x) for x in head[7:]] == [midnight, midnight + 86399]
    p = kept.home / "state" / f"{SID}-last.seg"
    assert os.name == "nt" or os.stat(p).st_mode & 0o777 == 0o600
    name = b"API Server"
    assert W.last_read(str(kept.home), SID, name, now=midnight + 86399, plain=True).endswith(b"read 4:12 PM ET")
    assert W.last_read(str(kept.home), SID, name, now=midnight + 86400, plain=True).endswith(b"Dec 22 2026 4:12 PM ET")
    assert W.last_read(str(kept.home), SID, name, now=kept.at - 1, plain=True) is None
    assert W.kept_segment(str(kept.home), SID + "-last", "API Server", now=kept.at, plain=True) is None   # never as now


def test_G10_5_P351_a_read_that_could_not_be_made_is_the_last_answer_and_hides_behind_no_count(kept, monkeypatch):
    add("Pick the venue")
    kept()
    (kept.home / "lanes.json").write_text("{not json")
    # The lane map is read before the settings, so the time stands in the computer's own zone: set here, whatever it is.
    named = timefmt.zone
    monkeypatch.setattr(timefmt, "zone", lambda name=None: named(name or "America/New_York"))
    out, lines = kept()
    assert out.startswith("Pit Board could not read its asks (lane map: not JSON)")
    assert lines[2] == ("At 4:12 PM ET: " + out).encode(), lines


def test_G10_5_P351_a_session_not_recorded_yet_leaves_nothing_and_an_ended_one_nothing_either(kept):
    """P346: nothing is written for a session the map does not hold. P31: what a session has goes when it ends."""
    add("Pick the venue")
    assert kept()[1] is not None
    cli.drop_segment(SID)
    assert not (kept.home / "state" / f"{SID}-last.seg").exists()
    (kept.home / "lanes.json").write_text("{}")
    out, lines = kept()
    assert "1 ask" in out and lines is None


def test_G10_5_P351_every_release_with_an_uninstall_knows_the_new_names(installed):  # noqa: F811
    """No older copy takes the two new files for the person's, and no new name is added to the table (P120)."""
    names = [f"{SID}-last.seg", f"{SID}-last.seg.99994242.tmp", "status-turn.json"]
    from test_g18_3_p120_an_earlier_copy_over_a_later_home import KEPT, kept_copy
    from pitboard import launch, leave
    for table in [leave.OWN_NAMES["state"], launch.OWN_IN["state"]] + [kept_copy(v).OWN_NAMES["state"] for v in KEPT]:
        assert all(table.fullmatch(n) for n in names), table.pattern


# ------------------------------------------------------------------ what a count that is read in time pays
@pytest.mark.skipif(os.name == "nt", reason="the few lines of Python in statusline.sh")
def test_G10_5_P351_a_count_read_in_time_pays_nothing_in_the_wrapper_for_the_slow_road(tmp_path):
    """Measured 2026-12-23: a redraw that runs Pit Board took 10% more processor time than under 0.1.7. The wrapper's
    own Python loaded subprocess and signal, more work than all the rest of it. Now it loads the parts its lines name
    and no more. Every word still comes through: an input longer than a pipe holds, the output, the exit code."""
    pb, on_path, log = tmp_path / "pb", tmp_path / "bin", tmp_path / "loaded"
    (pb / "bin").mkdir(parents=True)
    (pb / "state").mkdir()
    on_path.mkdir()
    (on_path / "python3").write_text(f'#!/bin/sh\nexec "{sys.executable}" -X importtime "$@" 2>>"{log}"\n')
    (pb / "bin" / "pitboard").write_text(f'#!/bin/sh\ncat >"{tmp_path}/given"\nprintf "3 asks"\n'
                                         f'exit $(cat "{tmp_path}/code")\n')
    for f in (on_path / "python3", pb / "bin" / "pitboard"):
        f.chmod(0o755)
    (tmp_path / "code").write_text("0")
    (pb / "statusline.sh").write_text(S.sh_wrapper_text("echo mine", str(pb)), encoding="utf-8")
    data = sample()[:-1] + b', "more": "' + b"x" * 300000 + b'"}'
    env = dict(os.environ, PATH=f"{on_path}{os.pathsep}{os.environ['PATH']}")

    def redraw():
        return subprocess.run(["sh", str(pb / "statusline.sh")], input=data, env=env, capture_output=True, timeout=30)
    r = capped.again_while_cut(redraw, lambda r: b"3 asks" in r.stdout)
    assert (r.returncode, r.stdout.decode(), r.stderr) == (0, "3 asks · mine", b"")
    assert (tmp_path / "given").read_bytes() == data
    loaded = {x.rsplit("|", 1)[1].strip() for x in log.read_text().splitlines() if x.count("|") == 2}
    assert "site" in loaded, sorted(loaded)
    more = sorted(loaded & {"subprocess", "signal", "enum", "threading", "selectors", "contextlib"})
    assert not more, f"the wrapper's own Python loaded {', '.join(more)} for a count that was read in time"
    (tmp_path / "code").write_text("7")
    assert redraw().stdout.decode() == f"{MARK} · mine"


def test_G10_5_P351_status_waits_for_no_disk_for_what_it_keeps_for_the_wrapper(kept, monkeypatch):
    """Both files are copies the wrapper checks before it shows them, so a redraw never waits for the disk."""
    add("Pick the venue")
    waited, real = [], os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (waited.append(fd), real(fd))[1])
    _, lines = kept()
    assert lines and (kept.home / "state" / f"{SID}.seg").exists()
    assert waited == [], f"it waited for the disk {len(waited)} times"


# ------------------------------------------------------------------ Windows' own calls, stood in
class Kernel:
    """The calls the Windows wrapper makes, in order, over a table of named things as Windows keeps them: a name is
    there while a handle to it is."""

    def __init__(self):
        self.calls, self.open, self.n, self.error, self.refuse = [], {}, 100, 0, None
        self.child = None                                            # the handle of the child that was started last

    def new(self, kind, name=None):
        self.n += 1
        self.error = 183 if name and name in self.open.values() else 0
        self.open[self.n] = name
        self.calls.append(kind)
        return self.n

    def CreateEventW(self, sec, manual, state, name):
        return self.new("event", name)

    def CreateJobObjectW(self, sec, name):
        return self.new("job")

    def SetInformationJobObject(self, *a):
        return True

    def AssignProcessToJobObject(self, job, h):
        self.calls.append("assign")
        return True

    def TerminateJobObject(self, job, code):
        self.calls.append("terminate")
        return True

    def CloseHandle(self, h):
        self.open.pop(h)
        return True

    def NtResumeProcess(self, h):
        self.calls.append("resume")

    def DuplicateHandle(self, me, h, child, access, inherit, options):
        assert (child, access, inherit, options) == (self.child, 0, False, 2) and h in self.open
        if self.refuse:
            raise OSError(5, "refused")
        self.calls.append("hand over")


@pytest.fixture
def windows(monkeypatch):
    """winline's Windows branches with the kernel stood in; the child is this system's own."""
    import types
    k = Kernel()
    ct = types.SimpleNamespace(set_last_error=lambda n: setattr(k, "error", n), get_last_error=lambda: k.error,
                               byref=lambda x: x, sizeof=lambda x: 1)
    monkeypatch.setattr(W, "_job_api", lambda: (k, k, None, ct))
    monkeypatch.setitem(sys.modules, "_winapi", types.SimpleNamespace(GetCurrentProcess=lambda: -1,
                                                                      DuplicateHandle=k.DuplicateHandle))
    real, made, system = subprocess.Popen, [], sys.platform

    def popen(argv, creationflags=0, **kw):
        k.calls.append("suspended" if creationflags & 4 else "started")
        monkeypatch.setattr(W.sys, "platform", system)               # the start itself is this system's
        p = real(argv, **kw)
        monkeypatch.setattr(W.sys, "platform", "win32")
        if system != "win32":
            p._handle = 7                                     # on Windows the child has its own: it is ended by it
        k.child = int(p._handle)
        made.append(p)
        return p
    monkeypatch.setattr(W.subprocess, "Popen", popen)
    monkeypatch.setattr(W.sys, "platform", "win32")
    yield k
    monkeypatch.undo()
    for p in made:
        p.kill()
        p.wait()


def test_G10_5_P351_on_windows_the_read_with_the_turn_holds_its_job_before_it_runs_and_is_not_ended_at_the_cap(windows,
                                                                                                            tmp_path):
    slow = [sys.executable, "-c", "import time; time.sleep(30)"]
    turn = W.event_turn("C:\\Users\\you\\.pitboard", SID, time.monotonic() + 1)
    assert len(turn) == 2
    with open(tmp_path / "in", "w+b") as f:
        assert W.capped(slow, f.fileno(), 0.3, None, turn) == (124, b"")
    assert windows.calls == ["event", "event", "suspended", "job", "assign", "hand over", "hand over", "hand over",
                             "resume"]                               # never "terminate"
    assert windows.open == {}                                        # nothing of it is held by the wrapper any more
    windows.calls.clear()
    assert W.capped(slow, b"", 0.3) == (124, b"") and windows.calls[-1] == "terminate"          # any other read
    windows.calls.clear()
    windows.refuse = True                                            # not handed over: it ends at the cap
    turn = W.event_turn("C:\\Users\\you\\.pitboard", SID, time.monotonic() + 1)
    with open(tmp_path / "in", "w+b") as f:
        assert W.capped(slow, f.fileno(), 0.3, None, turn) == (124, b"")
    assert windows.calls[-1] == "terminate" and windows.open == {}


def test_G10_5_P351_on_windows_one_session_in_a_home_has_the_turn(windows):
    home, soon = "C:\\Users\\you\\.pitboard", time.monotonic
    mine = W.event_turn(home, SID, soon())
    assert W.event_turn(home, OTHER, soon()) is None                 # another session's read has it
    assert W.event_turn("c:/users/YOU/.pitboard", SID, soon()) is False      # this session's own; the home in any case
    assert len(W.event_turn("D:\\other", SID, soon())) == 2          # another home has a turn of its own
    W.let_go(mine)
    assert len(W.event_turn(home, OTHER, soon())) == 2


def test_G10_5_P351_the_read_ends_its_own_process_at_the_limit_and_runs_the_file_as_python_would(tmp_path):
    prog = tmp_path / "prog.py"
    prog.write_text("import sys, time\nif __name__ == '__main__':\n    print(__file__, sys.argv[1:], sys.stdin.read())\n"
                    "    sys.stdout.flush()\n    time.sleep(float(sys.argv[2]))\n    sys.exit(5)\n")

    def go(limit, sleep):
        t = time.monotonic()
        r = subprocess.run([sys.executable, "-I", "-c", W.LIMITED, str(limit), str(prog), "status", str(sleep)], input="in",
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=60)
        return r.returncode, r.stdout.strip(), time.monotonic() - t
    code, out, _ = go(30, 0)
    assert (code, out) == (5, f"{prog} ['status', '0'] in")
    code, out, took = go(1, 45)
    assert code not in (0, 5) and out.startswith(str(prog)) and took < 30


def test_G10_5_P351_both_wrappers_hold_one_limit_and_one_text_of_what_is_trusted():
    sh, py = S.sh_wrapper_text(None, "/h"), S.windows_wrapper_text(None, "/h")
    for name in ("last_read", "file_turn"):
        text = S.own_text(name)
        assert text.startswith(f"def {name}(") and text in sh.replace("'\"'\"'", "'") and text in py
    assert S.READ_LIMIT_SECONDS == W.READ_LIMIT_SECONDS == 20 and f"READ_LIMIT_SECONDS = {W.READ_LIMIT_SECONDS}" in py
    assert f"' {S.STATUS_CAP_SECONDS} {S.READ_LIMIT_SECONDS} \"${{nok:+$sid}}\"" in sh
    assert S.STATUS_CAP_SECONDS == 1                                 # the maintainer's ruling: it stays


def test_G10_5_P351_the_time_is_in_the_boards_own_words():
    """The time beside an old count is the board's (4:12 PM ET), its day with the year."""
    at = "2026-12-22T21:12:05.000Z"
    tz = timefmt.zone("America/New_York")
    assert re.fullmatch(TIME, timefmt.show(at, tz, timefmt.contract.parse_ts(at)))
    assert re.fullmatch(DAY + TIME, timefmt.whole(at, tz))
