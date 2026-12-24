"""P31 (G3.3) and P54 (G10.5): a file of the person's own in Pit Board's state folder whose name is one a kept status-line
segment could have. The session's end and the status line's tidying each take a segment only by its first line, so a
file without that line stays, byte for byte. (An uninstall takes the whole state folder by its names, P40.)

P31's own test makes a link in the same run, which many Windows accounts may not, and P54's runs the sh wrapper: so
neither ran on Windows. Here no link is made and no shell is started."""
import io
import os
import time

import pytest

from pitboard import __version__, cli, lane as L, render as R
from test_g3_3_p31_a_session_that_records_nothing_leaves_nothing import (  # noqa: F401 - the fixture
    A, NAME, end, home, live, segment)
from test_g10_5_p191_the_status_line_on_windows import SID, run, sample

MINE = b"a file of the person's own\r\n"


@pytest.mark.parametrize("first", [MINE, b"", cli.SEG_MARK.encode() + b"0 is how this line of mine begins\n"],
                         ids=["a note", "an empty file", "a line that only begins like Pit Board's"])
def test_G3_3_P31_the_end_of_a_session_leaves_a_persons_file_of_that_name(home, first):  # noqa: F811
    seg = home / "state" / (A + ".seg")
    live(A, NAME)
    segment(home, A)
    end(A, NAME)
    assert not seg.exists()                                               # the control: Pit Board's own goes
    live(A, NAME)
    seg.write_bytes(first)
    end(A, NAME)
    assert seg.read_bytes() == first


def test_G10_5_P54_the_status_line_takes_old_segments_away_and_leaves_a_persons_file(home, monkeypatch):  # noqa: F811
    state = home / "state"
    assert run("add", "--lane", "api-server", "--title", "Pick the venue", "--suggested", "yes")[0] == 0
    L.resolve(SID, "API Server")
    state.mkdir(exist_ok=True)
    name = "11111111-0000-4000-8000-00000000000{}.seg".format
    ours = f"{cli.SEG_MARK} {{}} {R.SEGMENT_NEVER} 1 0 7\n\n\n"
    (state / name(1)).write_bytes(ours.format("0.0.1").encode())            # another version's
    (state / name(2)).write_bytes(ours.format(__version__).encode())        # this version's, over a week old
    (state / name(3)).write_bytes(MINE)
    (state / name(4)).write_bytes(b"")
    (state / "Notes.seg").write_bytes(ours.format("0.0.1").encode())        # no session has such an id
    week = time.time() - 8 * 86400
    for n in (2, 3, 4):
        os.utime(state / name(n), (week, week))
    monkeypatch.setenv("PITBOARD_WRAPPER_SID", SID)
    monkeypatch.setenv("PITBOARD_WRAPPER_NAME", "API Server")
    monkeypatch.setenv("PITBOARD_LAUNCH_NS", str(time.time_ns()))
    monkeypatch.setattr(cli.sys, "stdin", io.StringIO(sample().decode()))
    out = io.StringIO()
    assert cli.main(["status"], stdout=out, stderr=io.StringIO()) == 0 and "1 ask" in out.getvalue(), out.getvalue()
    assert (state / f"{SID}.seg").exists()                                  # it kept one, and so it tidied
    assert not (state / name(1)).exists() and not (state / name(2)).exists()
    assert (state / name(3)).read_bytes() == MINE and (state / name(4)).read_bytes() == b""
    assert (state / "Notes.seg").exists()
