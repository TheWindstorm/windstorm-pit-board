"""P321 (G10.5): a status line test never reads a run that the wrapper cut at its cap as a fault of the tree. The run is
printed in the log by the test's name with its seconds, and made again, up to 5 tries; one cut on every try fails.

Held for both helpers the status line tests use: capped.again_while_cut, and P54's own kept(), which also counts the
programs a redraw starts. The run is planted and the clock is the test's own, so no machine's load comes into it."""
import os
import time

import pytest

import capped
import test_g10_p54_no_python as P54
from pitboard import setup as S

GOOD, CUT, LONG, SHORT = b"1 ask", S.NOT_READ.encode(), S.STATUS_CAP_SECONDS + 0.25, 0.2
HELPERS = ["any test's"] + (["the kept segment's"] if os.name != "nt" else [])      # kept() is the sh wrapper's alone


@pytest.mark.parametrize("helper", HELPERS)
def test_G10_5_P321_a_run_cut_once_is_printed_and_made_again_and_one_cut_on_every_try_fails(
        tmp_path, monkeypatch, helper):
    now, tries = [100.0], []
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    monkeypatch.setattr(time, "sleep", lambda s: None)
    (tmp_path / "state").mkdir()

    def planted(cuts):
        """The step under test: its first `cuts` runs are cut at the cap, each later one prints the part in time."""
        tries.clear()

        def once(*a, **k):
            cut = len(tries) < cuts
            tries.append(LONG if cut else SHORT)
            now[0] += tries[-1]
            return CUT if cut else GOOD
        if helper == "any test's":
            return capped.again_while_cut(once, lambda out: GOOD in out)
        monkeypatch.setattr(P54, "redraw", lambda *a, **k: (once(), ["cat", "python3"]))
        return P54.kept({"pb": tmp_path}, b"", shown=GOOD)[0]

    with pytest.warns(UserWarning) as log:                              # cut once: printed, made again, and it passes
        assert planted(1) == GOOD and tries == [LONG, SHORT]
    me = os.environ["PYTEST_CURRENT_TEST"].rsplit(" (", 1)[0]
    line = " ".join(str(w.message) for w in log)
    assert line.startswith(me + ": ") and "on try 2 of 5" in line and line.endswith("times 1.25 s, 0.20 s"), line
    with pytest.warns(UserWarning, match="on try 5 of 5"):              # the fifth try is the last one that can pass
        assert planted(4) == GOOD
    with pytest.raises(AssertionError) as red:                          # cut on every try: a fault, each try's seconds
        planted(99)
    assert tries == [LONG] * 5 and "5 tries" in str(red.value), (tries, str(red.value))
    assert str(red.value).endswith("times " + ", ".join(["1.25 s"] * 5)), str(red.value)
