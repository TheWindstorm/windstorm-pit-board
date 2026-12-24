"""P385 (G6.2): with --json, `asks` holds the ask a command wrote to, also where the command closed it.

Seen 2026-12-23 on Linux, at 0.1.0, 0.1.6 and the code before this change: `pitboard done A1 --json` and `pitboard
withdraw A2 --reason moot --json` printed the ID in `ids` and an empty `asks`. The ask was looked up in what is kept
after the write, which holds the open and the answered asks alone."""
import io
import json

import pytest

from pitboard import cli


@pytest.fixture
def pb(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PITBOARD_HOME", str(tmp_path / "pb"))
    monkeypatch.setenv("PITBOARD_LANE", "api-server")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        code = cli.main([*argv, "--json"], stdout=out, stderr=err)
        assert code == 0, out.getvalue() + err.getvalue()
        return json.loads(out.getvalue())
    return run


def test_G6_2_P385_each_command_that_writes_to_an_ask_prints_the_ask_as_it_stands_after_the_write(pb):
    walk = [(("add", "--title", "Ship it?", "--suggested", "yes"), "open", {}),
            (("add", "--title", "Keep the page?", "--suggested", "no"), "open", {}),
            (("update", "A1", "--why", "The team waits"), "open", {"why": "The team waits"}),
            (("ok", "A1"), "answered", {"answer": "yes"}),
            (("done", "A1", "--note", "shipped"), "done", {"done_note": "shipped", "answer": "yes"}),
            (("reopen", "A1", "--reason", "it came back"), "open", {"done_note": None}),
            (("done", "A1"), "done", {"done_note": ""}),                        # an open ask, closed with no note
            (("withdraw", "A2", "--reason", "moot"), "withdrawn", {"withdrawn_reason": "moot"}),
            (("reopen", "A2", "--reason", "asked anew"), "open", {"withdrawn_reason": None}),
            (("answer", "A2", "--answer", "keep it"), "answered", {"answer": "keep it"}),
            (("withdraw", "A2", "--reason", "too late"), "withdrawn", {"withdrawn_reason": "too late"})]
    faults = []
    for argv, status, holds in walk:
        got = pb(*argv)
        want = pb("show", got["ids"][0])["asks"]                                # the ask read from the whole log
        if got["asks"] != want:
            faults.append(f"{argv[0]} {got['ids']}: asks {got['asks']}")
        assert [a["status"] for a in want] == [status] and {k: want[0][k] for k in holds} == holds, (argv, want)
    assert not faults, "\n".join(faults)
