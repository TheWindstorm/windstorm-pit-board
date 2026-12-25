"""P360 (G10.4, due 0.1.7): the status line's silence means that nothing waits, and nothing else. Seen 2026-12-22 in a
real Claude Code session on Linux: with the launcher in Pit Board's home damaged, its `status` ended 0 and printed
nothing, so the wrapper printed the person's own line alone while asks were open.

This file: the sh wrapper (statusline.sh) in each shell the tests have. The older launchers here are those of versions
a person can go back to: setup writes the wrapper, an update or a way back does not. The Windows wrapper's cases:
test_g10_4_p360_on_windows_a_damaged_launcher_is_marked.py."""
import json
import os
import re
import subprocess
import time

import pytest

from conftest import NOT_ON_WINDOWS_SH
from pitboard import setup as S
from test_g10_p54_no_python import SHELLS, fixture, redraw, run, segfile, world  # noqa: F401
from test_g21_4_p129_a_damaged_copy_of_pit_boards_code_in_its_home_is_said import LAUNCHER_WAYS, damage

MARK = S.NOT_READ.encode("ascii")
OLD_LAUNCHER_ENDS = ['exec "$P" -I "$(dirname "$0")/../pitboard/launch.py" "$@"', 'exec "$P" -I "$L" "$@"']


def uncut(call):
    """One redraw that the wrapper's 1 s cap did not cut: a cut one shows the same mark on a busy computer, so it proves
    nothing here and is made again."""
    for _ in range(12):
        t = time.monotonic()
        out = call()
        if time.monotonic() - t < S.STATUS_CAP_SECONDS:
            return out
    pytest.fail("every redraw was cut at the cap: a busy computer, nothing read")


def cut_launcher(path, how):
    """bin/pitboard, the sh half of the launcher: nothing in it, or cut before the line that starts Python."""
    raw = path.read_bytes()
    lines = raw.split(b"\n")
    first = next(i for i, ln in enumerate(lines) if ln.startswith(b"export "))
    path.write_bytes({"0 bytes": b"", "cut after its first command": b"\n".join(lines[:first + 1]) + b"\n",
                      "cut before its last line": raw.rstrip(b"\n").rsplit(b"\n", 1)[0] + b"\n"}[how])


def own_line(w, command):
    s = w["home"] / ".claude" / "settings.json"
    d = json.loads(s.read_text())
    d["statusLine"] = {"type": "command", "command": command}
    s.write_text(json.dumps(d))
    assert run("setup", "--minimal", "--apply")[0] == 0


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
@pytest.mark.parametrize("how", LAUNCHER_WAYS)
def test_G10_4_P360_a_damaged_launcher_shows_the_mark_and_never_silence(world, shell, how):
    own_line(world, "printf MINE")
    launch = world["pb"] / "pitboard" / "launch.py"
    whole = launch.read_bytes()
    quiet = uncut(lambda: redraw(world, fixture("name-1.json"), shell)[0])
    assert quiet == b"MINE", quiet                                  # whole, and nothing open: silent, as it was
    [f.unlink() for f in [segfile(world)] if f.exists()]
    damage(launch, how)
    for n in (1, 2):                                                # and never kept as a segment
        out = uncut(lambda: redraw(world, fixture("name-1.json"), shell)[0])
        assert out == MARK + " · MINE".encode() and not segfile(world).exists(), (how, n, out)
    launch.write_bytes(whole)
    again = uncut(lambda: redraw(world, fixture("name-1.json"), shell)[0])
    assert again == b"MINE", again


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
@pytest.mark.parametrize("how", ["0 bytes", "cut after its first command", "cut before its last line"])
def test_G10_4_P360_the_launchers_sh_half_cut_shows_the_mark(world, shell, how):
    own_line(world, "printf MINE")
    cut_launcher(world["pb"] / "bin" / "pitboard", how)
    out = uncut(lambda: redraw(world, fixture("name-1.json"), shell)[0])
    assert out == MARK + " · MINE".encode() and not segfile(world).exists(), (how, out)


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("last", OLD_LAUNCHER_ENDS, ids=["0.1.0 to 0.1.5", "0.1.6"])
def test_G10_4_P360_an_older_versions_launcher_with_nothing_open_stays_silent(world, last):
    own_line(world, "printf MINE")
    launcher = world["pb"] / "bin" / "pitboard"
    launcher.write_text("#!/bin/sh\nexit 0\n" + last + "\n")   # it ends 0, prints nothing, and is whole
    out = uncut(lambda: redraw(world, fixture("name-1.json"))[0])
    assert out == b"MINE", out


@NOT_ON_WINDOWS_SH
def test_G10_4_P360_pitboard_status_typed_with_a_damaged_launcher_names_it_and_its_step(world):
    damage(world["pb"] / "pitboard" / "launch.py", "0 bytes")
    r = subprocess.run([str(world["pb"] / "bin" / "pitboard"), "status"], input="{}", capture_output=True, text=True)
    assert r.returncode == 12 and r.stdout == "" and "is damaged" in r.stderr and "Start a new" in r.stderr, r
    h = subprocess.run([str(world["pb"] / "bin" / "pitboard"), "hook", "stop"], input="{}", capture_output=True, text=True)
    assert (h.returncode, h.stdout, h.stderr) == (0, "", ""), h     # a hook stays quiet, as it was


def test_G10_4_P360_the_readme_names_a_damaged_launcher_among_the_marks_causes():
    root = os.path.dirname(os.path.dirname(os.path.abspath(S.__file__)))
    with open(os.path.join(root, "README.md"), encoding="utf-8") as f:
        text = re.sub(r"\s+", " ", f.read())
    assert "`pitboard board`" in text and "launcher in Pit Board's home is damaged" in text
