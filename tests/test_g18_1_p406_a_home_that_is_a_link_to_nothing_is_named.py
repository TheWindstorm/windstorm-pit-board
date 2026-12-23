"""P406 (G18.1): where Pit Board's home is a link to a folder that is not there, setup says so.

Seen 2026-12-23 on Linux by whole commands, in 0.1.7's code and in 0.1.8's: ~/.pitboard was a link to a folder that was
gone. Setup for the account said "no write permission in ~/.pitboard", and its one step was "Give yourself write
permission there", which nobody can do. In 0.1.7, setup for one folder said only "[Errno 2] No such file or directory". P391 names this for the .claude folder only."""
import os

import pytest

from conftest import make_link
from pitboard import leave
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import flat, run, w  # noqa: F401
from test_g18_1_p391_a_setup_that_stops_leaves_everything_as_it_was import differs, whole
from told import told

ROADS = {"the account": lambda w: ("setup", "--minimal"), "one folder": lambda w: ("setup", "--folder", w.lane)}  # noqa: F811


@pytest.mark.parametrize("more", [(), ("--apply",)], ids=["plan", "apply"])
@pytest.mark.parametrize("road", ROADS)
@pytest.mark.parametrize("which", ["the home itself", "a folder above it"])
@pytest.mark.parametrize("step", ["the folder is there again", "the link is taken away"])
def test_G18_1_P406_a_home_that_is_a_link_to_nothing_is_named_with_a_step_that_works(
        w, monkeypatch, more, road, which, step):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    to, link = w.top / "drive" / "pb", w.pb
    if which == "a folder above it":
        link = w.user / "kept"
        monkeypatch.setenv("PITBOARD_HOME", str(link / "pb"))
    make_link(str(to), str(link), target_is_directory=True)
    before = whole(w)
    code, said = run(*ROADS[road](w), *more)
    assert code == (2 if road == "one folder" else 6) and not differs(before, whole(w)), (code, said)
    names = [leave._short(os.path.realpath(to)), leave._short(str(link))]
    assert "is a link, and the folder it leads to is not there" in flat(said) and all(n in said for n in names), said
    assert "permission" not in said and "Nothing changed." in said, said
    words, _ = told(said) or ([""], None)
    assert len(words) == 1 and "Make that folder reachable" in words[0] and "take the link away" in words[0], said
    if step == "the link is taken away":
        os.unlink(link)
    else:
        to.mkdir(parents=True)
    code, said = run(*ROADS[road](w), "--apply")
    home = w.pb if which == "the home itself" else link / "pb"
    assert (home / "bin" / "pitboard").exists() and code == 0, (code, said)
