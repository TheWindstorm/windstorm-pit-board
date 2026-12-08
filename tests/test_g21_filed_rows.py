"""A row that is filed waits for a real report: it is kept, its test must still pass, and it is due in no version.

The word `filed` in a row is read in two places: the gate (test_g21_promises.py) and the tag check
(test_g21_versions.py). Each of the five cases is seen here on planted rows; no nested test run is started.
"""
import copy
import json
import os

import pytest

import test_g21_promises as gate
import test_g21_versions as tagcheck

WORD = "By the maintainer's word, 2026-12-01: waits for a real report. A what-if from reading; no machine has shown it."
OWNERS = WORD.replace("maintainer", "owner")
GOOD = "test_G1_1_planted"
ROW = {"id": "PX", "seen": "planted", "promise": "planted promise", "codon": "G1.1", "owner": "maintainer",
       "first_ship_in": "0.1.1", "ship_in": "0.1.1", "test": GOOD, "proven": "planted", "issue": "1"}


def world(version="0.1.1", runner=None, twice=(), skipped=(), **row):
    return {"doc": {"rows": [dict(copy.deepcopy(ROW), **row)], "declined": []}, "version": gate._v(version),
            "plan": "**G1.1**", "runner": {GOOD: ("passed",)} if runner is None else runner, "twice": list(twice),
            "always_skipped": set(skipped)}


@pytest.mark.parametrize("text", [
    "waits for a real report.", "By the maintainer's word: waits for a real report.", "By the lane's word, 2026-12-01: waits",
    "by the maintainer's word, 2026-12-01: waits", "Filed. " + WORD, "By the maintainer's word, 1 December: waits", ["x"]])
def test_G21_14_a_filed_text_begins_with_whose_word_and_the_day(text):
    assert gate.filed_problems(world(filed=WORD)) == []
    assert gate.filed_problems(world(filed=OWNERS)) == []
    assert gate.filed_problems(world(filed=text)) == ["PX: filed, when given, begins with whose word it was and the day"]


@pytest.mark.parametrize("text", [None, "", "   "])
def test_G21_14_a_row_whose_filed_holds_nothing_is_not_filed(text):
    w = world(filed=text, test="", proven="")
    assert gate.filed_problems(w) == [] and len(gate.unbuilt_problems(w)) == 1
    assert len(gate.unproven_problems(world("0.1.2", filed=text, proven=""))) == 1


def test_G21_14_a_persons_row_is_filed_only_by_the_owners_word():
    assert gate.filed_problems(world(owner="person", filed=OWNERS)) == []
    assert gate.filed_problems(world(owner="person", filed=WORD)) == [
        "PX: only the owner's word files a row whose owner is 'person'"]


def test_G21_14_an_unbuilt_filed_row_is_due_in_no_version():
    for version in ("0.1.1", "0.1.2"):
        bare = world(version, test="", proven="")
        assert len(gate.unbuilt_problems(bare)) == 1
        assert gate.unbuilt_problems(world(version, test="", proven="", filed=WORD)) == []
    assert gate.unproven_problems(world("0.1.2", test="", proven="", filed=WORD)) == []


MISS = "By the maintainer's word, 2026-12-08: waits for a real report. A MISS: planted; no machine has shown it."


@pytest.mark.parametrize("kind", ["MISS", "no kind", "LOSES", "RUNS", "FALSE"])
def test_G21_14_an_unbuilt_filed_row_names_miss_and_never_loses_runs_or_false(kind):
    """Only a MISS is filed, and an unbuilt filed row is due in no version: so such a row's text
    names MISS, and a text that names LOSES, RUNS or FALSE is refused by that word (a fault of one of those kinds holds
    a version and is never filed). A built filed row files only its sighting: its test must still pass, and its text
    is not read for a kind."""
    text = {"MISS": MISS, "no kind": WORD, "LOSES": MISS.replace("A MISS", "LOSES"),
            "RUNS": MISS.replace("A MISS", "RUNS"), "FALSE": MISS.replace("A MISS", "FALSE")}[kind]
    want = {"MISS": [], "no kind": ["PX: an unbuilt filed row names its kind, MISS: only a miss is filed"]}.get(
        kind, [f"PX: an unbuilt filed row names {kind}: a fault of that kind holds a version, and is never filed"])
    assert gate.filed_problems(world(test="", proven="", filed=text)) == want
    assert gate.filed_problems(world(filed=text if kind in ("MISS", "no kind") else WORD)) == []    # built: not read


@pytest.mark.parametrize("kind", ["missing", "twice", "no reason", "always", "failed", "wrong codon"])
def test_G21_14_a_built_filed_rows_test_is_treated_as_any_built_rows(kind):
    how = {"missing": dict(runner={}),
           "twice": dict(twice=[f"x.{GOOD} is defined 2 times"]),
           "no reason": dict(runner={GOOD: ("skipped", "")}),
           "always": dict(runner={GOOD: ("skipped", "a reason")}, skipped=[GOOD]),
           "failed": dict(runner={GOOD: ("failed",)}),
           "wrong codon": dict(codon="G1.2")}[kind]
    assert "" in gate.NO_REASON
    assert gate.unbuilt_problems(world(filed=WORD)) == []
    plain, with_word = gate.unbuilt_problems(world(**how)), gate.unbuilt_problems(world(filed=WORD, **how))
    assert len(plain) == 1 and with_word == plain
    on_a_condition = dict(runner={GOOD: ("skipped", "a Mac only")})          # P240: held elsewhere, not built here
    plain = gate.unbuilt_problems(world(**on_a_condition))
    with_word = gate.unbuilt_problems(world(filed=WORD, **on_a_condition))
    assert len(plain) == 1 and "not counted as built" in plain[0] and with_word == plain
    assert len(gate.not_run_here(world(filed=WORD, **on_a_condition))) == 1


def test_G21_14_the_version_after_does_not_ask_a_filed_rows_proof():
    assert len(gate.unproven_problems(world("0.1.2", proven=""))) == 1
    for version in ("0.1.2", "0.1.3", "1.0.0"):
        assert gate.unproven_problems(world(version, proven="", filed=WORD)) == []


def test_G21_1_the_tag_check_does_not_ask_a_filed_rows_proof(tmp_path):
    def at(*rows):
        with open(os.path.join(str(tmp_path), "PROMISES.json"), "w", encoding="utf-8") as f:
            json.dump({"rows": list(rows)}, f)
        return tagcheck.promise_problems_at_tag(str(tmp_path), "v0.1.1")

    bare = dict(ROW, proven="")
    assert at(bare) == (["PX is due in 0.1.1 and has no proven line"], [])
    assert at(dict(bare, filed=WORD)) == ([], [])
    assert at(dict(bare, filed="  ")) == (["PX is due in 0.1.1 and has no proven line"], [])
    other = dict(bare, id="PY")                                          # one filed row frees no other row
    assert at(dict(bare, filed=WORD), other) == (["PY is due in 0.1.1 and has no proven line"], [])


def test_G21_14_the_real_rows_filed_texts_are_whole():
    w = {"doc": json.loads(gate._read("PROMISES.json"))}
    assert gate.filed_problems(w) == []
