"""P66 (G10.5), the third layer: where Pit Board cannot start at all, the status line says so, never nothing.

Seen 2026-11-25 and again 2026-11-26 in made homes: with a PATH that holds no python3 and no python, inside the kept
segment's minute the segment still showed; after it, only the person's own line: an open ask gone from the status
line and nothing said. The wrapper itself needs only sh, cat and date. It now prints one short line in the segment's
place when it has to run Pit Board and finds no python3 on its PATH (its own cap runs on python3), and the kept
segment, while that is still true, as before.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import time

import pytest

import capped
from claude_list import listed_for_the_account
from conftest import SH_WRAPPER_ONLY
from pitboard import __version__, cli, lane as L

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(ROOT, "tests", "fixtures", "statusline")
SID = "491fc210-0721-4fac-a44f-4ddaab42d465"            # the captured session's own id
LINE = b"Pit Board could not start: no python3 on the PATH of the status line"
TOOLS = ("cat", "date", "dirname", "python3", "python", "sh", "printf", "echo")   # dirname: the launcher's own line
SHELLS = [s for s in (["dash"], ["bash"], ["bash", "--posix"]) if shutil.which(s[0])]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue(), err.getvalue()


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    """A home set up with the wrapper; `own` is the person's status line command from before setup, or None."""
    if sys.platform == "win32":                   # on Windows the line that says it is statusline.cmd's (P217)
        pytest.skip(SH_WRAPPER_ONLY + "; with no Python at a redraw on Windows, statusline.cmd says so: "
                    "test_G10_5_P217_on_windows_with_no_python_at_a_redraw_the_status_line_says_so_in_every_shell")
    own = getattr(request, "param", None)
    home, pb = tmp_path / "home", tmp_path / "pb"
    (home / ".claude").mkdir(parents=True)
    if own:
        (home / ".claude" / "settings.json").write_text(json.dumps({"statusLine": {"type": "command", "command": own}}))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PITBOARD_HOME", str(pb))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "NO_COLOR", "PITBOARD_LAUNCH_NS", "PITBOARD_WRAPPER_SID",
              "PITBOARD_WRAPPER_NAME"):
        monkeypatch.delenv(k, raising=False)
    old = os.umask(0)
    os.umask(old | 0o022)
    listed_for_the_account(home / ".claude")          # P63 (c): Pit Board installed, as on the README's road
    assert run("setup", "--minimal", "--apply")[0] == 0
    v = home / ".claude" / "plugins" / "cache" / "thewindstorm" / "windstorm-pit-board" / __version__
    shutil.copytree(os.path.join(ROOT, "pitboard"), v / "pitboard", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(os.path.join(ROOT, "bin"), v / "bin")
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text(json.dumps(
        {"version": 2, "plugins": {"windstorm-pit-board@thewindstorm": [
            {"scope": "user", "installPath": str(v), "version": __version__}]}}))
    L.resolve(SID, "API Server")
    assert run("add", "--lane", "api-server", "--title", "Go?", "--suggested", "yes")[0] == 0
    paths, log = {}, tmp_path / "starts.log"
    for kind, left_out in (("whole", ()), ("no python", ("python3", "python")), ("python only", ("python3",))):
        d = tmp_path / ("path-" + kind.replace(" ", "-"))
        d.mkdir()
        for name in TOOLS:
            real = shutil.which("python3" if name == "python" else name)
            if real and name not in left_out:
                (d / name).write_text(f'#!/bin/sh\necho {name} >> "{log}"\nexec "{real}" "$@"\n')
                os.chmod(d / name, 0o755)
        paths[kind] = str(d)
    yield {"home": home, "pb": pb, "paths": paths, "log": log}
    os.umask(old)


def _clock():
    return {k: os.environ[k] for k in ("LD_PRELOAD", "SHIFT_SECONDS") if k in os.environ}


def redraw(w, path="whole", shell=("sh",)):
    """One redraw as Claude Code makes it. Returns (bytes printed, the programs started, in order)."""
    if w["log"].exists():
        w["log"].unlink()
    with open(os.path.join(FIX, "name-1.json"), "rb") as f:
        data = f.read()
    sh = [shutil.which(shell[0]) or "/bin/sh", *shell[1:]]
    r = subprocess.run([*sh, str(w["pb"] / "statusline.sh")], input=data, capture_output=True, timeout=30,
                       env={"HOME": str(w["home"]), "PATH": w["paths"][path], "NO_COLOR": "1", **_clock()})
    return r.stdout, (w["log"].read_text().split() if w["log"].exists() else [])


def kept(w):
    """Redraw with the whole PATH until the segment is kept and shown with no Python; returns its bytes."""
    times = []
    for i in range(6):
        t = time.monotonic()
        out, starts = redraw(w)
        if "python3" not in starts and "python" not in starts:
            return out
        times.append(time.monotonic() - t)
        if i:
            time.sleep(1.02 - time.time() % 1)
    raise AssertionError(f"never quiet: {starts}; {capped.cut_or_not(times)}")


def past_its_time(w):
    f = w["pb"] / "state" / (SID + ".seg")
    lines = f.read_bytes().split(b"\n")
    head = lines[0].split(b" ")
    head[3] = str(int(time.time()) - 1).encode()
    f.write_bytes(b"\n".join([b" ".join(head)] + lines[1:]))


@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_5_P66_after_the_kept_segments_time_no_python_is_said_never_nothing(world, shell):
    seg = kept(world)
    assert b"1 ask" in seg
    faults = []
    out, starts = redraw(world, "no python", shell)
    if out != seg or [s for s in starts if s.startswith("python")]:
        faults.append(f"inside the kept segment's time: {out!r}, started {starts}")
    past_its_time(world)
    out, starts = redraw(world, "no python", shell)
    if out != LINE:
        faults.append(f"after it, no python3 and no python: {out!r}")
    out, starts = redraw(world, "python only", shell)
    if out != LINE:
        faults.append(f"after it, python and no python3: {out!r}")
    times = []

    def back():
        t = time.monotonic()
        got = redraw(world, "whole", shell)
        times.append(time.monotonic() - t)
        return got
    try:                                                          # P142: a run the cap cut is made again, timed
        out, starts = capped.again_while_cut(back, lambda got: got[0] == seg)
    except AssertionError as e:
        faults.append(f"python3 back: {e}")
    else:
        if out != seg or "python3" not in starts:
            faults.append(f"python3 back: {out!r}, started {starts}; {capped.cut_or_not(times)}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_5_P66_a_session_with_no_kept_segment_says_it_at_its_first_redraw(world):
    out, starts = redraw(world, "no python")
    assert out == LINE and not [s for s in starts if s.startswith("python")], (out, starts)


@pytest.mark.parametrize("world", ["echo mine", "printf 'one\\ntwo\\n'"], indirect=True, ids=["one line", "two lines"])
def test_G10_5_P66_the_line_stands_where_the_segment_stands_beside_the_persons_own(world):
    out, _ = redraw(world, "no python")
    own, _ = redraw(world, "whole")
    faults = []
    if b"\n" in own.strip(b"\n") and out != LINE + b"\none\ntwo":
        faults.append(f"above a status line of several lines: {out!r}")
    if b"\n" not in own.strip(b"\n") and out != LINE + " · mine".encode():
        faults.append(f"before a one-line status line: {out!r}")
    assert not faults, f"{len(faults)} fault(s): " + "; ".join(faults)


def test_G10_5_P66_control_with_python3_the_line_is_never_said(world):
    for _ in range(3):                    # a redraw the cap cut (a busy machine) shows no count: made again, said
        out = capped.again_while_cut(lambda: redraw(world)[0], lambda o: b"1 ask" in o)
        assert b"could not start" not in out and b"1 ask" in out, out
