"""P166 (G18.1): where Claude Code's own uninstall for a folder fails, Pit Board puts the folder's settings back and
then tries it once more, and says what each try did.

Seen once on a stock guest: the folder's settings file was a link, Claude Code's own uninstall refused to write through
it, and after Pit Board had put the settings back the same command, typed by hand, ended without an error and the row
was gone. The stand-in here does that: it refuses while the settings file is a link that still holds the plugin's key.
What the second try writes in the settings file is put back too: the bytes from before setup stand at the end.
"""
import json
import os

import pytest

from claude_list import LIST
from conftest import make_link, stand_in_claude
from pitboard import leave as L
from test_g18_1_folder import PLUGIN, ls_of, run, world  # noqa: F401 (the fixture)

BEFORE = '{"model": "y"}\n'
REFUSED = "stand-in: refused to write through the link"
STAND_IN = r'''#!/usr/bin/env python3
import json, os, sys
''' + LIST + r'''log, way = os.environ["STAND_IN_LOG"], os.environ.get("STAND_IN_WAY", "")
with open(log, "a") as f:
    f.write(" ".join(sys.argv[1:]) + "\n")
ls = os.path.join(os.getcwd(), ".claude", "settings.local.json")
d = json.load(open(ls)) if os.path.exists(ls) else {}
ep = d.get("enabledPlugins") or {}
if sys.argv[1:3] == ["plugin", "install"]:
    os.makedirs(os.path.dirname(ls), exist_ok=True)
    json.dump(dict(d, enabledPlugins=dict(ep, **{sys.argv[3]: True})), open(ls, "w"), indent=2)
elif sys.argv[1:3] == ["plugin", "uninstall"]:
    tries = sum(ln.startswith("plugin uninstall ") for ln in open(log))
    if os.path.islink(ls) and sys.argv[3] in ep or way == "refuses":
        sys.stderr.write("REFUSED (try %d)\n" % tries); sys.exit(1)
    if way == "keeps its row at first" and tries == 1:
        print("done"); sys.exit(0)
    ep.pop(sys.argv[3], None)
    if way == "writes":
        os.makedirs(os.path.dirname(ls), exist_ok=True)
        json.dump(dict(d, enabledPlugins=ep), open(ls, "w"), indent=2)
as_claude_code_does()
'''.replace("REFUSED", REFUSED)


def flat(t):
    return " ".join(t.split())


@pytest.fixture
def lane(world, tmp_path):
    stand_in_claude(tmp_path / "bin", STAND_IN)
    return world[2]


def set_up(lane, before=BEFORE):
    if before is not None:
        (lane / ".claude").mkdir()
        ls_of(lane).write_text(before)
    rc, _, err = run("setup", "--folder", str(lane), "--apply")
    assert rc == 0, err


def linked(lane, tmp_path):
    """The person moves the folder's settings file into their own folder and links it back, after setup."""
    target = tmp_path / "mine.json"
    os.replace(str(ls_of(lane)), str(target))
    make_link(str(target), str(ls_of(lane)))
    return target


def uninstalls(tmp_path):
    return [ln for ln in (tmp_path / "calls.log").read_text().splitlines() if ln.startswith("plugin uninstall ")]


def listed(home):
    with open(str(home / ".claude" / "plugins" / "installed_plugins.json"), encoding="utf-8") as f:
        return PLUGIN in json.load(f)["plugins"]


@pytest.mark.parametrize("road", ["--folder", "the whole account"])
@pytest.mark.parametrize("way", ["", "writes"])
def test_G18_1_P166_the_uninstall_is_tried_once_more_after_the_settings_are_put_back(
        world, lane, tmp_path, monkeypatch, road, way):
    set_up(lane)
    target = linked(lane, tmp_path)
    monkeypatch.setenv("STAND_IN_WAY", way)
    rc, out, err = run("uninstall", *(("--folder", str(lane)) if road == "--folder" else ()), "--apply")
    said = flat(out + err)
    assert len(uninstalls(tmp_path)) == 2, said
    assert not listed(world[0]) and rc == 0, said                              # the second try took it off
    assert os.path.islink(str(ls_of(lane))) and target.read_text() == BEFORE   # and the settings stand as before setup
    assert not (lane / ".claude" / L.FOLDER_RECORD).exists()
    first, second = said.index(f"{REFUSED} (try 1)"), said.index(
        f"Second try, after the folder's settings were put back: plugin {PLUGIN}: removed from this folder")
    assert first < second, said                                                # what each try did, in that order
    assert "did part of its work" not in said and "run it yourself" not in said, said
    assert f"Pit Board is off in {lane}." in said


def test_G18_1_P166_a_second_try_that_fails_too_is_said_with_both_errors_and_the_one_step(
        world, lane, tmp_path, monkeypatch):
    set_up(lane)
    monkeypatch.setenv("STAND_IN_WAY", "refuses")
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    said = flat(out + err)
    assert rc == L.INCOMPLETE and len(uninstalls(tmp_path)) == 2, said         # once more, never a third time
    assert said.index("(try 1)") < said.index("Second try, after the folder's settings were put back") \
        < said.index("(try 2)"), said
    assert "Claude Code's uninstall failed at both tries; what each said is above" in said, said
    assert said.count("One next step") == 1 and "did part of its work" in said and "Pit Board is off in" not in said
    assert ls_of(lane).read_text() == BEFORE


def test_G18_1_P166_a_first_try_that_ended_well_and_took_nothing_off_is_tried_once_more_too(
        world, lane, tmp_path, monkeypatch):
    set_up(lane)
    monkeypatch.setenv("STAND_IN_WAY", "keeps its row at first")
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    said = flat(out + err)
    assert rc == 0 and len(uninstalls(tmp_path)) == 2 and not listed(world[0]), said
    assert "Claude Code's uninstall ended without an error, its plugin list still names it, and it said: done" in said
    assert "took it off at the second try" in said and ls_of(lane).read_text() == BEFORE


def test_G18_1_P166_a_folder_with_no_settings_before_setup_has_none_after_the_second_try(
        world, lane, tmp_path, monkeypatch):
    set_up(lane, before=None)
    monkeypatch.setenv("STAND_IN_WAY", "keeps its row at first")
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    assert rc == 0 and len(uninstalls(tmp_path)) == 2, out + err
    assert not (lane / ".claude").exists() and "removed (there was none before)" in flat(out)


def test_G18_1_P166_a_first_try_that_took_it_off_is_the_only_one(world, lane, tmp_path):
    set_up(lane)
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    assert rc == 0 and len(uninstalls(tmp_path)) == 1 and "econd try" not in flat(out + err), out + err


@pytest.mark.parametrize("tries", [1, 2])
def test_G18_1_P166_settings_that_cannot_be_read_after_a_try_are_said_as_that_and_the_record_stays(
        world, lane, tmp_path, monkeypatch, tries):
    """Unread after the first try: nothing is written and no second try is made. Unread after the second: put back
    before it, and never said to be unchanged."""
    set_up(lane)
    monkeypatch.setenv("STAND_IN_WAY", "refuses")
    real = L._object_of

    def unread_later(raw, path):
        if str(path).endswith("settings.local.json") and len(uninstalls(tmp_path)) == tries:
            raise L.Unread(f"{path} could not be read (made so)")
        return real(raw, path)
    monkeypatch.setattr(L, "_object_of", unread_later)
    rc, out, err = run("uninstall", "--folder", str(lane), "--apply")
    said = flat(out + err)
    assert rc == L.INCOMPLETE and len(uninstalls(tmp_path)) == tries, said
    assert "the record stays for the next run" in said and ("Second try" in said) == (tries == 2), said
    assert ("nothing in it was changed" in said) == (tries == 1), said
    assert ("it was put back before the second try" in said) == (tries == 2), said
    assert (ls_of(lane).read_text() == BEFORE) == (tries == 2)
    assert (lane / ".claude" / L.FOLDER_RECORD).exists()
