"""P231 (G10.4, issue 350, due 0.1.6): the status line never breaks and never lies. The person's own line is printed
whole; where Pit Board's part cannot be shown (it ran past the cap, its run failed, or it could not be started), the
wrapper itself prints one fixed mark in its place, NOT_READ, joined exactly as a segment is; a part that read and
found nothing open prints nothing. The mark is never kept as a segment, so the next redraw runs Pit Board again.

Seen twice on the project's CI before it was built, each time on a right tree: a redraw whose part the 1 s cap had
cut showed the person's own line alone, read as nothing open (the P217 redraw on the Windows leg, the P66 redraw on
the macOS leg).

This file holds the sh wrapper (statusline.sh) in each shell the tests have, and the P142 helper's reading of the
mark. The Windows wrapper's own cases are in test_g10_4_p231_on_windows_a_part_not_shown_is_marked.py."""
import json
import time

import pytest

from capped import TRIES, again_while_cut, shows_mark
from conftest import NOT_ON_WINDOWS_SH
from pitboard import setup as S
from test_g10_p54_no_python import SHELLS, fixture, redraw, run, segfile, world  # noqa: F401  (world: the fixture)

MARK = S.NOT_READ.encode("ascii")
PARTS = {                                               # a planted Pit Board part, as the launcher the wrapper starts
    "a segment": "printf 'SEG'",
    "nothing open": "exit 0\nexec \"$P\" \"$@\"",           # read, nothing open: prints nothing, ends 0, whole to its end (P360)
    "past the cap": "sleep 30",
    "a failed run": "printf 'HALF'; exit 1",
}
OWNS = {"no own line": "", "a one-line own line": "printf MINE", "an own line of two lines": "printf 'L1\\nL2'"}


def test_G10_4_P231_the_mark_is_short_plain_and_one_line():
    assert S.NOT_READ == "Pit Board: not read this time" and len(S.NOT_READ) == 29
    assert S.NOT_READ.isascii() and S.NOT_READ.isprintable() and "\x1b" not in S.NOT_READ


def own_line(w, command):
    """The person's own status line command, as setup takes it: written in the settings, then setup once more."""
    s = w["home"] / ".claude" / "settings.json"
    d = json.loads(s.read_text())
    d.pop("statusLine", None)
    if command:
        d["statusLine"] = {"type": "command", "command": command}
    s.write_text(json.dumps(d))
    assert run("setup", "--minimal", "--apply")[0] == 0


def plant(w, part):
    launcher = w["pb"] / "bin" / "pitboard"
    if part is None:
        launcher.unlink()                               # not there: the cap's run cannot start it
    else:
        launcher.write_text("#!/bin/sh\ncat >/dev/null\n" + part + "\n")


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
@pytest.mark.parametrize("own", list(OWNS), ids=list(OWNS))
@pytest.mark.parametrize("fault", ["past the cap", "a failed run", "not there"])
def test_G10_4_P231_a_part_past_the_cap_failed_or_not_there_shows_the_mark_where_a_segment_stands(world, shell, own,
                                                                                                  fault):
    """One try on purpose: the planted part is the cut or the failure, and the mark is what this test reads. The mark
    stands where a segment stands, byte for byte the same join: the same redraw with a part that prints SEG, with
    SEG put back by the mark, is what is printed."""
    own_line(world, OWNS[own])
    plant(world, PARTS["a segment"])
    seg, _ = redraw(world, fixture("name-1.json"), shell)
    assert b"SEG" in seg, seg
    plant(world, PARTS.get(fault))
    t = time.monotonic()
    out, starts = redraw(world, fixture("name-1.json"), shell)
    took = time.monotonic() - t
    assert out == seg.replace(b"SEG", MARK), (out, seg)
    assert not segfile(world).exists() and "python3" in starts, starts
    assert took < S.STATUS_CAP_SECONDS + 5, took                    # the cap held (the slow one sleeps 30 s)
    assert took >= S.STATUS_CAP_SECONDS or fault != "past the cap", took     # and the cut was the cap's


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_4_P231_the_mark_is_never_kept_two_redraws_of_a_failing_part_show_it_both_times(world, shell):
    """P54, P142: a part that could not be shown keeps no segment, so each redraw runs Pit Board again and says so."""
    own_line(world, "printf MINE")
    plant(world, PARTS["a failed run"])
    for n in (1, 2):
        out, starts = redraw(world, fixture("name-1.json"), shell)
        assert out == MARK + " · MINE".encode(), (n, out)
        assert "python3" in starts and not segfile(world).exists(), (n, starts)


@NOT_ON_WINDOWS_SH
@pytest.mark.parametrize("shell", SHELLS, ids=" ".join)
def test_G10_4_P231_a_part_that_found_nothing_prints_nothing_and_a_failed_one_the_mark(world, shell):
    """Side by side: a part that ends 0 and prints nothing (nothing open) adds nothing; a part that ends 1 adds the
    mark. Neither is ever the other."""
    own_line(world, "printf MINE")
    plant(world, PARTS["nothing open"])
    empty, _ = redraw(world, fixture("name-1.json"), shell)
    plant(world, PARTS["a failed run"])
    failed, _ = redraw(world, fixture("name-1.json"), shell)
    assert (empty, failed) == (b"MINE", MARK + " · MINE".encode())


# ------------------------------------------------------------------ P142's helper reads the mark as a cut
@pytest.mark.parametrize("printed,good,wanted", [
    (S.NOT_READ + " · MINE", "1 ask · MINE", lambda o: o.endswith("MINE")),
    (S.NOT_READ + " · MINE", "MINE", lambda o: "1 ask" not in o),     # a "nothing open" read: the mark is not nothing
    ((S.NOT_READ + " · MINE").encode(), "1 ask · MINE".encode(), lambda o: o.endswith(b"MINE")),
    ((0, S.NOT_READ + " · mine", ""), (0, "1 ask · mine", ""), lambda got: got[0] == 0),
], ids=["text", "text, nothing open wanted", "bytes", "a tuple"])
def test_G10_4_P231_P142_again_while_cut_makes_a_redraw_again_while_it_shows_the_mark_and_took_the_cap(
        monkeypatch, printed, good, wanted):
    """The helper's own case: a redraw that printed the mark and took the cap's time was cut, whatever the test's own
    reading says of it, so it is made again; the next one, with the part, is returned and the second try is said.
    A mark printed under the cap's time is the tree's own answer (a part that failed), returned at once."""
    import capped
    assert shows_mark(printed) and wanted(printed) and not shows_mark(good)   # the test's own reading alone passes it
    times = iter([0.0, S.STATUS_CAP_SECONDS + 0.1, 0.0, 0.2])     # try 1: start, end at the cap; try 2: start, end
    clock = {"t": 0.0}

    def monotonic():
        clock["t"] += next(times)
        return clock["t"]
    monkeypatch.setattr(capped.time, "monotonic", monotonic)
    outs = iter([printed, good])
    with pytest.warns(UserWarning, match=f"part printed on try 2 of {TRIES}"):
        assert again_while_cut(lambda: next(outs), wanted) == good

    times = iter([0.0, 0.2])                                        # under the cap: returned as it is, never again
    outs = iter([printed])
    assert again_while_cut(lambda: next(outs), wanted) == printed


def test_G10_4_P231_P142_every_try_showing_the_mark_at_the_cap_fails_with_each_try_s_time(monkeypatch):
    import capped
    clock = {"t": 0.0, "n": 0}

    def monotonic():
        clock["n"] += 1
        clock["t"] += S.STATUS_CAP_SECONDS + 0.25 if clock["n"] % 2 == 0 else 0.0
        return clock["t"]
    monkeypatch.setattr(capped.time, "monotonic", monotonic)
    with pytest.raises(AssertionError, match=f"never printed: {TRIES} tries, each cut at the cap"):
        again_while_cut(lambda: S.NOT_READ + " · MINE", lambda o: o.endswith("MINE"))
