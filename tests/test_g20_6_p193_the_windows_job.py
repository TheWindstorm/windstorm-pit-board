"""P193 (G20.6): the test workflow has a Windows job that runs the whole suite as the other jobs do.

On GitHub's Windows runner the whole suite once stopped at collection (2026-12-05, 20 and then 21 files), and the
0.1.5 and 0.1.6 branches had no Windows job, so the suite as a whole had never run on Windows. This test reads the
workflow: the job, its runner by name, the lowest and the highest Python of the matrix, the whole-suite step with no
file left out, and the report check after it.

A skip on Windows marks one test, never a file: so no test file skips or leaves itself out as it is read (a
module-level pytest.skip or importorskip, a pytestmark that skips), and no conftest leaves a file out of collection.
A second reader reads each file's top level for those forms."""
import ast
import glob
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "tests.yml")
LEAVES_OUT = ("--ignore", "--deselect", "-k", "--lf", "--last-failed", "-x", "--exitfirst", "--maxfail")


def _jobs(text):
    """{job name: its text} for the jobs: block."""
    body = text[text.index("\njobs:\n") + len("\njobs:\n"):]
    parts = re.split(r"(?m)^  ([A-Za-z0-9_-]+):\n", body)
    return dict(zip(parts[1::2], parts[2::2]))


def windows_problems(text):
    """What keeps the Windows job from running the whole suite, in words; [] when nothing does."""
    jobs = _jobs(text)
    win = [n for n, j in jobs.items() if re.search(r"(?m)^    runs-on: windows-[0-9]+(\.[0-9]+)?\s*$", j)]
    if not win:
        return ["no job runs on a Windows runner named by its image"]
    job, problems = jobs[win[0]], []
    pythons = re.findall(r'"(3\.[0-9]+)"', re.search(r"(?m)^        python: (\[.*\])", job).group(1)) \
        if re.search(r"(?m)^        python: (\[.*\])", job) else []
    whole = re.search(r'python: \["3\.9", "3\.10", "3\.13"\]', text)
    for want in ("3.9", "3.13"):
        if want not in pythons:
            problems.append(f"the Windows job has no Python {want} (the matrix's {'lowest' if want == '3.9' else 'highest'})")
    if not whole:
        problems.append("the matrix this reads its lowest and highest Python from is not there")
    steps = re.findall(r"(?m)^      - run: python -m pytest (.*)$", job)
    whole_steps = [s for s in steps if s.split()[-1] == "tests/"]
    if not whole_steps:
        problems.append("the Windows job has no step that runs pytest over tests/")
    for s in whole_steps:
        words = s.split()
        if "--junitxml=report.xml" not in words:
            problems.append("the whole-suite step writes no report.xml")
        left = [w for w in words if w.split("=")[0] in LEAVES_OUT]
        if left:
            problems.append(f"the whole-suite step leaves tests out: {' '.join(left)}")
        rest = job[job.index(s) + len(s):]
        nxt = re.search(r"(?m)^      - (.*)$", rest)
        if not nxt or nxt.group(1) != "run: python -I tests/report_check.py report.xml tests/":
            problems.append("the step after the whole suite is not the report check")
    return problems


def test_G20_6_P193_the_windows_job_runs_the_whole_suite():
    with open(WORKFLOW, encoding="utf-8") as f:
        assert windows_problems(f.read()) == []


def _last(text, old, new):
    """text with the last occurrence of old made new (unchanged when old is not there)."""
    i = text.rfind(old)
    return text if i < 0 else text[:i] + new + text[i + len(old):]


def test_G20_6_P193_the_reader_finds_each_thing_missing():
    with open(WORKFLOW, encoding="utf-8") as f:
        good = f.read()
    assert windows_problems(good) == []
    cases = {
        "no job runs on a Windows runner": good.replace("runs-on: windows-2025", "runs-on: windows-latest"),
        "no Python 3.9": good.replace('python: ["3.9", "3.13"]', 'python: ["3.13"]'),
        "no Python 3.13": good.replace('python: ["3.9", "3.13"]', 'python: ["3.9"]'),
        # the Windows job is the last of the test jobs: its whole-suite step and report check are the last of each
        "leaves tests out": _last(good, "--junitxml=report.xml tests/", "--junitxml=report.xml --ignore=tests/x.py tests/"),
        "not the report check": _last(good, "      - run: python -I tests/report_check.py report.xml tests/\n", ""),
    }
    for want, text in cases.items():
        assert text != good, want                                      # the plant took
        assert any(want in p for p in windows_problems(text)), (want, windows_problems(text))


WHOLE_FILE = ("skip", "importorskip")
LEAVE_OUT = ("collect_ignore", "collect_ignore_glob", "pytest_ignore_collect")


def _top_level(tree):
    """The nodes a module runs as it is read: its body, into if, try and with, never into a def, class or lambda."""
    todo = list(tree.body)
    while todo:
        node = todo.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(node))


def _names(node):
    """Every attribute and name in a node, e.g. pytest.mark.skipif(...) gives pytest, mark, skipif."""
    return {n.attr if isinstance(n, ast.Attribute) else n.id for n in ast.walk(node) if isinstance(n, (ast.Attribute, ast.Name))}


def whole_file_skips(name, text):
    """How the file skips or leaves out more than one test as it is read, in words; [] when it does not."""
    found = []
    for node in _top_level(ast.parse(text, name)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in WHOLE_FILE \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "pytest":
            found.append(f"{name}:{node.lineno}: pytest.{node.func.attr} as the file is read skips the whole file")
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            named = {t.id for t in targets if isinstance(t, ast.Name)}
            if "pytestmark" in named and _names(node.value) & {"skip", "skipif"}:
                found.append(f"{name}:{node.lineno}: a pytestmark that skips marks every test of the file")
            if named & set(LEAVE_OUT):
                found.append(f"{name}:{node.lineno}: {sorted(named & set(LEAVE_OUT))[0]} leaves files out of collection")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in LEAVE_OUT:
            found.append(f"{name}:{node.lineno}: {node.name} leaves files out of collection")
    return found


def test_G20_6_P193_no_test_file_skips_or_leaves_out_more_than_one_test_as_it_is_read():
    files = sorted(glob.glob(os.path.join(ROOT, "tests", "*.py")))
    assert len(files) > 100 and any(f.endswith("conftest.py") for f in files)            # the reader has its object
    found = []
    for path in files:
        with open(path, encoding="utf-8") as f:
            found += whole_file_skips(os.path.basename(path), f.read())
    assert found == []


def test_G20_6_P193_the_whole_file_reader_finds_each_form():
    good = 'import os\nimport pytest\nONE = pytest.mark.skipif(os.name == "nt", reason="why")\n\n\n' \
           '@ONE\ndef test_a():\n    pytest.skip("this test only")\n    pytest.importorskip("fcntl")\n'
    assert whole_file_skips("good.py", good) == []                                     # one test's skip stands
    planted = {
        "pytest.skip as the file is read": 'if os.name == "nt":\n    pytest.skip("no", allow_module_level=True)\n',
        "pytest.importorskip as the file is read": 'fcntl = pytest.importorskip("fcntl")\n',
        "pytest.importorskip as the file is read ": 'try:\n    import pty\nexcept ImportError:\n    pytest.importorskip("pty")\n',
        "a pytestmark that skips": 'pytestmark = pytest.mark.skipif(os.name == "nt", reason="no")\n',
        "a pytestmark that skips ": 'pytestmark = [pytest.mark.slow, pytest.mark.skip(reason="no")]\n',
        "collect_ignore leaves files out": 'collect_ignore = ["test_x.py"]\n',
        "collect_ignore_glob leaves files out": 'collect_ignore_glob = ["*_posix.py"]\n',
        "pytest_ignore_collect leaves files out": 'def pytest_ignore_collect(collection_path):\n    return True\n',
    }
    for want, extra in planted.items():
        found = whole_file_skips("planted.py", good + extra)
        assert len(found) == 1 and want.strip() in found[0], (want, found)


# 52 (n), 2026-12-12: reading the workflow is not reading the outcome. On run 48961301633 (c1ed3ec) both Windows legs
# failed the same 260 tests, 258 of them on Windows only, and the join still passed: it asks only that each row's test
# passed on one leg. The join now also fails for every test a Windows leg reports failed, but the two release gates
# (red on every leg until the head is a release head). A test that cannot run there is skipped by name, so it is never
# failed. The two reports below are that run's own leg reports (artifacts leg-Windows-3.13 and leg-Linux-3.13), packed.
LEGS_C1ED3EC = os.path.join(ROOT, "tests", "fixtures", "legs-c1ed3ec")
LEG_SUMS = {"leg-Windows-3.13.json": "e46b166dccc0459007f7af72a3a016e89248c8149c754e29eb1061b0742b9c21",
            "leg-Linux-3.13.json": "079e3f436edd38f0fc9a0642a3d7bfee87649c7aee0b22ba86f0b31efacd845a"}
RELEASE_GATES = ("test_G21_14_no_version_ships_while_a_promise_due_in_it_is_not_built",
                 "test_G21_14_the_version_after_needs_proof_on_a_real_machine")


def _real_legs(tmp_path):
    import gzip
    import hashlib
    out = []
    for name, want in sorted(LEG_SUMS.items()):
        with open(os.path.join(LEGS_C1ED3EC, name + ".gz"), "rb") as f:
            data = gzip.decompress(f.read())
        assert hashlib.sha256(data).hexdigest() == want, f"{name} is not the run's own report"
        (tmp_path / name).write_bytes(data)
        out.append(str(tmp_path / name))
    return out


def _windows_lines(said):
    return [x for x in said if "(win32)" in x and "not skipped by name" in x]


def test_G20_6_P193_a_test_a_windows_leg_failed_and_did_not_skip_by_name_fails_the_join(tmp_path):
    import importlib
    import json
    gj = importlib.import_module("gate_join")
    code, said = gj.join(_real_legs(tmp_path), 2, ROOT)
    win = _windows_lines(said)
    assert code == 1 and len(win) == 1, said
    assert ": 258 tests failed on this Windows leg that are not skipped by name:" in win[0], win
    assert not any(g in win[0] for g in RELEASE_GATES), win
    # planted: one failed Windows test is named; skipped by name it is not; the release gates and a Linux leg's
    # failure are not this rule's
    for case, outcomes, platform, named in (
            ("a failed test", {"test_G1_1_a": "failed", "test_G1_1_b": "passed"}, "win32", ["test_G1_1_a"]),
            ("skipped by name", {"test_G1_1_a": "skipped", "test_G1_1_b": "passed"}, "win32", []),
            ("the release gates", dict({g: "failed" for g in RELEASE_GATES}, test_G1_1_b="passed"), "win32", []),
            ("a linux leg", {"test_G1_1_a": "failed", "test_G1_1_b": "passed"}, "linux", [])):
        leg = tmp_path / f"{case.replace(' ', '-')}.json"
        leg.write_text(json.dumps({"platform": platform, "outcomes": outcomes}), encoding="utf-8")
        win = _windows_lines(gj.join([str(leg)], 1, ROOT)[1])
        if named:
            assert len(win) == 1 and win[0].endswith(": " + ", ".join(named)) and ": 1 test failed" in win[0], (case, win)
        else:
            assert win == [], (case, win)
