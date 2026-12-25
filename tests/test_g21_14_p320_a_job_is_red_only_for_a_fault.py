"""P320 (G21.14): every test job was red on every run for reasons already known (a test held to another system, a proof
still owed), so its red was no longer read and the next fault could walk through. Now a job is red only for a fault.
What is owed is printed by row, with its count, under "owed, not a fault"; the release gate is a test of its own, and
holds a version's tag until every row due in it is built and, where proof is due, proven.

The rows and their tests are planted: the gate's own run of the real rows is never started here.
"""
import json
import os
import re
import subprocess
import sys

import conftest
import gate_join
import pytest
import test_g21_promises as G

OTHER = next(p for p in G.PLATFORMS if p != sys.platform)
LATER = "P" + str(9998)                                          # built here, so it is not read as a row of the file

SCRATCH = f'''import sys

import pytest


@pytest.mark.xfail(strict=True, reason="red first: {LATER}, due in 0.2.0")
def test_G1_1_red_first():
    assert False, "not built yet"


@pytest.mark.skipif(sys.platform != {OTHER!r}, reason="on {OTHER} only")
def test_G1_1_held():
    assert True


def test_G1_1_passes():
    assert True


def test_G1_1_fails():
    assert False, "planted"
'''


def _row(i, test, ship_in="0.1.0", **more):
    return dict({"id": i, "codon": "G1.1", "ship_in": ship_in, "promise": "planted", "test": test, "proven": "seen"},
                **more)


BUILT = _row("BUILT", "test_G1_1_passes")
RED_FIRST = _row(LATER, "test_G1_1_red_first", "0.2.0")
OWED = [RED_FIRST, _row("HELD", "test_G1_1_held", systems=[OTHER]), _row("HELDTOO", "test_G1_1_held"),
        _row("PROOF", "test_G1_1_passes", "0.0.9", proven=""), _row("NEXT", "", "0.2.0"), _row("AFTER", "", "0.3.0")]
OWED_LINES = [
    f"{LATER}: its test test_G1_1_red_first is red first (red first: {LATER}, due in 0.2.0), and the row is due in "
    "0.2.0",
    f"HELD: its test test_G1_1_held was not run here (on {OTHER} only)",
    f"HELDTOO: its test test_G1_1_held was skipped here (on {OTHER} only), so it is not counted as built on "
    f"{sys.platform}",
    "PROOF was due in 0.0.9 and no real machine has proven it yet",
    "not built, due in 0.2.0: NEXT",
    "not built, due in 0.3.0: AFTER"]


@pytest.fixture(scope="module")
def ran(tmp_path_factory):
    root = tmp_path_factory.mktemp("planted")
    (root / "tests").mkdir()
    (root / "tests" / "test_scratch.py").write_text(SCRATCH, encoding="utf-8")
    names = set(re.findall(r"def (\w+)", SCRATCH))
    got = G.runner_outcomes(str(root), names)
    assert {n: got[n][0] for n in names if n in got} == {
        "test_G1_1_red_first": "xfailed", "test_G1_1_held": "skipped", "test_G1_1_passes": "passed",
        "test_G1_1_fails": "failed"}, got
    return {"version": (0, 1, 0), "runner": got, "platform": sys.platform, "twice": [], "always_skipped": set(),
            "red_first": G.red_first_marks(str(root / "tests"))}


def _w(ran, *rows):
    return dict(ran, doc={"rows": list(rows)})


def test_G21_14_P320_a_job_is_red_only_for_a_fault_and_what_is_owed_is_printed_by_row(ran):
    w = _w(ran, BUILT, *OWED)
    assert G.faults(w) == []                                                    # each owed kind leaves the job green
    assert gate_join.owed_block(*G.owed(w)) == ["owed, not a fault: 6 rows"] + OWED_LINES
    assert gate_join.owed_block(*G.owed(_w(dict(ran, red_first=[]), BUILT))) == []         # nothing owed, nothing said
    for row, said in ((_row("BROKE", "test_G1_1_fails"), "BROKE: its test test_G1_1_fails fails"),
                      (_row("NAMED", "test_G1_1_held", systems=[sys.platform, OTHER]),
                       "NAMED: its test test_G1_1_held was skipped here"),
                      (_row("LOST", "test_G1_1_is_not_there"), "LOST: its test test_G1_1_is_not_there is not one"),
                      (_row("DUENOW", "test_G1_1_red_first"), "DUENOW: its test test_G1_1_red_first is red first")):
        got = G.faults(_w(ran, BUILT, row, *OWED))
        assert len(got) == 1 and got[0].startswith(said), got                    # and each fault turns it red
        assert not [x for x in G.owed(_w(ran, BUILT, row, *OWED))[1] if x.startswith(row["id"])]


def test_G21_14_P320_the_gate_at_a_tag_is_red_until_what_is_due_is_built_and_proven(ran, tmp_path, monkeypatch):
    monkeypatch.delenv(G.RELEASE_WORD, raising=False)
    root = str(tmp_path)
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

    def git(*cmd):
        subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.com"] + list(cmd),
                       check=True, env=env, capture_output=True, timeout=30)
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "release")
    due = _row("DUE", "")
    w = _w(ran, BUILT, due, *OWED)
    assert G.faults(w) == [] and G.release_gate(w, root) == []                   # a branch: owed, printed, not red
    assert [x for x in G.owed(w)[1] if x.startswith("DUE ")], G.owed(w)
    git("tag", "v0.1.0")
    got = G.release_gate(w, root)
    assert [x.split()[0] for x in got] == ["DUE", "HELDTOO:", "PROOF"], got      # the tag's head: held by each
    left = [r for r in OWED if r["id"] not in ("HELDTOO", "PROOF")]              # built and proven: a tag may go out
    assert G.release_gate(_w(ran, BUILT, *left), root) == []
    git("tag", "-d", "v0.1.0")
    monkeypatch.setenv(G.RELEASE_WORD, "v0.1.0")                                 # the release step says its tag
    assert G.release_gate(w, root) == got


def test_G21_14_P320_a_tag_that_could_not_be_read_is_not_taken_for_a_branch(ran, tmp_path, monkeypatch):
    """Three answers at the release gate: a tag, no tag, and "could not be read". In a git checkout whose tags git does
    not give, the gate is red and says so; where there is no git checkout at all (a copied tree) it asks nothing."""
    monkeypatch.delenv(G.RELEASE_WORD, raising=False)
    root = tmp_path / "tree"
    root.mkdir()
    w = _w(ran, BUILT, _row("DUE", ""))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    assert G.release_gate(w, str(root)) == []                                    # no .git: not a checkout
    subprocess.run(["git", "init", "-q", str(root)], check=True, capture_output=True, timeout=30)
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q",
                    "--allow-empty", "-m", "a branch"], check=True, capture_output=True, timeout=30)
    assert G.release_gate(w, str(root)) == []                                    # read, and no tag: a branch
    want = "the tags on this commit could not be read"
    if os.name != "nt":                                                          # a git that fails, whatever it is asked
        bad = tmp_path / "bad"
        bad.mkdir()
        (bad / "git").write_text("#!/bin/sh\nexit 1\n")
        (bad / "git").chmod(0o755)
        with monkeypatch.context() as m:
            m.setenv("PATH", str(bad))
            assert G.release_gate(w, str(root)) == [want + ": git answered with exit code 1"]
    with monkeypatch.context() as m:
        m.setenv("PATH", str(tmp_path / "nothing"))
        assert G.release_gate(w, str(root)) == [want + ": no git on the PATH"]
    (root / ".git" / "HEAD").unlink()                                            # a checkout git does not read
    got = G.release_gate(w, str(root))
    assert len(got) == 1 and got[0].startswith(want + ": git answered with exit code "), got


def test_G21_14_P320_a_red_first_mark_names_a_row_not_yet_due_and_is_strict(ran):
    ok = [("t.py:1", f"red first: {LATER}", True)]
    assert G.faults(_w(dict(ran, red_first=ok), RED_FIRST)) == []
    assert G.faults(_w(dict(ran, red_first=[("t.py:1", "fails on purpose, with a file", True)]), BUILT)) == []
    for mark, row in ((("t.py:1", f"red first: {LATER}", False), RED_FIRST), (("t.py:1", "slow", True), RED_FIRST),
                      (("t.py:1", None, True), RED_FIRST), (ok[0], BUILT),
                      (("t.py:1", "fails on purpose", False), BUILT),
                      (ok[0], _row(LATER, "test_G1_1_passes"))):
        got = G.faults(_w(dict(ran, red_first=[mark]), row))
        assert len(got) == 1 and got[0].startswith("t.py:1: an xfail is strict"), (mark, got)
    assert [(r, s) for _, r, s in ran["red_first"]] == [(f"red first: {LATER}, due in 0.2.0", True)]
    here = G.red_first_marks(os.path.join(G.ROOT, "tests"))
    assert G.red_first_problems(dict(G._rows_world(), red_first=here)) == []


def test_G21_14_P320_the_join_prints_what_is_owed_in_a_block_of_its_own_and_stays_green(tmp_path):
    (tmp_path / ".claude-plugin").mkdir()
    (tmp_path / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "0.1.0"}), encoding="utf-8")
    leg = tmp_path / "leg.json"

    def join(outcome, *rows):
        (tmp_path / "PROMISES.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
        leg.write_text(json.dumps({"platform": "linux", "outcomes": {"test_G1_1_red_first": outcome,
                                                                      "test_G1_1_passes": "passed"}}), encoding="utf-8")
        return gate_join.join([str(leg)], 1, str(tmp_path))
    code, said = join("xfailed", BUILT, RED_FIRST, _row("NEXT", "", "0.2.0"))
    assert (code, said[:-1]) == (0, ["owed, not a fault: 2 rows", "not yet due (after 0.1.0), no test yet: NEXT",
                                     f"{LATER}: not yet due, its test is red first (due in 0.2.0)"]), said
    assert join("failed", BUILT, RED_FIRST)[0] == 1                              # a red that no mark names
    assert join("xfailed", BUILT, _row(LATER, "test_G1_1_red_first"))[0] == 1    # its own version: a fault


def test_G21_14_P320_the_owed_block_is_printed_at_the_end_of_the_run_and_no_step_hides_a_failure(monkeypatch):
    class Said(list):
        def write_sep(self, sep, title):
            self.append(title)

        def write_line(self, line):
            self.append(line)
    said = Said()
    monkeypatch.setattr(conftest, "OWED_SAID", ["owed, not a fault: 1 row", "NEXT"])
    conftest.pytest_terminal_summary(said, 0, None)
    assert said[:2] == ["owed, not a fault: 1 row", "NEXT"]
    flow = G._read(os.path.join(".github", "workflows", "tests.yml"))
    for hides in ("continue-on-error", "|| true", "|| :", "set +e"):
        assert hides not in flow, f"tests.yml has {hides}: a job could be green while its gate said FAILED"
