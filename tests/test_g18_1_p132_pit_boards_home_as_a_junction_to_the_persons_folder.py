"""P132 (G18.1): ~/.pitboard is a link that leads to the person's home folder, or to a folder of theirs with files in
it. Setup refuses it before any write and says why; an uninstall and the asks' delete take nothing there. P132's own
test makes a symbolic link, which many Windows accounts may not: here it is a junction, which every account can make."""
import json
import os

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, junction, still_leads
from pitboard import leave as L
from test_g18_3_p247_what_is_the_persons_in_the_home_stays import files
from test_g18_3_uninstall import MINE_TEXT, Tty, run, run_cli

SETUPS = [("--minimal",), ("--minimal", "--apply")]


@pytest.fixture(params=["the home folder", "a folder of the person's"])
def linked(request, tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_bytes(MINE_TEXT.encode())
    listed_for_the_account(home / ".claude")
    to = home if request.param == "the home folder" else tmp_path / "papers"
    (to / "state").mkdir(parents=True)
    for n in ("letter.txt", "state/letter.txt", "config.json"):           # two names Pit Board uses as well
        (to / n).write_bytes(b"the person's own\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    junction(to, home / ".pitboard")
    return home, to, request.param


def every(home, to):
    """Each file by its bytes and each folder's names, the link itself not gone through."""
    names = {str(f): sorted(os.listdir(f)) for f in {home, to, home / ".claude", to / "state"}}
    return names, files(home / ".claude"), {n: (to / n).read_bytes() for n in ("letter.txt", "state/letter.txt",
                                                                             "config.json")}


def test_G18_1_P132_setup_never_fills_a_folder_of_the_persons_that_the_home_leads_to(linked):
    home, to, which = linked
    before = every(home, to)
    for argv in SETUPS:
        code, out, err = run_cli("setup", *argv)
        flat = " ".join(err.split())
        assert code == 2 and "Nothing changed." in flat and "tell the person 1 of 1: " in flat, (argv, code, out, err)
        assert ("why: it is your home folder" if which == "the home folder" else "letter.txt") in flat, err
        assert every(home, to) == before and still_leads(home / ".pitboard", to), argv


@pytest.mark.parametrize("flag", [[], [L.DELETE_FLAG]], ids=["--apply", "with the asks' delete"])
def test_G18_1_P132_an_uninstall_takes_nothing_of_the_persons_through_that_link(linked, flag):
    home, to, _ = linked
    before = every(home, to)
    code, out, err = run("--apply", *flag, stdin=Tty("\n0\n"), stdout=Tty())
    after = every(home, to)
    lists = [k for k in before[1] if "installed_plugins" in k]            # Claude Code's own list may change
    for k in lists:
        before[1].pop(k), after[1].pop(k, None)
    assert after == before and still_leads(home / ".pitboard", to), (code, out, err)
    assert json.loads((home / ".claude" / "settings.json").read_text()) == json.loads(MINE_TEXT)
