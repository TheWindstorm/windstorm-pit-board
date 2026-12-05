"""P193 (G20.6): the test workflow has a Windows job that runs the whole suite as the other jobs do.

On GitHub's Windows runner the whole suite once stopped at collection (2026-12-05, 20 and then 21 files), and the
0.1.5 and 0.1.6 branches had no Windows job, so the suite as a whole had never run on Windows. This test reads the
workflow: the job, its runner by name, the lowest and the highest Python of the matrix, the whole-suite step with no
file left out, and the report check after it."""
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


def test_G20_6_P193_the_reader_finds_each_thing_missing():
    with open(WORKFLOW, encoding="utf-8") as f:
        good = f.read()
    assert windows_problems(good) == []
    cases = {
        "no job runs on a Windows runner": good.replace("runs-on: windows-2025", "runs-on: windows-latest"),
        "no Python 3.9": good.replace('python: ["3.9", "3.13"]', 'python: ["3.13"]'),
        "no Python 3.13": good.replace('python: ["3.9", "3.13"]', 'python: ["3.9"]'),
        "leaves tests out": good.replace("--junitxml=report.xml tests/\n        env:\n          COLUMNS: \"4096\"\n"
                                         "      - run: python -I tests/report_check.py report.xml tests/\n  skills:",
                                         "--junitxml=report.xml --ignore=tests/x.py tests/\n        env:\n"
                                         "          COLUMNS: \"4096\"\n      - run: python -I tests/report_check.py "
                                         "report.xml tests/\n  skills:"),
        "not the report check": good.replace("      - run: python -I tests/report_check.py report.xml tests/\n  skills:",
                                             "  skills:"),
    }
    for want, text in cases.items():
        assert text != good, want                                      # the plant took
        assert any(want in p for p in windows_problems(text)), (want, windows_problems(text))
