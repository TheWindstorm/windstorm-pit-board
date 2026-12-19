"""P333 (G21.14): a row whose systems field names the systems its claim is about is not a fault on a run of another
system when its test is skipped there for a written reason. The gate listed such a skip as "not counted as built" on
every run of another system, so a release step run on one system could never end clean while such a row was due,
though the join after every leg already needs the row passed, by name, on a leg of each system it names (P266).

The planted tests are held to a system other than the one this run is on, whichever that is, so the same steps hold on
every leg. A row with no systems field, a row whose test is skipped on a system it names, and a test that fails here
stay faults, as P240 has them.
"""
import sys

import test_g21_promises as G

OTHER = next(p for p in G.PLATFORMS if p != sys.platform)

SCRATCH = f'''import sys

import pytest


@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_held_to_its_systems():
    assert True


@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_held_with_no_systems():
    assert True


@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_skipped_on_a_system_it_names():
    assert True


def test_G1_1_fails_where_it_is_not_held():
    assert False, "planted"


def test_G1_1_runs_on_its_systems():
    assert True
'''
ROWS = (("held_to_its_systems", [OTHER]), ("held_with_no_systems", None),
        ("skipped_on_a_system_it_names", [sys.platform, OTHER]), ("fails_where_it_is_not_held", [OTHER]),
        ("runs_on_its_systems", [sys.platform]))


def _world(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(SCRATCH)
    got = G.runner_outcomes(str(tmp_path), {f"test_G1_1_{n}" for n, _ in ROWS})
    assert {k: v[0] for k, v in got.items()} == {
        "test_G1_1_held_to_its_systems": "skipped", "test_G1_1_held_with_no_systems": "skipped",
        "test_G1_1_skipped_on_a_system_it_names": "skipped", "test_G1_1_fails_where_it_is_not_held": "failed",
        "test_G1_1_runs_on_its_systems": "passed"}, got
    rows = []
    for n, systems in ROWS:
        row = {"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"}
        if systems is not None:
            row["systems"] = systems
        rows.append(row)
    return {"doc": {"rows": rows}, "version": (0, 1, 0), "runner": got, "platform": sys.platform,
            "twice": G.twice_defined(str(tmp_path / "tests")), "always_skipped": G.always_skipped(str(tmp_path / "tests"))}


def test_G21_14_P333_a_row_held_to_its_own_systems_is_not_a_fault_where_it_cannot_run(tmp_path):
    w = _world(tmp_path)
    problems = G.unbuilt_problems(w)
    assert [p for p in problems if p.startswith("held_to_its_systems:")] == [], problems   # not a fault here
    assert "held_to_its_systems: its test test_G1_1_held_to_its_systems was not run here " \
           f"(on {OTHER} only)" in G.not_run_here(w)                                         # listed, not a pass
    for n in ("held_with_no_systems", "skipped_on_a_system_it_names"):                       # P240, as before
        assert [p for p in problems if p.startswith(n + ":")] == [
            f"{n}: its test test_G1_1_{n} was skipped here (on {OTHER} only), so it is not counted as built "
            f"on {sys.platform}"], problems
    assert [p for p in problems if p.startswith("fails_where_it_is_not_held:")][0].startswith(
        "fails_where_it_is_not_held: its test test_G1_1_fails_where_it_is_not_held fails"), problems   # a fail stays
    assert [p.split(":")[0] for p in problems] == ["held_with_no_systems", "skipped_on_a_system_it_names",
                                                   "fails_where_it_is_not_held"], problems    # the rest built
