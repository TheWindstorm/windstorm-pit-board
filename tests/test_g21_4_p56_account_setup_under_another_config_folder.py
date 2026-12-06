"""P56 (G21.4): where Claude Code runs under another config folder (CLAUDE_CONFIG_DIR names one that is not Claude
Code's default), setup for the whole account stops, plan and apply, before anything is written, with the folder
road's words: Pit Board does not work there in this version, nothing changed, and no step, because there is none.

Read in the code of the build for 0.1.5: setup for the whole account never asked; it wrote the default folder's
settings and said Done, and that Claude Code never reads them. Each test makes a home of its own."""
import io
import json
import os

import pytest

from pitboard import cli, leave

SETTINGS = {"theme": "dark", "statusLine": {"type": "command", "command": "~/my-line.sh"}}


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    (h / ".claude").mkdir(parents=True)
    (h / ".claude" / "settings.json").write_text(json.dumps(SETTINGS, indent=2) + "\n")
    os.chmod(str(h / ".claude" / "settings.json"), 0o644)
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("COLUMNS", "200")
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CONFIG_DIR", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    getattr(leave, "_FOUND", {}).clear()
    return h


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def names(root):
    return sorted(os.path.relpath(os.path.join(d, n), str(root)) for d, ds, fs in os.walk(str(root)) for n in ds + fs)


@pytest.mark.parametrize("step", ["plan", "apply"])
def test_G21_4_P56_setup_for_the_account_under_another_config_folder_stops_before_anything_is_written(
        home, monkeypatch, step):
    other = home / "other-claude"
    other.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(other))
    before, st = names(home), os.stat(str(home / ".claude" / "settings.json"))
    code, said = run("setup", "--minimal", *(["--apply"] if step == "apply" else []))
    assert code != 0, said
    flat = " ".join(said.split())
    assert "Claude Code here runs under another config folder" in flat and "other-claude" in flat, said
    assert "Pit Board does not work there in this version" in flat and "Nothing changed." in flat, said
    assert "There is no step for Pit Board to name." in flat and "Done" not in said, said
    assert names(home) == before, "setup wrote something under another config folder"
    now = os.stat(str(home / ".claude" / "settings.json"))
    assert (now.st_ino, now.st_mtime_ns) == (st.st_ino, st.st_mtime_ns)
    assert json.loads((home / ".claude" / "settings.json").read_text()) == SETTINGS


@pytest.mark.parametrize("named", ["the default folder", "nothing"])
def test_G21_4_P56_setup_for_the_account_where_the_config_folder_is_the_default_one_goes_on(home, monkeypatch, named):
    if named == "the default folder":
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(home / ".claude"))
    code, said = run("setup", "--minimal")
    assert code == 0 and "another config folder" not in said, said
