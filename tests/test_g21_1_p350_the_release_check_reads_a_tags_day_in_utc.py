"""P350 (G21.1): the release check reads the tag's day the same whatever offset the tag carries.

Read 2026-12-21 in the check: P190 compared the top dated CHANGELOG.md heading with the day git records on the tag, in
the offset the tag carries. One moment is one day in one offset and the next day in another, so whether a tag passed
in the hours around midnight hung on the clock setting of the machine that made it. The day is now read in UTC, the
one time zone the plan names for release days (G21.1).
"""
import os
import shutil
import subprocess

import pytest

import test_g21_versions as gate

# one moment written in three offsets, on both sides of midnight in UTC; the day it is in UTC, and the other day
MOMENTS = [
    ("half past midnight in UTC", "2026-11-25", "2026-11-24",
     ["2026-11-24T19:30:00-05:00", "2026-11-25T00:30:00+00:00", "2026-11-25T09:30:00+09:00"]),
    ("half an hour before midnight in UTC", "2026-11-24", "2026-11-25",
     ["2026-11-24T18:30:00-05:00", "2026-11-24T23:30:00+00:00", "2026-11-25T08:30:00+09:00"])]


@pytest.mark.skipif(not shutil.which("git"), reason="no git here")
@pytest.mark.parametrize("annotated", [True, False], ids=["an annotated tag", "a tag with no tagger"])
def test_G21_1_P350_one_moment_in_three_offsets_gets_one_answer(tmp_path, monkeypatch, annotated):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))                       # P51: git runs with the test's home
    monkeypatch.setenv("TZ", "JST-9")                                        # nor does the reader's own zone count
    env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@example.invalid", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    faults, n = [], 0
    for name, day, other, written in MOMENTS:
        for heading in (day, other):
            want = [] if heading == day else [
                f"CHANGELOG.md's top dated heading 0.1.2 names {other}; tag v0.1.2 was made {day} in UTC, the time zone "
                "of a release's day"]
            for when in written:
                n += 1
                src = gate._tree(tmp_path / f"src{n}", changelog=(f"## 0.1.2 ({heading})", "## 0.1.1 (2026-11-22)"))
                gate._rows(src, {"id": "P1", "ship_in": "0.1.2", "proven": "a stock machine, 0.1.2, 2026-11-23"})
                # an annotated tag's own day is the tagger's: its commit is days older, and is not what is read
                made = dict(env, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE="2026-11-20T12:00:00+00:00" if annotated else when)
                tag = ["tag", "-a", "-m", "release", "v0.1.2"] if annotated else ["tag", "v0.1.2"]
                for cmd, e in ((["init", "-q", "-b", "main"], made), (["add", "-A"], made),
                               (["commit", "-q", "-m", "release"], made), (tag, dict(made, GIT_COMMITTER_DATE=when))):
                    subprocess.run(["git", "-C", src] + cmd, check=True, env=e, capture_output=True, timeout=60)
                there = str(tmp_path / f"clone{n}")
                subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", "v0.1.2", "file://" + src, there],
                               check=True, env=env, capture_output=True, timeout=60)
                got = gate.release_step_problems(there, "v0.1.2")
                if got != want:
                    faults.append(f"{name}, written {when}, heading {heading}: the release step says {got}, not {want}")
    assert not faults, f"{len(faults)} faults of {n}\n" + "\n".join(faults)
