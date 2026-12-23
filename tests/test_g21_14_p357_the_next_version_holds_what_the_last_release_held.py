"""P357 (G21.14): every row of the newest release stands in this tree, with a test that exists and its proven line.

A release made on a branch of its own that is never merged back takes its cures, rows and tests with it, and no other
test can miss what is gone. tests/fixtures/last-release-rows.json is that release's list, written by
tests/release_rows.py after each tag. It needs no git, so it holds in every checkout and every copy."""
import copy
import json
import os
import re

import pytest

import release_rows

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADING = re.compile(r"^## (\d+)\.(\d+)\.(\d+) \(\d{4}-\d{2}-\d{2}\)", re.M)


def _read(*name):
    with open(os.path.join(ROOT, *name), encoding="utf-8") as f:
        return f.read()


def test_names():
    out = set()
    for at, _dirs, files in os.walk(os.path.join(ROOT, "tests")):
        for name in files:
            if name.startswith("test_") and name.endswith(".py"):
                with open(os.path.join(at, name), encoding="utf-8") as f:
                    out.update(re.findall(r"^def (test_\w+)\(", f.read(), re.M))
    return out


test_names.__test__ = False


def lost(kept, rows, names):
    """What the newest release held and these rows do not, a line each. A row whose test was renamed names the old one
    in `test_was`. A row that a later one replaced (its `replaced`) may have lost its test: the gate in
    test_g21_promises.py asks for the replacing row's instead."""
    ours, out = {r["id"]: r for r in rows}, []
    for k in kept["rows"]:
        r, of = ours.get(k["id"]), f"{k['id']} of release {kept['release']}"
        if r is None:
            out.append(f"{of} is no row here: is that release merged into this branch?")
            continue
        if k["test"] and r.get("test") != k["test"] and r.get("test_was") != k["test"]:
            out.append(f"{of} had the test {k['test']}, and its row names neither it nor, in test_was, that it was renamed")
        if k["test"] and r.get("test") not in names and not r.get("replaced"):
            out.append(f"{of} had a test, and the one its row names now is not in tests/")
        if k["proven"] and not str(r.get("proven") or "").strip():
            out.append(f"{of} had a proven line, and it is gone")
    return out


def newest_release_before(version, changelog):
    """The newest version with a day in the changelog, older than this tree's own; a -dev tree counts as its number."""
    own = tuple(int(n) for n in version.split("-")[0].split("."))
    return max(v for v in (tuple(int(n) for n in m) for m in HEADING.findall(changelog)) if v < own)


def test_G21_14_P357_every_row_of_the_newest_release_stands_here():
    kept, rows = json.loads(_read("tests", "fixtures", "last-release-rows.json")), json.loads(_read("PROMISES.json"))["rows"]
    assert len(kept["rows"]) > 300
    assert lost(kept, rows, test_names()) == []


def test_G21_14_P357_the_kept_list_is_the_newest_releases():
    version = json.loads(_read(".claude-plugin", "plugin.json"))["version"]
    newest = ".".join(str(n) for n in newest_release_before(version, _read("CHANGELOG.md")))
    kept = json.loads(_read("tests", "fixtures", "last-release-rows.json"))["release"]
    assert kept == newest, f"the kept rows are of {kept}; run: python3 tests/release_rows.py v{newest}"


ROW = {"id": "PX", "test": "test_G1_1_planted", "proven": "Seen on a planted day."}


@pytest.mark.parametrize("change, said", [
    (None, []),
    ("no row", ["PX of release 9.9.9 is no row here: is that release merged into this branch?"]),
    ("proven emptied", ["PX of release 9.9.9 had a proven line, and it is gone"]),
    ("proven said in other words", []),
    ("test gone", ["PX of release 9.9.9 had a test, and the one its row names now is not in tests/"]),
    ("test renamed, not said", ["PX of release 9.9.9 had the test test_G1_1_planted, and its row names neither it nor, in "
                                "test_was, that it was renamed"]),
    ("test renamed and said", []),
    ("replaced by a later row, its test gone", []),
])
def test_G21_14_P357_what_is_lost_is_named(change, said):
    kept, row = release_rows.kept_form("9.9.9", [ROW]), copy.deepcopy(ROW)
    names, rows = {"test_G1_1_planted", "test_G1_1_new"}, [row]
    if change == "no row":
        rows = []
    elif change == "proven emptied":
        row["proven"] = " "
    elif change == "proven said in other words":
        row["proven"] = "Seen again."
    elif change == "test gone":
        names = {"test_G1_1_new"}
    elif change == "replaced by a later row, its test gone":
        names, row["replaced"] = {"test_G1_1_new"}, "Replaced in 9.9.10 by PY."
    elif change == "test renamed, not said":
        row["test"] = "test_G1_1_new"
    elif change == "test renamed and said":
        row.update(test="test_G1_1_new", test_was="test_G1_1_planted")
    assert lost(kept, rows, names) == said


@pytest.mark.parametrize("version, newest", [("0.2.1-dev", (0, 2, 0)), ("0.2.0", (0, 1, 9)), ("0.10.0", (0, 9, 0))])
def test_G21_14_P357_the_newest_release_is_read_by_number_and_never_this_one(version, newest):
    log = "## 0.2.1 (not yet released)\n## 0.2.0 (2027-01-02)\n## 0.1.9 (2027-01-01)\n"
    if version == "0.10.0":
        log = "## 0.10.0 (2027-03-02)\n## 0.9.0 (2027-03-01)\n" + log
    assert newest_release_before(version, log) == newest
