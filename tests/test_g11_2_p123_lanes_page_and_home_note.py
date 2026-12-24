"""P123 (G11.2): three more views show a control character as a visible mark: `pitboard lanes` (a lane's name), the
lines of `pitboard page` (the names found beside the page, and the home's path) and the board's line that names a
home that is not the default one (the home's path). What is stored is never changed.

Read in the code of the build for 0.1.5: `lanes` was not among the views that mark, and `page` and the board's home
line print whole, past the mark. Each test makes a home of its own; one character of each class."""
import io
import json
import os

import pytest

from conftest import c0_cases
from pitboard import cli, page

SID = "00000000-0000-4000-8000-000000000123"
MARK = "�"
CHARS = {"C0, ESC": "\x1b", "C0, CR": "\r", "DEL": "\x7f", "C1, CSI": "\x9b"}      # named by class only


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    monkeypatch.setenv("COLUMNS", "250")
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "PITBOARD_HUB_URL", "PITBOARD_HOME"):
        monkeypatch.delenv(k, raising=False)

    def made(name="pb", title="Api Server"):
        h = tmp_path / name
        monkeypatch.setenv("PITBOARD_HOME", str(h))
        obj = {"session_id": SID, "hook_event_name": "session-start", "cwd": str(tmp_path), "source": "startup",
               "session_title": title, "transcript_path": str(tmp_path / "t.jsonl")}
        real = cli.sys.stdin
        cli.sys.stdin = io.StringIO(json.dumps(obj))
        try:
            assert cli.main(["hook", "session-start"], stdout=io.StringIO(), stderr=io.StringIO()) == 0
        finally:
            cli.sys.stdin = real
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
        code, said = run("add", "--title", "Merge now?", "--suggested", "yes")   # a lane is kept once it holds an ask
        assert code == 0, said
        return h
    return made


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(argv), stdout=out, stderr=err)
    return code, out.getvalue() + err.getvalue()


def _bare(c, words):
    return c in words


@pytest.mark.parametrize("cls", list(CHARS))
def test_G11_2_P123_pitboard_lanes_shows_a_control_character_in_a_lane_name_as_a_mark(home, cls):
    c = CHARS[cls]
    home(title=f"Api{c}Server")
    code, said = run("lanes")
    assert code == 0, said
    assert not _bare(c, said) and f"Api{MARK}Server" in said, (cls, said)


@pytest.mark.parametrize("cls", c0_cases(CHARS))
def test_G11_2_P123_pitboard_page_shows_a_control_character_in_a_name_beside_the_page_as_a_mark(home, cls):
    c = CHARS[cls]
    home()
    assert run("page")[0] == 0
    folder = os.path.dirname(page.path())
    with open(os.path.join(folder, f"mine{c}.txt"), "w") as f:
        f.write("the person's own\n")
    os.utime(os.path.join(folder, f"mine{c}.txt"), (1, 1))                 # not a page write of this minute
    code, said = run("page")
    assert code == 0, said
    assert not _bare(c, said) and f"mine{MARK}.txt" in said, (cls, said)


@pytest.mark.parametrize("cls", c0_cases(CHARS))
def test_G11_2_P123_pitboard_page_and_the_boards_home_line_show_a_control_character_in_the_homes_path_as_a_mark(
        home, cls, monkeypatch):
    c = CHARS[cls]
    h = home(name=f"pb{c}home")
    code, said = run("page")
    assert code == 0, said
    assert not _bare(c, said) and f"pb{MARK}home" in said, (cls, "page", said)
    monkeypatch.setenv("NO_COLOR", "1")                                     # the board's own colours are not the case
    code, said = run("board")
    assert code == 0, said
    assert not _bare(c, said) and f"pb{MARK}home" in said, (cls, "board", said)
    assert os.path.isdir(str(h)), "the home itself is as it was made"
