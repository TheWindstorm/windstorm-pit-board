"""P170 (G21.14): the release gate says what ran, case by case, and a test that a value of its own data switched off
holds no row. Three kinds of test are planted in a small tree of their own, run by the gate's own runner, and what
the gate does with each is read: every case skipped on the data (by a line in the test, by a mark, by a list of cases
that came out empty) is refused; some cases passed and one skipped is told case by case and stands; every case
skipped on the machine (another system, a program not found) is told as not run here and not counted, and that run is
not refused.

At a tag's head the gate still refuses the last kind, as P240 says (its part (a), changed by P320): there each row due
needs its pass. The gate's own file is never run here: it holds the whole gate.
"""
import os
import sys

import pytest

import test_g21_promises as G

OTHER = next(p for p in G.PLATFORMS if p != sys.platform)
TESTS = os.path.dirname(os.path.abspath(__file__))

SCRATCH = f'''import shutil
import sys

import pytest

KEPT = ["0.1.1", "0.1.2"]


@pytest.mark.parametrize("version", KEPT)
def test_G1_1_data_by_a_line(version):
    if version in KEPT:
        pytest.skip(f"nothing to check for {{version}}")
    assert False


@pytest.mark.skipif(len(KEPT) > 1, reason="more than one is kept")
@pytest.mark.parametrize("version", KEPT)
def test_G1_1_data_by_a_mark(version):
    assert False


@pytest.mark.parametrize("version", [v for v in KEPT if v > "0.1.9"])
def test_G1_1_data_by_no_case(version):
    assert False


@pytest.mark.parametrize("version", KEPT + ["there"])
def test_G1_1_data_and_machine(version):
    if sys.platform != {OTHER!r} and version == "there":
        pytest.skip("on {OTHER} only")
    if version != "there":
        pytest.skip("an older one")


@pytest.mark.parametrize("case", ["one", "two", "held"])
def test_G1_1_some_passed(case):
    if case == "held" and sys.platform != {OTHER!r}:
        pytest.skip("on {OTHER} only")


@pytest.mark.parametrize("case", ["one", "two"])
@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_machine_by_its_system(case):
    assert False


@pytest.mark.skipif(not shutil.which("pitboard-no-such-program"), reason="no such program")
def test_G1_1_machine_by_a_program():
    assert False
'''
DATA = {"data_by_a_line": ["[0.1.1] (nothing to check for 0.1.1)", "[0.1.2] (nothing to check for 0.1.2)"],
        "data_by_a_mark": ["[0.1.1] (more than one is kept)", "[0.1.2] (more than one is kept)"],
        "data_by_no_case": None,                                       # the runner's own words, by its version
        "data_and_machine": ["[0.1.1] (an older one)", "[0.1.2] (an older one)"]}
HELD = {"machine_by_its_system": f"on {OTHER} only", "machine_by_a_program": "no such program"}


def _tree(tmp_path, text):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_scratch.py").write_text(text, encoding="utf-8")
    return str(tmp_path / "tests")


def test_G21_14_P170_the_gate_says_what_ran_and_a_skip_on_the_data_holds_no_row(tmp_path):
    tests = _tree(tmp_path, SCRATCH)
    names = [*DATA, "some_passed", *HELD]
    w = {"doc": {"rows": [{"id": n, "codon": "G1.1", "ship_in": "0.1.0", "promise": n, "test": f"test_G1_1_{n}"}
                          for n in names]},
         "version": (0, 1, 0), "runner": G.runner_outcomes(str(tmp_path), {f"test_G1_1_{n}" for n in names}),
         "twice": [], "always_skipped": G.always_skipped(tests)}
    assert [n for n in names if w["runner"][f"test_G1_1_{n}"][0] != "skipped"] == ["some_passed"], w["runner"]

    refused = {x.split(":")[0]: x for x in G.faults(w)}
    assert sorted(refused) == sorted(DATA), G.gate_lines(w)                       # those on the data, and no other
    for n, cases in DATA.items():
        assert "has no passed case here" in refused[n], refused[n]
        assert all(c in refused[n] for c in cases or ["empty parameter set"]), refused[n]
    assert "[there]" not in refused["data_and_machine"], refused["data_and_machine"]       # it names what is at fault

    told = G.some_skipped(w)
    assert told == ["some_passed: its test test_G1_1_some_passed: 2 of 3 cases passed here, skipped: "
                    f"[held] (on {OTHER} only)"], told
    assert not [x for x in G.not_run_here(w) + G.unbuilt_problems(w) if x.startswith("some_passed")]     # it stands
    for n, why in HELD.items():
        assert f"{n}: its test test_G1_1_{n} was not run here ({why})" in G.not_run_here(w)
        assert [(kind, "is not counted as built" in x) for kind, x in G.gate_lines(w) if x.startswith(n)] == [
            (G.OWED, True)], G.gate_lines(w)                                      # no pass, and no fault of this run

    for r in w["doc"]["rows"]:                                                    # due later: owed, not refused yet
        r["ship_in"] = "0.2.0"
    assert G.faults(w) == [] and {x.split(":")[0] for _, x in G.gate_lines(w)} == {*DATA, *HELD}


def test_G21_14_P170_no_skip_in_the_suites_own_code_is_on_a_condition_of_the_data():
    """A case for a version with nothing to check asserts what does hold there, or is not made. A new condition that is
    on the machine, and is not seen to be, is named in ON_THE_MACHINE with what it reads of the machine."""
    found = G.skips(TESTS)
    assert len(found) > 100, len(found)                                           # the reader does find them
    assert [f"{f}:{line}: {condition}" for f, line, _, _, condition, machine in found if not machine] == []
    assert not [f for f, _ in G.ON_THE_MACHINE if not any(x[0].startswith(f) for x in found)]


CONDITIONS = {'os.name == "nt"': True, "not NT": True, "NT and kept": True, "NT or kept": False, "kept": False,
              "not (NT or kept)": True, "not (NT and kept)": False, "mine": True, "theirs": False,
              "kept == 'os.name'": False,
              "sys.version_info < (3, 9) or NT": True, "len(KEPT) > 1": False, 'shutil.which("git") is None': True}


@pytest.mark.parametrize("condition", sorted(CONDITIONS))
def test_G21_14_P170_a_condition_is_on_the_machine_only_where_it_reads_the_machine(tmp_path, condition):
    tests = _tree(tmp_path, f'''import os
import shutil
import sys

import pytest

NT = os.name == "nt"
KEPT = [1, 2]


@pytest.mark.parametrize("kept", KEPT)
def test_one(kept):
    mine, theirs = 1, 2
    mine = NT
    theirs = KEPT[0]
    if {condition}:
        pytest.skip("why")


def test_two():
    theirs = os.name                      # another test's own name says nothing of the first one's
''')
    assert [x[4:] for x in G.skips(tests)] == [(condition.replace('"', "'"), CONDITIONS[condition])]
