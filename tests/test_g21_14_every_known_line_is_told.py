"""G21.14: what this version is known to do wrong is told: each in docs/KNOWN.md with its issue, and what loses something of the
person's, or runs something they did not ask for, in the README too, word for word. The README's link is to this version's tag."""
import os
import re

import pytest

import pitboard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWN = [  # the issue, its kind, how its line begins
    (605, "FALSE", 'The plan of `pitboard uninstall` does not look first whether it may'),
    (606, "FALSE", 'On Windows, if `pitboard status` prints an `icacls` line while Pit Board\'s folder is away'),
    (532, "FALSE", 'On Windows, if you set Pit Board up over ssh as an administrator'),
    (565, "MISS", 'If you press Ctrl-C near the end'),
    (216, "MISS", 'Pit Board takes `ok A1` as your answer'),
    (612, "MISS", 'Where Claude Code asks before each command'),
    (615, "MISS", 'On a Mac without Apple\'s developer tools'),
    (462, "REPORT", 'On Windows, in the classic console window'),
    (616, "REPORT", 'On Windows, ending a session with `/exit`'),
]


def text(*name):
    with open(os.path.join(ROOT, *name), encoding="utf-8") as f:
        return f.read()


@pytest.mark.parametrize("issue, kind, begins", KNOWN, ids=[str(k[0]) for k in KNOWN])
def test_G21_14_every_known_line_is_in_the_document_and_a_loss_in_the_readme_too(issue, kind, begins):
    lines = [ln for ln in text("docs", "KNOWN.md").split("\n") if ln.startswith("- " + begins)]
    link = f" ([#{issue}](https://github.com/TheWindstorm/windstorm-pit-board/issues/{issue}))"
    assert len(lines) == 1 and lines[0].endswith(link), lines
    if kind in ("LOSES", "RUNS"):
        assert lines[0][:-len(link)] in text("README.md").split("\n")


def test_G21_14_the_readme_links_the_document_at_this_versions_tag_and_counts_what_it_leaves_out():
    known, readme = text("docs", "KNOWN.md"), text("README.md")
    part = readme[readme.index("does not do yet\n"):]
    part = part[:part.index("\n## ")]
    said = re.findall(r"(\d+) more are in \[docs/KNOWN\.md\]\(https://github\.com/TheWindstorm/windstorm-pit-board/blob/v([^/]+)/docs/", part)
    points = len(re.findall(r"(?m)^- ", known)) - len(re.findall(r"(?m)^- ", part))
    # between two releases the document is still the released version's, and so is its tag: the newest dated heading
    version = pitboard.__version__
    if version.endswith("-dev"):
        version = re.search(r"(?m)^## (\S+) \(\d{4}-\d\d-\d\d\)$", text("CHANGELOG.md")).group(1)
    assert said == [(str(points), version)], (said, points)
