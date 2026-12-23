"""P142: a redraw that the status line wrapper cut at its cap keeps no segment (P52), and the next redraw runs Pit
Board again. A test that needs Pit Board's part after a redraw makes that redraw again, at most TRIES times, and only
while it was cut; a try beyond the first is said as a warning that names the test, the try and each try's time, so a
run's summary shows a slow leg and the sightings can be counted. The cap and the wrapper are never changed for a test.

Where the programs a redraw starts are counted, the test's own helper asks more (tests/test_g10_p54_no_python.py,
kept()). Here, where they are not, the time is the guard: a redraw on the quiet road never takes the cap's time, and
a call that ended under the cap is the tree's answer, never tried again."""
import os
import re
import time
import warnings

from pitboard import setup as S

TRIES = 5
OLDER = re.compile(r", read (?:[A-Z][a-z]{2} [A-Z][a-z]{2} \d{1,2} \d{4} )?\d{1,2}:\d\d [AP]M ")     # P351: the last count, with its time


def said(what, times):
    """The warning for a try beyond the first: `what` is what the last try did ('segment kept', 'part printed')."""
    test = os.environ.get("PYTEST_CURRENT_TEST", "?").rsplit(" (", 1)[0]
    warnings.warn(f"{test}: Pit Board's {what} on try {len(times)} of {TRIES}; the wrapper cut each try before it at "
                  f"its cap; times {', '.join(f'{x:.2f} s' for x in times)}")


def shows_mark(out):
    """P231: does what a redraw printed hold the wrapper's mark for a part it could not show, or (P351) an older count
    in its place? `out` is what the test's call returns: text, bytes, a completed run (its stdout), or a tuple or list
    holding any of these."""
    if isinstance(out, str):
        return S.NOT_READ in out or bool(OLDER.search(out))
    if isinstance(out, (bytes, bytearray)):
        return shows_mark(bytes(out).decode("utf-8", "replace"))
    if isinstance(out, (tuple, list)):
        return any(shows_mark(x) for x in out)
    stdout = getattr(out, "stdout", None)
    return stdout is not None and shows_mark(stdout)


def again_while_cut(call, has_part):
    """`call()` makes one whole redraw and returns what it printed. It is made again only while it was cut: it lacks
    Pit Board's part (`has_part` says) or shows the wrapper's mark for a part it could not show (P231), AND the call
    took the cap's time. Returns the last thing printed: the test's own assertions decide on it. After TRIES calls
    that were all cut, it fails with each try's time."""
    times = []
    for _ in range(TRIES):
        t = time.monotonic()
        out = call()
        times.append(time.monotonic() - t)
        if has_part(out) and not shows_mark(out):
            if len(times) > 1:
                said("part printed", times)
            return out
        if times[-1] < S.STATUS_CAP_SECONDS:
            return out                                   # not cut at the cap: the tree's own answer
        time.sleep(1)                                    # P351: the read just cut goes on; the next try may find its answer
    raise AssertionError(f"Pit Board's part was never printed: {len(times)} tries, each cut at the cap; times "
                         + ", ".join(f"{x:.2f} s" for x in times))


def cut_or_not(times):
    """What a failure says of its redraws' times, so a red under load names its cause: every one cut at the wrapper's
    cap (Pit Board's run did not end in time, and a cut run keeps no segment), or not (the tree's own answer)."""
    each = ", ".join(f"{x:.2f} s" for x in times)
    if times and all(x >= S.STATUS_CAP_SECONDS for x in times):
        return (f"every redraw that ran Pit Board was cut at the wrapper's {S.STATUS_CAP_SECONDS} s cap (a busy "
                f"machine; a cut run keeps no segment, so the next redraw runs it again); times {each}")
    return f"not every redraw was cut at the cap, so this is the tree's own answer; times {each}"
