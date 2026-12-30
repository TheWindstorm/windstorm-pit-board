"""P144 (G18.1, G18.3) by the link every Windows account can make: Claude Code's folder ~/.claude, or the folder above
it, is a junction into a folder of the person's (their dotfiles, another drive). Setup changes the file it leads to,
the link stays a link, and uninstall brings the file's bytes back. P144's own tests link the settings file itself,
which needs a right many Windows accounts lack."""
import json
import os

import pytest

from claude_list import listed_for_the_account
from conftest import NO_CLAUDE_PATH, junction, still_leads
from pitboard import leave as L
from test_g18_1_p128_status_line_not_put_back import run
from test_g18_3_uninstall import run_cli

MINE = json.dumps({"statusLine": {"type": "command", "command": "echo mine"}, "model": "x"}, indent=4).encode() + b"\r\n"


@pytest.mark.parametrize("record", ["whole", "gone"])
@pytest.mark.parametrize("place", [".claude", "the home folder"])
def test_G18_1_P144_the_link_stays_a_link_and_the_settings_come_back(tmp_path, monkeypatch, place, record):
    dots = tmp_path / "dots"
    dots.mkdir()
    at, home = tmp_path / "home", tmp_path / "home"
    if place == ".claude":
        home.mkdir()
        at = home / ".claude"
    junction(dots, at)
    (home / ".claude").mkdir(exist_ok=True)
    st = home / ".claude" / "settings.json"
    st.write_bytes(MINE)
    real = (dots if place == ".claude" else dots / ".claude") / "settings.json"
    assert real.read_bytes() == MINE                                     # the control: it is one file
    listed_for_the_account(home / ".claude")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    monkeypatch.delenv("PITBOARD_HOME", raising=False)
    for _ in range(2):                                                    # and setup once more
        code, out, err = run_cli("setup", "--minimal", "--apply")
        assert code == 0 and still_leads(at, dots), out + err
        now = json.loads(real.read_bytes())
        assert ".pitboard" in now["statusLine"]["command"] and now["model"] == "x"
    if record == "gone":
        os.remove(home / ".pitboard" / L.SETUP_RECORD)
    # Claude Code's own uninstall already took the plugin off, so none is looked for on the PATH
    (home / ".claude" / "plugins" / "installed_plugins.json").write_text('{"version": 2, "plugins": {}}')
    code, said, _ = run("--apply")
    assert code == 0 and still_leads(at, dots), said
    assert json.loads(real.read_bytes()) == json.loads(MINE), said
    assert record == "gone" or real.read_bytes() == MINE, said
    assert not (home / ".pitboard" / "bin").exists(), said
