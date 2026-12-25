"""P62 (G10.5): a status line run can be cut at any point, and nothing it leaves is read or needs a person.

Seen 2026-11-24 in a real Claude Code: a status line run still going when the next update comes is cancelled by
SIGTERM. Every file `pitboard status` writes is written under `<name>.<pid>.tmp` and renamed, so a run cut between
the write and the rename leaves that temporary file; nothing read it, and nothing cleared it but uninstall. Here a
real run is ended by SIGTERM at each of its five writes: the next run reads a whole file or none and shows the right
segment, and once a leftover is older than a minute a later run takes it away.
"""
import io
import json
import os
import signal
import subprocess
import sys
import time

import pytest

from conftest import make_link
from pitboard import cli, lane as L, store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SID = "00000000-0000-4000-8000-000000000062"
KEY = "api-server"
ENDED = signal.SIGTERM if os.name == "nt" else -signal.SIGTERM   # how a process ended by os.kill(its id, SIGTERM) reads
CHILD = """
import io, os, signal, sys
target, real = sys.argv[1], os.replace
def replace(src, dst, *a, **k):
    if target and os.path.basename(os.fspath(dst)) == target:
        os.kill(os.getpid(), signal.SIGTERM)             # as Claude Code cancels a run that is still going
        signal.pause()
    return real(src, dst, *a, **k)
os.replace = replace
from pitboard import cli
cli.sys.stdin = io.StringIO(sys.argv[2])
sys.exit(cli.main(["status"]))
"""


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("NO_COLOR", "1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "COLUMNS", "PITBOARD_LAUNCH_NS",
              "PITBOARD_WRAPPER_SID", "PITBOARD_WRAPPER_NAME"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    assert L.resolve(SID, "API Server")["lane"] == KEY
    assert cli.main(["add", "--lane", KEY, "--title", "Merge now?", "--suggested", "yes"], stdout=io.StringIO(),
                    stderr=io.StringIO()) == 0
    return tmp_path / "pb"


def status(name, cut_at=""):
    """One run of `pitboard status` as the wrapper starts it, in a process of its own; ended by SIGTERM just before
    the rename onto the file named `cut_at`. Returns (exit code, what it printed, its process id)."""
    env = dict(os.environ, PYTHONPATH=ROOT, PYTHONDONTWRITEBYTECODE="1", PITBOARD_LAUNCH_NS=str(time.time_ns()),
               PITBOARD_WRAPPER_SID=SID, PITBOARD_WRAPPER_NAME=json.dumps(name)[1:-1])
    data = json.dumps({"session_id": SID, "session_name": name, "cwd": "/home/user/project"})
    p = subprocess.Popen([sys.executable, "-c", CHILD, cut_at, data], env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate(timeout=60)
    assert err == "", err
    return p.returncode, out, p.pid


def whole_or_none(path):
    """None when the file is not there; else it is read whole (JSON, or a kept segment by its first line)."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if str(path).endswith(".seg"):
        assert text.startswith(cli.SEG_MARK + " ") and text.endswith("\n"), text
        return text
    return json.loads(text)


def test_G10_5_P62_a_status_run_cut_at_any_write_leaves_nothing_that_is_read_and_its_leftover_goes(pb):
    state = pb / "state"
    files = {"lanes.json": pb / "lanes.json", "statusline-seen.json": state / "statusline-seen.json",
             f"{KEY}.json": state / f"{KEY}.json", f"{SID}.seg": state / f"{SID}.seg",
             f"{SID}-last.seg": state / f"{SID}-last.seg"}                       # P351: the last count, with its time
    leftovers, faults = [], []
    for target in files:                                   # the five writes of a status run, in its own order
        if target in (f"{KEY}.json", "statusline-seen.json"):
            os.unlink(files[target])                       # written when it is not there (the minute's note; the cache)
        name = {"lanes.json": "Renamed", "statusline-seen.json": "Renamed Twice"}.get(
            target, L.read_map()[SID]["lane_name"])        # a new name: the lane map and the minute's note are written
        code, out, pid = status(name, cut_at=target)
        left = f"{files[target]}.{pid}.tmp"
        if code != ENDED or out != "" or not os.path.exists(left):
            faults.append(f"cut at {target}: exit {code}, printed {out!r}, leftover there: {os.path.exists(left)}")
            continue
        leftovers.append(left)
        for f in files.values():                           # every file is whole, or not there
            whole_or_none(f)
        code, out, _ = status(name)                        # the next run: the right segment, from whole files
        if code != 0 or "1 ask" not in out:
            faults.append(f"the run after the cut at {target}: exit {code}, {out!r}")
        if not os.path.exists(left):
            faults.append(f"the run after the cut at {target} removed a leftover younger than a minute")
    assert not faults, "\n".join(faults)
    written = [whole_or_none(f) is not None for f in files.values()]      # the later runs wrote them whole; the
    assert written == [True, False, True, True, True], written                  # minute's note has no rename left to note
    assert L.read_map()[SID]["lane_name"] == "Renamed Twice"

    old = time.time() - 120
    # 9999424x: above every system's process numbers, so no process of the test writes a file of that name
    stays = {"young": state / f"{KEY}.json.99994242.tmp", "not our name": state / "My Notes.99994242.tmp",
             "no process id": state / f"{KEY}.json.tmp", "a folder": state / f"{SID}.seg.99994243.tmp",
             "in another folder": pb / "lanes" / f"{KEY}.jsonl.99994242.tmp"}
    for what, p in stays.items():
        if what == "a folder":
            p.mkdir()
        else:
            p.write_text("x")
        if what != "young":
            os.utime(p, (old, old))
    ours_in_home = pb / "lanes.json.99994245.tmp"
    ours_in_home.write_text("cut short")
    for p in leftovers + [str(ours_in_home)]:
        os.utime(p, (old, old))
    code, out, _ = status("Renamed Twice")
    assert code == 0 and "1 ask" in out
    assert [p for p in leftovers + [str(ours_in_home)] if os.path.exists(p)] == []          # older than a minute: gone
    assert [what for what, p in stays.items() if not os.path.lexists(p)] == []
    assert [whole_or_none(f) is not None for f in files.values()] == written
    assert store.TMP_LEFT_SECONDS == 60


@pytest.mark.skipif(os.name == "nt", reason="Python's os.utime sets no link's own time on Windows, so no link can be "
                                            "made older than a minute there")
def test_G10_5_P62_a_link_under_a_writes_own_name_is_never_taken_away(pb):
    old, outside = time.time() - 120, pb.parent / "outside.txt"
    outside.write_text("the person's")
    link, file = pb / "state" / f"{KEY}.json.99994244.tmp", pb / "state" / f"{KEY}.json.99994245.tmp"
    make_link(outside, link)
    file.write_text("cut short")
    for p in (link, file, outside):
        os.utime(p, (old, old), follow_symlinks=False)
    code, out, _ = status("Renamed")
    assert code == 0 and "1 ask" in out
    assert not file.exists() and link.is_symlink() and outside.read_text() == "the person's"
