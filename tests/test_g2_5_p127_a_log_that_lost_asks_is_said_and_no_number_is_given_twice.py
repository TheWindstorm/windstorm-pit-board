"""P127 (#225, G2.5): a lane's log that lost something is said, and an ask's number is never given out twice.

Seen 2026-11-25 in made homes, with the 0.1.3 release head, and again 2026-12-20 on Linux, on the released 0.1.5 and
on 0.1.6's release head: with the log's last line cut off, no view said that A3 was gone and the next `add` gave A3
to another ask; four lines that are no events were passed over with no word; with a log of 0 bytes the next `add`
gave A1.

The maintainer's rulings, 2026-12-20: Pit Board repairs nothing in the log. The board and the list say in one line how
many lines of the log are not events, with the file; `version` says how many lanes' logs hold such lines, without
naming them. Before the state file is made anew from a log that holds fewer asks than it knew, the asks it lacks are
named, in the board and the list only, in one line: "these asks were in the log and are not now: <IDs>. Pit Board
repairs nothing; the file is <path>. If you have a copy of it, putting it back ends this line." It stands until the
log holds those asks again, never ended by time; the status line and the hooks do not say this line (P354: the status
line says in a few words that asks are gone, until the person marks it as seen; a hook's board says this line where
nothing is open). The state file keeps
the highest number ever given (max_given), so `add` never gives out a number the log or the state file shows as given.
No road of Pit Board's own shortens a log while its state file stays: a write that fails is cut back to the length it
found (P289), and uninstall takes the state folder before it deletes the log (its delete runs only once all of the
tool went); each holds no line.
"""
import json
import os

import pytest

from pitboard import cli, lane as L, store
from test_g2_4_p289_an_event_is_in_the_log_whole_or_not_at_all import (SID, Disk, a_lane_with_open_asks, hook,
                                                                        log_bytes)
from test_g2_4_p289_an_event_is_in_the_log_whole_or_not_at_all import home  # noqa: F401  (the fixture)
from test_g2_4_p289_an_event_is_in_the_log_whole_or_not_at_all import run as run_with_input
from test_g2_4_p126_a_write_the_lanes_log_could_not_take_is_never_lost_in_silence import run, words

LOST = "these asks were in the log and are not now:"
BAD = ("not json at all", "[1, 2, 3]", "word", "42")       # four kinds of line that are no event


def views(key):
    """The board and the list, each read as words (the line may wrap), with its exit."""
    return {name: run(*argv) for name, argv in (("board", ["board", "--plain", "--lane", key]),
                                                ("list", ["list", "--lane", key]))}


def lost_line(key, ids):
    where = L._short(store.log_path(key))
    return (f"{LOST} {', '.join(ids)}. Pit Board repairs nothing; the file is {where}. If you have a copy of it, "
            "putting it back ends this line.")


def lines_of(raw):
    return [ln + b"\n" for ln in raw.split(b"\n") if ln]


def add(key, title="The next one?"):
    code, said = run("add", "--lane", key, "--title", title, "--suggested", "yes")
    asks = [a["ask"] for a in store.read_state(key)["asks"] if a.get("title") == title]
    return code, said, asks


def quiet(key):
    """The status line and a hook: nothing of a lost ask (the board and the list only)."""
    _, out, err = run_with_input("status", stdin=json.dumps({"session_id": SID,
                                                            "workspace": {"current_dir": "/home/user/project"}}))
    status = out + err
    told = hook("user-prompt-submit", prompt="What is next?")
    return [f"{what} says it: {text!r}" for what, text in (("the status line", status), ("a hook", told))
            if "were in the log" in text]


def a_log_cut_at_a_line_names_what_it_lost_and_the_next_add_takes_a_new_number(home, monkeypatch, keep):
    key = a_lane_with_open_asks(3)
    whole = log_bytes(key)
    with open(store.log_path(key), "wb") as f:
        f.write(b"".join(lines_of(whole)[:keep]))
    gone = [f"A{n}" for n in range(keep + 1, 4)]
    faults = []
    for name, (code, said) in views(key).items():
        if code != 0 or words(said).count(words(lost_line(key, gone))) != 1:
            faults.append(f"{name}: exit {code}, not the one lost line for {gone}: {said!r}")
    code, said, got = add(key)
    if code != 0 or got != ["A4"]:
        faults.append(f"the next add: exit {code}, numbered {got}, not A4: {said!r}")
    for name, (code, said) in views(key).items():                 # the log still lacks them: the line stands
        if words(lost_line(key, gone)) not in words(said):
            faults.append(f"{name}, after the add: the lost line is gone: {said!r}")
    faults += quiet(key)
    assert not faults, f"the log cut to its first {keep} line(s):\n" + "\n".join(faults)


def putting_the_copy_back_ends_the_line(home, monkeypatch):
    key = a_lane_with_open_asks(3)
    whole = log_bytes(key)
    with open(store.log_path(key), "wb") as f:
        f.write(b"".join(lines_of(whole)[:1]))
    assert LOST in words(views(key)["board"][1])
    with open(store.log_path(key), "wb") as f:                    # the person's copy, put back
        f.write(whole)
    for name, (code, said) in views(key).items():
        assert code == 0 and LOST not in words(said) and "A3" in said, (name, said)


def lines_that_are_no_events_are_counted_with_the_file(home, monkeypatch):
    key = a_lane_with_open_asks(2)
    with open(store.log_path(key), "ab") as f:
        f.write("".join(b + "\n" for b in BAD).encode())
    want = f"4 lines of the lane's log are not events: {L._short(store.log_path(key))}"
    faults = []
    for name, (code, said) in views(key).items():
        if code != 0 or words(said).count(want) != 1 or LOST in words(said):
            faults.append(f"{name}: exit {code}, not the one line {want!r}: {said!r}")
    code, said = run("version")
    if "1 lane's log holds lines that are not events: pitboard board in that lane names the file" not in words(said):
        faults.append(f"version: exit {code}, the lane's log with lines that are not events is not said: {said!r}")
    code, said, got = add(key)
    if code != 0 or got != ["A3"]:
        faults.append(f"the next add: exit {code}, numbered {got}, not A3: {said!r}")
    assert not faults, "\n".join(faults)


def a_half_line_a_write_closed_is_counted(home, monkeypatch):
    """A half line at the log's end (one an earlier version left) may be a write still going on, so it is left; the
    next write closes it with a line feed (P289), and from then it is a line that is not an event, counted."""
    key = a_lane_with_open_asks(2)
    with open(store.log_path(key), "ab") as f:
        f.write(b'{"type": "asked", "ask": "A')
    code, said, got = add(key)
    assert code == 0 and got == ["A3"], (code, said, got)
    want = f"1 line of the lane's log is not an event: {L._short(store.log_path(key))}"
    for name, (code, said) in views(key).items():
        assert code == 0 and words(said).count(want) == 1 and LOST not in words(said), (name, said)


def a_write_cut_back_by_pit_board_itself_says_no_loss(home, monkeypatch):
    """P289's road: a write the disk could not take is cut back to the length it found; the log lost nothing."""
    key = a_lane_with_open_asks(2)
    with monkeypatch.context() as m:
        Disk(m, store.log_path(key), room=60)
        run("add", "--lane", key, "--title", "Cut back?", "--suggested", "yes")
    for name, (code, said) in views(key).items():
        assert code == 0 and LOST not in words(said) and "not events" not in words(said), (name, said)
    code, said, got = add(key)
    assert code == 0 and got == ["A3"], (code, said, got)
    for name, (code, said) in views(key).items():                 # a half line left behind would show here, closed
        assert code == 0 and LOST not in words(said) and "not an event" not in words(said), (name, said)


def the_state_taken_before_the_log_as_uninstall_does_says_no_loss(home, monkeypatch):
    """Uninstall's order: the state folder goes with the tool, and the log only after (delete_kept runs once all of
    the tool went). A lane begun anew then starts at A1, with no lost line: nothing remembers, and nothing was lost."""
    key = a_lane_with_open_asks(3)
    state = os.path.dirname(store.state_path(key))
    for name in os.listdir(state):
        os.remove(os.path.join(state, name))
    os.remove(store.log_path(key))
    code, said, got = add(key, "Begun anew?")
    assert code == 0 and got == ["A1"], (code, said, got)
    for name, (code, said) in views(key).items():
        assert code == 0 and LOST not in words(said), (name, said)


def a_number_set_by_hand_far_past_the_log_is_not_read_on_any_road(home, monkeypatch, past):
    """A state file whose max_given was set by hand far past the log's own top: one meaning on every road. Past
    store.LOST_RANGE it is not read (add gives the log's top + 1, no ask is named as lost, and the state file written
    after holds no such number); at the border itself it is read (add gives the number above it)."""
    key = a_lane_with_open_asks(2)
    store.read_state(key)                                          # a cache true for the log
    path = store.state_path(key)
    with open(path, encoding="utf-8") as f:
        st = json.load(f)
    st["max_given"] = 2 + past
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st, f)
    read = past <= store.LOST_RANGE
    want = f"A{2 + past + 1}" if read else "A3"
    code, said, got = add(key)
    faults = [] if code == 0 and got == [want] else [f"the next add: exit {code}, numbered {got}, not {want}: {said!r}"]
    for name, (code, said) in views(key).items():
        if LOST in words(said) and not read:
            faults.append(f"{name}: asks are named as lost: {said!r}")
    with open(path, encoding="utf-8") as f:
        kept = json.load(f).get("max_given")
    if not read and kept > 3:
        faults.append(f"the state file written after the add still holds max_given {kept}")
    assert not faults, f"max_given set by hand to the log's top + {past}:\n" + "\n".join(faults)


CASES = (
    [pytest.param(a_log_cut_at_a_line_names_what_it_lost_and_the_next_add_takes_a_new_number, {"keep": keep},
                  id=f"the log cut to its first {keep} line(s)") for keep in (2, 1, 0)]
    + [pytest.param(putting_the_copy_back_ends_the_line, {}, id="the copy put back ends the line"),
       pytest.param(lines_that_are_no_events_are_counted_with_the_file, {}, id="four lines that are no events"),
       pytest.param(a_half_line_a_write_closed_is_counted, {}, id="a half line a write closed"),
       pytest.param(a_write_cut_back_by_pit_board_itself_says_no_loss, {}, id="a write P289 cut back"),
       pytest.param(the_state_taken_before_the_log_as_uninstall_does_says_no_loss, {}, id="uninstall's order")]
    + [pytest.param(a_number_set_by_hand_far_past_the_log_is_not_read_on_any_road, {"past": past}, id=f"max_given "
                    f"set by hand to the log's top + {what}") for past, what in ((store.LOST_RANGE + 1, "LOST_RANGE + 1"),
                                                                              (store.LOST_RANGE, "LOST_RANGE"))])


@pytest.mark.parametrize("case, given", CASES)
def test_G2_5_P127_a_log_that_lost_asks_is_said_and_no_number_is_given_twice(home, monkeypatch, case, given):
    """P127's row: the log cut at each line, each kind of bad line planted, the words and the next number read; and
    Pit Board's own roads that make a log shorter, or the state go, say no loss."""
    case(home, monkeypatch, **given)
