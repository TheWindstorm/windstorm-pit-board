"""P343 (G21.1): each bullet of the README's "What Pit Board does" is tied to rows of PROMISES.json that are built (a
test of this tree, which the gate needs passed) and not due in a later version than the newest release. At 0.1.6 five of
the bullets promised what no code did, and no test read them against what is built.

Read is the part's own list, the bullets right under its heading; the bullets further down tell of the two hooks Claude
Code warns about, and one of them says itself that its test is still due. A bullet is named by its words in bold. A new or reworded bullet is red until it is tied here, by hand, to the rows that
hold what it says. The README's status line and its status line example are held in
test_g21_1_the_readme_says_what_the_newest_release_does.py."""
import json
import os
import re

import gate_join

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIES = {                                                       # the bullet's words in bold: the rows that hold it
    "Every ask the agent records is kept": ("P2", "P289"),
    "The agent is told the rule": ("P4", "P73"),
    "Asks come back after compaction": ("P178", "P287"),       # P287's test starts a session by compaction
    "No scrolling": ("P1", "P92", "P244"),
    "One-line answers": ("P98",),
    "One list for this computer": ("P155", "P198", "P313"),
    "You choose how it updates": ("P196", "P201", "P222"),
}


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def bullets(readme):
    """The words in bold that open each bullet of the part's list, without the mark that ends them; the line's start
    where there are none. The list ends at the first line that is neither a bullet, empty, nor set in under one."""
    part = re.search(r"^## What Pit Board does\n((?:- .*\n|[ \t].*\n|\n)*)", readme, re.M)
    lines = re.findall(r"^- (.*)", part.group(1) if part else "", re.M)
    return [m.group(1).rstrip(",.:") if m else ln[:60] for ln in lines for m in [re.match(r"\*\*(.+?)\*\*", ln)]]


def tie_problems(readme, ties, rows, version, tests):
    by_id, there, out = {r["id"]: r for r in rows}, bullets(readme), []
    if not there:
        return ["the README has no bullet under 'What Pit Board does'"]
    out += [f"the bullet '{b}' is tied to no row" for b in there if not ties.get(b)]
    out += [f"the tie '{b}' has no bullet" for b in ties if b not in there]
    for b in there:
        for i in ties.get(b, ()):
            r = by_id.get(i)
            if r is None:
                out.append(f"the bullet '{b}' is tied to {i}, which is not a row")
            elif not r["test"] or r["test"] not in tests:
                out.append(f"the bullet '{b}' is tied to {i}, which is not built")
            elif gate_join._v(r["ship_in"]) > version:
                out.append(f"the bullet '{b}' is tied to {i}, which is due in {r['ship_in']}")
    return out


def _tests():
    here = os.path.join(ROOT, "tests")
    return {t for n in os.listdir(here) if n.startswith("test_") and n.endswith(".py")
            for t in re.findall(r"^def (test_\w+)", _read(os.path.join("tests", n)), re.M)}


def test_G21_1_P343_each_bullet_of_what_pit_board_does_is_tied_to_rows_that_are_built():
    rows = json.loads(_read("PROMISES.json"))["rows"]
    assert tie_problems(_read("README.md"), TIES, rows, gate_join.gate_version(ROOT), _tests()) == []


def test_G21_1_P343_a_bullet_or_a_tie_with_nothing_built_behind_it_is_named():
    readme = "## What Pit Board does\n\n- **It sings,** all day.\n\n- **It counts:** asks.\n\nWords.\n\n- Not in the list.\n\n## Next\n\n- **Not read.**\n"
    rows = [{"id": "PA", "test": "test_a", "ship_in": "0.1.0"}, {"id": "PB", "test": "", "ship_in": "0.1.0"},
            {"id": "PC", "test": "test_gone", "ship_in": "0.1.0"}, {"id": "PD", "test": "test_a", "ship_in": "0.1.1"}]

    def said(**ties):
        return tie_problems(readme, {k.replace("_", " "): v for k, v in ties.items()}, rows, (0, 1, 0), {"test_a"})

    assert bullets(readme) == ["It sings", "It counts"]
    assert bullets("## What Pit Board does\n\n- It has no bold words.\n") == ["It has no bold words."]
    assert said(It_sings=("PA",), It_counts=("PA",)) == []
    assert said(It_counts=("PA",)) == ["the bullet 'It sings' is tied to no row"]
    assert said(It_sings=(), It_counts=("PA",)) == ["the bullet 'It sings' is tied to no row"]
    assert said(It_sings=("PA",), It_counts=("PA",), It_floats=("PA",)) == ["the tie 'It floats' has no bullet"]
    for i, why in (("PZ", "is not a row"), ("PB", "is not built"), ("PC", "is not built"), ("PD", "is due in 0.1.1")):
        assert said(It_sings=("PA",), It_counts=("PA", i)) == [f"the bullet 'It counts' is tied to {i}, which {why}"]
    assert tie_problems("# No such part\n", TIES, rows, (0, 1, 0), set()) == [
        "the README has no bullet under 'What Pit Board does'"]
