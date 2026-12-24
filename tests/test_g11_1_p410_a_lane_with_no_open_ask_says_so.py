"""P410 (G11.1): `pitboard list` for one lane says "no open ask in lane KEY" where nothing is open, on standard output as
`--all-lanes` says it, and never prints nothing. Its `--json` answer and the export are as they were.

Seen by a lane on a Windows laptop: `pitboard list` printed nothing where nothing was open, so it could not be told from
a command that had not run, while `list --all-lanes` said "no open ask in 1 lane".
"""
import json

import pytest

from conftest import IS_ROOT, unreadable
from test_g11_1_p84_every_lane_list import home, run  # noqa: F401  (the fixture: three lanes with open asks)

from pitboard import store

KEY = ("--lane", "web-shop")


def close(key="web-shop"):
    for i in ("A1", "A2"):
        assert run("withdraw", i, "--lane", key, "--reason", "over")[0] == 0


def test_G11_1_P410_list_for_a_lane_with_nothing_open_says_so_in_one_line():
    assert "no open ask" not in run("list", *KEY)[1]         # with asks open: the asks alone
    close()
    assert run("list", *KEY) == (0, "no open ask in lane web-shop\n", "")
    assert run("list", *KEY, "--sort", "age") == (0, "no open ask in lane web-shop\n", "")
    code, out, _ = run("list", *KEY, "--all")                # the closed ones are there: they are the answer
    assert code == 0 and "ask in lane" not in out and "Raise the price?" in out and "Cheaper courier?" in out, out


def test_G11_1_P410_a_lane_with_no_ask_at_all_says_that(home):  # noqa: F811
    assert run("hook", "session-start", stdin=json.dumps(
        {"session_id": "00000000-0000-4000-8000-000000000410", "hook_event_name": "session-start", "source": "startup",
         "cwd": "/home/user/project", "session_title": "Quiet Lane"}))[0] == 0
    for argv, want in ((("list", "--lane", "quiet-lane"), "no open ask in lane quiet-lane\n"),
                       (("list", "--lane", "quiet-lane", "--all"), "no ask in lane quiet-lane\n")):
        assert run(*argv) == (0, want, ""), argv


def test_G11_1_P410_the_json_answer_and_the_export_are_as_they_were():
    close()
    code, out, err = run("list", *KEY, "--json")
    assert (code, err) == (0, "")
    assert json.loads(out) == {"ok": True, "exit": 0, "message": "", "ids": [], "asks": [], "data": {}}
    assert "no open ask" not in run("export", *KEY)[1]


@pytest.mark.skipif(IS_ROOT, reason="root reads every file")
def test_G11_1_P410_a_log_that_could_not_be_read_is_never_no_open_ask():
    close()
    give_back = unreadable(store.log_path("web-shop"))
    try:
        out = run("list", *KEY)[1]
    finally:
        give_back()
    assert out.strip() and "no open ask" not in out, out


def test_G11_1_P410_a_log_with_a_damaged_line_is_never_no_open_ask():
    close()
    with open(store.log_path("web-shop"), "ab") as f:
        f.write(b"not an event\n")
    out = run("list", *KEY)[1]
    assert out.strip() and "no open ask in lane" not in out, out


def test_G11_1_P410_the_line_fits_the_terminal(monkeypatch):
    close()
    monkeypatch.setenv("COLUMNS", "20")
    out = run("list", *KEY)[1]
    assert out.count("\n") == 1 and len(out) <= 21, out
