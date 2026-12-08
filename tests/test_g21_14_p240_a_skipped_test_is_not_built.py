"""P240 (G21.14): the release gate counts a row as built only where its test is reported passed on a system where it is
meant to run. A test skipped by a mark that holds it to another system was counted as built: listed as "not run here"
and never as missing, so on a Linux or macOS run a row whose only test runs on Windows read as built, though no run may
ever have passed it.

The planted test is held to a system other than the one this run is on, whichever that is, so the same steps hold on
every leg.
"""
import sys

import test_g21_promises as G

OTHER = next(p for p in G.PLATFORMS if p != sys.platform)

SCRATCH = f'''import sys

import pytest


@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_held_on_another_system():
    assert True


def test_G1_1_real():
    assert True
'''


def _world(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(SCRATCH)
    names = {"test_G1_1_held_on_another_system", "test_G1_1_real"}
    got = G.runner_outcomes(str(tmp_path), names)
    assert got == {"test_G1_1_held_on_another_system": ("skipped", f"on {OTHER} only"),
                   "test_G1_1_real": ("passed",)}, got
    rows = [{"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"}
            for n in ("held_on_another_system", "real")]
    return {"doc": {"rows": rows}, "version": (0, 1, 0), "runner": got,
            "twice": G.twice_defined(str(tmp_path / "tests")), "always_skipped": G.always_skipped(str(tmp_path / "tests"))}


def test_G21_14_P240_a_row_whose_only_test_is_skipped_by_a_mark_for_another_system_is_not_counted_as_built(tmp_path):
    w = _world(tmp_path)
    problems = G.unbuilt_problems(w)
    held = [p for p in problems if p.startswith("held_on_another_system:")]
    assert len(held) == 1 and "not counted here" in held[0], problems
    assert not [p for p in problems if p.startswith("real:")], problems                # the passed one stays built
