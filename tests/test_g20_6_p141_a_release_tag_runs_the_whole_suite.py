"""P141 (G20.6): a release tag's push starts the whole suite on GitHub, the same jobs as main's push. Seen 2026-11-26:
the workflow ran on pushes to main and release-* branches and on pull requests, never on a tag, so the suite's
release check, which reads the tag at the commit's head, never ran on GitHub for a release tag.

A tag's push and main's push on one commit are two runs that never wait on or cancel each other: a push's
concurrency group carries the pushed ref beside the commit. The pull request group is not touched. That the tag
before the change started no run, and that the first tag after it started one, are read on GitHub, by job, not
here."""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WF = os.path.join(ROOT, ".github", "workflows", "tests.yml")


def text():
    with open(WF, encoding="utf-8") as f:
        return f.read()


def on_block(t):
    m = re.search(r"^on:\n((?:  .*\n)+)", t, re.M)
    assert m, "no on: block"
    return m.group(1)


def test_G20_6_P141_a_push_of_a_tag_that_begins_with_v_starts_the_workflow():
    block = on_block(text())
    assert re.search(r"^  push:\n    branches: \[main, \"release-\*\"\]\n    tags: \[\"v\*\"\]\n", block, re.M), block
    assert re.search(r"^  pull_request:\n", block, re.M), block
    assert block.count("tags:") == 1 and "tags-ignore" not in block and "branches-ignore" not in block, block


def test_G20_6_P141_a_push_group_carries_the_ref_and_a_pull_request_group_is_as_it_was():
    t = text()
    m = re.search(r"^concurrency:\n  group: \$\{\{ (.*) \}\}\n  cancel-in-progress: (.*)\n", t, re.M)
    assert m, "no concurrency block"
    group, cancel = m.group(1), m.group(2)
    pr, push = group.split(" || ")
    assert pr == ("github.event_name == 'pull_request' && format('{0}-pr-{1}', github.workflow, "
                  "github.event.pull_request.number)"), pr
    assert push == "format('{0}-push-{1}-{2}', github.workflow, github.ref, github.sha)", push
    assert cancel == "${{ github.event_name == 'pull_request' }}", cancel


def test_G20_6_P141_the_mac_jobs_a_tag_runs_are_main_s():
    """The Mac job's Python list asks only whether the event is a pull request, so a tag's push runs every Python, as
    main's push does: no matrix by any other event."""
    t = text()
    assert "github.ref_type" not in t and "refs/tags" not in t and "startsWith(github.ref" not in t
    assert re.search(r"python: \$\{\{ fromJSON\(github\.event_name == 'pull_request' && '.*?' \|\| '.*?'\) \}\}", t)
