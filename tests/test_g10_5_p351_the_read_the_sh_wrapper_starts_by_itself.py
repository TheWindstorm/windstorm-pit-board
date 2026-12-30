"""P351 (G10.5, issue 511): statusline.sh's few lines of Python start the read themselves, with no `subprocess`. What
that module did for them is held here: what the read gets, every way a read can end, and that nothing stays after it.

The lines are run as they stand in the wrapper, by themselves, with a stand-in read, so each case has its own limits.
The last tests hold what the wrapper trusts: `status` does not wait for the disk for the two files it keeps, so what a
power cut can leave of one must make the wrapper run Pit Board, never show a count from it.
"""
import os
import subprocess
import sys
import time

import pytest

import test_g10_p54_no_python as P54
from conftest import NOT_ON_WINDOWS_SH
from pitboard import folder, setup as S, winline as W
from test_g10_p54_no_python import SID, add, redraw, world  # noqa: F401 (world is the fixture)

pytestmark = NOT_ON_WINDOWS_SH
MANY = 300000                                               # bytes: more than a pipe holds


class Lines:
    def __init__(self, tmp_path):
        self.tmp, self.home, self.prog = tmp_path, tmp_path / "pb", tmp_path / "read"
        (self.home / "state").mkdir(parents=True)
        self.text = S.CAP_RUNNER % "\n\n\n".join(map(S.own_text, ("last_read", "file_turn")))

    def go(self, read, data=b"in", cap=20, limit=20, turn=False, argv=None, **kw):
        """(exit code, output) of the lines for this stand-in read (an sh script), and how long they took."""
        self.prog.write_text("#!/bin/sh\n" + read)
        self.prog.chmod(0o755)
        t = time.monotonic()
        r = subprocess.run([sys.executable, "-I", "-c", self.text, str(cap), str(limit), SID if turn else "", "",
                            *(argv or [str(self.prog)])], input=data, capture_output=True, timeout=60,
                           env=dict(os.environ, PITBOARD_HOME=str(self.home), T=str(self.tmp)), **kw)
        assert r.stderr == b"", r.stderr.decode()
        return (r.returncode, r.stdout), time.monotonic() - t


@pytest.fixture
def lines(tmp_path):
    return Lines(tmp_path)


def gone(pids, wait=20):
    """No process of these ids is there any more, not even one that ended and that nobody has collected."""
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if not any(os.path.exists(f"/proc/{p}") if os.path.isdir("/proc/self") else folder._lives(p) for p in pids):
            return True
        time.sleep(0.05)
    return False


@pytest.mark.parametrize("turn", [False, True], ids=["no turn", "with the turn"])
def test_G10_5_P351_the_read_gets_its_input_its_output_and_no_other_open_file(lines, turn):
    """A read that held the wrapper's output would hold the line past the cap; one that held the turn, or a program it
    leaves behind, would keep the next redraw from its own. Files the wrapper was itself started with, a high number
    among them, reach neither the read nor the process that watches it."""
    show = lines.tmp / "show.py"
    show.write_text("import os\n"
                    "def held(d):\n"
                    "    out = {}\n"
                    "    for n in os.listdir(d):\n"
                    "        try:\n"
                    "            os.fstat(int(n)) if d == '/dev/fd' else None\n"
                    "            out[int(n)] = os.readlink(f'{d}/{n}') if d != '/dev/fd' else ''\n"
                    "        except OSError:\n"
                    "            pass\n"
                    "    return out\n"
                    "proc = os.path.isdir('/proc/self/fd')\n"
                    "print(repr((held('/proc/self/fd' if proc else '/dev/fd'),\n"
                    "            held(f'/proc/{os.getppid()}/fd') if proc else {})))\n")
    mark = os.open(lines.tmp / "a file of the shell's", os.O_RDWR | os.O_CREAT)
    try:
        os.dup2(mark, 200)                                   # under the 256 open files macOS allows
        (code, out), _ = lines.go(f'exec "{sys.executable}" -I "$T/show.py"\n', turn=turn, pass_fds=(mark, 200))
    finally:
        os.close(mark)
        os.close(200)
    assert code == 0, out
    read, watcher = eval(out)
    assert sorted(read) == [0, 1, 2], f"the read holds more than its input, its output and nothing: {read}"
    if watcher:                                              # Linux says what each one is
        assert read[0].startswith("pipe:") and read[1].startswith("pipe:") and read[2] == os.devnull, read
        assert read[1] not in [v for k, v in watcher.items() if k < 3], (read, watcher)
        assert not [v for v in watcher.values() if "shell's" in v], f"the watching process holds: {watcher}"
        assert [v for v in watcher.values() if v.endswith("status-turn.json")] == (
            [str(lines.home / "state" / "status-turn.json")] if turn else []), watcher


def test_G10_5_P351_a_read_that_closes_its_output_and_goes_on_is_waited_for(lines):
    assert lines.go('printf "3 asks"; exec >&-; sleep 0.3; exit 5')[0] == (5, b"3 asks")
    got, _ = lines.go('printf "3 asks"; exec >&-; wc -c >"$T/n"; exit 0', data=b"x" * MANY)
    assert got == (0, b"3 asks") and int((lines.tmp / "n").read_text()) == MANY       # its input still comes, all of it


def test_G10_5_P351_more_than_a_pipe_holds_goes_in_and_comes_out_whole(lines):
    data = bytes(range(256)) * (MANY // 256)
    assert lines.go("exec cat", data=data)[0] == (0, data)
    assert lines.go("sleep 0.3; exec cat", data=data)[0] == (0, data)
    read = 'dd bs=5000 count=1 of="$T/some" 2>/dev/null; head -c 300000 /dev/zero; cat >"$T/rest"'
    (code, out), _ = lines.go(read, data=data)
    assert (code, out) == (0, b"\0" * 300000)       # it takes a little, says much, and only then takes the rest
    assert (lines.tmp / "some").read_bytes() + (lines.tmp / "rest").read_bytes() == data


def test_G10_5_P351_a_read_that_never_takes_its_input_is_no_fault(lines):
    assert lines.go('printf "3 asks"', data=b"x" * MANY)[0] == (0, b"3 asks")
    assert lines.go('sleep 0.3; printf "3 asks"', data=b"x" * MANY)[0] == (0, b"3 asks")
    assert lines.go('printf "3 asks"', data=b"")[0] == (0, b"3 asks")


def test_G10_5_P351_a_read_ended_by_a_signal_or_not_there_never_ends_0(lines):
    """A broken pipe ends the read as it does in a shell: Python itself ignores that signal, and the read must not."""
    assert lines.go('printf "3 asks"; kill -9 $$')[0] == (137, b"3 asks")
    assert lines.go("kill -PIPE $$; printf alive")[0] == (141, b"")
    assert lines.go("exit 7")[0] == (7, b"")
    assert lines.go("", argv=[str(lines.tmp / "no such program")])[0] == (127, b"")
    (lines.tmp / "not a program").write_text("x")
    assert lines.go("", argv=[str(lines.tmp / "not a program")])[0] == (127, b"")


@pytest.mark.parametrize("turn, limit", [(False, 20), (True, 3)], ids=["at the cap", "at the limit, with the turn"])
def test_G10_5_P351_nothing_is_left_after_a_read_is_ended(lines, turn, limit):
    """Neither the read, nor a program it started, nor the process that watched it; and the wrapper waited for none."""
    read = 'sleep 300 & echo $! $$ $PPID >"$T/pids.tmp"; mv "$T/pids.tmp" "$T/pids"; wait'
    for _ in range(5):              # on a busy machine a read can be ended before its first line: then once more
        got, took = lines.go(read, cap=1, limit=limit, turn=turn)
        assert got == (124, b"") and took < 15, (got, took)
        end = time.monotonic() + 10
        while not (lines.tmp / "pids").exists() and time.monotonic() < end:
            time.sleep(0.05)
        if (lines.tmp / "pids").exists():
            break
    pids = [int(x) for x in (lines.tmp / "pids").read_text().split()]
    assert len(pids) == 3 and gone(pids), f"still there: {[p for p in pids if not gone([p], 0.2)]} of {pids}"


# ------------------------------------------------------------------ the two files a power cut may leave cut short
def cut_forms(whole):
    """What a file whose bytes had not all reached the disk can hold: a start of it, or that start and zero bytes."""
    for n in range(len(whole)):
        yield whole[:n]
        yield whole[:n] + b"\0" * (len(whole) - n)


def test_G10_5_P351_a_kept_file_cut_short_is_never_shown_and_pit_board_is_run(world):  # noqa: F811
    add()
    data = P54.fixture("name-1.json")
    P54.settle(world, data)
    f = P54.segfile(world)
    whole, at = f.read_bytes(), f.stat().st_mtime_ns
    lines_ = whole.split(b"\n")
    assert b"1 ask" in lines_[2]
    lines_[2] = b"9 asks"                                    # a count that is not so, to be known when it is shown
    lie = b"\n".join(lines_)

    def plant(b):
        f.write_bytes(b)
        os.utime(f, ns=(at, at))
    plant(lie)
    assert b"9 asks" in redraw(world, data)[0]               # whole, it is trusted: the test would see it
    name = lines_[1].decode()
    assert W.kept_segment(str(world["pb"]), SID, name, plain=False) == "9 asks"
    for b in cut_forms(lie):
        plant(b)
        assert W.kept_segment(str(world["pb"]), SID, name, plain=False) is None, b
    second = lie.index(b"9 asks") + len(b"9 asks\n")
    for b in (b"", b"\0" * len(lie), lie[:second], lie[:second] + b"\0" * (len(lie) - second), lie[:-1],
              lie[:-1] + b"\0"):
        plant(b)
        out, starts = redraw(world, data)
        assert b"9 asks" not in out and "python3" in starts, (b, out, starts)
        P54.read_ended(world)


def test_G10_5_P351_a_kept_file_from_before_the_last_change_is_never_shown(world):  # noqa: F811
    """The new file's name had not reached the disk, so the one before it is there again, whole, with its own time. The
    lane's log is newer than it, and that check makes the wrapper run Pit Board."""
    add()
    data = P54.fixture("name-1.json")
    P54.settle(world, data)
    f = P54.segfile(world)
    old, at = f.read_bytes(), f.stat().st_mtime_ns
    add("And this?")
    P54.settle(world, data)
    f.write_bytes(old)
    os.utime(f, ns=(at, at))
    out, starts = redraw(world, data)
    assert b"1 ask" not in out and "python3" in starts, (out, starts)
    P54.read_ended(world)


def test_G10_5_P351_a_last_count_cut_short_is_none(tmp_path):
    (tmp_path / "state").mkdir()
    f, now = tmp_path / "state" / f"{SID}-last.seg", int(time.time())
    whole = (f"pitboard-seg 1 0.1.8 0 {now - 5} 0 0 {now - 50} {now + 50}\n"
             "API\n9 asks, read 4:12 PM ET\n9 asks, read then\n")
    f.write_bytes(whole.encode())
    assert W.last_read(str(tmp_path), SID, b"API", plain=False) == b"9 asks, read 4:12 PM ET"
    for b in cut_forms(whole.encode()):
        f.write_bytes(b)
        assert W.last_read(str(tmp_path), SID, b"API", plain=False) is None, b
