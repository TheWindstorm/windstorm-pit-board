"""P133 (#213, G18.3), a folder's part: uninstall never ends with "off this computer" or "nothing of Pit Board is here"
while a folder's status line setting, in a record it read, names a wrapper with Pit Board's mark in a home it did not
undo. That home is named, the one line that takes it off is printed last, neither closing sentence is said, the exit
is 11, and nothing in that home is changed. The account's own setting is held by the P133 test beside this one.

Read 2026-12-20 on 0.1.6's release head in a made home on Linux: a second home set up for one folder with PITBOARD_HOME
set, that folder then taken off, so nothing uninstall reads leads to that home. The default home set up for another
folder, whose status line setting the person then pointed by hand at the second home's wrapper. `uninstall --apply`,
without the variable, said the folder's settings were put back with "other changes made since setup are kept",
ended 0 and told the person that Pit Board is off their account; the folder's setting still ran the second home's
wrapper, and that home was whole."""
import json
import shlex

import pytest

from test_g18_3_p133_a_home_the_status_line_setting_names import OFF, PLUGINS, quiet, sh  # noqa: F401
from test_g21_4_p134_a_homes_own_copy_acts_for_its_home import NOTHING, WORLDS, World
from test_g21_4_p23_the_uninstalls_reads import run


def files(d):
    return {str(p.relative_to(d)) for p in d.rglob("*") if not {"logs", "state"} & set(p.relative_to(d).parts)}


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World(tmp_path / "n", monkeypatch, WORLDS[0], folder=True)
    theirs = json.loads((w.a / ".claude" / "settings.local.json").read_text())["statusLine"]["command"]
    assert run("uninstall", "--folder", str(w.a), "--apply")[0] == 0       # nothing read leads to that home now
    assert (w.other / "statusline.sh").exists() and (w.other / "bin").exists()
    monkeypatch.delenv("PITBOARD_HOME")
    mine = w.home / "work" / "mine"
    mine.mkdir(parents=True)
    assert run("setup", "--folder", str(mine), "--apply")[0] == 0           # the default home, for another folder
    ls = mine / ".claude" / "settings.local.json"
    d = json.loads(ls.read_text())
    d["statusLine"]["command"] = theirs                                     # by hand: the second home's wrapper
    ls.write_text(json.dumps(d))
    return w, ls, theirs


def test_G18_3_P133_a_folders_setting_set_by_hand_to_another_homes_wrapper_names_that_home_with_its_line(world):
    w, ls, theirs = world
    step = f"  PITBOARD_HOME={shlex.quote(str(w.other))} ~/other-pb/bin/pitboard uninstall"
    kept, faults = files(w.other), []
    for tail in ("", " --apply"):                                           # the plan first, then the apply
        rc, said = sh(w, PLUGINS + " uninstall" + tail)
        lines = said.rstrip().splitlines()
        faults += [f"uninstall{tail}: {what}" for what, wrong in [
            (f"exit {rc}, not 11", rc != 11),
            ("it does not name the home", "  kept: Pit Board in ~/other-pb (" not in said),
            (f"it says {NOTHING!r}", NOTHING in said),
            (f"it says {OFF!r}", OFF in said),
            (f"its last line is {lines[-1]!r}, not the one line {step + tail!r}", lines[-1] != step + tail),
            ("something in that home changed", files(w.other) != kept),
            ("the folder's setting no longer names that home's wrapper",
             json.loads(ls.read_text()).get("statusLine", {}).get("command") != theirs),
        ] if wrong]
    rc, said = sh(w, (step + " --apply").strip())                           # the one line, as printed
    faults += [f"the one line, taken as printed: {what}" for what, wrong in [
        (f"exit {rc}, not 0: {said[-300:]!r}", rc != 0),
        ("the second home's wrapper is still there", (w.other / "statusline.sh").exists()),
    ] if wrong]
    assert not faults, "\n".join(faults)
