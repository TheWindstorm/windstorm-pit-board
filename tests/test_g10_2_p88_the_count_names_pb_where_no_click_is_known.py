"""P88 (b) (G10.2): where Pit Board cannot tell that a click on the count opens the page, the words beside the count
name `pb`. It can tell in one case only: a terminal that Claude Code's documentation names as one that passes links
(iTerm2, Kitty, WezTerm), with no tmux in between, and with a page to open.

Seen 2026-11-25 by the skill's owner: they clicked the count, nothing opened, and nothing on the screen named `pb`.
"""
import io
import json
import re
import sys

import pytest

from pitboard import cli, lane, page, store

SID = "00000000-0000-4000-8000-000000000881"
WORDS = " \u00b7 type pb"
NAMED = {"iterm2": {"TERM_PROGRAM": "iTerm.app"}, "wezterm": {"TERM_PROGRAM": "WezTerm"}, "kitty": {"KITTY_WINDOW_ID": "1"}}
OTHERS = {"nothing named": {}, "Terminal.app": {"TERM_PROGRAM": "Apple_Terminal"},
          "VS Code": {"TERM_PROGRAM": "vscode"}, "iTerm2, inside tmux": {"TERM_PROGRAM": "iTerm.app", "TMUX_PANE": "%1"},
          "Kitty, inside tmux": {"KITTY_WINDOW_ID": "1", "TMUX_PANE": "%1"}}


def run(*argv, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sys, "stdin", io.StringIO(stdin))
        assert cli.main(list(argv), out, err) == 0, err.getvalue()
    return out.getvalue()


def count():
    """(what the status line shows, whether it is a link)."""
    out = run("status", stdin=json.dumps({"session_id": SID}))
    return re.sub("\x1b(\\]8;;[^\x07]*\x07|\\[[0-9;]*m)", "", out), "\x1b]8;;" in out


@pytest.fixture
def ask(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "TERM_PROGRAM", "KITTY_WINDOW_ID", "NO_COLOR"):
        monkeypatch.delenv(k, raising=False)
    (tmp_path / "home").mkdir()
    lane.resolve(SID, "API Server")

    def add():
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)
        run("add", "--title", "Ship it?", "--kind", "decision", "--suggested", "yes")
        monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
    return add


def on(monkeypatch, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)


@pytest.mark.parametrize("terminal", sorted(OTHERS))
def test_G10_2_P88_where_no_click_is_known_the_words_beside_the_count_name_pb(ask, monkeypatch, terminal):
    ask()
    on(monkeypatch, OTHERS[terminal])
    said, linked = count()
    assert said.endswith(WORDS) and "1 ask (word)" in said and linked      # the link stays: it may work all the same


@pytest.mark.parametrize("terminal", sorted(NAMED))
def test_G10_2_P88_where_the_terminal_is_named_as_one_that_passes_links_the_count_is_as_it_was(ask, monkeypatch, terminal):
    ask()
    on(monkeypatch, NAMED[terminal])
    said, linked = count()
    assert said.endswith("under 1 min") and linked


def test_G10_2_P88_in_such_a_terminal_with_no_page_to_open_or_no_link_the_words_are_there(ask, monkeypatch):
    ask()
    on(monkeypatch, NAMED["iterm2"])
    monkeypatch.setenv("NO_COLOR", "1")
    assert count() == ("\U0001f534 RED 1 ask (word) \u00b7 oldest under 1 min" + WORDS, False)
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(page, "door", lambda write=True: (None, None))
    said, linked = count()
    assert said.endswith(WORDS) and not linked


def test_G10_2_P88_with_no_ask_open_nothing_is_said_and_a_plain_line_asked_for_is_as_it_was(ask):
    lane.resolve(SID, "API Server")
    store.ensure_home()
    assert count() == ("", False)
    ask()
    assert run("status", "--plain", "--lane", "api-server").rstrip().endswith("under 1 min")


@pytest.mark.parametrize("terminal", sorted(OTHERS) + sorted(NAMED))
def test_G10_2_P88_setups_plan_says_so_where_the_count_will(ask, terminal):
    env = dict(OTHERS, **NAMED)[terminal]
    told = "\n".join(page.passing(env, tmux=lambda pane, what: "tmux 3.4" if "version" in what else "hyperlinks"))
    assert ("so the count says type pb beside it" in told) == (terminal in OTHERS)
