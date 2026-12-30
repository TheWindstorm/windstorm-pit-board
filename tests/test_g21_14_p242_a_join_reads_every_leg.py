"""P242 (G21.14): after every leg has run, one join step reads each leg's report and fails unless every built row has
its test reported passed, by name, on at least one leg; it also fails when a leg's report is missing (a cancelled leg,
or one that wrote no report, is never a pass).

Each leg turns the test runner's own JUnit report into a leg report (tests/gate_join.py leg), read with the gate's own
rules for a test run as several cases. The join (tests/gate_join.py join) reads PROMISES.json and the version from the
checkout it runs in. Here both are planted in a folder of their own; no nested test run is started.
"""
import importlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

A = "P" + str(9998)       # a made row number, built so no text names it: "replaced" names a row by P and digits
ROWS = [  # made row ids: no text names them
    {"id": A, "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_runs_everywhere"},
    {"id": "PB", "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_stood_in",
     "test_on": {"win32": "test_G1_1_on_windows_itself"}},
    {"id": "PC", "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_on_linux_only"},
    {"id": "PD", "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_gone", "replaced": f"Replaced in 0.1.0 by {A}."},
    {"id": "PE", "codon": "G1.1", "ship_in": "0.1.0", "test": ""},                  # no test: nothing to join
]
PLANTED = {"id": "PX", "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_passes_on_no_leg"}
SPLIT = {"id": "PF", "codon": "G1.1", "ship_in": "0.1.0", "test": "test_G1_1_passes_then_fails"}

LEGS = {  # leg: (sys.platform value, {test name: [(outcome, words)] one per case})
    "linux": ("linux", {"test_G1_1_runs_everywhere": [("passed", "")],
                        "test_G1_1_stood_in": [("passed", "")],
                        "test_G1_1_on_linux_only": [("passed", ""), ("skipped", "nothing to check in this case")],
                        "test_G1_1_passes_on_no_leg": [("failed", "assert False")],
                        "test_G1_1_passes_then_fails": [("passed", ""), ("failed", "assert False")]}),
    "windows": ("win32", {"test_G1_1_runs_everywhere": [("passed", "")],
                          "test_G1_1_stood_in": [("passed", "")],
                          "test_G1_1_on_windows_itself": [("passed", "")],
                          "test_G1_1_on_linux_only": [("skipped", "on linux only"), ("skipped", "on linux only")],
                          "test_G1_1_passes_on_no_leg": [("skipped", "on linux only")]}),
}


def _gate_join():
    return importlib.import_module("gate_join")


def _junit(path, tests):
    cases = []
    for name, outcomes in tests.items():
        for i, (kind, words) in enumerate(outcomes):
            inner = {"passed": "", "skipped": f'<skipped message="{words}"/>',
                     "failed": f'<failure message="{words}">{words}</failure>'}[kind]
            cases.append(f'<testcase classname="tests.test_x" name="{name}[{i}]" time="0">{inner}</testcase>')
    path.write_text('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
                    + "".join(cases) + "</testsuite></testsuites>", encoding="utf-8")


def _world(tmp_path, rows):
    root = tmp_path / "checkout"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "0.1.0"}), encoding="utf-8")
    full = [dict(r, owner="maintainer", first_ship_in=r["ship_in"], seen="planted", promise="planted") for r in rows]
    (root / "PROMISES.json").write_text(json.dumps({"rows": full, "declined": []}), encoding="utf-8")
    gj, reports = _gate_join(), []
    for leg, (platform, tests) in sorted(LEGS.items()):
        _junit(tmp_path / f"{leg}.xml", tests)
        out = tmp_path / "legs" / leg / "leg.json"
        out.parent.mkdir(parents=True)
        gj.leg_report(str(tmp_path / f"{leg}.xml"), str(out), platform=platform)
        reports.append(str(out))
    return str(root), reports


def test_G21_14_P242_a_join_after_every_leg_needs_each_built_row_passed_on_one_leg(tmp_path):
    gj = _gate_join()
    root, reports = _world(tmp_path, ROWS + [PLANTED])
    code, said = gj.join(reports, 2, root)
    assert code == 1 and said[:-1] == ["PX: its test passed on none of the 2 leg reports (linux, win32)"], said
    assert said[-1] == "3 of 4 rows with a test passed on at least one of 2 leg reports (2 expected)", said
    root, reports = _world(tmp_path / "without", ROWS)
    assert gj.join(reports, 2, root) == (0, ["3 of 3 rows with a test passed on at least one of 2 leg reports "
                                             "(2 expected)"])
    # PB passed by the name test_on gives on win32 and by its own test elsewhere; PC by one case of two on linux;
    # PD is replaced by a row asked for its own test, so PD's is not asked (it is on no leg); PE names no test.


def test_G21_14_P240_one_failed_case_fails_the_test_on_its_leg_whatever_passed_before_it(tmp_path):
    """P240: a test run as several cases is a pass on a leg only when none of its cases failed there. Its first case
    passed and its second failed, so a reader that takes the first case, or a passed one before a failed one, would
    count it built."""
    gj = _gate_join()
    root, reports = _world(tmp_path, ROWS + [SPLIT])
    with open(reports[0], encoding="utf-8") as f:                                 # the linux leg (legs in name order)
        leg = json.load(f)
    assert leg["platform"] == "linux" and leg["outcomes"]["test_G1_1_passes_then_fails"] == "failed", leg
    code, said = gj.join(reports, 2, root)
    assert code == 1 and said[:-1] == ["PF: its test passed on none of the 2 leg reports (linux, win32)"], said


def test_G21_14_P242_a_leg_report_that_is_missing_or_cannot_be_read_fails_the_join(tmp_path):
    gj = _gate_join()
    root, reports = _world(tmp_path, ROWS)
    code, said = gj.join(reports[:1], 2, root)                                   # one leg cancelled: no report
    assert code == 1 and "1 leg report, 2 expected" in said, said
    assert "PB: its test passed on none of the 1 leg report (linux)" not in said            # it passed there by test
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    code, said = gj.join([reports[0], str(broken)], 2, root)
    assert code == 1 and any(x.startswith(f"{broken}: not a leg report") for x in said), said
    code, said = gj.join(reports, 2, root)
    assert code == 0, said
    assert gj.join([], 0, root)[0] == 1                                              # no report at all is never a pass


def _job(text, name):
    """The lines of one job of the workflow, from its key to the next job's key."""
    m = re.search(rf"^  {re.escape(name)}:\n((?:    .*\n|\n)*)", text, re.M)
    assert m, f"no job {name}"
    return m.group(1)


def test_G21_14_P242_ci_runs_the_join_after_every_leg():
    with open(os.path.join(ROOT, ".github", "workflows", "tests.yml"), encoding="utf-8") as f:
        wf = f.read()
    legs = ("test", "test-mac", "test-windows")
    for leg in legs:
        job = _job(wf, leg)
        step = re.search(r"- if: always\(\)\n\s+run: python -I tests/gate_join\.py leg report\.xml leg\.json\n", job)
        assert step, f"{leg}: no step that always writes its leg report"
        assert re.search(r"uses: actions/upload-artifact@v4\n(?:\s+.*\n)*?\s+if-no-files-found: error", job), leg
    join = _job(wf, "join")
    assert re.search(r"needs: \[test, test-mac, test-windows\]", join) and "if: always()" in join, join
    assert "uses: actions/download-artifact@v4" in join, join
    # eight legs on a pull request (4 Ubuntu, 1 Mac, 3 Windows), ten on a push (4 Ubuntu, 3 Mac, 3 Windows)
    assert ("python -I tests/gate_join.py join --expect ${{ github.event_name == 'pull_request' && 8 || 10 }} "
            "legs/*/leg.json") in join, join
