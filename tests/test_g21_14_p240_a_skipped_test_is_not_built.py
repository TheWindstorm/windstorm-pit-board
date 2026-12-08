"""P240 (G21.14): the release gate counts a row as built only where its test is reported passed on a system where it is
meant to run. A test skipped by a mark that holds it to another system was counted as built: listed as "not run here"
and never as missing, so on a Linux or macOS run a row whose only test runs on Windows read as built, though no run may
ever have passed it.

The planted test is held to a system other than the one this run is on, whichever that is, so the same steps hold on
every leg. A test run as several cases counts as passed here when one case passed and none failed (a row whose test
covers each kept release, the newest with nothing to check, stays built); it is not built here only when every case
was skipped.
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


@pytest.mark.parametrize("case", ["runs", "held"])
def test_G1_1_some_cases_held(case):
    if case == "held":
        pytest.skip("nothing to check in this case")


@pytest.mark.parametrize("case", ["one", "two"])
@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_every_case_held(case):
    assert True
'''
NAMES = ("held_on_another_system", "real", "some_cases_held", "every_case_held")


def _world(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(SCRATCH)
    got = G.runner_outcomes(str(tmp_path), {f"test_G1_1_{n}" for n in NAMES})
    assert got == {"test_G1_1_held_on_another_system": ("skipped", f"on {OTHER} only"),
                   "test_G1_1_real": ("passed",), "test_G1_1_some_cases_held": ("passed",),
                   "test_G1_1_every_case_held": ("skipped", f"on {OTHER} only")}, got
    rows = [{"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"} for n in NAMES]
    return {"doc": {"rows": rows}, "version": (0, 1, 0), "runner": got,
            "twice": G.twice_defined(str(tmp_path / "tests")), "always_skipped": G.always_skipped(str(tmp_path / "tests"))}


def test_G21_14_P240_a_row_whose_only_test_is_skipped_by_a_mark_for_another_system_is_not_counted_as_built(tmp_path):
    w = _world(tmp_path)
    problems = G.unbuilt_problems(w)
    for n in ("held_on_another_system", "every_case_held"):
        assert [p for p in problems if p.startswith(n + ":")] == [
            f"{n}: its test test_G1_1_{n} was skipped here (on {OTHER} only), so it is not counted as built "
            f"on {sys.platform}"], problems
    assert [p.split(":")[0] for p in problems] == ["held_on_another_system", "every_case_held"], problems   # the rest built
