"""P425 (G6.8): a command that Pit Board prints about an ask of a lane that is not the reader's own names that lane.

Seen 2026-12-23 on Linux with 0.1.6, 0.1.7 and the build for 0.1.8: in a session of lane one, `pitboard list --lane two`
and `pitboard board --all --lane two` ended a cut line with `pitboard show A1`. Every lane has an A1, so that command
showed lane one's: another ask than the line it stood on. The same held for the line for two asks of one ID, for the
history's last line, and for the step after a write that may have failed. What a board says of an answer is P426's.

Each command is taken from what was printed and run in the same session: the ask it brings must be the one it stood by.
Where the lane is the reader's own, the short line stays.
"""
import io
import json
import os
import re
import shlex

import pytest

from pitboard import cli, store
from test_g10_p299_the_status_line_names_the_lane_of_the_sessions_name import SID, add, home, row, run  # noqa: F401

ONE, TWO, LONG = "one", "two", "k" * 64
WORDS = "a title so long that every view has to cut it before its end, at every width that is read here "
HANDED = re.compile(r"pitboard (?:(?:show|update|answer|withdraw|ok|no) (?:A\d+|<ID>)|list(?! --all-lanes)|board)"
                    r"(?: --all\b)?(?: --lane [a-z0-9-]+)?")
VIEWS = {"list": ("list",), "list --all": ("list", "--all"), "board": ("board", "--plain"),
         "board --all": ("board", "--all", "--plain"), "show": ("show", "A1")}
NAMED = "Answer in lane {}'s own session, not in another one."     # P426: the board of a lane that --lane named


def lane_with(key, n=2, doubled=False):
    """A lane whose asks A1 to An name it in their titles; `doubled`: its last has the ID of the one before it."""
    for i in range(n):
        run("add", "--lane", key, "--title", f"{key[:5]} {WORDS}{i}", "--suggested", "yes", "--stops-nothing")
    if doubled:
        path = store.log_path(key)
        with open(path, "rb") as f:
            raw = f.read()
        with open(path, "wb") as f:
            f.write(raw.replace(f'"A{n}"'.encode(), f'"A{n - 1}"'.encode()))
        os.unlink(store.state_path(key))                      # it knew the last number: not a lost ask here
        store.rebuild_state(key)


@pytest.fixture
def two_lanes(home, monkeypatch):  # noqa: F811
    lane_with(ONE)
    row(ONE, "One")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SID)


def commands(said):
    """Every command in a view, each whole: a line's end inside one is a space."""
    return sorted(set(HANDED.findall(" ".join(said.split()))))


def lanes_of(command):
    """The lanes of the asks that a printed command brings, in this session."""
    out = io.StringIO()
    cli.main(shlex.split(command.replace("<ID>", "A1"))[1:] + ["--json"], stdout=out, stderr=io.StringIO())
    got = json.loads(out.getvalue())
    return {f"lane {a['lane']}'s ask" for a in got["asks"]} or {got["message"]}


def faults(said, key):
    got = {c: lanes_of(c) for c in commands(said)}
    want = f"lane {key}'s ask"
    return [f"{c!r} brings {', '.join(sorted(lanes))}, not {want}" for c, lanes in got.items() if lanes != {want}]


def last_words(said):
    """The board's own last line; the line for a home of another name (P39) comes after it."""
    return [ln for ln in said.splitlines() if ln.startswith(("Answer", "pb = ", "pitboard board"))][-1]


@pytest.mark.parametrize("width", ["40", "100"])
@pytest.mark.parametrize("world", ["two asks", "two asks of one ID", "more than fit"])
def test_G6_8_P425_every_command_about_another_lanes_ask_brings_that_lanes(two_lanes, monkeypatch, world, width):
    monkeypatch.setenv("COLUMNS", width)
    lane_with(TWO, *{"two asks": (2,), "two asks of one ID": (3, True), "more than fit": (40,)}[world])
    bad, seen = [], set()
    for name, argv in VIEWS.items():
        said = run(*argv, "--lane", TWO)
        seen |= {name} if commands(said) else set()
        bad += [f"{name}: {x}" for x in faults(said, TWO)]
        assert commands(json.loads(run(*argv, "--lane", TWO, "--json"))["message"]) == commands(said), name
    for lane in (ONE, TWO):                                   # every lane's list, as it was: each line by its own lane
        for ln in re.split(rf"(?m)^(?=(?:{ONE}|{TWO}) )", run("list", "--all-lanes", "--sort", "stopped")):
            bad += [f"list --all-lanes: {x}" for x in faults(ln, lane)] if ln.startswith(lane + " ") else []
    assert not bad, "\n".join(bad)
    assert seen == set(VIEWS) - {"show"}, "each view but `show` hands a command here"


def test_G6_8_P425_the_last_line_of_another_lanes_history_names_that_lane_and_its_board_offers_no_answer(two_lanes):
    """`pb` typed in this session is lane one's board; `ok A1` would be lane one's A1 (P426)."""
    lane_with(TWO)
    assert last_words(run("board", "--plain", "--lane", TWO)) == NAMED.format(TWO)
    assert last_words(run("board", "--all", "--plain", "--lane", TWO)) == \
        f"pitboard board --lane {TWO} = open asks · pitboard show A1 --lane {TWO} = one ask in full"


def test_G6_8_P425_after_a_write_that_may_have_failed_the_step_lists_the_lane_it_was_for(two_lanes):
    lane_with(TWO)
    said = {k: cli._log_failed(store.NotKnown(store.log_path(k), OSError("full"), OSError("full"))) for k in (ONE, TWO)}
    assert commands(said[TWO]) == ["pitboard list --lane two"] and commands(said[ONE]) == ["pitboard list"], said
    assert not faults(said[TWO], TWO) + faults(said[ONE], ONE)


@pytest.mark.parametrize("by", ["the lane map", "PITBOARD_LANE"])
@pytest.mark.parametrize("flag", [(), ("--lane", ONE)], ids=["no flag", "its own lane named"])
def test_G6_8_P425_in_the_readers_own_lane_the_short_line_stays(two_lanes, monkeypatch, flag, by):
    lane_with(ONE, 2, doubled=True)
    if by == "PITBOARD_LANE":
        monkeypatch.delenv("CLAUDE_CODE_SESSION_ID")
        monkeypatch.setenv("PITBOARD_LANE", ONE)
    for name, argv in VIEWS.items():
        said = run(*argv, *flag)
        assert not any("--lane" in c for c in commands(said)) and not faults(said, ONE), (name, said)
    last = NAMED.format(ONE) if flag else "Answer: ok A3 A4 · no A4 · or just reply · pb all = history"
    assert last_words(run("board", "--plain", *flag)) == last
    assert last_words(run("board", "--all", "--plain", *flag)) == "pb = open asks · pitboard show A1 = one ask in full"


def test_G6_8_P425_a_reader_with_no_lane_gets_the_lane_named(home):  # noqa: F811
    """Without it the command ends 3 there: which lane?"""
    lane_with(TWO, 3, doubled=True)
    for name, argv in VIEWS.items():
        assert not faults(run(*argv, "--lane", TWO), TWO), name


def test_G6_8_P425_the_command_is_whole_under_the_longest_key(two_lanes):
    lane_with(LONG, 40)
    lane_with(LONG, 2, doubled=True)
    for name, argv in VIEWS.items():
        said = run(*argv, "--lane", LONG)
        lines = said.splitlines()
        for c in commands(said):
            assert any(c in ln for ln in lines) and c.endswith(f"--lane {LONG}"), (name, c)


def test_G6_8_P425_a_lane_map_that_cannot_be_read_gets_the_lane_named(two_lanes):
    from pitboard import lane as L
    lane_with(TWO)
    with open(L.map_path(), "w", encoding="utf-8") as f:
        f.write("{")
    out, err = io.StringIO(), io.StringIO()
    assert cli.main(["list", "--lane", TWO], stdout=out, stderr=err) == 0, err.getvalue()
    assert commands(out.getvalue()) == [f"pitboard show A{i} --lane {TWO}" for i in (1, 2)], out.getvalue()
