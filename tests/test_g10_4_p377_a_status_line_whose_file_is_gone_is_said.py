"""P377 (G10.4): with the status line's own file gone, `pitboard version` never says that it runs a version.

Seen 2026-12-23 on Linux: with only ~/.pitboard/statusline.sh gone, `pitboard version` still ended with "status line
runs <version>", while the setting named a file that was not there. On Windows the setting's line was said (P371), and
the last line still named a version.
"""
import io
import json
import os
import shutil

import pytest

from claude_list import listed_for_the_account
from conftest import IS_ROOT, NO_CLAUDE_PATH, shut
from pitboard import cli, leave

NT = os.name == "nt"
FILE = leave.WRAPPER_CMD if NT else "statusline.sh"
SAID = f"status line setting: the {FILE} it names is not there, so nothing of it runs"
LAST = "status line runs nothing: the file its setting names is not there"


@pytest.fixture
def user(tmp_path, monkeypatch):
    user = tmp_path / "home"
    (user / ".claude").mkdir(parents=True)
    listed_for_the_account(user / ".claude")
    for k in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(k, str(user))
    for k in ("PITBOARD_HOME", "PITBOARD_LANE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("PATH", NO_CLAUDE_PATH)
    (user / ".claude" / "settings.json").write_text(
        json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    assert run("setup", "--minimal", "--apply")[0] == 0
    return user


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    return cli.main(list(argv), stdout=out, stderr=err), out.getvalue() + err.getvalue()


def test_G10_4_P377_version_says_the_status_lines_file_is_gone_and_the_one_command_that_puts_it_back(user):
    rows = run("version")[1].splitlines()
    assert rows[-1].startswith("status line runs ") and rows[-1] != LAST and SAID not in rows, rows
    (user / ".pitboard" / FILE).unlink()
    rows = run("version")[1].splitlines()
    assert rows[-1] == LAST and SAID in rows, rows
    step = rows[rows.index(SAID) + 1:-1]
    assert "to write it anew:" in step[0] and any(ln.endswith("setup --minimal --apply") for ln in step), rows
    assert not any("status line wrapper" in ln or "status line speaker" in ln for ln in step), rows
    assert run("setup", "--minimal", "--apply")[0] == 0 and (user / ".pitboard" / FILE).is_file()
    rows = run("version")[1].splitlines()
    assert SAID not in rows and rows[-1] != LAST, rows


def test_G10_4_P377_with_the_whole_home_gone_the_command_is_one_that_is_there(user):
    shutil.rmtree(user / ".pitboard")
    rows = run("version")[1].splitlines()
    assert rows[-1] == LAST and SAID in rows, rows
    if not NT:
        line = rows[rows.index(SAID) + 1]
        assert str(user) not in line and ".pitboard/bin" not in line, line


def test_G10_4_P377_a_persons_own_status_line_is_never_called_gone(user):
    (user / ".claude" / "settings.json").write_text(
        json.dumps({"statusLine": {"type": "command", "command": "echo mine"}}))
    (user / ".pitboard" / FILE).unlink()
    assert SAID not in run("version")[1] and LAST not in run("version")[1]


@pytest.mark.skipif(NT or IS_ROOT, reason="a folder's search bit")
def test_G10_4_P377_a_file_that_could_not_be_looked_at_is_not_called_gone(user):
    shut(user / ".pitboard", 0o600)
    said = run("version")[1]
    assert SAID not in said and LAST not in said, said
