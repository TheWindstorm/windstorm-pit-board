"""P251 and P335 (G18.3), with P306 (c) and P20: an uninstall left unfinished ends "Pit Board is not yet off this
computer", the home it kept named, then one numbered block, printed last, that holds every step that finishes it,
each step said once and counted.

Seen 2026-12-19 on a stock Linux guest with real Claude Code 2.1.352 (P72's two roads) and on three fresh standard
Windows accounts: where a home of Pit Board's was kept because a step before it was not finished (Claude Code's own
uninstall failed, claude was not on the PATH, a lane was busy), the run ended on census lines. It never said "not yet
off"; the step to finish was said twice or lived inside a reason; there was no numbered block for the person.
The roads: R1 Claude Code's own uninstall failed (claude on the PATH); R2 claude not on the PATH, found at an install
place, the plan and --apply; R3 a lane busy (exit 7); R4 the loop's other reasons for keeping a home (a line above
could not be read; a status line setting still runs the wrapper). P336: R3 on Windows, where uninstall read no lane
lock.
"""
import errno
import json
import os
import re
import subprocess
import sys

import pytest

from claude_list import CLAUDE, found_only
from conftest import NO_CLAUDE_PATH, claude_code_shell, with_python
from pitboard import leave as L
from test_g18_3_uninstall import _hold, registry, row_off, run, world  # noqa: F401 - world is the fixture

NAME = "windstorm-pit-board@thewindstorm"
OWN_LINE = f"claude plugin uninstall {NAME} --scope user"
PASTE = re.compile(r"Give the person the (?:(\d+) )?numbered lines? below whole, word for word, numbers included:")
ITEM = re.compile(r"tell the person (\d+) of (\d+): ")
USER_ROW = [{"scope": "user", "version": "0.1.6", "installPath": "/x"}]


def flat(t):
    return " ".join(t.split())


def split(out):
    """(above, items): the lines above the numbered block, and the block's items, each its lines joined."""
    lines = out.rstrip("\n").splitlines()
    at = [i for i, ln in enumerate(lines) if PASTE.fullmatch(ln.strip())]
    assert at, "no numbered block:\n" + out
    above, block = lines[:at[-1]], lines[at[-1] + 1:]
    items = []
    for ln in block:
        if ITEM.match(ln):
            items.append([ln])
        else:
            assert items, "a line before the block's first item:\n" + out
            items[-1].append(ln)
    assert items and int(PASTE.fullmatch(lines[at[-1]].strip()).group(1) or 1) == len(items), out
    assert [int(ITEM.match(it[0]).group(1)) for it in items] == list(range(1, len(items) + 1)), out
    return above, ["\n".join(it) for it in items]


def not_yet_off(out, steps, home):
    """P306 (c) on every road: never off; the last plain line above the block says not yet off, with the count of the
    steps below, and the home kept is named there."""
    above, items = split(out)
    said = flat("\n".join(above))
    assert "Pit Board is off this computer" not in flat(out), out
    assert "own files are removed" not in flat(out), out
    lead = L.NOT_YET_OFF[1] if steps == 1 else L.NOT_YET_OFF_MANY
    tail = flat("\n".join(above[-3:]))
    assert lead.strip() in tail, out
    assert L._short(str(home)) in tail, out
    assert len(items) == steps, out
    return said, items


def _sh(line, home, tmp_path, path):
    return subprocess.run([claude_code_shell("/bin/sh"), "-c", line.strip()], capture_output=True, text=True,
                          timeout=60, cwd=str(home), env=with_python({"HOME": str(home), "PATH": path}))


# ---------------------------------------------------------------- R1: Claude Code's own uninstall failed

def test_G18_3_P251_claude_codes_uninstall_failed_ends_not_yet_off_with_its_two_steps_counted(world, tmp_path):
    """R1 (P72's road (a), seen 2026-12-19): step 1 is Claude Code's own line, step 2 Pit Board's uninstall again,
    each its own counted step, printed once; the census row that keeps the plugin points at the block. Taken in
    turn, the two steps finish the leave."""
    home, pb, st = world
    registry(home, USER_ROW)
    code, out, _ = run("--apply", fail=True)
    assert code == L.INCOMPLETE and (pb / "bin" / "pitboard").exists(), out
    said, items = not_yet_off(out, 2, pb)
    assert OWN_LINE in items[0].splitlines()[-1], items                              # the line, on its own
    assert "uninstall --apply" in items[1] and OWN_LINE not in items[1], items
    assert out.count(OWN_LINE) == 1, out                                             # said once, in the block
    row = [ln for ln in out.splitlines() if ln.startswith(f"  kept: plugin {NAME} (user scope)")]
    assert row and "numbered block below" in row[-1] and "run yourself" not in row[-1], out
    assert out.rstrip().splitlines()[-1] == items[1].splitlines()[-1], out           # the last thing printed
    row_off(["claude", "plugin", "uninstall", NAME, "--scope", "user"])              # step 1, as Claude Code does it
    if os.name == "nt":
        code2, out2, _ = run("--apply")                                              # step 2 (each shell's form: W1)
        assert code2 == 0, out2
    else:
        r = _sh(items[1].splitlines()[-1], home, tmp_path, NO_CLAUDE_PATH)           # step 2, typed as printed
        assert r.returncode == 0, r.stdout + r.stderr
    assert not (pb / "bin" / "pitboard").exists() and (pb / "lanes" / "api.jsonl").exists()


# ---------------------------------------------------------------- R2: claude not on the PATH, at an install place

def _at_a_place(home, monkeypatch):
    exe = home / ".local" / "bin" / CLAUDE
    exe.parent.mkdir(parents=True)
    exe.write_text("#!/bin/sh\nexit 0\n")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    return exe


@pytest.mark.parametrize("apply", [True, False], ids=["--apply", "the plan"])
def test_G18_3_P236_with_claude_off_the_path_the_line_by_its_place_is_the_blocks_one_step_and_the_last_line(
        world, monkeypatch, apply):
    """R2 (P236, P247, seen on three Windows accounts 2026-12-19): --apply says not yet off and hands the --claude line
    as the block's one step, its last line; the plan keeps "Nothing changed." above the same block and never says
    not yet off (P286: a plan changes nothing). One step in two shells on Windows is one step."""
    home, pb, st = world
    registry(home, USER_ROW)
    _at_a_place(home, monkeypatch)
    code, out, _ = run(*(["--apply"] if apply else []))
    assert code == L.INCOMPLETE, out
    if apply:
        said, items = not_yet_off(out, 1, pb)
    else:
        above, items = split(out)
        said = flat("\n".join(above))
        assert "Nothing changed." in said and "not yet off" not in flat(out), out
        assert len(items) == 1, out
    handed = [ln for ln in out.splitlines() if "uninstall --apply --claude" in ln]
    assert len(handed) == (2 if os.name == "nt" else 1), out                         # said once (each shell's form)
    assert out.rstrip().splitlines()[-1] == handed[-1] and handed[-1] in items[0], out
    assert "This one line takes both off" not in said, out                           # its words are in the block


# ---------------------------------------------------------------- R5: Claude Code's step, with no home of Pit Board's

@pytest.fixture
def bare(tmp_path, monkeypatch):
    """P235's own world (its Windows test red on CI's Windows legs 2026-12-19 at 8b751e4): Claude Code's entry for
    the plugin, and no home of Pit Board's on the account, so no home is kept and only Claude Code's step is left."""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    registry(home, USER_ROW)
    return home


@pytest.mark.parametrize("road", ["claude off the PATH, --apply", "claude off the PATH, the plan",
                                  "Claude Code's own uninstall failed"])
def test_G18_3_P251_with_no_home_of_pit_boards_claude_codes_step_is_the_blocks_one_step_and_the_last_line(
        bare, tmp_path, monkeypatch, road):
    """P251 and P20 where no home of Pit Board's is kept (none on the account): the census row that keeps Claude
    Code's entry points at the numbered block, so the block is there, printed last, its one step Claude Code's own
    (the line by its place, P236; or Claude Code's own line, R1), said once; --apply says not yet off and names no
    files of Pit Board's as kept; the plan keeps "Nothing changed." above the block and never says not yet off."""
    home = bare
    apply = road != "claude off the PATH, the plan"
    if road.startswith("claude off the PATH"):
        _at_a_place(home, monkeypatch)
        code, out, _ = run(*(["--apply"] if apply else []))
        handed = [ln for ln in out.splitlines() if "--claude" in ln and "uninstall --apply" in ln]
        assert len(handed) == (2 if os.name == "nt" else 1), out                     # said once (each shell's form)
    else:
        monkeypatch.setenv("PATH", found_only(tmp_path) + os.pathsep + NO_CLAUDE_PATH)
        code, out, _ = run("--apply", fail=True)
        handed = [ln for ln in out.splitlines() if ln.strip() == OWN_LINE]
        assert len(handed) == 1, out                                                 # said once, in the block
    assert code == L.INCOMPLETE, out
    above, items = split(out)
    assert len(items) == 1 and handed[-1] in items[0], out
    assert out.rstrip().splitlines()[-1] == handed[-1], out                          # the last thing printed
    row = [ln for ln in above if ln.startswith(f"  kept: plugin {NAME} (user scope)")]
    assert row and "numbered block below" in row[-1], out
    said = flat("\n".join(above))
    assert "Pit Board is off this computer" not in flat(out) and "Its files stay" not in flat(out), out
    if apply:
        assert "not yet off this computer" in flat("\n".join(above[-3:])), out
    else:
        assert "Nothing changed." in said and "not yet off" not in flat(out), out


# ---------------------------------------------------------------- R3: a lane busy (exit 7)

def test_G18_3_P335_a_lane_busy_ends_not_yet_off_with_the_wait_in_the_block(world, monkeypatch, tmp_path):
    """R3 (P72's road (b), seen 2026-12-19): exit 7 with the home whole; not yet off, the home named, and one step in
    the block: the wait's own words (P70) and the home's uninstall again, its last line; with the lane let go, that
    line typed as printed finishes the leave."""
    home, pb, st = world
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    fd = _hold(pb / "lanes" / "api.lock")
    try:
        code, out, _ = run("--apply")
    finally:
        os.close(fd)
    assert code == L.BUSY and (pb / "bin" / "pitboard").exists(), out
    said, items = not_yet_off(out, 1, pb)
    block = flat(items[0])
    assert "lane api" in block and "in a moment" in block and "changes nothing" in block, items
    last = out.rstrip().splitlines()[-1]
    assert last == items[0].splitlines()[-1] and "uninstall --apply" in last, out
    if os.name != "nt":
        r = _sh(last, home, tmp_path, NO_CLAUDE_PATH)
        assert r.returncode == 0, r.stdout + r.stderr
        assert not (pb / "bin" / "pitboard").exists() and (pb / "lanes" / "api.jsonl").exists()


_WRITER = """import sys
from pitboard.store import LaneLock
with LaneLock("api", timeout=10, path=sys.argv[1]):
    print("held", flush=True)
    sys.stdin.readline()
"""


def _held_by_a_writer(path):
    """A second process holds the lane's lock as Pit Board's own writer takes it (store.LaneLock: msvcrt.locking on
    one byte on Windows, flock elsewhere), until a line comes on its stdin."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(L.__file__)))
    p = subprocess.Popen([sys.executable, "-c", _WRITER, str(path)], cwd=root, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "held"
    except BaseException:
        p.kill()
        p.wait(timeout=30)
        raise
    return p


def _let_go(p):
    try:
        p.communicate("\n", timeout=30)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=30)
    assert p.returncode == 0


def test_G18_3_P336_on_windows_a_lane_busy_ends_not_yet_off_with_the_wait_in_the_block(world, monkeypatch):
    """P336 (read in the code 2026-12-19): on Windows uninstall --apply read no lane lock, so it never waited for a
    session writing to a lane. With the lane's lock held past the wait by another process, as Pit Board's writer
    holds it, the run ends 7 with the home and the lane's asks whole: not yet off, the home named, one step in the
    block, the wait's own words (P70) and the home's uninstall again, last. With the lane let go, uninstall --apply
    again ends 0 and Pit Board's files are gone. It runs on every system; only Windows was without the read."""
    home, pb, st = world
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    asks = (pb / "lanes" / "api.jsonl").read_bytes()
    writer = _held_by_a_writer(pb / "lanes" / "api.lock")
    try:
        code, out, _ = run("--apply")
    finally:
        _let_go(writer)
    assert code == L.BUSY and (pb / "bin" / "pitboard").exists(), out
    assert (pb / "lanes" / "api.jsonl").read_bytes() == asks, out
    said, items = not_yet_off(out, 1, pb)
    block = flat(items[0])
    assert "lane api" in block and "in a moment" in block and "changes nothing" in block, items
    last = out.rstrip().splitlines()[-1]
    assert last == items[0].splitlines()[-1] and "uninstall --apply" in last, out
    code, out, _ = run("--apply")
    assert code == 0 and not (pb / "bin" / "pitboard").exists(), out


class _OneByte:
    """A stand-in for msvcrt where `held` is the lock file whose byte another process holds, and `err` what the try
    says of it; every call is kept as (the position, the mode, the length)."""
    LK_NBLCK, LK_UNLCK = 2, 0

    def __init__(self, held=None, err=errno.EACCES):
        self.held, self.err, self.calls = held, err, []

    def locking(self, fd, mode, n):
        self.calls.append((os.lseek(fd, 0, os.SEEK_CUR), mode, n))
        if mode == self.LK_NBLCK and self.held and os.path.samestat(os.fstat(fd), os.stat(self.held)):
            raise OSError(self.err, os.strerror(self.err))


def test_G18_3_P336_the_windows_read_of_a_lane_lock_answers_held_free_or_unread(world, monkeypatch):
    """P336 and P23, the read itself on every system, with Windows' lock call stood in: each lock file's byte 0 is
    tried without a wait and let go at once (free: None); a byte held past the wait names its lane; any other
    answer of the try is Unread, never "none held"; and with no lock call at all the read is Unread too."""
    home, pb, st = world
    lock = pb / "lanes" / "api.lock"
    monkeypatch.setattr(L, "LOCK_WAIT_SECONDS", 0.3)
    monkeypatch.setattr(L, "fcntl", None)
    free = _OneByte()
    monkeypatch.setattr(L, "msvcrt", free, raising=False)
    assert L.lock_holder(str(pb)) is None
    files = [p for p in (pb / "lanes.json.lock", lock) if p.exists()]
    assert free.calls == [(0, 2, 1), (0, 0, 1)] * len(files), free.calls
    plan = _OneByte(held=lock)
    monkeypatch.setattr(L, "msvcrt", plan)
    assert L.lock_holder(str(pb), wait=False) is None and plan.calls == []
    monkeypatch.setattr(L, "msvcrt", _OneByte(held=lock))
    assert L.lock_holder(str(pb)) == "api"
    monkeypatch.setattr(L, "msvcrt", _OneByte(held=lock, err=errno.EINVAL))
    with pytest.raises(L.Unread, match=re.escape(f"{lock} could not be read (OSError)")):
        L.lock_holder(str(pb))
    monkeypatch.setattr(L, "msvcrt", None)
    with pytest.raises(L.Unread, match="could not be read on this system"):
        L.lock_holder(str(pb))


# ---------------------------------------------------------------- R4: the loop's other reasons for keeping a home

def _claude_failed(world, monkeypatch):
    home, pb, st = world
    registry(home, USER_ROW)                                                         # P72's road (a), a stop in
    return {"fail": True}                                                            # Claude Code's step


def _unread_list(world, monkeypatch):
    home, pb, st = world
    p = registry(home, USER_ROW)
    p.write_text("{ not json")                                                       # a made state: the list unread
    return {}


def _wrapper_still_runs(world, monkeypatch):
    home, pb, st = world
    raw = json.loads(st.read_text())                                                 # P70's world: a change the
    raw["statusLine"]["command"] += " --mine"                                        # person makes first
    st.write_text(json.dumps(raw))
    return {}


@pytest.mark.parametrize("road", [_claude_failed, _unread_list, _wrapper_still_runs],
                         ids=["a stop in Claude Code's step", "Claude Code's list unread",
                              "a setting still runs the wrapper"])
def test_G18_3_P306_every_road_that_keeps_a_home_ends_not_yet_off_with_the_block_last(world, monkeypatch, road):
    """P306 (c) on the roads its own test did not take (a stop in Claude Code's step, seen 2026-12-19) and R4:
    whatever keeps a home, the run never ends on census lines: not yet off, the home named, the block last."""
    home, pb, st = world
    kw = road(world, monkeypatch)
    code, out, _ = run("--apply", **kw)
    assert code == L.INCOMPLETE and (pb / "bin" / "pitboard").exists(), out
    above, items = split(out)
    tail = flat("\n".join(above[-3:]))
    assert "Pit Board is off this computer" not in flat(out), out
    assert "not yet off this computer" in tail and L._short(str(pb)) in tail, out
    assert out.rstrip().splitlines()[-1] == items[-1].splitlines()[-1], out
