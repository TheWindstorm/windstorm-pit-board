"""P407 (G18.1): Pit Board is taken off the computer in another window while setup for one folder runs.

Seen 2026-12-23 on Linux by whole commands, in 0.1.8's code: Pit Board's home was there when the setup began, and an
uninstall ran in another window while Claude Code's own install worked. Setup ended with "Pit Board is on"; the home
held its record and the status line file alone, the way back it printed ended 127, and setup, run once more, was
refused."""
import json

import pytest

from pitboard import folder, leave
from test_g18_1_p389_a_link_the_system_does_not_follow_is_named_with_its_step import (  # noqa: F401
    ADD, LANE, done, flat, run, w)
from told import told


@pytest.mark.parametrize("asks", [False, True], ids=["no asks", "an ask, which uninstall keeps"])
@pytest.mark.parametrize("older", [False, True], ids=["this version's wrapper", "an older wrapper"])
def test_G18_1_P407_a_home_taken_away_while_a_folders_setup_ran_is_a_stop_whose_step_works(
        w, monkeypatch, asks, older):  # noqa: F811
    monkeypatch.setenv("COLUMNS", "400")
    done("setup", "--minimal", "--apply")
    if asks:
        done(*ADD)
    if older:
        monkeypatch.setattr(folder, "older", lambda home: folder._home_made(home))
    local = w.lane / ".claude" / "settings.local.json"
    before, real = local.read_bytes(), folder._claude

    def then(args, *a, **k):
        if args[1] == "install":                              # the other window's uninstall
            done("uninstall", "--apply")
            assert not (w.pb / "bin" / "pitboard").exists() and w.pb.exists() is asks
        return real(args, *a, **k)
    with monkeypatch.context() as m:
        m.setattr(folder, "_claude", then)
        code, said = run("setup", "--folder", w.lane, "--apply")
    assert code == 6 and "; undone" in said and "Pit Board is on" not in said, (code, said)
    assert local.read_bytes() == before and not (w.lane / ".claude" / folder.RECORD).exists(), said
    assert w.pb.exists() is asks and not (w.pb / leave.SETUP_RECORD).exists() and "stays" not in flat(said), said
    words, _ = told(said) or ([""], None)
    assert "Pit Board's own files were taken out of its home while setup ran" in words[0], said
    assert words[0].endswith("Run setup for that folder once more: it puts them there again."), said
    code, said = run("setup", "--folder", w.lane, "--apply")          # the step, taken
    assert code == 0 and (w.pb / "bin" / "pitboard").exists(), (code, said)
    assert "statusLine" in json.loads(local.read_text()) and (not asks or "Merge it?" in run("list", *LANE)[1])
