"""P266 (G21.14): a row whose promise is a claim about one or more systems names them in a field of its own, systems,
as sys.platform values, and the join counts it only where its test (by the name test_on gives for that system, else
its own) passed on a leg of each system it names: a pass on another system never carries it. A row whose promise names
Windows, macOS or Linux and has no such field fails the gate and the join, so a claim is never missed. A row not yet
built, due after the checkout's version, is named as not yet due. The join names each row and the system it has not
passed on. Planted here as P242's tests plant a checkout and its leg reports; no nested test run is started."""
import importlib
import json

from test_g21_14_p242_a_join_reads_every_leg import LEGS, _junit

ROW = {"codon": "G1.1", "ship_in": "0.1.0", "promise": "planted"}


def _world(tmp_path, rows, legs=LEGS):
    root = tmp_path / "checkout"
    (root / ".claude-plugin").mkdir(parents=True)
    (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "0.1.0"}), encoding="utf-8")
    full = [dict(ROW, owner="maintainer", first_ship_in=r.get("ship_in", "0.1.0"), seen="planted", **r) for r in rows]
    (root / "PROMISES.json").write_text(json.dumps({"rows": full, "declined": []}), encoding="utf-8")
    gj, reports = importlib.import_module("gate_join"), []
    for leg, (platform, tests) in sorted(legs.items()):
        _junit(tmp_path / f"{leg}.xml", tests)
        out = tmp_path / "legs" / leg / "leg.json"
        out.parent.mkdir(parents=True)
        gj.leg_report(str(tmp_path / f"{leg}.xml"), str(out), platform=platform)
        reports.append(str(out))
    return gj, str(root), reports


def test_G21_14_P266_a_row_counts_only_where_its_test_passed_on_each_system_it_names(tmp_path):
    # test_G1_1_on_linux_only passed on linux and was skipped on win32 (P242's legs)
    gj, root, legs = _world(tmp_path / "one", [{"id": "PA", "test": "test_G1_1_on_linux_only"}])
    assert gj.join(legs, 2, root)[0] == 0                                   # no systems: a pass on any leg, as before
    gj, root, legs = _world(tmp_path / "two", [{"id": "PA", "test": "test_G1_1_on_linux_only",
                                                "promise": "On Windows and on Linux, planted.",
                                                "systems": ["linux", "win32"]}])
    code, said = gj.join(legs, 2, root)
    assert code == 1 and said[:-1] == ["PA: its test has not passed on win32, which its systems name "
                                       "(leg reports: linux 1, win32 1)"], said
    assert said[-1] == "0 of 1 rows with a test passed on at least one of 2 leg reports (2 expected)", said
    # by the name test_on gives on win32, and its own test on linux: passed on each system it names
    gj, root, legs = _world(tmp_path / "three", [{"id": "PB", "test": "test_G1_1_stood_in", "promise": "On Windows.",
                                                  "test_on": {"win32": "test_G1_1_on_windows_itself"},
                                                  "systems": ["win32", "linux"]}])
    assert gj.join(legs, 2, root) == (0, ["1 of 1 rows with a test passed on at least one of 2 leg reports "
                                          "(2 expected)"])
    gj, root, legs = _world(tmp_path / "four", [{"id": "PC", "test": "test_G1_1_runs_everywhere",
                                                 "promise": "On a Mac.", "systems": ["darwin"]}])
    code, said = gj.join(legs, 2, root)                                     # no darwin leg read: never a pass there
    assert code == 1 and said[0] == ("PC: its test has not passed on darwin, which its systems name "
                                     "(leg reports: linux 1, win32 1)"), said


def test_G21_14_P266_a_promise_that_names_a_system_needs_the_field_and_the_field_holds_platform_values(tmp_path):
    gate = importlib.import_module("test_g21_promises")
    for promise, named in (("Windows says so.", "Windows"), ("On macOS and Linux alike.", "Linux, macOS"),
                           ("A Mac keeps it.", "Mac")):
        gj, root, legs = _world(tmp_path / named.replace(", ", "-"), [{"id": "PD", "test": "test_G1_1_runs_everywhere",
                                                                        "promise": promise}])
        code, said = gj.join(legs, 2, root)
        line = (f"PD: its promise names {named} and the row has no systems field (the sys.platform values its claim "
                "is about)")
        assert code == 1 and said[0] == line, said
        assert gate.systems_problems({"id": "PD", "promise": promise}) == [line]
    for bad in (["windows"], [], "win32", ["win32", "win32"]):
        assert gate.systems_problems({"id": "PE", "promise": "On Windows.", "systems": bad}) == [
            "PE: systems, when given, lists sys.platform values (win32, darwin, linux), each once"], bad
    assert gate.systems_problems({"id": "PF", "promise": "planted"}) == []
    assert gate.systems_problems({"id": "PF", "promise": "On Windows.", "systems": ["win32"]}) == []


def test_G21_14_P266_a_row_not_yet_built_and_due_later_is_named_as_not_yet_due(tmp_path):
    gj, root, legs = _world(tmp_path, [{"id": "PA", "test": "test_G1_1_runs_everywhere"},
                                       {"id": "PG", "test": "", "ship_in": "0.1.1"},
                                       {"id": "PH", "test": "", "ship_in": "0.2.0"}])
    assert gj.join(legs, 2, root) == (0, ["owed, not a fault: 2 rows",                                 # P320: its heading
                                          "not yet due (after 0.1.0), no test yet: PG, PH",
                                          "1 of 1 rows with a test passed on at least one of 2 leg reports "
                                          "(2 expected)"])


def test_G21_14_P266_a_row_due_later_is_named_where_it_has_not_passed_and_is_a_fault_in_its_own_version(tmp_path):
    """A row due after the checkout's version, whose test has passed on a leg but not on each system it names, is
    printed every run with each such system and the version it is due in, and is no fault. In the version it is due in,
    the same row is a fault by itself: nothing is moved by hand. A row due later whose test passed on no leg is a fault,
    as before."""
    row = {"id": "PJ", "test": "test_G1_1_on_linux_only", "promise": "On Windows and on Linux, planted.",
           "systems": ["win32", "linux"], "ship_in": "0.1.1"}
    gj, root, legs = _world(tmp_path / "later", [row])
    assert gj.join(legs, 2, root) == (0, ["owed, not a fault: 1 row",
                                          "PJ: not yet due there, its test has not passed on win32 (due in 0.1.1)",
                                          "1 of 1 rows with a test passed on at least one of 2 leg reports "
                                          "(2 expected)"])
    gj, root, legs = _world(tmp_path / "due", [dict(row, ship_in="0.1.0")])
    code, said = gj.join(legs, 2, root)
    assert code == 1 and said[0] == ("PJ: its test has not passed on win32, which its systems name "
                                     "(leg reports: linux 1, win32 1)"), said
    gj, root, legs = _world(tmp_path / "none", [dict(row, test="test_G1_1_passes_on_no_leg")])
    code, said = gj.join(legs, 2, root)
    assert code == 1 and said[0].startswith("PJ: its test has not passed on win32, linux"), said


SET_BY_HAND = '''import os
import sys


def _nt(m):
    m.setattr(os, "name", "nt")


def test_G1_1_in_its_body(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")


def test_G1_1_by_its_string(monkeypatch):
    monkeypatch.setattr("os.name", "nt")


def test_G1_1_through_a_helper(monkeypatch):
    _nt(monkeypatch)


def test_G1_1_on_windows_itself():
    assert os.name == os.name
'''


def test_G21_14_P266_a_test_that_sets_the_systems_name_by_hand_is_never_a_test_on_name(tmp_path):
    """SB's ruling: such a test passes the same on every system, so its pass on a system's leg says nothing of that
    system. The gate sees it in the test's own body, by a string, or through a function of its own file."""
    gate = importlib.import_module("test_g21_promises")
    (tmp_path / "test_planted.py").write_text(SET_BY_HAND, encoding="utf-8")
    assert gate.by_hand(str(tmp_path)) == {"test_G1_1_in_its_body", "test_G1_1_by_its_string",
                                           "test_G1_1_through_a_helper"}
    w = {"doc": {"rows": []}, "version": (0, 1, 0), "runner": {}, "twice": [], "always_skipped": set(),
         "platform": "win32", "by_hand": gate.by_hand(str(tmp_path))}
    for t, said in (("test_G1_1_through_a_helper", ["PK: test_on's win32 names test_G1_1_through_a_helper, which "
                                                    "sets the system's name by hand, so its pass says nothing of "
                                                    "win32 (P266)"]),
                    ("test_G1_1_on_windows_itself", [])):
        w["doc"]["rows"] = [dict(ROW, id="PK", test="", ship_in="0.2.0", test_on={"win32": t})]
        w["runner"] = {t: ("passed",)}
        assert [x for x in gate.unbuilt_problems(w) if "by hand" in x] == said, t
