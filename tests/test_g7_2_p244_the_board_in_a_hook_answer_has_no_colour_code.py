"""P244 (G7.2, #388): the prompt hook's answer to pb, and to every other word it answers with the board, carries no
colour code shown as text.

Seen 2026-12-08 on a Windows test laptop and on Linux: pb typed in a session, with an ask open, was answered with
"A1 �[31m\U0001F534 RED�[0m". The board's line carried the terminal colour code of the ask's flag, and the
hook's answer marks every control character (P123), the escape character of Pit Board's own colour code too.

The flag's mark and its word show as the board says them, with no terminal code around them; a control character in
an ask's own text is still shown with the mark. Every system: the hook is called in this process, with NO_COLOR unset.
"""
import io
import json
import re

import pytest

from pitboard import cli, flags

WHO = ("00000000-0000-4000-8000-000000000244", "API Server", "api-server")
CODE = re.compile(r"\x1b|\[\d+(?:;\d+)*m")                  # the escape character, or a colour code left as text
OWN = "Ring\x07the bell?"                                    # an ask's own control character: shown with the mark
OWN_SHOWN = "Ring�the bell?"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(list(argv), stdout=out, stderr=err) == 0, (argv, out.getvalue(), err.getvalue())
    return out.getvalue()


def hook(name, **more):
    obj = dict({"session_id": WHO[0], "hook_event_name": name, "cwd": "/home/user/project", "session_title": WHO[1],
                "source": "startup"}, **more)
    out, err = io.StringIO(), io.StringIO()
    real = cli.sys.stdin
    cli.sys.stdin = io.StringIO(json.dumps(obj))
    try:
        code = cli.main(["hook", name], stdout=out, stderr=err)
    finally:
        cli.sys.stdin = real
    assert code == 0 and err.getvalue() == "", (code, err.getvalue())
    return json.loads(out.getvalue()) if out.getvalue() else {}


@pytest.fixture
def lane(tmp_path, monkeypatch):
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_MACHINE", "studio-1")
    monkeypatch.setenv("PITBOARD_TZ", "America/New_York")
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "env.sh"))
    for k in ("PITBOARD_LANE", "CLAUDE_CODE_SESSION_ID", "TMUX_PANE", "NO_COLOR", "COLUMNS"):
        monkeypatch.delenv(k, raising=False)
    hook("session-start")
    run("add", "--lane", WHO[2], "--title", "Merge #1 now?", "--suggested", "yes")
    run("add", "--lane", WHO[2], "--title", OWN, "--suggested", "yes")
    run("add", "--lane", WHO[2], "--title", "Merge #3 now?", "--suggested", "yes")


@pytest.mark.parametrize("word", ["pb", "pb all", "/board", "/board all", "pb ok A1"])
def test_G7_2_P244_the_hooks_answer_with_the_board_shows_no_colour_code_and_marks_an_asks_own_control(lane, word):
    said = hook("user-prompt-submit", prompt=word).get("reason") or ""
    assert "A3" in said and "Merge #3 now?" in said, said                  # the board is there, A3 still open
    assert not CODE.search(said), said                                    # no colour code, kept or shown as text
    assert OWN_SHOWN in said, said                                        # the ask's own control: the mark, still
    assert said.count("�") == said.count(OWN_SHOWN), said            # and the mark nowhere else
    marks = "|".join(re.escape(f"{flags.SYMBOL[f]} {flags.WORD[f]}") for f in flags.SYMBOL)
    assert re.search(rf"\bA3 (?:{marks}) ", said), said                   # the flag's mark and its word, as they are
