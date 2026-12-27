"""G21.14: what this version is known to do wrong is told: each in docs/KNOWN.md with its issue, and what loses something of the
person's, or runs something they did not ask for, in the README too, word for word. The README's link is to this version's tag."""
import os
import re

import pytest

import pitboard

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOWN = [  # the issue, its kind, how its line begins
    (585, "LOSES", 'A number belongs to one lane.'),
    (534, "FALSE", 'On Windows, where `~/.claude/settings.json` is read-only and hidden too'),
    (532, "FALSE", 'On Windows, setup cannot see beforehand that an access list closes'),
    (533, "FALSE", "On Windows, where your account may not read Pit Board's own page file"),
    (535, "FALSE", 'On Linux and macOS, if only `~/.pitboard/statusline.sh` is gone'),
    (545, "FALSE", '`pitboard uninstall` takes off every install of Pit Board'),
    (546, "FALSE", 'Where only a folder is set up and the shell does not find `claude`'),
    (544, "FALSE", '`pitboard uninstall --folder DIR --apply --delete-asks-and-log` changes nothing'),
    (547, "FALSE", "Where Claude Code's own uninstall of the plugin fails in more than one place"),
    (552, "MISS", 'After an update, a folder set up with `--folder` whose status line file'),
    (550, "FALSE", 'On Linux and macOS, `pitboard setup --folder DIR --apply` can stop with'),
    (551, "LOSES", 'If `~/.pitboard/config.json` does not exist yet'),
    (564, "LOSES", 'If `~/.pitboard` is a link to a folder that is not there (a drive not attached)'),
    (556, "FALSE", 'Set `PITBOARD_HOME` to a full path.'),
    (555, "FALSE", 'If you set Pit Board up for one folder and that folder has since been deleted'),
    (548, "FALSE", 'On Windows 11, some sessions do not follow a link'),
    (575, "RUNS", 'On Windows, if your `settings.json` belongs to another account'),
    (577, "FALSE", 'On Windows, where Pit Board says "the numbered line below" or "the command '),
    (549, "FALSE", "If your account may not read a program file of Pit Board's copy"),
    (365, "FALSE", 'Where the shell does not find `claude`, `pitboard uninstall --apply` in a terminal'),
    (554, "FALSE", 'Where the shell does not find `claude`, `pitboard uninstall --apply --delete-asks-and-log`'),
    (557, "FALSE", 'If the `.claude` of a folder you set up with `--folder` has since become a link'),
    (558, "FALSE", 'If the `.claude` of a folder you set up with `--folder` is a link to a drive'),
    (563, "FALSE", 'If you moved a folder after you set Pit Board up for it with `--folder`, and left a link'),
    (568, "FALSE", 'If you moved a folder after you set Pit Board up for it with `--folder`, its reminders'),
    (559, "FALSE", 'If your status line setting changes while setup'),
    (560, "FALSE", 'If `~/.pitboard` is a link to a folder that is not there, on a drive'),
    (561, "MISS", 'If you deleted `~/.pitboard` by hand'),
    (565, "MISS", 'If you press Ctrl-C near the end'),
    (570, "FALSE", 'If `PITBOARD_HOME` names a folder that you made before setup'),
    (573, "LOSES", 'If Claude Code says `UserPromptSubmit hook failed`'),
    (571, "LOSES", 'If an ask you answered with `ok A1` is still in the count'),
    (216, "MISS", 'Pit Board takes `ok A1` as your answer'),
    (578, "MISS", 'A long message that names a path with a space in it can break inside that p'),
    (612, "MISS", 'Where Claude Code asks before each command'),
    (582, "FALSE", 'If your `.claude` folder is closed to your own account'),
    (583, "FALSE", 'In a session, `pitboard list --lane OTHER`'),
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
