"""P242 (G21.14): the join after every leg. Standard library only, so it runs with python -I and never loads the
suite's own set-up (conftest), and the gate (test_g21_promises.py) reads a runner's report with the same rules.

Each leg, after its tests, whatever they said:

    python -I tests/gate_join.py leg report.xml leg.json

turns the test runner's own JUnit report into a leg report: the leg's system (sys.platform) and, for every test, its
outcome there. A test run as several cases is failed if any case failed, xfailed (red first, and marked so: P320) if
none failed and one was, passed if one passed, and skipped only when every case was skipped (P240). A leg with no readable report writes nothing; its upload then fails.

Then one job, after every leg, however each ended:

    python -I tests/gate_join.py join --expect N legs/*/leg.json

reads PROMISES.json and the version from the checkout it runs in, and fails (exit 1) unless it read N leg reports and
every row that names a test has that test reported passed on at least one leg: by the name the row's test_on gives for
that leg's system, else its own test. A row replaced by a later row from its version on is not asked for its own test
(the later row is asked for its own). A cancelled leg, or one that wrote no report, is never a pass.

P266: a row whose promise is a claim about one or more systems names them in its own field, systems, as sys.platform
values. Such a row passes only where its test passed on a leg of EACH system it names; a pass on another system never
carries it, and the join names each system it has not passed on. A row whose promise names Windows, macOS or Linux and
has no systems field fails the join, so a claim is never missed. A row due after the checkout's version whose test
passed on a leg but not yet on a system it names is printed, with that system and the version it is due in, at every
run: a note, and a fault by itself in that version. A row with no test that is due after the checkout's version is
named as not yet due (a note, not a fault). A test that sets the system's name by hand is never a test_on name (the
gate, tests/test_g21_promises.py, says so).
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OWED = "owed, not a fault"                                      # P320: the heading of what is printed and never red
FAILED_LINES = 40                                               # P209: what a failed case carries
PLACE = re.compile(r"(?:.*[\\/])?([^\\/:]+\.py):([0-9]+): ")       # P170: "folder/test_x.py:12: the reason"
REPLACED = re.compile(r"Replaced in ([0-9]+\.[0-9]+\.[0-9]+) by (P[0-9]+)\b")
PLATFORMS = ("win32", "darwin", "linux")                     # sys.platform values: test_on's keys, systems' items
NAMES_A_SYSTEM = re.compile(r"\b(Windows|macOS|Macs?|Linux)\b")   # P266: a promise that names one needs systems


def systems_problems(r):
    """P266: systems, when given, lists sys.platform values, each once; a promise that names a system needs it."""
    s = r.get("systems")
    if s is None:
        named = sorted(set(NAMES_A_SYSTEM.findall(r.get("promise") or "")))
        return [f"{r.get('id')}: its promise names {', '.join(named)} and the row has no systems field (the "
                "sys.platform values its claim is about)"] if named else []
    if not (isinstance(s, list) and s and all(x in PLATFORMS for x in s) and len(set(s)) == len(s)):
        return [f"{r.get('id')}: systems, when given, lists sys.platform values ({', '.join(PLATFORMS)}), each once"]
    return []


def _due_after(r, version):
    """P266: the row is due in a version after this checkout's: what it has not yet passed is named, not a fault."""
    return bool(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", str(r.get("ship_in", "")))) and _v(r["ship_in"]) > version


def _v(s):
    return tuple(int(x) for x in s.split("."))


def gate_version(root):
    """The version whose rows the gate asks for. P341: a tree that is not the release states X.Y.Z-dev; its gate asks for
    the last release's rows, the one CHANGELOG.md's top dated heading names, and for X.Y.Z's from the release commit on."""
    v = _load(os.path.join(root, ".claude-plugin", "plugin.json"))["version"]
    if v.endswith("-dev"):
        with open(os.path.join(root, "CHANGELOG.md"), encoding="utf-8") as f:
            v = re.search(r"^## ([0-9]+\.[0-9]+\.[0-9]+) \([0-9]{4}-[0-9]{2}-[0-9]{2}\)\s*$", f.read(), re.M).group(1)
    return _v(v)


def asked(r, w):
    """The test the gate asks of row r on this leg, and why: the name test_on gives for w's platform (a sys.platform
    value), when the row gives one; else the row's 'test'. A test that can run on one system only is named there."""
    on = r.get("test_on")
    name = on.get(w.get("platform", sys.platform)) if isinstance(on, dict) else None
    if isinstance(name, str) and name.strip():
        return name, "test_on"
    return r.get("test") or "", "test"


def replaced_by(r, w):
    """(version, the replacing row) when r carries a 'replaced' of the right form naming a row; else None."""
    m = REPLACED.match(r["replaced"]) if isinstance(r.get("replaced"), str) else None
    by = next((x for x in w["doc"]["rows"] if m and x.get("id") == m.group(2)), None)
    return (_v(m.group(1)), by) if m and by is not None else None


def junit_cases(report, names=None):
    """{test name: [(its case, ("passed",) | ("skipped", reason) | ..., where it was skipped)]} from a JUnit report, for
    the names given (every test when None): each case by itself (P170), its name what stands in the brackets. Where: the
    file's name and the line, as the runner wrote them before the reason; ("", 0) where it wrote none.
    Raises OSError or ET.ParseError when the report cannot be read."""
    cases = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        base, _, its = case.get("name", "").partition("[")
        if names is not None and base not in names:
            continue
        skipped, where = case.find("skipped"), None
        bad = [e for e in (case.find("failure"), case.find("error")) if e is not None]
        if bad:
            said = "\n".join(x for e in bad for x in (e.get("message") or "", e.text or "") if x).splitlines()
            got = ("failed", "\n".join(said[-FAILED_LINES:]))
        elif skipped is not None:
            kind = "xfailed" if skipped.get("type") == "pytest.xfail" else "skipped"
            got, where = (kind, (skipped.get("message") or "").strip()), PLACE.match(skipped.text or "")
        else:
            got = ("passed",)
        cases.setdefault(base, []).append((its[:-1], got, (where.group(1), int(where.group(2))) if where else ("", 0)))
    return cases


def junit_outcomes(report, names=None):
    """{test name: ("passed",) | ("skipped", reason) | ("xfailed", reason) | ("failed", its last lines)} from a JUnit
    report, for the names given (every test when None). A test run as several cases ("name[case]") is failed if any case
    failed, else xfailed if one failed as its xfail mark says (P320), else passed if one passed, and skipped only when
    every case was skipped (with the first case's reason).
    Raises OSError or ET.ParseError when the report cannot be read."""
    order = ("failed", "xfailed", "passed", "skipped")
    return {name: min((got for _, got, _ in cases), key=lambda c: order.index(c[0]))
            for name, cases in junit_cases(report, names).items()}


def leg_report(junit, out, platform=None):
    """Write this leg's report: its system and each test's outcome word there (a failed test's lines are left out)."""
    got = junit_outcomes(junit)
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"platform": platform or sys.platform, "outcomes": {n: o[0] for n, o in sorted(got.items())}}, f,
                  indent=1, sort_keys=True)
        f.write("\n")


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def owed_block(n, lines):
    """P320: what is owed, under its own heading with the count of its rows; nothing owed, nothing said."""
    return [f"{OWED}: {n} row{'' if n == 1 else 's'}"] + lines if lines else []


def _reports(n):
    return f"{n} leg report{'' if n == 1 else 's'}"


def _red_first(r, w, legs):
    """P320: due after this checkout's version, its test failed as its xfail mark says on a leg, and failed on none."""
    got = {d["outcomes"].get(asked(r, d)[0]) for d in legs}
    return _due_after(r, w["version"]) and "xfailed" in got and "failed" not in got


def join(paths, expect, root=ROOT):
    """(exit code, the lines to print) for the leg reports at paths, expect of them."""
    said, legs = [], []
    for p in paths:
        try:
            d = _load(p)
            if not (isinstance(d, dict) and isinstance(d.get("platform"), str) and isinstance(d.get("outcomes"), dict)):
                raise ValueError("no platform or outcomes")
            legs.append(d)
        except (OSError, ValueError) as e:
            said.append(f"{p}: not a leg report ({e.__class__.__name__}), so that leg is not a pass")
    if len(paths) != expect or not paths:
        said.append(f"{_reports(len(paths))}, {expect} expected")
    w = {"doc": _load(os.path.join(root, "PROMISES.json")),
         "version": gate_version(root)}
    asked_rows, passed, later, later_on = [], 0, [], []
    for r in w["doc"]["rows"]:
        bad = systems_problems(r)                        # P266
        said += bad
        rep = replaced_by(r, w)
        if rep and w["version"] >= rep[0]:
            continue                                     # the row that replaced it is asked for its own test
        names = {asked(r, {"platform": d["platform"]})[0] for d in legs} | {asked(r, {"platform": None})[0]}
        if not any(names):
            if _due_after(r, w["version"]):
                later.append(r["id"])                    # P266: named, not a fault
            continue
        asked_rows.append(r["id"])
        systems = r.get("systems") if not bad and isinstance(r.get("systems"), list) else None
        if systems:                                      # P266: a pass on each system it names, by that leg's name
            missing = [s for s in systems if not any(d["platform"] == s and d["outcomes"].get(asked(r, d)[0]) == "passed"
                                                     for d in legs)]
            if not missing:
                passed += 1
            elif _due_after(r, w["version"]) and any(d["outcomes"].get(asked(r, d)[0]) == "passed" for d in legs):
                passed += 1                              # P266: named every run, with its systems and version
                later_on.append(f"{r['id']}: not yet due there, its test has not passed on {', '.join(missing)} "
                                f"(due in {r['ship_in']})")
            elif _red_first(r, w, legs):
                later_on.append(f"{r['id']}: not yet due, its test is red first (due in {r['ship_in']})")
            else:
                per = [p + " " + str(sum(d["platform"] == p for d in legs)) for p in sorted({d["platform"] for d in legs})]
                said.append(f"{r['id']}: its test has not passed on {', '.join(missing)}, which its systems name "
                            f"(leg reports: {', '.join(per) or 'none'})")
        elif any(d["outcomes"].get(asked(r, d)[0]) == "passed" for d in legs):
            passed += 1
        elif _red_first(r, w, legs):
            later_on.append(f"{r['id']}: not yet due, its test is red first (due in {r['ship_in']})")
        else:
            said.append(f"{r['id']}: its test passed on none of the {_reports(len(legs))} "
                        f"({', '.join(d['platform'] for d in legs)})")
    notes = [f"not yet due (after {'.'.join(map(str, w['version']))}), no test yet: {', '.join(later)}"] if later else []
    said.append(f"{passed} of {len(asked_rows)} rows with a test passed on at least one of {_reports(len(legs))} "
                f"({expect} expected)")
    notes = owed_block(len(later) + len(later_on), notes + later_on)                                      # P320
    return (1 if len(said) > 1 else 0), said[:-1] + notes + said[-1:]


def main(argv):
    if argv[:1] == ["leg"] and len(argv) == 3:
        try:
            leg_report(argv[1], argv[2])
        except (OSError, ET.ParseError) as e:
            print(f"GATE: {argv[1]} cannot be read ({e.__class__.__name__}): no leg report written", file=sys.stderr)
            return 1
        return 0
    if argv[:2] == ["join", "--expect"] and len(argv) >= 3 and argv[2].isdigit():
        code, said = join(argv[3:], int(argv[2]))
        for x in said:
            print(("GATE: " if code and x is not said[-1] else "") + x)
        return code
    print("usage: gate_join.py leg REPORT.xml OUT.json | gate_join.py join --expect N LEG.json...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
