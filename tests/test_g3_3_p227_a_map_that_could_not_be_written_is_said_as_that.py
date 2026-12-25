"""P227 (G3.3): at a session's end, a lane map that could not be written is said as that, never as the lane's lock.

Seen 2026-12-06 on Windows, with a lane map that has the read-only bit, and 2026-12-20 on Linux, with Pit Board's home
made read-only between a session's start and its end: the log said "nothing taken out: the lane's lock could not be
opened (PermissionError)", though the lock had opened and the write of the map had failed.
"""
import errno
import os

import pytest

from conftest import IS_ROOT
from pitboard import store as s
from test_g3_3_p31_a_session_that_records_nothing_leaves_nothing import A, KEY, NAME, add, end, home, listing, live, \
    log_tail  # noqa: F401 - `home` is the fixture

NOT_SAVED = "nothing taken out: the lane map could not be saved"
LOCK = "nothing taken out: the lane's lock could not be opened"


def line(words):
    return f"session-end {KEY} reason=other {words} sid=00000000"


def kept(before, after):
    """Every file but the session's status line segment, which goes at every end."""
    return {k: v for k, v in before.items() if not k.endswith(".seg")} == {
        k: v for k, v in after.items() if not k.endswith(".seg")}


@pytest.mark.parametrize("recorded", [False, True], ids=["no ask", "an ask"])
@pytest.mark.parametrize("cause", [OSError(errno.ENOSPC, "full"), PermissionError(errno.EACCES, "refused")],
                         ids=["disk full", "refused"])
def test_G3_3_P227_a_failed_write_of_the_map_is_said_as_that_with_its_error(home, monkeypatch, recorded, cause):  # noqa: F811
    """Both writes of a session's end: the row taken out, and, where the lane has a log, the time of the end."""
    live(A, NAME)
    if recorded:
        add(A)
    before, real = listing(home), s.write_json_atomic

    def refuse(path, obj, *a, **k):
        if os.path.basename(path) == "lanes.json":
            raise cause
        return real(path, obj, *a, **k)
    monkeypatch.setattr(s, "write_json_atomic", refuse)
    assert end(A, NAME) == ""
    assert log_tail(home) == line(f"{NOT_SAVED} ({type(cause).__name__})")
    assert kept(before, listing(home))


@pytest.mark.skipif(IS_ROOT, reason="root writes into a folder of mode 500")
def test_G3_3_P227_a_map_this_account_may_not_write_over_is_said_as_that(home):  # noqa: F811
    """The worlds it was seen in: off Windows a home that cannot be written, on Windows the map's read-only bit."""
    live(A, NAME)
    before = listing(home)
    shut, mode = (home / "lanes.json", 0o444) if os.name == "nt" else (home, 0o500)
    was = os.stat(shut).st_mode & 0o777
    os.chmod(shut, mode)
    try:
        assert end(A, NAME) == ""
    finally:
        os.chmod(shut, was)
    assert log_tail(home) == line(f"{NOT_SAVED} (PermissionError)")
    assert kept(before, listing(home))                      # nothing taken out, and no file of ours left beside the map


def test_G3_3_P227_the_lanes_lock_keeps_its_own_words(home):  # noqa: F811
    live(A, NAME)
    lock = home / "lanes" / f"{KEY}.lock"
    lock.unlink()
    lock.mkdir()                                            # a lock file that cannot be opened, on every system
    assert end(A, NAME) == ""
    said = log_tail(home)
    assert said.startswith(f"session-end {KEY} reason=other {LOCK} (") and NOT_SAVED not in said, said
